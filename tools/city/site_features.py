"""Hand-measured site features for build_csdi_roads.py: retaining walls, flights and railings.

Some places matter more than the CSDI polygons can show: there a public stepped lane
(flights and landings) and the retaining wall beside it have no pavement polygon, so the
generic builder could only lay survey ground over them (a smooth hump). A block may
supply tools/source/city/csdi/<block>/site_features.json, measured from the survey and
checked against Street View, with its references recorded in the same file. This module
turns that file into geometry:

  * one straight stair: landings and flights in a row, with a central handrail per flight,
  * the retaining wall: outer face down past the foot, coping with a small upstand,
    and a two-rail pipe railing on top that follows the flights,
  * steps along a curved line between two footway levels (the plaza steps), whose
    bottom and top meet the footway surfaces exactly,
  * a level zone: a plane fitted to the survey that the builder uses for the footway
    inside it, so a flat plaza stays flat up to the top step.

Everything is laid out in the file's (t, v) frame and converted to game x/z at the end.
Heights in the file are survey levels; `lift` (the builder's LIFT + kerb) is added.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

RISER_TARGET = 0.165

MATERIALS = {
    "plaza_concrete":  (0.62, 0.61, 0.58),  # grey concrete slab paving (terrace, walkway)
    "wall_stained":    (0.56, 0.55, 0.51),  # weathered grey retaining wall face (sRGB albedo)
    "wall_coping":     (0.66, 0.65, 0.61),  # wall top / upstand
    "rail_galvanised": (0.66, 0.68, 0.68),  # galvanised pipe railing
}


def _polys(g):
    if g is None or g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g]
    return [p for s in getattr(g, "geoms", []) for p in _polys(s)]


class SiteFeatures:
    def __init__(self, path: Path, R, lift: float):
        self.spec = json.loads(path.read_text(encoding="utf-8"))
        self.path = path
        self.R = R
        self.lift = lift
        fr = self.spec["frame"]
        self.o = np.array(fr["origin_xz"], float)
        u = np.array(fr["u_xz"], float)
        self.u = u / np.linalg.norm(u)
        self.v = np.array([-self.u[1], self.u[0]])
        lv = self.spec["levels_survey_m"]
        prof = np.array(lv["terrace_profile_t"], float)
        self.terrace = lambda t: np.interp(t, prof[:, 0], prof[:, 1])
        self._footway_y = None  # set by build(): footway surface below the first riser

        w = self.spec["wall"]
        self.face = LineString(w["face_tv"])
        self.thick = float(w["thickness_m"])
        # Right of the face line (walking in +t) is the building side.
        self.wall_tv = self.face.buffer(-self.thick, single_sided=True, join_style="mitre")
        fc = list(self.face.coords)
        # everything on the plaza side of the wall face, over the wall's length
        self.outside_tv = Polygon(fc + [(fc[-1][0], 60.0), (fc[0][0], 60.0)]).buffer(0)
        self.segments = []
        for sg in self.spec["stair"]["segments"]:
            part = box(sg["t"][0], sg["v"][0], sg["t"][1], sg["v"][1])
            part = part.difference(self.outside_tv).difference(self.wall_tv).buffer(0)
            self.segments.append((sg, part))
        self.zone_tv = Polygon(self.spec["plaza_zone_tv"])
        self.zone_xz = self.to_xz_geom(self.zone_tv)
        zx, zz = self._grid_in(self.zone_xz, 0.5)
        zy = self.R.sample(zx, zz)
        A = np.column_stack([np.ones_like(zx), zx, zz])
        coef = np.linalg.lstsq(A, zy, rcond=None)[0]
        for _ in range(3):  # drop survey outliers (wall foot, kiosk) and refit
            keep = np.abs(A @ coef - zy) < 0.08
            coef = np.linalg.lstsq(A[keep], zy[keep], rcond=None)[0]
        self.zone_plane = coef
        self.zone_rms = float(np.sqrt(np.mean((A[keep] @ coef - zy[keep]) ** 2)))
        self.steps_tv = None  # set by build (needs footway mask)
        self.footprint_xz = None

    # -- frame ---------------------------------------------------------------------------------
    def xz(self, t, v):
        t = np.asarray(t, float)
        v = np.asarray(v, float)
        return (self.o[0] + self.u[0] * t + self.v[0] * v, self.o[1] + self.u[1] * t + self.v[1] * v)

    def to_xz_geom(self, g):
        return shapely.transform(g, lambda c: np.column_stack(self.xz(c[:, 0], c[:, 1])))

    @staticmethod
    def _grid_in(poly, step):
        x0, z0, x1, z1 = poly.bounds
        X, Z = np.meshgrid(np.arange(x0, x1, step), np.arange(z0, z1, step))
        m = shapely.contains_xy(poly, X, Z)
        return X[m], Z[m]

    def zone_y(self, x, z):
        a, b, c = self.zone_plane
        return a + b * np.asarray(x) + c * np.asarray(z)

    def level(self, key, t=None):
        """Survey level (no lift) of a named or numeric walking level at t."""
        if isinstance(key, (int, float)):
            return float(key)
        if key == "terrace_profile_t":
            return float(self.terrace(t))
        if key == "footway":
            v = float(self.spec["stair"]["centre_handrail"]["v"])
            x, z = self.xz(t - 0.4, v)
            return float(self._footway_y(np.array([x]), np.array([z]))[0]) - self.lift
        raise KeyError(key)

    def flight_steps(self, sg):
        """(y0, y1, risers, riser, going) of a flight, survey levels."""
        t0, t1 = sg["t"]
        y0 = self.level(sg["y_bottom"], t0)
        y1 = self.level(sg["y_top"], t1)
        n = max(1, round((y1 - y0) / RISER_TARGET))
        return y0, y1, n, (y1 - y0) / n, (t1 - t0) / n

    def walk_level(self, t):
        """Walking level at t (survey): landings, or the nosing line on flights."""
        for sg, _ in self.segments:
            t0, t1 = sg["t"]
            if not (t0 - 1e-6 <= t <= t1 + 1e-6):
                continue
            if sg["kind"] == "landing":
                return self.level(sg["y"], t)
            y0, y1, n, r, g = self.flight_steps(sg)
            k = min(n - 1, max(0, int((t - t0) / g)))
            return y0 + (k + 1) * r
        return None

    def nosing_line(self, sg, t):
        """Line through the nosings of a flight (for rails), survey level."""
        y0, y1, n, r, g = self.flight_steps(sg)
        return min(y1, y0 + r + (t - sg["t"][0]) * r / g)

    # -- plan ----------------------------------------------------------------------------------
    def plan(self, footway_xz):
        """Lay out the plaza steps inside the footway and return the full footprint (xz)."""
        ps = self.spec["plaza_steps"]
        path = LineString(ps["path_tv"])
        path = shapely.segmentize(path, 0.3)
        pts = np.array(path.coords)
        d = np.gradient(pts, axis=0)
        d /= np.linalg.norm(d, axis=1)[:, None]
        right = np.column_stack([d[:, 1], -d[:, 0]])
        if ps.get("high_side", "right") != "right":
            right = -right
        run = float(ps["run_m"])
        n = int(ps["risers"])
        offs = np.linspace(-run / 2, run / 2, n)  # riser lines: first at the low edge, last at the high edge
        self.steps = {"pts": pts, "normal": right, "offs": offs, "n": n}
        band = Polygon(np.vstack([pts + right * offs[0], (pts + right * offs[-1])[::-1]])).buffer(0)
        footway_tv = shapely.transform(footway_xz, lambda c: np.column_stack(self.tv(c[:, 0], c[:, 1])))
        self.steps_tv = band.intersection(footway_tv).difference(self.wall_tv).buffer(0)
        parts = [self.wall_tv, self.steps_tv] + [p for _, p in self.segments]
        self.footprint_tv = unary_union(parts).buffer(0)
        self.footprint_xz = self.to_xz_geom(self.footprint_tv)
        self.steps_xz = self.to_xz_geom(self.steps_tv)
        return self.footprint_xz

    def tv(self, x, z):
        d = np.column_stack([np.asarray(x, float) - self.o[0], np.asarray(z, float) - self.o[1]])
        return d @ self.u, d @ self.v

    # -- geometry ------------------------------------------------------------------------------
    def build(self, mesh, triangles, footway_y):
        """Emit everything into `mesh`. footway_y(x, z) -> footway surface y (lift included)."""
        L = self.lift
        stats = {"flights": [], "wall_m": round(self.face.length, 1)}

        def tri_tv(mat, poly_tv, yfun, seg=1.0):
            for t in triangles(_polys(shapely.segmentize(poly_tv, seg))):
                ts = np.array([p[0] for p in t])
                vs = np.array([p[1] for p in t])
                xs, zs = self.xz(ts, vs)
                ys = yfun(ts, vs)
                mesh.tri(mat, *[(float(xs[i]), float(ys[i]), float(zs[i])) for i in range(3)])

        def wall_tv(mat, a, b, ya_top, yb_top, ya_bot, yb_bot, out_tv):
            ax, az = self.xz(a[0], a[1])
            bx, bz = self.xz(b[0], b[1])
            ox = self.u[0] * out_tv[0] + self.v[0] * out_tv[1]
            oz = self.u[1] * out_tv[0] + self.v[1] * out_tv[1]
            mesh.wall(mat, (float(ax), float(az)), (float(bx), float(bz)), ya_top, yb_top, ya_bot, yb_bot, ox, oz)

        def survey_floor(t, v, out_tv, top):
            ds = np.array([0.3, 0.6, 1.0, 1.5])
            xs, zs = self.xz(t + out_tv[0] * ds, v + out_tv[1] * ds)
            return min(top - 0.3, float(np.min(self.R.sample(xs, zs))) - 0.25)

        def chord(poly, t):
            seg = poly.intersection(LineString([(t, -50), (t, 50)]))
            return [g for g in ([seg] if seg.geom_type == "LineString" else getattr(seg, "geoms", []))
                    if g.geom_type == "LineString" and g.length > 1e-3]

        self._footway_y = footway_y
        segs = self.segments
        covered_by = unary_union([p for _, p in segs]).buffer(0)
        rl = self.spec["wall"]["railing"]

        def rail_level(t):
            """Landing level or flight nosing line at t (survey); terrace profile elsewhere."""
            for sg, _ in segs:
                if sg["t"][0] - 1e-6 <= t <= sg["t"][1] + 1e-6:
                    return self.level(sg["y"], t) if sg["kind"] == "landing" else self.nosing_line(sg, t)
            return float(self.terrace(t))

        def outward(g, a, b):
            e = np.array(b) - np.array(a)
            out = np.array([e[1], -e[0]]) / max(np.linalg.norm(e), 1e-9)
            m = (np.array(a) + np.array(b)) / 2
            if g.buffer(1e-9).contains(Point(*(m + out * 0.02))):
                out = -out
            return (float(out[0]), float(out[1]))

        def open_edge(g, a, b):
            """Edge of a walking surface that needs a side face down to the ground (or None)."""
            m = Point((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            if self.wall_tv.distance(m) < 0.02:
                return None  # the wall's upstand closes it
            out = outward(g, a, b)
            probe = Point(m.x + out[0] * 0.05, m.y + out[1] * 0.05)
            if covered_by.contains(probe):
                return None  # the next landing or flight continues there
            return out

        def side_faces(g, yfun_edge, skip):
            cs = np.array(shapely.segmentize(g.exterior, 0.5).coords)
            for a, b in zip(cs[:-1], cs[1:]):
                a, b = tuple(a), tuple(b)
                if skip(a, b):
                    continue
                out = open_edge(g, a, b)
                if out is None:
                    continue
                ya, yb = yfun_edge(a[0]), yfun_edge(b[0])
                wall_tv("wall_stained", a, b, ya, yb, survey_floor(a[0], a[1], out, ya),
                        survey_floor(b[0], b[1], out, yb), out)

        stats["landings"] = []
        for sg, part in segs:
            if sg["kind"] == "landing":
                tri_tv("plaza_concrete", part, lambda ts, vs, sg=sg: np.array([self.level(sg["y"], t) for t in ts]) + L)
                for g in _polys(part):
                    side_faces(g, lambda t, sg=sg: self.level(sg["y"], t) + L, lambda a, b: False)
                stats["landings"].append({"id": sg["id"], "t": sg["t"],
                                          "y": round(self.level(sg["y"], sg["t"][0]), 2)})
                continue
            t0, t1 = sg["t"]
            y0, y1, n, r, gg = self.flight_steps(sg)
            for k in range(n):
                ta, tb = t0 + k * gg, t0 + (k + 1) * gg
                y = y0 + (k + 1) * r + L
                step = part.intersection(box(ta, -50, tb, 50))
                tri_tv("stairs_granite", step, lambda ts, vs, y=y: np.full(len(ts), y))
                for c in chord(part, ta + 1e-4):
                    a, b = c.coords[0], c.coords[-1]
                    wall_tv("riser_shadow", (ta, a[1]), (ta, b[1]), y, y, y - r, y - r, (-1, 0))
                for g in _polys(step):
                    side_faces(g, lambda t, y=y: y,
                               lambda a, b, ta=ta, tb=tb: abs(a[0] - b[0]) < 1e-6 and
                               (abs(a[0] - ta) < 1e-4 or abs(a[0] - tb) < 1e-4))
            stats["flights"].append({"id": sg["id"], "risers": n, "riser_m": round(r, 3), "going_m": round(gg, 3),
                                     "bottom_y": round(y0, 2), "top_y": round(y1, 2)})

        # ---- central handrail on every flight ----
        ch = self.spec["stair"]["centre_handrail"]
        vc, hh = float(ch["v"]), float(ch["height_m"])
        for sg, part in segs:
            if sg["kind"] != "flight":
                continue
            t0, t1 = sg["t"]
            ta, tb = t0 + 0.2, t1 - 0.2
            if not part.contains(Point(ta, vc)) or not part.contains(Point(tb, vc)):
                continue
            k = max(1, math.ceil((tb - ta) / float(ch["post_spacing_m"])))
            ts = [ta + (tb - ta) * i / k for i in range(k + 1)]
            for t in ts:
                x, z = self.xz(t, vc)
                base = self.walk_level(t) + L
                self._box(mesh, "rail_galvanised", (float(x), base, float(z)),
                          (float(x), self.nosing_line(sg, t) + L + hh + ch["rail_m"] / 2, float(z)), float(ch["post_m"]))
            for t_a, t_b in zip(ts[:-1], ts[1:]):
                xa, za = self.xz(t_a, vc)
                xb, zb = self.xz(t_b, vc)
                self._box(mesh, "rail_galvanised", (float(xa), self.nosing_line(sg, t_a) + L + hh, float(za)),
                          (float(xb), self.nosing_line(sg, t_b) + L + hh, float(zb)), float(ch["rail_m"]))

        # ---- railing along the open east edge above the terrace ----
        er = self.spec["stair"].get("east_railing")
        if er:
            e0, e1 = er["t"]
            ve = float(er["v"])
            knots = sorted({e0, e1} | {t for sg, _ in segs for t in sg["t"] if e0 < t < e1})
            posts = []
            for ta, tb in zip(knots[:-1], knots[1:]):
                k = max(1, math.ceil((tb - ta) / float(rl["post_spacing_m"])))
                posts += [ta + (tb - ta) * i / k for i in range(k)]
            posts.append(knots[-1])
            heights = [float(h) for h in rl["heights_m"]]
            for t in posts:
                x, z = self.xz(t, ve)
                self._box(mesh, "rail_galvanised", (float(x), self.walk_level(t) + L, float(z)),
                          (float(x), rail_level(t) + L + heights[-1] + rl["rail_m"] / 2, float(z)), float(rl["post_m"]))
            for h in heights:
                for ta, tb in zip(knots[:-1], knots[1:]):
                    xa, za = self.xz(ta, ve)
                    xb, zb = self.xz(tb, ve)
                    self._box(mesh, "rail_galvanised", (float(xa), rail_level(ta) + L + h, float(za)),
                              (float(xb), rail_level(tb) + L + h, float(zb)), float(rl["rail_m"]))

        # ---- wall: outer face, coping, upstand, railing ----
        up = float(self.spec["wall"]["upstand_m"])
        face = shapely.segmentize(self.face, 0.5)
        fc = np.array(face.coords)
        inner = np.array(sorted(self.face.offset_curve(-self.thick, join_style="mitre").coords, key=lambda c: c[0]))
        inner_line = LineString(inner)

        def top_at(t):
            return rail_level(t) + L + up

        for (ta, va), (tb, vb) in zip(fc[:-1], fc[1:]):
            dt, dv = tb - ta, vb - va
            out = (dv, -dt)  # left of +t travel is outward (+v)
            out = (-out[0], -out[1]) if out[1] < 0 else out
            ln = math.hypot(*out)
            out = (out[0] / ln, out[1] / ln)
            ya, yb = top_at(ta), top_at(tb)
            fa = survey_floor(ta, va, out, ya)
            fb = survey_floor(tb, vb, out, yb)
            wall_tv("wall_stained", (ta, va), (tb, vb), ya, yb, fa, fb, out)
        # coping on top of the wall strip (follows the walking level plus the upstand)
        tri_tv("wall_coping", self.wall_tv, lambda ts, vs: np.array([top_at(t) for t in ts]), seg=0.25)
        # upstand inner face, from the coping down to the walking surface
        ic = np.array(shapely.segmentize(inner_line, 0.25).coords)
        for (ta, va), (tb, vb) in zip(ic[:-1], ic[1:]):
            wa = self.walk_level((ta + tb) / 2)
            if wa is None:
                wa = float(self.terrace((ta + tb) / 2))
            wb = wa
            wall_tv("wall_coping", (ta, va), (tb, vb), top_at(ta), top_at(tb), wa + L - 0.2, wb + L - 0.2, (0, -1))
        # end caps of the wall strip
        for end in (0, -1):
            a = tuple(fc[end])
            b = tuple(inner[end])
            ya = top_at(a[0])
            sgn = -1 if end == 0 else 1
            wall_tv("wall_stained", a, b, ya, ya, survey_floor(a[0], a[1], (sgn, 0), ya), survey_floor(b[0], b[1], (sgn, 0), ya), (sgn, 0))

        # railing on the coping centreline
        centre = LineString(sorted(self.face.offset_curve(-self.thick / 2, join_style="mitre").coords, key=lambda c: c[0]))
        post, rail = float(rl["post_m"]), float(rl["rail_m"])
        heights = [float(h) for h in rl["heights_m"]]
        # break the centreline where the slope changes so rails follow flights exactly
        knots = sorted({c[0] for c in centre.coords} |
                       {t for sg, _ in self.segments for t in sg["t"]} |
                       {float(t) for t, _ in self.spec["levels_survey_m"]["terrace_profile_t"]} |
                       {centre.coords[0][0], centre.coords[-1][0]})
        knots = [t for t in knots if centre.coords[0][0] <= t <= centre.coords[-1][0]]

        def centre_at(t):
            seg = centre.intersection(LineString([(t, -50), (t, 50)]))
            p = seg if seg.geom_type == "Point" else next(iter(getattr(seg, "geoms", [])), None)
            if p is None:
                cs = np.array(centre.coords)
                return (t, float(np.interp(t, cs[:, 0], cs[:, 1])))
            return (p.x, p.y)

        posts = []
        for ta, tb in zip(knots[:-1], knots[1:]):
            k = max(1, math.ceil((tb - ta) / float(rl["post_spacing_m"])))
            posts += [ta + (tb - ta) * i / k for i in range(k)]
        posts.append(knots[-1])
        for t in posts:
            c = centre_at(t)
            x, z = self.xz(c[0], c[1])
            self._box(mesh, "rail_galvanised", (float(x), top_at(t), float(z)), (float(x), top_at(t) + heights[-1] + rail / 2, float(z)), post)
        for h in heights:
            for ta, tb in zip(knots[:-1], knots[1:]):
                ca, cb = centre_at(ta), centre_at(tb)
                xa, za = self.xz(ca[0], ca[1])
                xb, zb = self.xz(cb[0], cb[1])
                self._box(mesh, "rail_galvanised", (float(xa), top_at(ta) + h, float(za)), (float(xb), top_at(tb) + h, float(zb)), rail)

        # ---- plaza steps ----
        st = self.steps
        pts, nrm, offs, n = st["pts"], st["normal"], st["offs"], st["n"]
        clip = self.steps_tv
        low = pts + nrm * (offs[0] - 0.08)
        high = pts + nrm * (offs[-1] + 0.08)
        yb = footway_y(*self.xz(low[:, 0], low[:, 1]))
        yt = footway_y(*self.xz(high[:, 0], high[:, 1]))
        rises = (yt - yb) / n
        for j in range(n - 1):  # treads between riser j and riser j+1
            for i in range(len(pts) - 1):
                q = Polygon([pts[i] + nrm[i] * offs[j], pts[i + 1] + nrm[i + 1] * offs[j],
                             pts[i + 1] + nrm[i + 1] * offs[j + 1], pts[i] + nrm[i] * offs[j + 1]]).buffer(0)
                q = q.intersection(clip)
                if q.is_empty:
                    continue
                ya, yb_ = yb[i] + (j + 1) * rises[i], yb[i + 1] + (j + 1) * rises[i + 1]

                def yfun(ts, vs, i=i, ya=ya, yb_=yb_):
                    # interpolate along the path between stations i and i+1
                    seg = pts[i + 1] - pts[i]
                    w = np.clip(((np.column_stack([ts, vs]) - pts[i]) @ seg) / (seg @ seg), 0, 1)
                    return ya + (yb_ - ya) * w
                tri_tv("stairs_granite", q, yfun)
        for j in range(n):  # risers
            line = LineString(pts + nrm * offs[j])
            for seg in _polys_lines(line.intersection(clip.buffer(1e-6))):
                cs = np.array(seg.coords)
                for a, b in zip(cs[:-1], cs[1:]):
                    i = int(np.argmin(np.linalg.norm(pts - (a + b) / 2, axis=1)))
                    bot = yb[i] + j * rises[i]
                    top = yb[i] + (j + 1) * rises[i]
                    wall_tv("riser_shadow", tuple(a), tuple(b), top, top, bot - (0.05 if j == 0 else 0), bot - (0.05 if j == 0 else 0),
                            (-nrm[i][0], -nrm[i][1]))
        # open ends of the steps (at the road and along the wall): close down to the survey
        def step_y(p):
            i = int(np.argmin(np.linalg.norm(pts - p, axis=1)))
            d = float((p - pts[i]) @ nrm[i])
            j = int(np.clip(np.searchsorted(offs, d) - 1, -1, n - 2))
            return yb[i] + (j + 1) * rises[i]
        ring = np.array(shapely.segmentize(clip.exterior, 0.25).coords) if clip.geom_type == "Polygon" else np.zeros((0, 2))
        for a, b in zip(ring[:-1], ring[1:]):
            m = (a + b) / 2
            i = int(np.argmin(np.linalg.norm(pts - m, axis=1)))
            d = float((m - pts[i]) @ nrm[i])
            if np.min(np.abs(offs - d)) < 0.03:
                continue  # on a riser line
            ya, yb2 = step_y(a + (b - a) * 0.01), step_y(b + (a - b) * 0.01)
            e = b - a
            out = np.array([e[1], -e[0]]) / max(np.linalg.norm(e), 1e-9)
            if clip.contains(shapely.Point(*(m + out * 0.02))):
                out = -out
            ys = min(ya, yb2)
            wall_tv("riser_shadow", tuple(a), tuple(b), ya, yb2,
                    survey_floor(a[0], a[1], tuple(out), ys), survey_floor(b[0], b[1], tuple(out), ys), tuple(out))
        stats["plaza_steps"] = {"risers": n, "riser_m": [round(float(rises.min()), 3), round(float(rises.max()), 3)],
                                "going_m": round(float(offs[1] - offs[0]), 3),
                                "length_m": round(float(clip.area / max(offs[-1] - offs[0], 1e-6)), 1)}
        stats["plaza_plane_rms_m"] = round(self.zone_rms, 3)
        return stats

    @staticmethod
    def _box(mesh, mat, p, q, w):
        """Square bar of width w from p to q (x, y, z)."""
        p, q = np.array(p, float), np.array(q, float)
        d = q - p
        L = np.linalg.norm(d)
        if L < 1e-4:
            return
        d /= L
        a = np.cross(d, [0.0, 1.0, 0.0]) if abs(d[1]) < 0.95 else np.cross(d, [1.0, 0.0, 0.0])
        a /= np.linalg.norm(a)
        b = np.cross(d, a)
        h = w / 2
        ring = [a * h + b * h, -a * h + b * h, -a * h - b * h, a * h - b * h]
        P = [tuple(p + r) for r in ring]
        Q = [tuple(q + r) for r in ring]
        for i in range(4):
            j = (i + 1) % 4
            mesh.quad(mat, P[i], P[j], Q[j], Q[i])
        mesh.quad(mat, P[3], P[2], P[1], P[0])
        mesh.quad(mat, Q[0], Q[1], Q[2], Q[3])


def _polys_lines(g):
    if g is None or g.is_empty:
        return []
    if g.geom_type == "LineString":
        return [g]
    return [s for s in getattr(g, "geoms", []) for s in _polys_lines(s)]
