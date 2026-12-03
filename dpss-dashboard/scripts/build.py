"""Rebuild the page data from data/dpss_log.csv and data/ann_arbor_roads.geojson.

Run from the repository root:   python scripts/build.py
Writes site/data/incidents.json, site/data/roads.json and site/data/dpss_incidents.csv.
"""
import json, os, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from clean import clean
from classify import classify
from geo import load_roads, geocode
from export import export

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'
SITE_DATA = ROOT / 'site' / 'data'


def main():
    SITE_DATA.mkdir(parents=True, exist_ok=True)
    df, stats = clean(DATA / 'dpss_log.csv')
    print(f"{stats['raw_rows']} rows read, {stats['duplicates_removed']} duplicates removed, {len(df)} incidents")
    df, unknown = classify(df)
    for d in unknown:
        n = int((df.description == d).sum())
        msg = f"New DPSS description '{d}' ({n} entries) is not in classify.py GROUPS; counted under Other incidents."
        print(('::warning::' if os.environ.get('GITHUB_ACTIONS') else 'WARNING: ') + msg)
    roads = load_roads(DATA / 'ann_arbor_roads.geojson')
    df = geocode(df, roads)
    status_file = DATA / 'pull_status.json'
    through = None
    if status_file.exists():
        through = json.loads(status_file.read_text(encoding='utf-8')).get('complete_through')
    if not through:
        through = df.dt.max().strftime('%Y-%m-%d')
    meta, n_locs, n_roads = export(df, roads, SITE_DATA, stats, unknown, through)
    print(f"Data through {through}. {meta['incidents']} incidents, {n_locs} locations, {n_roads} road lines, "
          f"{meta['unmapped']} not mapped.")
    print('Coordinates:', meta['geo_source'])
    print({f.name: f'{f.stat().st_size // 1024} KB' for f in SITE_DATA.iterdir()})


if __name__ == '__main__':
    main()
