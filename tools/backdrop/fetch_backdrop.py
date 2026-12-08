#!/usr/bin/env python3
"""Fetch low-detail backdrop sources: a coarse DEM (Copernicus GLO-90 via Open-Meteo)
and OSM building footprints with heights across the harbour and beyond the survey.
Writes into tools/map_source/backdrop/. Owner approved these downloads 2026-12-08."""
import json, sys, time, urllib.request, urllib.parse
from pathlib import Path
OUT = Path(__file__).resolve().parents[1] / 'map_source/backdrop'
UA = {'User-Agent': 'hong-kong-bus-map-builder/1.0'}

def get(url, data=None):
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, data=data, headers=UA)
            with urllib.request.urlopen(req, timeout=180) as r: return r.read()
        except Exception as e:
            print('retry', attempt, e, file=sys.stderr); time.sleep(30 * (attempt + 1))
    raise SystemExit('failed: ' + url[:80])

def dem():
    lat0, lat1, lon0, lon1, step = 22.235, 22.345, 114.095, 114.235, 0.002
    lats = [round(lat1 - i * step, 5) for i in range(int((lat1 - lat0) / step) + 1)]
    lons = [round(lon0 + i * step, 5) for i in range(int((lon1 - lon0) / step) + 1)]
    pts = [(a, o) for a in lats for o in lons]; elev = []
    for k in range(0, len(pts), 100):
        chunk = pts[k:k + 100]
        q = urllib.parse.urlencode({'latitude': ','.join(str(a) for a, _ in chunk), 'longitude': ','.join(str(o) for _, o in chunk)})
        elev += json.loads(get('https://api.open-meteo.com/v1/elevation?' + q))['elevation']
        time.sleep(6)  # Open-Meteo rate-limits by location count
    (OUT / 'dem.json').write_text(json.dumps({'source': 'Copernicus DEM GLO-90 via Open-Meteo', 'lats': lats, 'lons': lons, 'elevation': elev}))
    print('dem', len(lats), 'x', len(lons))

def buildings():
    # Kowloon waterfront to Mong Kok; Causeway Bay / North Point; Mid-Levels to the Peak.
    boxes = [(22.2930, 114.1450, 22.3260, 114.1950), (22.2700, 114.1800, 22.2950, 114.2050), (22.2550, 114.1150, 22.2780, 114.1800)]
    servers = ['https://overpass-api.de/api/interpreter']  # mirrors returned database errors 2026-12-08
    for k, bbox in enumerate(boxes):
        path = OUT / f'buildings_{k}.osm'
        if path.exists() and path.stat().st_size > 1000: continue
        query = '[out:xml][timeout:300];(way["building"](%s,%s,%s,%s););(._;>;);out body;' % bbox
        for url in servers:
            try:
                raw = get(url, urllib.parse.urlencode({'data': query}).encode()); break
            except SystemExit as e: print(e, file=sys.stderr)
        else: raise SystemExit('all Overpass servers failed')
        path.write_bytes(raw); print(path.name, len(raw), 'bytes'); time.sleep(10)

if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    if 'dem' in sys.argv[1:] or len(sys.argv) == 1: dem()
    if 'buildings' in sys.argv[1:] or len(sys.argv) == 1: buildings()
