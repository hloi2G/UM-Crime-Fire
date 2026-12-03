"""Step 4: write the files the page loads (site/data/)."""
import json
from datetime import datetime
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import box, Point

from classify import GROUP_ORDER, SETTINGS, OUTCOMES
from geo import AREAS

VIEW = (-83.785, 42.228, -83.64, 42.33)  # map extent for roads.json


def export(df, r, site_data, stats, unknown, data_through):
    df = df.sort_values(['dt', 'id']).reset_index(drop=True)

    offs = df.groupby(['group', 'offense', 'description']).size().reset_index(name='n')
    offs['gi'] = offs.group.map(GROUP_ORDER.index)
    offs = offs.sort_values(['gi', 'n', 'offense'], ascending=[True, False, True]).reset_index(drop=True)
    off_index = {o: i for i, o in enumerate(offs.offense)}

    # Display names and location keys
    addr_name = df[df.location != ''].groupby('address').location.agg(lambda s: s.value_counts().index[0])
    def lname(row):
        if row.location: return row.location.title()
        if row.address in addr_name.index: return addr_name[row.address].title()
        return row.address.title()
    df['lat'] = np.where(df.snap_lat.notna(), df.snap_lat, df.latitude).astype(float)
    df['lon'] = np.where(df.snap_lat.notna(), df.snap_lon, df.longitude).astype(float)
    df['mapped'] = (df.area != 'Location not mapped') & df.latitude.notna() & (df.latitude != 0)
    df['lk'] = df.lat.round(5).astype(str) + ',' + df.lon.round(5).astype(str)
    df['nm'] = df.apply(lname, axis=1)
    m = df[df.mapped]
    # Merge points that share a display name and lie within 200 m of that name's most common point
    for nm, g in m[m.setting != 'Roadway'].groupby('nm'):
        canon = g.lk.value_counts().index[0]; la, lo = map(float, canon.split(','))
        d = np.hypot((g.lat - la) * 111000, (g.lon - lo) * 82000)
        df.loc[g.index[d < 200], 'lk'] = canon
    m = df[df.mapped]

    # Roadway stubs: road pieces within 30 m of the snapped point
    rgeo = r.set_index('sid').geometry
    stubs = {}
    for _, row in m[m.road_segs.map(len) > 0].iterrows():
        if row.lk in stubs: continue
        p = gpd.GeoSeries([Point(row.lon, row.lat)], crs=4326).to_crs(26917)[0].buffer(30)
        pieces = []
        for s in row.road_segs:
            g = rgeo[s].intersection(p)
            for ln in ([g] if g.geom_type == 'LineString' else getattr(g, 'geoms', [])):
                if ln.length > 1:
                    pieces.append([[round(x, 5), round(y, 5)] for x, y in gpd.GeoSeries([ln], crs=26917).to_crs(4326)[0].coords])
        stubs[row.lk] = pieces
    locs = []
    li = {}
    for k, g in m.groupby('lk'):
        la, lo = map(float, k.split(','))
        li[k] = len(locs)
        locs.append([la, lo, g.nm.value_counts().index[0], g.address.value_counts().index[0].title(), stubs.get(k, [])])

    inc = [[row.id, row.dt.strftime('%Y-%m-%d %H:%M'), off_index[row.offense], SETTINGS.index(row.setting),
            AREAS.index(row.area), OUTCOMES.index(row.outcome), li[row.lk] if row.mapped else -1, row.narrative]
           for row in df.itertuples()]

    now = datetime.now(ZoneInfo('America/Detroit'))
    meta = dict(
        generated=now.isoformat(timespec='minutes'),
        data_start='2025-01-01',
        data_through=data_through,
        latest_incident=df.dt.max().strftime('%Y-%m-%d %H:%M') if len(df) else None,
        raw_rows=stats['raw_rows'], duplicates_removed=stats['duplicates_removed'],
        incidents=len(df),
        geo_source={k: int(v) for k, v in df.geo_source.replace('', 'Not mapped').value_counts().items()},
        unmapped=int((~df.mapped).sum()),
        uncategorized_descriptions=unknown,
    )
    payload = dict(meta=meta, groups=GROUP_ORDER, settings=SETTINGS, areas=AREAS, outcomes=OUTCOMES,
                   offenses=[[o, int(gi), d] for o, gi, d in zip(offs.offense, offs.gi, offs.description)],
                   locations=locs, incidents=inc)
    with open(site_data / 'incidents.json', 'w', encoding='utf-8') as f:
        json.dump(payload, f, separators=(',', ':'), ensure_ascii=False)

    # Roads clipped to the map extent
    view = gpd.GeoSeries([box(*VIEW)], crs=4326).to_crs(26917)[0]
    rr = r[r.intersects(view)].copy(); rr['geometry'] = rr.geometry.simplify(2.5); rr = rr.to_crs(4326)
    roads = []
    for _, s in rr.iterrows():
        cls = 1 if s.NFC in (1, 2) else 2 if s.NFC in (3, 4) else 3 if s.NFC == 5 else 4
        g = s.geometry; lines = [g] if g.geom_type == 'LineString' else list(g.geoms)
        for ln in lines:
            roads.append([cls, (s.rname.title() if cls <= 3 else ''), [[round(x, 5), round(y, 5)] for x, y in ln.coords]])
    with open(site_data / 'roads.json', 'w', encoding='utf-8') as f:
        json.dump(roads, f, separators=(',', ':'))

    # Full cleaned table for download
    out = pd.DataFrame({
        'id': df.id, 'datetime': df.dt.dt.strftime('%Y-%m-%d %H:%M'), 'offense': df.offense, 'dpss_description': df.description,
        'offense_group': df.group, 'setting': df.setting, 'area': df.area, 'outcome': df.outcome,
        'disposition': df.disposition, 'location': df.nm, 'address': df.address,
        'latitude': df.latitude.round(6), 'longitude': df.longitude.round(6), 'geo_source': df.geo_source.replace('', 'Not mapped'),
        'narrative': df.narrative})
    out.to_csv(site_data / 'dpss_incidents.csv', index=False, encoding='utf-8')
    return meta, len(locs), len(roads)
