"""Step 3: fill missing coordinates, assign campus areas, snap roadway incidents to roads.

Campus areas are approximate rectangles (see area()), not official boundaries.
STREET lists the street names used to place entries that DPSS published
without coordinates. Add a street here if new entries go unmapped.
"""
import re
import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point
from shapely.ops import nearest_points

AREAS = ['Medical Campus', 'Central Campus', 'Athletic Campus', 'North Campus',
         'Other Ann Arbor', 'Outside Ann Arbor', 'Location not mapped']
STREET = {'TAPPAN': 'TAPPAN', 'UNIVERSITY': 'UNIVERSITY', 'FIFTH': '5TH', 'CHURCH': 'CHURCH ST', 'THOMPSON': 'THOMPSON',
          'ANN': 'ANN', 'OBSERVATORY': 'OBSERVATORY', 'WILLARD': 'WILLARD', 'HOOVER': 'HOOVER', 'DEAN': 'DEAN',
          'WASHTENAW': 'WASHTENAW', 'HILL': 'HILL', 'FULLER': 'FULLER', 'MEDICAL': 'MEDICAL CENTER', 'GEDDES': 'GEDDES',
          'HUBBARD': 'HUBBARD', 'FOURTH': '4TH', 'HANNAH': 'MARK HANNAH', 'ZINA': 'ZINA PITCHER', 'GLEN': 'GLEN',
          'CATHERINE': 'CATHERINE', 'STRAWBERRY': 'STRAWBERRY LAKE'}
CAMPUS_CENTER = (-83.7382, 42.2768)


def load_roads(path):
    r = gpd.read_file(path).to_crs(26917)  # UTM 17N, meters
    for c in ['FEDIRP', 'NAME', 'FETYPE', 'FEDIRS']:
        r[c] = r[c].fillna('').astype(str)
    r['rname'] = (r.FEDIRP.str.strip() + ' ' + r.NAME.str.strip() + ' ' + r.FETYPE.str.strip() + ' ' + r.FEDIRS.str.strip()
                  ).str.replace(r'\s+', ' ', regex=True).str.strip().str.upper()
    for c in ['FRADDL', 'TOADDL', 'FRADDR', 'TOADDR', 'NFC']:
        r[c] = pd.to_numeric(r[c], errors='coerce').fillna(0)
    r = r.reset_index(drop=True)
    r['sid'] = r.index
    return r


def area(la, lo, ok):
    if not ok: return 'Outside Ann Arbor'
    if (42.2795 <= la <= 42.2875 and -83.7345 <= lo <= -83.7190) or (42.2875 < la <= 42.2900 and -83.7370 <= lo <= -83.7250): return 'Medical Campus'
    if 42.2875 < la <= 42.3050 and -83.7300 <= lo <= -83.6950: return 'North Campus'
    if 42.2600 <= la < 42.2725 and -83.7560 <= lo <= -83.7300: return 'Athletic Campus'
    if 42.2690 <= la <= 42.2875 and -83.7520 <= lo <= -83.7190: return 'Central Campus'
    return 'Other Ann Arbor'


def geocode(df, r):
    df['geo_source'] = np.where(df.latitude.fillna(0) != 0, 'DPSS', '')
    good = df[df.geo_source == 'DPSS']
    norm = lambda s: re.sub(r'\s+', ' ', s.upper().replace('.', '')).strip()
    addr_pt = good.groupby(good.address.map(norm))[['latitude', 'longitude']].median()
    loc_pt = good[good.location != ''].groupby('location')[['latitude', 'longitude']].median()

    # 1) same address or same facility name as an entry that has coordinates
    for i, row in df[df.geo_source == ''].iterrows():
        a = norm(row.address)
        if a in addr_pt.index:
            df.loc[i, ['latitude', 'longitude']] = addr_pt.loc[a].values; df.loc[i, 'geo_source'] = 'Matched address'
        elif row.location in loc_pt.index:
            df.loc[i, ['latitude', 'longitude']] = loc_pt.loc[row.location].values; df.loc[i, 'geo_source'] = 'Matched location'
        elif a in ('CCTC', 'CENTRAL CAMPUS TRANSIT') and 'CCTC' in loc_pt.index:
            df.loc[i, ['latitude', 'longitude']] = loc_pt.loc['CCTC'].values; df.loc[i, 'geo_source'] = 'Matched location'

    # 2) intersections and street address ranges on the road network
    def segs(token):
        if token == 'CHURCH ST': return r[r.rname == 'CHURCH ST']
        return r[r.NAME.str.strip().str.upper() == token]
    diag = gpd.GeoSeries([Point(*CAMPUS_CENTER)], crs=4326).to_crs(26917)[0]

    def place(row):
        a = (row.address.upper() + ' ' + row.location.upper()).replace('ANN ARBOR', '').replace('MEDICAL/', 'MEDICAL CENTER/')
        toks = [t for t in STREET if re.search(r'\b' + t + r'\b', a)]
        if len(toks) >= 2:
            s1, s2 = segs(STREET[toks[0]]), segs(STREET[toks[1]])
            if len(s1) and len(s2):
                u1, u2 = s1.union_all(), s2.union_all()
                if u1.distance(u2) < 30:
                    return nearest_points(u1, u2)[0], 'Road intersection'
        m = re.search(r'(\d+)', a)
        if toks and m:
            n = int(m.group(1)); s = segs(STREET[toks[0]])
            rng = s[['FRADDL', 'TOADDL', 'FRADDR', 'TOADDR']]
            hit = s[(rng.min(axis=1) <= n + 99) & (rng.max(axis=1) >= n) & (s[['FRADDL', 'TOADDL']].max(axis=1) > 0)]
            if len(hit):
                g = hit.geometry.iloc[np.argmin(hit.distance(diag))]
                return g.interpolate(0.5, normalized=True), 'Road address range'
        return None, ''

    for i, row in df[df.geo_source == ''].iterrows():
        p, src = place(row)
        if p is not None:
            ll = gpd.GeoSeries([p], crs=26917).to_crs(4326)[0]
            df.loc[i, ['latitude', 'longitude']] = [ll.y, ll.x]; df.loc[i, 'geo_source'] = src

    # Areas
    lat, lon = df.latitude.fillna(0), df.longitude.fillna(0)
    in_aa = lat.between(42.225, 42.335) & lon.between(-83.80, -83.64)
    df['area'] = [area(a, b, (c and a != 0)) for a, b, c in zip(lat, lon, in_aa)]
    df.loc[df.geo_source == '', 'area'] = 'Location not mapped'

    # Snap roadway incidents to the road network
    pts = gpd.GeoSeries([Point(x, y) for x, y in zip(lon, lat)], crs=4326, index=df.index).to_crs(26917)
    sidx = r.sindex
    df['road_segs'] = [[] for _ in range(len(df))]
    df['snap_lat'] = np.nan; df['snap_lon'] = np.nan
    todo = df.index[(df.setting == 'Roadway') & ~df.area.isin(['Location not mapped', 'Outside Ann Arbor'])]
    for i in todo:
        p = pts[i]; near = r.iloc[sidx.query(p.buffer(120))]
        if not len(near): continue
        d = near.distance(p); j = d.idxmin(); sp = nearest_points(r.geometry[j], p)[0]
        legs = near[near.distance(sp) < 12].sid.tolist()
        ll = gpd.GeoSeries([sp], crs=26917).to_crs(4326)[0]
        df.at[i, 'road_segs'] = legs; df.loc[i, ['snap_lat', 'snap_lon']] = [ll.y, ll.x]
    return df
