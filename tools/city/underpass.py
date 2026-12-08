"""Pedder Street Underpass: Connaught Road Central's open ramps and covered box.

The 2 m survey grid saw the ramps as a jagged trench and import_map.py drops the
covered part (OSM tunnel=yes), so the ramps dead-ended at a wall of ground.
This tool lays the underpass out from the OSM centrelines, which agree with the
surveyed trench to a metre:

  plan  (run after import_map.py): replaces the OSM ramp edges in district.json
        by two directional carriageways through the tunnel, flagged "underpass",
        and writes the cross-section plan to assets/map_data/underpass.json.
  finish(graded, d) (called by grade_roads.py once the street surface is graded):
        fits the floor profile to the graded street at both ends, sets the
        underpass node heights and lists the height-grid posts the collider
        must leave open (build_city.gd builds the structure itself).
"""
import json, math, sys
import xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OSM = ROOT / 'tools/map_source/osm_raw/north_shore.osm'
DISTRICT = ROOT / 'assets/map_data/district.json'
PLAN = ROOT / 'assets/map_data/underpass.json'
ORIGIN = (114.1515, 22.2858)
XMET = 111320 * math.cos(math.radians(ORIGIN[1])); ZMET = 111320
TUNNEL_NAME = 'Pedder Street Underpass'
STEP = 2.0            # centreline sample spacing (m)
LANE_OFFSET = 4.6     # each 2-lane carriageway's centre from the median
HALF = 9.6            # median to the inside face of the side walls
WALL = 0.45           # side wall thickness
CUT_IN = 4.0          # the floor leaves the street this far inside each ramp end
FLOOR = -1.8          # tunnel floor (m above Principal Datum), 5 m headroom under the deck
SLAB = 0.9            # deck slab between the tunnel ceiling and the street above
RAMP_PAST_PORTAL = 6.0  # the ramp reaches the floor this far inside the portal


def project(lon, lat):
    return ((lon - ORIGIN[0]) * XMET, (ORIGIN[1] - lat) * ZMET)


def osm_lines():
    """The two directional centrelines (west -> east) and the tunnel ways."""
    root = ET.parse(OSM).getroot()
    nodes = {n.get('id'): project(float(n.get('lon')), float(n.get('lat'))) for n in root.iter('node')}
    ways = {}
    for w in root.iter('way'):
        tags = {t.get('k'): t.get('v') for t in w.iter('tag')}
        ways[w.get('id')] = (tags, [x.get('ref') for x in w.iter('nd')])
    tunnels = [k for k, (tg, _) in ways.items() if tg.get('tunnel') == 'yes' and TUNNEL_NAME in tg.get('name:en', tg.get('name', ''))]
    lines = []; ramps = set()
    for k in tunnels:
        tg, nd = ways[k]
        before = [w for w, (t2, n2) in ways.items() if 'highway' in t2 and w not in tunnels and n2[-1] == nd[0]]
        after = [w for w, (t2, n2) in ways.items() if 'highway' in t2 and w not in tunnels and n2[0] == nd[-1]]
        assert len(before) == 1 and len(after) == 1, (k, before, after)
        ramps |= {before[0], after[0]}
        chain = ways[before[0]][1] + nd[1:] + ways[after[0]][1][1:]
        pts = np.array([nodes[n] for n in chain])
        covered = (np.array(nodes[nd[0]]), np.array(nodes[nd[-1]]))
        if pts[-1][0] < pts[0][0]:
            pts = pts[::-1]; covered = covered[::-1]
        lines.append((pts, covered, int(k)))
    assert len(lines) == 2
    return lines, {int(r) for r in ramps}


def resample(pts, step):
    seg = np.hypot(*np.diff(pts, axis=0).T); s = np.concatenate([[0], np.cumsum(seg)])
    t = np.arange(0, s[-1] + 1e-6, step)
    return np.stack([np.interp(t, s, pts[:, 0]), np.interp(t, s, pts[:, 1])], 1)


def station(line, p):
    """Arc length of the point on the polyline nearest p."""
    best = (1e18, 0.0); acc = 0.0
    for a, b in zip(line[:-1], line[1:]):
        ab = b - a; L = float(np.hypot(*ab)); u = np.clip(np.dot(p - a, ab) / max(L * L, 1e-9), 0, 1)
        d = float(np.hypot(*(a + ab * u - p)))
        if d < best[0]: best = (d, acc + u * L)
        acc += L
    return best[1]


def medial(lines):
    (A, covA, idA), (B, covB, idB) = lines
    # The left-hand carriageway (Hong Kong drives on the left) runs west->east.
    a1 = resample(A, 1.0); b1 = resample(B, 1.0)
    mid = []
    for p in a1:
        d = np.hypot(*(b1 - p).T); k = int(np.argmin(d)); mid.append((p + b1[k]) / 2)
    mid = np.array(mid)
    from scipy.ndimage import gaussian_filter1d
    mid = np.stack([gaussian_filter1d(mid[:, 0], 5, mode='nearest'), gaussian_filter1d(mid[:, 1], 5, mode='nearest')], 1)
    c = resample(mid, STEP)
    s = np.arange(len(c)) * STEP
    tang = np.gradient(c, axis=0); tang /= np.hypot(*tang.T)[:, None]
    left = np.stack([tang[:, 1], -tang[:, 0]], 1)  # up x tangent in Godot's x-east, z-south frame
    side = 1 if np.dot(A[len(A) // 2] - c[len(c) // 2], left[len(c) // 2]) > 0 else -1
    eastbound = (A, covA, idA) if side > 0 else (B, covB, idB)
    westbound = (B, covB, idB) if side > 0 else (A, covA, idA)
    portals = []
    for _, cov, _ in (eastbound, westbound):
        portals.append(sorted(station(c, q) for q in cov))
    covered = [round(float(np.mean([p[0] for p in portals])), 2), round(float(np.mean([p[1] for p in portals])), 2)]
    return c, s, tang, left, covered, eastbound[2], westbound[2]


def offset_line(c, left, o):
    return c + left * o


def plan():
    lines, ramp_ids = osm_lines()
    c, s, tang, left, covered, east_id, west_id = medial(lines)
    L = float(s[-1])
    d = json.loads(DISTRICT.read_text())
    nodes = d['nodes']; edges = d['edges']
    removable = [e for e in edges if e.get('underpass') or int(e.get('osm_id', 0)) in ramp_ids]
    keep = [e for e in edges if not (e.get('underpass') or int(e.get('osm_id', 0)) in ramp_ids)]
    used_keep = set(); [used_keep.update((e['i'], e['j'])) for e in keep]
    rem_nodes = set(); [rem_nodes.update((e['i'], e['j'])) for e in removable]
    junction_nodes = sorted(rem_nodes & used_keep)
    free = sorted(rem_nodes - used_keep)
    assert len(junction_nodes) == 4, junction_nodes
    d['junctions'] = [j for j in d.get('junctions', []) if j['node'] not in free]

    def nearest_junction(p):
        return min(junction_nodes, key=lambda n: math.hypot(nodes[n][0] - p[0], nodes[n][2] - p[1]))

    new_edges = []
    for o, osm_tunnel in ((LANE_OFFSET, east_id), (-LANE_OFFSET, west_id)):
        line = offset_line(c, left, o)
        start = nearest_junction(line[0]); end = nearest_junction(line[-1])
        # Interior nodes every ~10 m, plus the portals so covered/open edges split there.
        marks = sorted(set([float(v) for v in np.arange(10.0, L - 9.0, 10.0)] + covered))
        chain = [start]
        for m in marks:
            p = np.array([np.interp(m, s, line[:, 0]), np.interp(m, s, line[:, 1])])
            k = free.pop(0) if free else len(nodes)
            if k == len(nodes): nodes.append([0, 0, 0])
            nodes[k] = [round(float(p[0]), 4), 0.0, round(float(p[1]), 4)]
            chain.append(k)
        chain.append(end)
        for u, v in zip(chain, chain[1:]):
            mu = station(c, np.array([nodes[u][0], nodes[u][2]])); mv = station(c, np.array([nodes[v][0], nodes[v][2]]))
            inside = covered[0] - 0.5 <= (mu + mv) / 2 <= covered[1] + 0.5
            new_edges.append({'a': nodes[u], 'b': nodes[v], 'width': 7.6,
                              'name': TUNNEL_NAME if inside else 'Connaught Road Central',
                              'osm_id': osm_tunnel, 'tram': False, 'i': u, 'j': v, 'underpass': True})
    assert not free, 'unused freed nodes %s' % free
    d['edges'] = keep + new_edges
    for k, e in enumerate(d['edges']): e['a'] = nodes[e['i']]; e['b'] = nodes[e['j']]
    DISTRICT.write_text(json.dumps(d, separators=(',', ':')))
    out = {'source': 'OpenStreetMap contributors, ODbL 1.0 (Pedder Street Underpass and its ramps)',
           'centre': [[round(float(x), 3), round(float(z), 3)] for x, z in c],
           'step': STEP, 'length': round(L, 2), 'covered': covered,
           'cut': [CUT_IN, round(L - CUT_IN, 2)],
           'lane_offset': LANE_OFFSET, 'half': HALF, 'wall': WALL, 'slab': SLAB,
           'replaces': sorted(ramp_ids)}
    PLAN.write_text(json.dumps(out, separators=(',', ':')))
    print('underpass: %.0f m, covered %.0f-%.0f m, %d edges' % (L, covered[0], covered[1], len(new_edges)))


def load_plan():
    p = json.loads(PLAN.read_text())
    c = np.array(p['centre']); s = np.arange(len(c)) * p['step']
    tang = np.gradient(c, axis=0); tang /= np.hypot(*tang.T)[:, None]
    left = np.stack([tang[:, 1], -tang[:, 0]], 1)
    return p, c, s, left


def to_section(p_xz, c, s, left):
    """(station, signed offset, distance beyond the ends) for points (N,2)."""
    P = np.asarray(p_xz, float)
    best = np.full(len(P), np.inf); st = np.zeros(len(P)); off = np.zeros(len(P))
    for k in range(len(c) - 1):
        a = c[k]; ab = c[k + 1] - a; L2 = ab @ ab
        u = np.clip(((P - a) @ ab) / L2, 0, 1)
        q = a + u[:, None] * ab; dd = np.hypot(*(P - q).T)
        m = dd < best
        best[m] = dd[m]; st[m] = s[k] + u[m] * math.sqrt(L2)
        lft = left[k] * (1 - u[m, None]) + left[k + 1] * u[m, None]
        off[m] = np.einsum('ij,ij->i', P[m] - q[m], lft)
    return st, off


def footprint_mask(t, c, s, left, half, s0, s1):
    nx, nz, step = t['nx'], t['nz'], t['step']; ox, oz = t['origin']
    lo = c.min(0) - half - 4; hi = c.max(0) + half + 4
    i0 = int((lo[0] - ox) / step); i1 = int((hi[0] - ox) / step) + 1
    j0 = int((lo[1] - oz) / step); j1 = int((hi[1] - oz) / step) + 1
    I, J = np.meshgrid(np.arange(i0, i1 + 1), np.arange(j0, j1 + 1))
    P = np.stack([ox + I.ravel() * step, oz + J.ravel() * step], 1)
    st, off = to_section(P, c, s, left)
    inside = (abs(off) <= half) & (st >= s0) & (st <= s1)
    mask = np.zeros((nz, nx), bool); mask[J.ravel()[inside], I.ravel()[inside]] = True
    return mask


def smoothstep(x):
    x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)


def profile(p, s, street):
    """Floor height along the median: street level at the cut ends, the tunnel
    floor from just inside each portal, smooth vertical curves between."""
    a, b = p['cut']; ca, cb = p['covered']
    floor = p['floor']
    h = np.full(len(s), floor, float)
    w = s <= ca + RAMP_PAST_PORTAL
    h[w] = street[0] - (street[0] - floor) * smoothstep((s[w] - a) / (ca + RAMP_PAST_PORTAL - a))
    e = s >= cb - RAMP_PAST_PORTAL
    h[e] = street[1] - (street[1] - floor) * smoothstep((b - s[e]) / (b - (cb - RAMP_PAST_PORTAL)))
    return h


def finish(graded, d, t):
    """Fit the floor to the graded street, set underpass node heights and list
    the collider posts to open. Returns the footprint mask (posts inside)."""
    p, c, s, left = load_plan()
    nx, step = t['nx'], t['step']; ox, oz = t['origin']

    def at(x, z):
        u = (x - ox) / step; v = (z - oz) / step; i = int(u); j = int(v); fu = u - i; fv = v - j
        return float((graded[j, i] * (1 - fu) + graded[j, i + 1] * fu) * (1 - fv) + (graded[j + 1, i] * (1 - fu) + graded[j + 1, i + 1] * fu) * fv)
    a, b = p['cut']
    street = [at(*np.array([np.interp(a, s, c[:, 0]), np.interp(a, s, c[:, 1])])),
              at(*np.array([np.interp(b, s, c[:, 0]), np.interp(b, s, c[:, 1])]))]
    ca, cb = p['covered']
    k = (s > ca) & (s < cb)
    deck = np.array([at(x, z) for x, z in c[k]])
    # 5 m headroom under the lowest part of the deck, never above the design floor.
    p['floor'] = round(min(FLOOR, float(deck.min()) - p['slab'] - 5.0), 3)
    h = profile(p, s, street)
    p['street'] = [round(v, 3) for v in street]
    p['floor_profile'] = [round(float(v), 3) for v in h]
    p['ceiling'] = round(p['floor'] + 5.0, 3)
    outer = p['half'] + p['wall']
    mask = footprint_mask(t, c, s, left, outer + 0.01, a, b)
    p['holes'] = [[int(i), int(j)] for j, i in zip(*np.where(mask))]
    PLAN.write_text(json.dumps(p, separators=(',', ':')))
    nodes = d['nodes']; ids = set()
    for e in d['edges']:
        if e.get('underpass'): ids.update((e['i'], e['j']))
    inner = [n for n in ids if not any((not e.get('underpass')) and n in (e['i'], e['j']) for e in d['edges'])]
    st, _ = to_section(np.array([[nodes[n][0], nodes[n][2]] for n in inner]), c, s, left)
    for n, v in zip(inner, st): nodes[n][1] = round(float(np.interp(v, s, h)), 3)
    print('underpass floor %.2f m, street %.2f / %.2f m, deck min %.2f m, %d open posts' % (
        p['floor'], street[0], street[1], deck.min(), len(p['holes'])))
    return inner


def plan_mask(t, pad=0.0):
    """Posts inside the side walls over the whole cut (for grading)."""
    p, c, s, left = load_plan()
    return footprint_mask(t, c, s, left, p['half'] + p['wall'] + pad, p['cut'][0] - pad, p['cut'][1] + pad)


if __name__ == '__main__':
    plan()


def roof():
    """(footprint polygon, lowest level a building above may reach): survey
    buildings standing on the deck keep their foundation skirts above the
    tunnel ceiling (export_blocks.py)."""
    if not PLAN.exists(): return None
    from shapely.geometry import Polygon
    p, c, s, left = load_plan()
    if 'ceiling' not in p: return None
    outer = p['half'] + p['wall']; a, b = p['cut']
    st = [a] + [v for v in s if a < v < b] + [b]
    at = lambda v, o: (float(np.interp(v, s, c[:, 0]) + np.interp(v, s, left[:, 0]) * o), float(np.interp(v, s, c[:, 1]) + np.interp(v, s, left[:, 1]) * o))
    ring = [at(v, outer) for v in st] + [at(v, -outer) for v in st[::-1]]
    return Polygon(ring), p['ceiling'] + 0.1
