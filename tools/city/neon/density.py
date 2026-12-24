"""How crowded is a street of signs? The same ruler for photos and for our own layouts.

Everything is measured above the horizon line, on sign outlines in the picture:
  signs     how many are at least 2% of the picture wide
  cover     share of the picture covered by signs
  middle    the same for the middle third, the part over the road
  overlap   share of signs that partly cover, or are partly covered by, another sign
  spread    a long sign (90th percentile width) against a short one (10th percentile)
  big       signs wider than an eighth of the picture
  hole      the largest empty rectangle, as a share of the picture
  Signs hidden by nearer ones do not count, and half-hidden ones count for the part that shows.
  gap       typical free height between a sign and the next one below it, in sign heights
"""
import json, math
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[3]

def hole(g):
    best, h = 0, np.zeros(g.shape[1], int)
    for row in g:
        h = np.where(row == 0, h+1, 0); st = []
        for i, v in enumerate([*h, 0]):
            s = i
            while st and st[-1][1] >= v: s, q = st.pop(); best = max(best, q*(i-s))
            st.append((s, v))
    return best/g.size
def measure(boxes, size, horizon):
    W, H = size[0], horizon; g = np.zeros((300, 400), int); B = []
    for x0,y0,x1,y1 in boxes:
        x0,x1 = max(0,x0),min(W,x1); y0,y1 = max(0,y0),min(H,y1)
        if x1-x0 >= .02*W and y1-y0 > .005*H: B.append((x0/W,y0/H,x1/W,y1/H))
    for a in B: g[int(a[1]*300):math.ceil(a[3]*300), int(a[0]*400):math.ceil(a[2]*400)] += 1
    def hit(a, b): return min(a[2],b[2])-max(a[0],b[0]) > .004 and min(a[3],b[3])-max(a[1],b[1]) > .004
    w = np.array([a[2]-a[0] for a in B]); gaps = []
    for a in B:
        d = [b[1]-a[3] for b in B if b is not a and b[3] > a[3] and min(a[2],b[2])-max(a[0],b[0]) > .25*min(a[2]-a[0],b[2]-b[0])]
        if d: gaps.append(max(0,min(d,key=lambda v:abs(v)))/(a[3]-a[1]))
    return dict(signs=len(B), cover=round(float((g>0).mean()),3), middle=round(float((g[:,133:267]>0).mean()),3), overlap=round(sum(any(hit(a,b) for b in B if b is not a) for a in B)/len(B),3),
                big=int((w>.125).sum()), hole=round(float(hole(g)),3), spread=round(float(np.percentile(w,90)/np.percentile(w,10)),1), gap=round(float(np.median(gaps)),2) if gaps else None)

def project(corners, eye, target, fov, size):
    """Godot-style camera. Returns the outline of 3D corners in pixels, or None when behind the camera."""
    f = np.subtract(target, eye); f = f/np.linalg.norm(f); r = np.cross(f, (0,1,0)); r /= np.linalg.norm(r); u = np.cross(r, f)
    k = size[1]/2/math.tan(math.radians(fov/2)); out = []
    for c in corners:
        d = np.subtract(c, eye); z = d@f
        if z < .5: return None
        out.append((size[0]/2+k*(d@r)/z, size[1]/2-k*(d@u)/z))
    a = np.array(out); return [*a.min(0), *a.max(0)]
def horizon(eye, target, fov, size):
    d = np.subtract(target, eye); return min(size[1], size[1]/2 + size[1]/2/math.tan(math.radians(fov/2))*d[1]/math.hypot(d[0], d[2]))
def corners(x, y, z, w, h): return [(x+a*w/2, y+b*h/2, z) for a in (-1,1) for b in (-1,1)]

def visible(boxes, size):
    """Near signs first. Keep only the part of each sign that can be seen, as on a photo."""
    k = 4; seen = np.zeros((size[1]//k, size[0]//k), bool); out = []
    for b in boxes:
        x0,y0,x1,y1 = (int(max(0,min(v,m))/k) for v,m in zip(b,(size[0],size[1])*2)); s = ~seen[y0:y1, x0:x1]
        if s.size and s.mean() > .2:
            ys, xs = np.flatnonzero(s.mean(1) > .25), np.flatnonzero(s.mean(0) > .25)
            if len(ys) and len(xs): out.append([(x0+xs[0])*k, (y0+ys[0])*k, (x0+xs[-1]+1)*k, (y0+ys[-1]+1)*k])
        seen[y0:y1, x0:x1] = True
    return out
def photos(street='portland'):
    d = json.loads((ROOT/'docs/research/sign_layout/photo_boxes.json').read_text())
    return {k: measure(v['boxes'], v['size'], v['horizon']) for k, v in sorted(d[street].items())}
# About where the photographers stood, looking slightly up. neon.gd uses the same numbers.
VIEWS = {'portland': dict(eye=(-.9,1.7,8), target=(.2,5.9,-13), fov=42, size=(1280,960)), 'nathan': dict(eye=(-2.6,2.4,14), target=(-1.6,8.2,-13), fov=42, size=(1280,960))}
VIEW = VIEWS['portland']
def first_try():
    """The evenly spaced street from the first neon review, kept as the 'before' of the comparison."""
    s = {r['id']: r for r in json.loads((ROOT/'captures/neon_kit/signs.json').read_text())}
    order = 'N02 N07 N15 N09 N14 N23 N04 N24 N08 N22 N05 N13 N19 N12 N06 N10 N01 N11 N21 N03'.split(); lv = [[7.4,11.6,9.3,14.2],[8.6,12.8,7.6,10.6]]; out = []
    for k in range(44):
        r = s[order[k%20]]; side = -1 if k%2 == 0 else 1; y = max(lv[k%2][k//2%4], 5.8+r['h']/2)
        out.append(corners(side*(6.6-r['w']/2-.75), y, -3-k*2.05, r['w'], r['h']))
    return out
def see(signs, view=VIEW):
    b = [(min(q[2] for q in c), project(c, view['eye'], view['target'], view['fov'], view['size'])) for c in signs]
    return measure(visible([q for _, q in sorted(b, key=lambda t: -t[0]) if q], view['size']), view['size'], horizon(view['eye'], view['target'], view['fov'], view['size']))
if __name__ == '__main__':
    for k, v in {**photos(), **{'nathan '+k: v for k, v in photos('nathan').items()}, 'first try': see(first_try())}.items(): print(k, v)
