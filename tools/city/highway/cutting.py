"""A road that runs below the ground beside it: walls that hold the ground back, the bridge of a street that crosses over it, and what the game must take out of its ground.

In a site's file, "cutting": true lets the builder look for places where the game's ground stands above the road, between its walls.
"covered": {"ends": [[a, b], [a, b]], "thick": m} is a street that crosses on a slab: the slab's two ends as seen from the road below, in game metres.
Its carriageway (fit: "street", from the map) stays the game's own ground with its paint and kerbs; the pavements over the opening, the parapets and the underside are built here."""
import numpy as np
from shapely import constrained_delaunay_triangles
from shapely.geometry import LineString, MultiPoint, Point, Polygon
from shapely.ops import unary_union

from alignment import at

STRIP = 0.3                     # m, the thickness of a wall that holds the ground back
OVER = 0.15                     # m it stands above the ground behind it
PARAPET = 1.0                   # m, along the ends of the bridge (HyD Structures Design Manual table 11.5)
KERB = 0.13                     # m, a pavement above the carriageway
RIM = 0.8                       # m, along a kerb the game's street sags towards the bank by more than a slab is thick: that strip is laid here, level
WING, FALL = 10.0, 4.0          # m, how far the bridge's ends run on beside the opening while the ground behind lies low, and over how much of it the pavement comes down to the ground
UP = np.array([0, 1.0, 0])


def polygons(g):
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and p.area > 0.02]


class Cutting:
    def __init__(self, site, D, ground, pieces):
        self.D, self.g, self.axis = D, ground, site.axis
        d = D.d
        self.knots = [np.array(pieces(d["from"], d["to"], "Near")) for _ in (0, 1)]      # the joints of the side walls, so that both stand in one line
        S = np.arange(d["from"] + 0.5, d["to"], 0.5)
        need = np.array([self.rise(s) > 0.03 for s in S])
        self.runs = []
        for s in S[need]:
            if self.runs and s - self.runs[-1][1] < 8:
                self.runs[-1][1] = float(s)
            else:
                self.runs.append([float(s), float(s)])
        for q in self.runs:                                    # from joint to joint
            K = self.knots[0]
            q[0] = d["from"] if q[0] < d["from"] + 6 else q[0]      # no odd stretch left at a road's end
            q[1] = d["to"] if q[1] > d["to"] - 6 else q[1]
            q[0], q[1] = float(K[max(0, np.searchsorted(K, q[0]) - 1)]), float(K[min(len(K) - 1, np.searchsorted(K, q[1]))])
        cover = site.spec["site"].get("covered")
        self.lid = self.street = None
        rings = [self.ring(a, b) for a, b in self.runs]
        self.hole = [Polygon(r).buffer(0) for r in rings]
        if cover:
            ends = [np.array(e, float) for e in cover["ends"]]
            long = [LineString([a - (b - a) * 2, b + (b - a) * 2]) for a, b in ends]
            band = MultiPoint([c for q in long for c in q.coords]).convex_hull
            self.street = Polygon(site.spec["fit"]["covered"]["street"]).buffer(0)
            k = max(range(len(self.hole)), key=lambda i: self.hole[i].intersection(band).area)
            self.lid, self.ends, self.thick = self.hole[k].intersection(band), long, cover["thick"]
            self.kept = self.street.buffer(-RIM)
            self.around = self.hole[k]
            q = np.array([p.coords[0] for c in polygons(self.lid.intersection(self.kept)) for p in self.grid(c)])
            y = ground.height(*q.T)
            self.plane = np.linalg.lstsq(np.c_[q, np.ones(len(q))], y, rcond=None)[0]
            self.level = lambda x, z: float(self.plane @ (x, z, 1))
        crossing = self.lid.intersection(self.kept) if self.lid else Polygon()
        self.open = [p for h in self.hole for p in polygons(h.difference(crossing))]

    @staticmethod
    def grid(p, step=0.5):
        x0, z0, x1, z1 = p.bounds
        return [q for x in np.arange(x0, x1, step) for z in np.arange(z0, z1, step) for q in (Point(x, z),) if p.contains(q)]

    def edge(self, k, s):
        """The side wall's back, straight from joint to joint."""
        K = self.knots[k]
        return float(np.interp(s, K, [float(at(self.D.d[("left", "right")[k]], v)) for v in K]))

    def rise(self, s):
        """How far the ground stands above the road between its walls."""
        l, r = self.edge(0, s), self.edge(1, s)
        t = np.linspace(l, r, 13)
        h = self.g.height(*np.array([self.axis.point(s, v) for v in t]).T) - self.D.road(s, t)
        return float(np.nanmax(h)) if np.isfinite(h).any() else -9.0

    def ring(self, a, b):
        out = []
        for k in (0, 1):
            S = [s for s in self.knots[k] if a - 1e-6 <= s <= b + 1e-6]
            line = [tuple(self.axis.point(s, self.edge(k, s) + (2 * k - 1) * STRIP)) for s in S]
            out += line if k == 0 else line[::-1]
        return out

    def behind(self, k, s):
        """The ground just behind the wall."""
        t = self.edge(k, s) + (2 * k - 1) * np.array([STRIP + 0.02, STRIP + 0.25, STRIP + 0.5])
        return float(np.nanmax(self.g.height(*np.array([self.axis.point(s, v) for v in t]).T)))

    def under_bridge(self, k, s):
        if self.lid is None:
            return False
        return self.lid.buffer(0.02).contains(Point(self.axis.point(s, self.edge(k, s))))

    def top(self, k, s0, s1):
        """The top of one piece of wall at its two ends: straight, above the ground behind it everywhere, level with the cast wall in front where that is higher."""
        road = lambda s: float(self.D.road(s, self.edge(k, s)))
        S = np.linspace(s0, s1, 7)
        G = np.array([self.behind(k, s) for s in S])
        need = np.where(G > np.array([road(s) for s in S]) + 0.3, G + OVER, G + 0.01)
        own = [road(s) + self.D.wall(k, s)[0] for s in (s0, s1)]
        w = np.linspace(0, 1, 7)
        ends = [max(own[0], need[0]), max(own[1], need[-1])]
        over = float(np.max(need - (ends[0] + (ends[1] - ends[0]) * w)))
        return ends if over <= 0 else [e + over for e in ends]

    def build(self, M):
        P = lambda s, t, y: (lambda p: np.array([p[0], y, p[1]]))(self.axis.point(s, t))
        name = "retaining_concrete"
        for a, b in self.runs:
            for k in (0, 1):
                sign = 2 * k - 1
                S = [s for s in self.knots[k] if a - 1e-6 <= s <= b + 1e-6]
                fine = sorted(set(S) | {float(s) for s in np.arange(a, b, 0.25) if self.under_bridge(k, s) != self.under_bridge(k, s + 0.25)})
                rows = []
                for s0, s1 in zip(fine, fine[1:]):
                    inside = self.under_bridge(k, (s0 + s1) / 2)
                    rows.append([s0, s1, inside, self.top(k, s0, s1)])
                for q, n in zip(rows, rows[1:]):               # one top where two pieces meet
                    if not q[2] and not n[2]:
                        q[3][1] = n[3][0] = max(q[3][1], n[3][0])
                for i, (s0, s1, inside, top) in enumerate(rows):
                    M.part((s0 + s1) / 2)
                    f, r = self.axis.frame((s0 + s1) / 2)[1:]
                    r, f = np.array([r[0], 0, r[1]]) * sign, np.array([f[0], 0, f[1]])
                    e0, e1 = self.edge(k, s0), self.edge(k, s1)
                    o0, o1 = e0 + sign * STRIP, e1 + sign * STRIP
                    low = lambda s, e: float(self.D.road(s, e)) - 0.4
                    if inside:
                        top = [self.ceiling(*self.axis.point(s, e)) for s, e in ((s0, e0), (s1, e1))]
                    M.quad(name, P(s0, e0, low(s0, e0)), P(s1, e1, low(s1, e1)), P(s1, e1, top[1]), P(s0, e0, top[0]), -r)
                    if inside:
                        continue
                    M.quad(name, P(s0, e0, top[0]), P(s1, e1, top[1]), P(s1, o1, top[1]), P(s0, o0, top[0]), UP)
                    foot = [min(self.behind(k, s), low(s, e)) - 0.6 for s, e in ((s0, e0), (s1, e1))]
                    M.quad(name, P(s0, o0, foot[0]), P(s1, o1, foot[1]), P(s1, o1, top[1]), P(s0, o0, top[0]), r)
                    for s, e, o, y, y_, way, last in ((s0, e0, o0, foot[0], top[0], -1, i == 0 or rows[i - 1][2]), (s1, e1, o1, foot[1], top[1], 1, i == len(rows) - 1 or rows[i + 1][2])):
                        if last:
                            M.quad(name, P(s, e, y), P(s, o, y), P(s, o, y_), P(s, e, y_), f * way)
        if self.lid is not None:
            self.bridge(M, name)

    def ceiling(self, x, z):
        return self.level(x, z) - self.thick

    def flat(self, M, name, area, y, out):
        for p in polygons(area):
            for t in constrained_delaunay_triangles(p).geoms:
                q = np.array([[x, y(x, z), z] for x, z in list(t.exterior.coords)[:3]])
                if t.area > 1e-5:
                    M.add(name, q if np.cross(q[1] - q[0], q[2] - q[0]) @ out > 0 else q[::-1])

    def wings(self):
        """Along each end of the bridge: the opening, and how far the end runs on to either side, until the ground behind it is no longer low. -> [a, b, unit, towards the bridge, run on at a, run on at b]"""
        c, out = np.array(self.lid.centroid.coords[0]), []
        for line in self.ends:
            on = line.intersection(self.around.buffer(-0.05 - STRIP, join_style=2))
            on = min(getattr(on, "geoms", [on]), key=lambda g: g.distance(self.lid.centroid))      # a finger past the side walls, so no slot is left between them
            a, b = (np.array(v) for v in (on.coords[0], on.coords[-1]))
            w = (b - a) / np.hypot(*(b - a))
            n = np.array([-w[1], w[0]])
            n = n if n @ (c - a) > 0 else -n
            run = []
            for p, u in ((a, -w), (b, w)):
                far = 0.0
                while far < WING:
                    q = p + u * far + n * 0.5
                    if float(self.g.height(*q[:, None])[0]) > self.level(*q) - 0.3:
                        break
                    far += 1.0
                run.append(max(far, 1.0))
            out.append((a, b, w, n, *run))
        # the two ends face each other: put them the same way round
        if out[0][2] @ out[1][2] < 0:
            a, b, w, n, ra, rb = out[1]
            out[1] = (b, a, -w, n, rb, ra)
        return out

    def bridge(self, M, name):
        c = self.lid.centroid
        M.part(float(self.axis.locate([(c.x, c.y)])[0, 0]))
        self.flat(M, name, self.lid, self.ceiling, -UP)
        self.flat(M, name, self.lid, lambda x, z: self.level(x, z) - self.thick / 2, UP)      # never seen: it keeps the sun out where two surfaces above only just meet
        W = self.wings()
        V = lambda p, y: np.array([p[0], y, p[1]])
        def stations(i, side):                                 # along one end, from the opening outwards: point and how far the pavement has come down
            a, b, w, n, ra, rb = W[i]
            p, u, run = ((a, -w, ra), (b, w, rb))[side]
            k = max(2, int(round(max(W[0][4 + side], W[1][4 + side]))))
            fall = min(FALL, run)
            return [(p + u * f, max(0.0, (f - run + fall) / fall)) for f in np.linspace(0, run, k + 1)]
        def top(p, down, lift):
            g = float(self.g.height(*np.array(p, float)[:, None])[0])
            y = self.level(*p) + lift
            return y if down == 0 else max(y * (1 - down) + (g + 0.03) * down, min(g + 0.03, y))
        def cover(quad, downs):
            """A piece of the bridge's top: pavement, and level road along the kerb where the game's own sags away."""
            Q = Polygon(quad).buffer(0)
            near, far = LineString([quad[0], quad[3]]), LineString([quad[1], quad[2]])
            def down(x, z):                                    # exact along both ends of the piece, so that neighbours meet
                e, f = near.distance(Point(x, z)), far.distance(Point(x, z))
                return (downs[0] * f + downs[1] * e) / (e + f)
            self.flat(M, "fw_concrete", Q.difference(self.street), lambda x, z: top((x, z), down(x, z), KERB), UP)
            self.flat(M, "deck_asphalt", Q.intersection(self.street).difference(self.kept.buffer(-0.3)), lambda x, z: top((x, z), down(x, z), 0.01), UP)
            edge = self.street.exterior.intersection(Q)
            for g in getattr(edge, "geoms", [edge]):
                q = np.array(g.coords) if g.geom_type == "LineString" else np.zeros((0, 2))
                for a, b in zip(q, q[1:]):
                    u = (b - a) / max(1e-9, np.hypot(*(b - a)))
                    o = np.array([-u[1], u[0]])
                    o = o if self.street.contains(Point((a + b) / 2 + o * 0.02)) else -o
                    M.quad("fw_concrete", *(V(p, top(p, down(*p), h)) for p, h in ((a, -0.1), (b, -0.1), (b, KERB), (a, KERB))), np.array([o[0], 0, o[1]]))
        cover([W[0][0], W[0][1], W[1][1], W[1][0]], (0, 0))
        for side in (0, 1):
            A, B = stations(0, side), stations(1, side)
            for (p, dp), (q, dq), (p_, dp_), (q_, dq_) in zip(A, A[1:], B, B[1:]):
                cover([p, q, q_, p_], (dp, dq))
        for i, (a, b, w, n, ra, rb) in enumerate(W):           # a parapet along each whole end; beside the opening it is the top of a wall down to the ground
            row = [(p, d, True) for p, d in stations(i, 0)[::-1]] + [(p, d, False) for p, d in stations(i, 1)]
            for j, ((p, dp, _), (q, dq, _)) in enumerate(zip(row, row[1:])):
                over = np.allclose(p, a) and np.allclose(q, b)
                hi = [top(p, dp, KERB) + PARAPET, top(q, dq, KERB) + PARAPET]
                def low(v):
                    g = [float(self.g.height(*(v + n * t)[:, None])[0]) for t in (-0.3, 0.0, 0.3)]
                    return min(float(np.nanmin(g)), self.ceiling(*v)) - 0.6
                lo = [self.ceiling(*v) - 0.02 for v in (p, q)] if over else [low(p), low(q)]
                P_, Q_ = p + n * STRIP, q + n * STRIP
                for (x, y0, y1), (x2, z0, z1), o in (((p, lo[0], hi[0]), (q, lo[1], hi[1]), -n), ((P_, lo[0], hi[0]), (Q_, lo[1], hi[1]), n)):
                    M.quad(name, V(x, y0), V(x2, z0), V(x2, z1), V(x, y1), np.array([o[0], 0, o[1]]))
                M.quad(name, V(p, hi[0]), V(q, hi[1]), V(Q_, hi[1]), V(P_, hi[0]), UP)
                if over:
                    M.quad(name, V(p, lo[0]), V(q, lo[1]), V(Q_, lo[1]), V(P_, lo[0]), -UP)
                for x, X, y0, y1, o, cap in ((p, P_, lo[0], hi[0], -w, j == 0 or np.allclose(p, b)), (q, Q_, lo[1], hi[1], w, j == len(row) - 2 or np.allclose(q, a))):
                    if cap:
                        M.quad(name, V(x, y0), V(X, y0), V(X, y1), V(x, y1), np.array([o[0], 0, o[1]]))

    def plan(self):
        r = lambda p: [[round(float(x), 3), round(float(z), 3)] for x, z in list(p.exterior.coords)[:-1]]
        return [{"hole": [r(p) for h in self.hole for p in polygons(h)], "open": [r(p) for p in self.open]}] if self.runs else []


def street_over(cover, elevated):
    """The carriageway on the bridge, from the map: only its part near the slab."""
    near = MultiPoint([c for e in cover["ends"] for c in e]).convex_hull.buffer(WING + 5)
    g = unary_union(elevated((0,))).intersection(near).buffer(0.05).buffer(-0.05)
    g = max(polygons(g), key=lambda p: p.area).simplify(0.03)
    return [[round(x, 2), round(z, 2)] for x, z in list(g.exterior.coords)[:-1]]
