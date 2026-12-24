"""The skin tone table for the people of the city, and the sampler.

  python tools/city/people/skin_tones.py      write skin_tones.json next to this file

There is no published measurement of skin colour across the whole of Hong Kong. This table is an estimate:
  how many people of each group live here (2021 Population Census)  x  skin colour measured on faces of that group (published studies).
Where nobody published usable numbers for a group, another group stands in for it. See `stand_in`.
Colours are CIELAB (D65). ITA is the usual scale for skin: higher is lighter. ITA = atan((L - 50) / b).
"""
import json, math
from pathlib import Path
import numpy as np
D = Path(__file__).parent
CENSUS = 'https://www.census2021.gov.hk/doc/pub/21c-ethnic-minorities.pdf'
TOTAL = 7413070
XIAO = dict(name='Xiao and others, 2017', url='https://eprints.whiterose.ac.uk/id/eprint/100718/')
JAKARTA = dict(name='Du and others, 2022', url='https://pmc.ncbi.nlm.nih.gov/articles/PMC9907585/')
INDIA = dict(name='Pawar and others, 2024', url='https://pmc.ncbi.nlm.nih.gov/articles/PMC11614129/')
# measured on the cheek. lab: mean and standard deviation of L, a, b
MEASURED = {
 'chinese': dict(name='Chinese', src=XIAO, where='Beijing, spectrophotometer', parts=[(1, (58.9, 3.1), (11.4, 2.1), (14.2, 1.5))]),
 'white': dict(name='White', src=XIAO, where='England, spectrophotometer', parts=[(1, (59.6, 5.5), (11.8, 3.1), (14.6, 2.6))]),
 'thai': dict(name='Thai', src=XIAO, where='Bangkok, spectrophotometer', parts=[(1, (60.7, 4.0), (10.5, 2.3), (17.2, 2.1))]),
 # this study prints only how many of the 419 women fall in each ITA class: 5.0% intermediate, 70.7% tan, 24.3% brown.
 # The bell curve with exactly these shares has mean 15.4 and deviation 7.7. Redness and yellowness are not printed, so they come from the Thai row.
 'indonesian': dict(name='Indonesian', src=JAKARTA, where='Jakarta, 419 women, spectrophotometer', ita=(15.36, 7.69), a=(10.5, 2.3), b=(17.2, 2.1)),
 # three clusters of 368 adults, with their share. In the darkest one, lightness and yellowness fall together (.68, from the slope between the first two clusters).
 # Without that link the darkest rows turn purple. No study prints the link for the other groups, so there it is zero
 'indian': dict(name='Indian', src=INDIA, where='Wardha, 368 adults, colorimeter', parts=[(.2391, (34.53, 4.31), (8.55, 2.0), (11.42, 3.70), .68), (.6087, (51.67, 3.42), (8.79, 3.13), (21.36, 2.38)), (.1522, (62.66, 3.08), (6.53, 1.79), (17.73, 2.39))]),
}
# census group: people, measured group, why another group stands in
GROUPS = [
 ('Chinese', TOTAL-619568, 'chinese', 'Measured in Beijing. No usable face numbers from Hong Kong or Guangdong.'),
 ('Filipino', 201291, 'indonesian', 'The Jakarta study says its lightness is like Manila’s.'),
 ('Indonesian', 142065, 'indonesian', ''),
 ('Mixed', 66732, 'mixed', 'No study. Halfway between two random people, by the parents in the census.'),
 ('White', 61582, 'white', ''),
 ('Indian', 42569, 'indian', ''),
 ('Nepalese', 29701, 'indian', 'No study found. A weak stand-in.'),
 ('Pakistani', 24385, 'indian', 'No study found. A weak stand-in.'),
 ('Thai', 12972, 'thai', ''),
 ('Other Asian', 10574, 'thai', 'Many countries. A weak stand-in.'),
 ('Japanese', 10291, 'chinese', 'Close to Beijing in one study, but its numbers are not public.'),
 ('Korean', 8700, 'chinese', 'Close to Cantonese in one study of 461 women.'),
 ('Other South Asian', 5314, 'indian', 'No study found. A weak stand-in.'),
 ('Others', 3392, 'indian', 'Black, Latin American and others. No study used: the group with the widest range stands in.')]
MIXED_WITH_CHINESE = 54541/66732
# share of each group that lives in the two districts on our route, and the district's share of all people (census report, table 8.1). Percent
ROUTE = {'Filipino': 9.2+7.9, 'Indonesian': 4.2+3.9, 'Indian': 9.8+4.4, 'Nepalese': 2.1+5.9, 'Pakistani': 1.3+.9, 'Other South Asian': 4.8+2.2, 'Thai': 4.3+7.5, 'Japanese': 7.9+9.7, 'Korean': 14.3+6.9, 'Other Asian': 8.0+5.4, 'White': 21.8+11.9, 'Mixed': 8.1+6.6, 'Others': 8.1+6.6}
ROUTE_ALL = 3.2+2.2
CLASSES = [('Very light', 55, 91), ('Light', 41, 55), ('Intermediate', 28, 41), ('Tan', 10, 28), ('Brown', -30, 10), ('Dark', -91, -30)]
# rows of the table, about 5 degrees of ITA each. No row crosses the limit between two classes, so that picking from the table keeps the share of every class
EDGES = np.unique(np.concatenate([np.linspace(a, b, n+1) for a, b, n in [(-90, -30, 12), (-30, 10, 8), (10, 28, 4), (28, 41, 3), (41, 55, 3), (55, 90, 7)]]).round(1))

def ita(q): return np.degrees(np.arctan2(q[..., 0]-50, q[..., 2]))
def hexes(q):
    q = np.atleast_2d(q); fy = (q[:, 0]+16)/116; f = np.stack([fy+q[:, 1]/500, fy, fy-q[:, 2]/200], 1); d = 6/29
    x = np.where(f > d, f**3, 3*d*d*(f-4/29))*[.95047, 1, 1.08883]
    c = x @ np.array([[3.2404542, -1.5371385, -.4985314], [-.9692660, 1.8760108, .0415560], [.0556434, -.2040259, 1.0572252]]).T
    c = np.clip(c, 0, 1); s = np.where(c <= .0031308, 12.92*c, 1.055*c**(1/2.4)-.055)
    return ['#%02x%02x%02x' % tuple(int(round(v*255)) for v in r) for r in s]
def measured(k, n, rng):
    m = MEASURED[k]; z = lambda: np.clip(rng.standard_normal(n), -2.6, 2.6); bell = lambda ms: ms[0]+ms[1]*z()
    if 'ita' in m: t, a, b = bell(m['ita']), bell(m['a']), bell(m['b']); return np.stack([50+b*np.tan(np.radians(t)), a, b], 1)
    pick = rng.choice(len(m['parts']), n, p=np.array([p[0] for p in m['parts']])/sum(p[0] for p in m['parts'])); o = np.zeros((n, 3))
    for i, (_, L, a, b, *link) in enumerate(m['parts']):
        k = link[0] if link else 0; zl = z(); o = np.where((pick == i)[:, None], np.stack([L[0]+L[1]*zl, bell(a), b[0]+b[1]*(k*zl+math.sqrt(1-k*k)*z())], 1), o)
    return o
def weights(where='all'):
    w = {g[0]: g[1] for g in GROUPS}
    if where == 'route':
        w = {k: w[k]*ROUTE.get(k, 0)/100 for k in w}; w['Chinese'] = TOTAL*ROUTE_ALL/100-sum(w.values())
    t = sum(w.values()); return {k: v/t for k, v in w.items()}
def group(name, n, rng):
    k = {g[0]: g[2] for g in GROUPS}[name]
    if k != 'mixed': return measured(k, n, rng)
    others = [g for g in GROUPS if g[0] not in ('Chinese', 'Mixed')]; p = np.array([g[1] for g in others])/sum(g[1] for g in others)
    def parent(): i = rng.choice(len(others), n, p=p); return sum(np.where((i == j)[:, None], measured(g[2], n, rng), 0) for j, g in enumerate(others))
    one = np.where((rng.random(n) < MIXED_WITH_CHINESE)[:, None], measured('chinese', n, rng), parent()); return (one+parent())/2
def people(n, seed=1, where='all'):
    """n random people: census group and skin colour (L, a, b)."""
    rng = np.random.default_rng(seed); w = weights(where); names = list(w); g = rng.choice(len(names), n, p=list(w.values())); o = np.zeros((n, 3))
    for i, k in enumerate(names):
        if (g == i).any(): o[g == i] = group(k, int((g == i).sum()), rng)
    return [names[i] for i in g], o
def classes(q): t = ita(q); return {c: float(((t >= a) & (t < b)).mean()) for c, a, b in CLASSES}
def table(where, n=400000):
    """Rows by lightness, each with a low, middle and high redness. Every row lists its share of people."""
    _, q = people(n, 20261224, where); t = np.digitize(ita(q), EDGES)-1; rows = []
    for k in sorted(set(t), reverse=True):
        r = q[t == k]
        if len(r) < 30: continue     # rarer than 1 in 13,000: joins no row
        r = r[np.argsort(r[:, 1])]; tri = [x.mean(0) for x in np.array_split(r, 3)]
        rows.append(dict(ita=[float(EDGES[k]), float(EDGES[k+1])], share=len(r)/n, lab=[[round(float(v), 1) for v in x] for x in tri], hex=[hexes(x)[0] for x in tri]))
    s = sum(r['share'] for r in rows)
    for r in rows: r['share'] = round(r['share']/s, 6)
    return rows
def sample(rows, n, seed=1):
    """Pick from the table: a row by its share, then one of its three colours. This is all the game needs."""
    rng = np.random.default_rng(seed); p = np.array([r['share'] for r in rows]); i = rng.choice(len(rows), n, p=p/p.sum()); j = rng.integers(0, 3, n)
    return [rows[a]['hex'][b] for a, b in zip(i, j)], np.array([rows[a]['lab'][b] for a, b in zip(i, j)])

LIFT = 18      # lightness added to everybody's skin when drawing: "much brighter", picked by the owner on 24 December 2026. The tables keep the measured colours
if __name__ == '__main__':
    o = {w: table(w) for w in ('all', 'route')}
    (D/'skin_tones.json').write_text(json.dumps(dict(note='Made by skin_tones.py. An estimate: 2021 census groups x published skin measurements.', census=CENSUS, lift=LIFT, tables=o), indent=1))
    for w in o:
        g, q = people(200000, 3, w); print(w, len(o[w]), 'rows', {k: round(v*100, 1) for k, v in classes(q).items()}, {k: round(v*100, 2) for k, v in weights(w).items()})
    rng = np.random.default_rng(2)
    for k in MEASURED: q = measured(k, 100000, rng); print(k, q.mean(0).round(1), q.std(0).round(1), 'ITA', ita(q).mean().round(1), {c: round(v*100, 1) for c, v in classes(q).items()}, hexes(np.median(q, 0))[0])
