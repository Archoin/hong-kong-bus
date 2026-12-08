#!/usr/bin/env python3
"""Reduce the Transport Department routes-and-fares GeoJSON to stops inside the game bounds.

Usage: python3 tools/map_source/td_stops/filter_stops.py <dir with JSON_BUS.json and JSON_GMB.json> <date>
Writes tools/map_source/td_stops/stops_in_bounds.json (one record per stop ID, routes merged).
"""
import json, math, re, sys
from pathlib import Path

ORIGIN = (114.1515, 22.2858)
XMET = 111320 * math.cos(math.radians(ORIGIN[1])); ZMET = 111320
BOUNDS = (-2906, -475, 2344, 1325)


def project(lon, lat):
    return (lon - ORIGIN[0]) * XMET, (ORIGIN[1] - lat) * ZMET


def main():
    src = Path(sys.argv[1]); date = sys.argv[2]
    stops = {}
    for name, kind in [('JSON_BUS.json', 'franchised_bus'), ('JSON_GMB.json', 'green_minibus')]:
        data = json.loads((src / name).read_text(encoding='utf-8-sig'))
        for feature in data['features']:
            lon, lat = feature['geometry']['coordinates'][:2]
            x, z = project(lon, lat)
            if not (BOUNDS[0] <= x <= BOUNDS[2] and BOUNDS[1] <= z <= BOUNDS[3]): continue
            p = feature['properties']; sid = p['stopId']
            clean = lambda s: re.sub(r'^.*<br>', '', s or '').strip()
            row = stops.setdefault(sid, {'stop_id': sid, 'kind': kind, 'operators': [], 'name_en': clean(p['stopNameE']),
                                         'name_zh': clean(p['stopNameC']), 'lon': lon, 'lat': lat, 'routes': []})
            for op in (p.get('companyCode') or '').split('+'):
                if op and op not in row['operators']: row['operators'].append(op)
            if p['routeNameE'] not in row['routes']: row['routes'].append(p['routeNameE'])
    rows = sorted(stops.values(), key=lambda r: (r['kind'], r['stop_id']))
    for r in rows: r['routes'].sort(); r['operators'].sort()
    out = Path(__file__).with_name('stops_in_bounds.json')
    out.write_text(json.dumps({'source': 'Transport Department, HKSAR Government, via DATA.GOV.HK: Routes and fares of public transport (GeoJSON) JSON_BUS.json and JSON_GMB.json',
                               'downloaded': date,
                               'filter': f'stops whose WGS84 point projects inside game bounds {BOUNDS} with origin {ORIGIN[0]},{ORIGIN[1]} at 1:1',
                               'stops': rows}, ensure_ascii=False, indent=1) + '\n')
    print(len(rows), 'stops;', sum(r['kind'] == 'franchised_bus' for r in rows), 'bus,', sum(r['kind'] == 'green_minibus' for r in rows), 'GMB')


if __name__ == '__main__':
    main()
