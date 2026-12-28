#!/usr/bin/env python3
"""Describes the facades of a block by itself: the first draft of what prototypes/fit_parametric.py builds from.

usage: .venv-city/bin/python tools/city/describe_facades.py <block> [more blocks] [--out DIR] [--jobs N]
       .venv-city/bin/python tools/city/describe_facades.py --check         compares with the block that was described by hand

Reads   the Lands Department models with photos (tools/map_source/landsd/ref_textured, looked at only, never used as a texture)
        the survey models and the sockets (street sides) of the block
Writes  <out>/parametric/<block>.json   per building: tiers, templates per side, storey height, window sizes, colours
        <out>/marks/<block>.json        per street side: where shops, name boards and hanging signs are ("TODO: ..." panels)
        (default out: tools/source/city). A file made by hand is never overwritten.

How: every side is drawn straight on from the model with photos. Rows that repeat give the storey height; what differs from the wall at the same
place on most storeys is a window; its size and the share of the wall it takes choose the template. A side without a photo, or with a smeared one, is
marked unreadable: against a neighbour it stays plain, else it follows the building's best side. Changes by a person go into
tools/source/city/parametric/edits/<block>.json and are laid over the draft at the end, so describing a block again keeps them."""
from __future__ import annotations

import argparse
import colorsys
import glob
import json
import math
import multiprocessing
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_shells as B  # noqa: E402
import elevation  # noqa: E402
from landsd_to_blender import read_arrays  # noqa: E402

ROOT = B.ROOT
SRC = ROOT / "tools/source/city"
PPM = 14.0                  # pixels per metre of the pictures
NAMES = "NESW"
UP = np.array([0.0, 1.0, 0.0])
WAVE, SAME = 0.06, 0.3     # a stretch of wall has windows if it changes at least so much from floor to ceiling, and alike on odd and even storeys


# ---------------------------------------------------------------- pictures
def photo_model(row):
    """[(corners in the world (n,3,3), picture coordinates, picture or None, sharpness px/m (n))] or None where there is no model with photos."""
    bid = row["id"]
    root = elevation.models()
    found = sorted(glob.glob(str(root / f"*/BUILDING/{bid[:-2]}A0/*.gltf")))
    if not found:
        return None
    base = float(json.loads((ROOT / row["file"]).read_text())["nodes"][0]["matrix"][13])
    low = read_arrays(row)[0][:, 2].min()
    out = []
    try:
        prims = list(elevation.primitives(Path(found[0])))
    except FileNotFoundError:                                                  # the model is there, its pictures are not
        return None
    for t, uv, im in prims:
        w = np.stack([row["x"] + t[..., 0], base + t[..., 2] - low, row["z"] - t[..., 1]], -1)
        out.append((w, uv, im))
    return out


def picture(parts, o, right, n, w, h, ppm=PPM, reach=(-40.0, 6.0), facing=0.62, sharp=None):
    """The side seen straight on: o lower left corner, right along it, n towards the viewer. Returns colour (0-1), depth (m in front of o, -inf where
    nothing) and what is known there: 0 nothing, 1 photo, 2 wall without a photo or with a smeared one. Row 0 is the lowest.
    sharp: an array that takes the pixels per metre of the photo at each place."""
    W, H = max(2, int(round(w * ppm))), max(2, int(round(h * ppm)))
    img, near, kind = np.zeros((H, W, 3), np.float32), np.full((H, W), -np.inf), np.zeros((H, W), np.uint8)
    for T, uvs, im in parts:
        N = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
        L = np.linalg.norm(N, axis=1)
        ok = L > 1e-9
        face = np.zeros(len(T))
        face[ok] = N[ok] @ n / L[ok]
        d = T - o
        x, y, z = (d @ right) * ppm, d[..., 1] * ppm, d @ n
        for i in np.where(ok & (face > facing) & (x.max(1) > 0) & (x.min(1) < W) & (y.max(1) > 0) & (y.min(1) < H) & (z.max(1) > reach[0]) & (z.max(1) < reach[1]))[0]:
            a, b, uv = x[i], y[i], uvs[i]
            ar = (a[1] - a[0]) * (b[2] - b[0]) - (a[2] - a[0]) * (b[1] - b[0])
            if abs(ar) < 1e-6:
                continue
            x0, x1, y0, y1 = max(0, int(a.min())), min(W, int(a.max()) + 2), max(0, int(b.min())), min(H, int(b.max()) + 2)
            X, Y = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
            q = ((X - a[0]) * (b[2] - b[0]) - (a[2] - a[0]) * (Y - b[0])) / ar
            r = ((a[1] - a[0]) * (Y - b[0]) - (X - a[0]) * (b[1] - b[0])) / ar
            p = 1 - q - r
            Z = p * z[i, 0] + q * z[i, 1] + r * z[i, 2]
            cut = np.s_[y0:y1, x0:x1]
            k = (p >= -1e-6) & (q >= -1e-6) & (r >= -1e-6) & (Z > near[cut])
            if not k.any():
                continue
            near[cut][k] = Z[k]
            if im is None:
                kind[cut][k] = 2
                img[cut][k] = 0.5
                continue
            s = (p[..., None] * uv[0] + q[..., None] * uv[1] + r[..., None] * uv[2])[k] % 1.0
            img[cut][k] = im[np.minimum((s[:, 1] * im.shape[0]).astype(int), im.shape[0] - 1), np.minimum((s[:, 0] * im.shape[1]).astype(int), im.shape[1] - 1)] / 255.0
            # photo pixels per metre in the worse direction: a stretched photo shows no windows
            M = np.linalg.pinv(np.array([[a[1] - a[0], b[1] - b[0]], [a[2] - a[0], b[2] - b[0]]]) / ppm) @ ((uv[1:] - uv[0]) * [im.shape[1], im.shape[0]])
            fine = np.linalg.svd(M, compute_uv=False)[-1]
            kind[cut][k] = 1 if fine > 3.0 else 2
            if sharp is not None:
                sharp[cut][k] = fine
    return img, near, kind


# ---------------------------------------------------------------- frame of a building
def frame(T):
    """axis_deg, {side: bearing}, {side: (right, normal, lower left corner u, width)} from the survey walls: the direction most wall area runs in."""
    N = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    A = np.linalg.norm(N, axis=1)
    k = np.abs(N[:, 1]) < 0.2 * np.maximum(A, 1e-9)
    if A[k].sum() < 1:
        ang = 0.0
    else:
        b = np.degrees(np.arctan2(N[k, 0], -N[k, 2])) * 4          # bearing, four sides folded into one
        hist = np.zeros(360)
        np.add.at(hist, np.round(b).astype(int) % 360, A[k])
        s = ndimage.gaussian_filter1d(hist, 6, mode="wrap")
        ang = ((int(s.argmax()) + 180) % 360 - 180) / 4
    bearing = {side: round((ang + 90 * i) % 360, 1) for i, side in enumerate(NAMES)}
    P, sides = T.reshape(-1, 3), {}
    for side, b in bearing.items():
        n = np.array([math.sin(math.radians(b)), 0, -math.cos(math.radians(b))])
        r = np.cross(UP, n)                                        # to the right for somebody looking at the wall
        u = P @ r
        sides[side] = (r, n, float(u.min()), float(np.ptp(u)))
    return round(-ang, 1), bearing, sides


# ---------------------------------------------------------------- reading a wall
def grey(img):
    return img @ np.array([0.3, 0.55, 0.15], np.float32)


def storey_height(pics, lo=2.55, hi=4.6):
    """(height of a storey, how sure 0-1) from pictures of the same rows of several sides."""
    lags = np.arange(int(lo * PPM), int(hi * PPM) + 1)
    num, den = np.zeros(len(lags)), np.zeros(len(lags))
    for img, ok in pics:
        g = grey(img)
        keep = ok.mean(0) > 0.7
        if keep.sum() < PPM or len(g) < 2.4 * lo * PPM:
            continue
        g = np.where(ok, g, np.nan)[:, keep]
        g = np.nan_to_num(g - np.nanmean(g, 0))
        k = int(4 * PPM) | 1
        g = g - ndimage.uniform_filter1d(g, k, axis=0, mode="nearest")
        g = g / (np.sqrt(np.maximum(ndimage.uniform_filter1d(g * g, k, axis=0, mode="nearest"), 0)) + 0.02)
        for i, lag in enumerate(lags):
            if lag < len(g) - PPM * 2:
                a, b = g[:-lag], g[lag:]
                num[i] += (a * b).sum() / a.shape[0] * len(g)
                den[i] += math.sqrt((a * a).sum() * (b * b).sum()) / a.shape[0] * len(g)
    if not den.any():
        return 3.1, 0.0
    c = np.where(den > 0, num / np.maximum(den, 1e-9), -1)
    c = ndimage.gaussian_filter1d(c, 0.8)
    score = c - 0.10 * np.abs(lags / PPM - 3.1)                    # between two equal answers the usual one
    i = int(score.argmax())
    return round(float(lags[i] / PPM), 2), float(np.clip(c[i], 0, 1))


def finer(pics, fh):
    """The storey height to about a centimetre: over many storeys a small error adds up."""
    G = []
    for img, ok in pics:
        g = grey(img)
        keep = ok.mean(0) > 0.7
        if keep.sum() >= PPM and len(g) > 2.4 * fh * PPM:
            g = g[:, keep] - ndimage.uniform_filter1d(g[:, keep], int(4 * PPM) | 1, axis=0, mode="nearest")
            G.append(ndimage.gaussian_filter1d(g, 1.5, axis=0))
    if not G:
        return fh
    most = max(int(len(g) / (fh * PPM)) for g in G) - 1
    h, wide = fh, 0.12
    for reach in (3, 6, 12, 24, 48):                                  # further apart, the same error shows more
        best = (-9.0, h)
        for t in np.arange(h - wide, h + wide + 1e-6, wide / 12):
            c = m = 0.0
            for g in G:
                for k in range(1, min(reach, most) + 1):
                    lag = int(round(k * t * PPM))
                    if lag > len(g) - 2 * PPM:
                        break
                    p, q = g[:-lag], g[lag:]
                    c += (p * q).sum() / math.sqrt((p * p).sum() * (q * q).sum() + 1e-9)
                    m += 1
            if m and c / m > best[0] + 1e-5:
                best = (c / m, float(t))
        h, wide = best[1], wide / 2
        if reach >= most:
            break
    return round(h, 3)


def level(img, ok):
    """The picture without daylight and shadow: every place against the plain wall round it (wall = 1), and the wall's own colour."""
    f = 2
    h, w = len(img) // f, img.shape[1] // f
    small = img[: h * f, : w * f].reshape(h, f, w, f, 3).mean((1, 3))
    good = ok[: h * f, : w * f].reshape(h, f, w, f).mean((1, 3)) > 0.5
    L = grey(small)
    L = np.where(good, L, np.median(L[good]) if good.any() else 0.5)
    size = int(3.4 * PPM / f) | 1
    ref = ndimage.gaussian_filter(ndimage.percentile_filter(L, 70, size=(size, size), mode="nearest"), 3)
    rel = small / np.maximum(ref, 0.03)[..., None]
    plain = good & (L > 0.88 * ref) & (L < 1.15 * ref)
    wall = np.median(small[plain], axis=0) if plain.sum() > 20 else np.median(small[good], axis=0) if good.any() else np.full(3, 0.6)
    return rel, good, wall, plain, PPM / f


def runs(on, least=1):
    e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
    return [(int(a), int(b)) for a, b in zip(e[::2], e[1::2]) if b - a >= least]


def read_side(img, ok, fh):
    """What one side of a tier shows: the openings of its typical storey {u, width, sill, height, from the floor line up} and how sure that is."""
    out = {"photo": round(float(ok.mean()), 2)}
    rel, good, wall, plain, ppm = level(img, ok)
    rows = int(round(fh * ppm))
    n = int((len(rel) + 0.25 * rows) // (fh * ppm))
    if out["photo"] < 0.3 or img.shape[1] < 1.2 * PPM or n < 1:
        return out | {"sure": 0.0, "openings": [], "share": 0.0}
    out["wall"] = wall
    at = (np.arange(n)[:, None] * fh * ppm + np.arange(rows)).round().astype(int).clip(0, len(rel) - 1)
    S = np.where(good[at][..., None], rel[at], np.nan)
    seen = good[at].mean(0) >= 0.4
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            M = np.nanmedian(S, axis=0)                               # the typical storey: air conditioners, washing and odd shadows drop out
    seen &= np.isfinite(M).all(-1)
    M = np.where(seen[..., None], np.nan_to_num(M, nan=1.0), 1.0)
    out["storeys"] = n
    G = M @ np.array([0.3, 0.55, 0.15])
    W, step = M.shape[1], max(2, int(round(0.25 * ppm)))
    # A place with windows looks the same on every storey and changes from floor to ceiling; plain wall does neither.
    wave, same = np.zeros(W // step + 1), np.zeros(W // step + 1)
    Z = grey(np.where(good[at][..., None], rel[at], np.nan))
    for i in range(len(wave)):
        c = np.s_[:, i * step:(i + 1) * step]
        if not seen[c].size or seen[c].mean() < 0.5:
            continue
        m = M[c].mean(1)
        wave[i] = np.sqrt(((m - m.mean(0)) ** 2).mean(0)).max()
        g, each = G[c].mean(1), np.nanmean(Z[:, :, i * step:(i + 1) * step], axis=2)
        g, each = g - g.mean(), np.nan_to_num(each - np.nanmean(each, axis=1, keepdims=True))
        fits = (each * g).sum(1) / np.sqrt((each * each).sum(1) * (g * g).sum() + 1e-9)
        same[i] = np.median(fits)
    least = SAME + 0.3 / max(n - 1, 1)                               # of few storeys, each weighs in the typical one
    busy = (wave > WAVE) & ((same > least) | (n == 1))
    busy = ndimage.binary_opening(ndimage.binary_closing(np.pad(busy, 2), np.ones(2)), np.ones(2))[2:-2]
    out["sure"] = round(float(np.clip(same[busy].mean() if busy.any() else 0.5 * min(1.0, float(seen.mean()) * 1.2), 0, 1)) * min(1.0, 0.4 + 0.2 * n), 2)
    zones = []
    k = max(3, int(0.45 * ppm))
    for i, j in runs(busy, 2):
        u0, u1 = i * step, min(W, j * step)
        m = M[:, u0:u1]
        rough = ndimage.uniform_filter1d(np.abs(np.diff(m, axis=0, append=m[:1])).mean((1, 2)) + 0.5 * m.std(1).mean(-1), k, mode="wrap")
        light = ndimage.uniform_filter1d(G[:, u0:u1].mean(1), k, mode="wrap")
        r = int((rough + 0.3 * (light.max() - light)).argmin())         # the plainest and lightest strip of the storey is the wall under the window; a large pane is plain too, but darker
        tone = np.median(np.roll(m, k // 2 - r, 0)[:k].reshape(-1, 3), axis=0)
        off = np.abs(m - tone).max(-1)
        dark = off > float(np.clip(split(off), 0.08, 0.35))
        dark = np.roll(dark, len(dark) // 2 - r, 0)                    # the wall strip to the middle: nothing is cut in two at the join
        dark = np.roll(ndimage.binary_opening(ndimage.binary_closing(np.pad(np.roll(dark, len(dark) // 2, 0), 4), np.ones((3, 5))), np.ones((4, 3)))[4:-4, 4:-4], len(dark) // 2, 0)
        zones.append((u0, u1, np.roll(dark, r - len(dark) // 2, 0), r))
    if not zones:
        return out | {"openings": [], "share": 0.0, "floor": 0.0, "shafts": shafts(G, seen, ppm)}
    found, area = [], 0.0
    # one floor line for the side, so that the usual window head is 2.45 m above it
    heads = []
    for u0, u1, dark, r in zones:
        for p, q, y0, y1 in parts_of(np.roll(dark, -r, 0), ppm):
            if 0.6 < y1 - y0 < 2.3:
                heads.append((q - p, (y1 + r / ppm) % fh))
    if heads:
        x = np.arange(0, fh, 0.05)
        votes = sum(m * np.exp(-(((x - h + fh / 2) % fh - fh / 2) / 0.2) ** 2) for m, h in heads)
        floor = int((x[votes.argmax()] - min(2.45, fh - 0.35)) * ppm) % rows
    else:
        floor = int(np.median([z[3] for z in zones]) - 0.35 * ppm) % rows
    for a, b, dark, r in zones:
        got, w_ = tidied(parts_of(np.roll(dark, -floor, 0), ppm)), (b - a) / ppm
        wide = sum(q - p for p, q, *_ in got)
        if wide < 0.45 * w_ and w_ > 1.0 and wide < 0.8:                  # it repeats, but its outline does not come out
            got = [[0.15, w_ - 0.15, 0.95, 2.35]]
        found += [[a / ppm + p, a / ppm + q, y0, y1] for p, q, y0, y1 in got]
        area += sum((q - p) * (y1 - y0) for p, q, y0, y1 in got)
    out["openings"], out["floor"] = sorted(found), floor / ppm
    out["share"] = round(area / max(seen.mean() * W / ppm * fh, 0.1), 3)
    out["shafts"] = [q for q in shafts(G, seen, ppm) if not any(min(q[1], z[1] / ppm) - max(q[0], z[0] / ppm) > 0.4 for z in zones)]
    return out


def split(x):
    """The value that parts the numbers best into two groups (Otsu)."""
    h, e = np.histogram(x, 48)
    c, m = np.cumsum(h), np.cumsum(h * (e[1:] + e[:-1]) / 2)
    with np.errstate(all="ignore"):
        v = (m[-1] * c / c[-1] - m) ** 2 / (c * (c[-1] - c))
    return e[int(np.nanargmax(np.where(np.isfinite(v), v, -1))) + 1]


def tidied(got):
    """Slivers under 0.6 m that touch a wider opening belong to it."""
    out = []
    for g in got:
        if out and g[0] - out[-1][1] < 0.3 and min(g[1] - g[0], out[-1][1] - out[-1][0]) < 0.6:
            big = max(out[-1], g, key=lambda z: z[1] - z[0])
            out[-1] = [out[-1][0], g[1], big[2], big[3]]
        else:
            out.append(list(g))
    return out


def shafts(G, seen, ppm):
    """Upright stretches much darker than the wall that do not change from floor to ceiling: a dark finish or a deep recess."""
    c = np.where(seen.mean(0) > 0.5, np.median(G, axis=0), 1.0)
    return [[a / ppm, b / ppm] for a, b in runs(ndimage.median_filter(c, 5) < 0.62, int(0.9 * ppm)) if (b - a) < 0.7 * len(c)]


def parts_of(dark, ppm):
    """The openings of a storey, [left, right, sill, head]: a change of width or height of more than 0.45 m starts a new one, so that a window is
    not joined with the dark shaft beside it."""
    H = len(dark)
    lab, _ = ndimage.label(np.pad(dark, 1)[1:-1, 1:-1])
    n = dark.sum(0)
    lo, hi = np.where(n > 0, dark.argmax(0), 0), np.where(n > 0, H - dark[::-1].argmax(0), 0)
    solid = n > 0.55 * np.maximum(hi - lo, 1)
    use = (n >= 0.35 * ppm) & solid
    out, k = [], 0
    for a, b in runs(use, 2):
        cut = [a]
        for u in range(a + 1, b):
            if abs(np.median(lo[cut[-1]:u]) - np.median(lo[u:min(b, u + 3)])) > 0.45 * ppm or abs(np.median(hi[cut[-1]:u]) - np.median(hi[u:min(b, u + 3)])) > 0.45 * ppm:
                if u - cut[-1] >= 3:
                    cut.append(u)
        for p, q in zip(cut, cut[1:] + [b]):
            y0, y1 = float(np.median(lo[p:q])) / ppm, float(np.median(hi[p:q])) / ppm
            if q - p >= 0.35 * ppm and y1 - y0 >= 0.4 and (q - p) / ppm * (y1 - y0) > 0.25:
                out.append([p / ppm, q / ppm, y0, y1])
    return out


# ---------------------------------------------------------------- from openings to templates
def kinds(q, fh, w, back=None):
    """[(left, right, kind, window)] of one side, kinds: plain, punched, strip, glass, dark; back(u0, u1): how far that stretch lies behind the wall."""
    got = []
    for a, b, y0, y1 in q["openings"]:
        h = y1 - y0
        if h > 0.8 * fh:
            got.append([a, b, "glass" if b - a > 3.5 and not (back and back(a, b) > 1.0) else "dark", None])
        elif b - a >= 2.1 and h < 2.4:
            got.append([a, b, "strip", (b - a, h, y0)])
        elif h < 2.4 and b - a < 2.1:
            got.append([a, b, "punched", (b - a, h, y0)])
        else:
            got.append([a, b, "glass" if h > 0.6 * fh else "strip", (b - a, min(h, 2.2), y0)])
    got = sorted(got + [[a, b, "dark", None] for a, b in q.get("shafts", [])], key=lambda z: z[0])
    zones = []
    for a, b, k, win in got:                                         # windows of one kind less than a flat apart make one zone
        z = zones[-1] if zones else None
        if z and z[2] == k and a - z[1] < (2.6 if k == "punched" else 1.0) and k != "dark" and (win is None or z[3][-1] is None or abs(z[3][-1][0] - win[0]) < max(1.0, 0.6 * win[0]) or k == "strip"):
            z[1] = b
            z[3].append(win)
        else:
            zones.append([a, b, k, [win]])
    return zones


def spell(zones, w, fh):
    """A side's description from its zones: one template if one kind rules the side, else upright zones (facade_column_mix)."""
    use = {"punched": "plain_punched_wall", "strip": "tenement_strip_window", "glass": "curtain_transom_grid"}
    zones = [z for z in zones if z[1] - z[0] > 0.3]
    big = [z for z in zones if z[2] != "dark" or z[1] - z[0] > 0.8]
    if not big:
        return {"blank": True}

    def window(k, wins):
        wins = np.array([x for x in wins if x is not None])
        if not len(wins):
            return None
        ww, h, sill = np.median(wins, axis=0)
        ww = float(np.clip(ww, 0.45, 6.0))
        h = float(np.clip(h, 0.5, 1.7 if k == "strip" else 2.0))
        return {"w": round(ww, 2), "h": round(h, 2), "sill": round(float(np.clip(sill, 0.35, fh - h - 0.35)), 2)}
    names = {z[2] for z in big}
    cover = sum(z[1] - z[0] for z in big)
    edge = max(big[0][0], w - big[-1][1], *[b[0] - a[1] for a, b in zip(big, big[1:])], 0)
    if len(names) == 1 and "dark" not in names and edge < 3.0:
        k, wins = names.pop(), [x for z in big for x in z[3]]
        win = window(k, wins)
        out = {"want": use[k], "asm": "curtain_transom_grid" if k == "glass" else "recessed_utility_stack"}
        if k == "glass":
            return {"asm": "facade_column_mix", "want": "facade_column_mix", "columns": [[0, round(w, 1), "curtain"]], "win": None}
        n = len(wins)
        return out | {"win": win, "bw": round(float(np.clip((w - 0.7) / max(n, 1), 1.2, 8.0)), 2) if k == "punched" else 0.8}
    cols, at = [], 0.0
    for a, b, k, wins in big:
        pad = 0.35 if k in ("punched", "strip") else 0.0
        a, b = max(at, a - pad), min(w, b + pad)
        if b - a < 0.5:
            continue
        if a - at > 0.3:
            cols.append([round(at, 1), round(a, 1), "blank"])
        else:
            a = at
        if k == "dark":
            cols.append([round(a, 1), round(b, 1), "dark blank"])
        elif k == "glass":
            cols.append([round(a, 1), round(b, 1), "curtain"])
        else:
            cols.append([round(a, 1), round(b, 1), k, window(k, wins) | {"n": len(wins), "full": round(b - a, 1)}])
        at = b
    if w - at > 0.3:
        cols.append([round(at, 1), round(w, 1), "blank"])
    elif cols:
        cols[-1][1] = round(w, 1)
    return {"asm": "recessed_utility_stack", "want": "facade_column_mix", "columns": cols, "win": next((c[3] for c in cols if len(c) > 3), None)}


def window_width(q, w):
    return 0.0 if q.get("blank") else w if "columns" not in q else sum(c[1] - c[0] for c in q["columns"] if len(c) > 3 or c[2] == "curtain")


# ---------------------------------------------------------------- colours
def hexa(c):
    return "#" + "".join(f"{int(round(float(np.clip(v, 0, 1)) * 255)):02x}" for v in c)


def paint(wall):
    """The daylight colour of a wall from its photo. Most are taken in shade, so dark ones come up and strong ones pale a little; the numbers are
    the best fit to the colours picked by hand in block_-7_-2 (each building left out in turn: mean error 0.07 of 1)."""
    c = np.clip(np.asarray(wall, float), 0.02, 1)
    L = float(grey(c[None])[0])
    c = np.array([0.399, 0.062, 0.274]) + np.array([0.634, 0.941, 0.654]) * np.clip(c / L, 0.6, 1.5)
    return np.clip(c / float(grey(c[None])[0]) * float(np.clip(0.392 + 0.461 * L, 0.36, 0.82)), 0, 0.9)


# ---------------------------------------------------------------- a building
def tiers_of(T, base, fp_area):
    """Heights where the description changes: above the shop storey, at each big set-back, at the main roof."""
    top = float(T[..., 1].max())
    roof = float(np.clip(B.main_roof(T, base, top), base + 2, top))
    H, R = top - base, roof - base
    if H < 6.5:
        return [(0.0, H)]
    cuts, last = [min(4.6, R * 0.5)], None
    ys = np.arange(base + 1.5, roof - 1, 1.0)
    areas = np.array([sum(p.area for p in B.polys(B.slice_at(T, y))) for y in ys])
    if len(areas) > 24:
        areas = ndimage.median_filter(areas, 5, mode="nearest")
        for i in range(8, len(ys) - 10):                                # a podium or a big set-back, not every terrace
            a, b = np.median(areas[max(0, i - 6):i + 1]), np.median(areas[i + 1:i + 8])
            if a > 1 and b < 0.7 * a and ys[i] - base > cuts[-1] + 9:
                cuts.append(float(ys[i] - base + 0.5))
    out = list(zip([0.0] + cuts, cuts + [R]))
    if H - R > 0.6:
        out.append((R, H))
    return out


def describe(row, streets):
    T, base = B.load(row)
    axis, bearing, sides = frame(T)
    parts = photo_model(row)
    H = float(T[..., 1].max() - base)
    out = {"height": round(H, 2), "base_hkpd": round(base, 2), "axis_deg": axis, "bearing": bearing, "width": {k: round(v[3], 1) for k, v in sides.items()}}
    faces = {k for k in NAMES for n in streets if max(NAMES, key=lambda q: sides[q][1] @ n) == k}
    P3, tiers, wall = T.reshape(-1, 3), tiers_of(T, base, 0), []
    raw = []
    for y0, y1 in tiers:
        pics = {}
        for k, (r, n, u, w) in sides.items():
            o = r * u + n * float((P3 @ n).max()) + UP * (base + y0)
            if parts and w > 0.5:
                img, near, kind = picture(parts, o, r, n, w, y1 - y0)
                pics[k] = (img, kind == 1, near, kind)
        body = y1 - y0 > 5.5 and y0 > 0 or len(tiers) == 1
        fh, sure = storey_height([p[:2] for p in pics.values()]) if y1 - y0 > 5.6 else (min(4.6, y1 - y0), 0.0)
        if sure > 0.12:
            fh = finer([p[:2] for p in pics.values()], fh)
        elif y1 - y0 > 5.6:
            fh = next((t[2] for t in raw if t[3] > 0.2), 3.05)
        raw.append((y0, y1, fh, sure, {k: read_side(p[0], p[1], fh) | {"bare": float((p[3] == 2).mean()), "near": p[2]} for k, p in pics.items()} if y1 - y0 > 5.6 else {}, pics))
    # colour: the sharpest and lightest sides of the largest tier
    main = max(raw, key=lambda t: (t[1] - t[0]) * (t[0] > 0 or len(raw) == 1))
    tones = [(q["photo"] * grey(q["wall"][None])[0], q["wall"]) for q in main[4].values() if "wall" in q]
    colour = paint(max(tones, key=lambda t: t[0])[1]) if tones else np.array([0.70, 0.68, 0.63])
    out["raw_wall"] = [round(float(x), 3) for x in max(tones, key=lambda t: t[0])[1]] if tones else None
    look = {"wall": hexa(colour), "trim": hexa(colour * 0.4 + 0.5 * 0.86), "accent": hexa(colour * 0.72), "glass": "#3a4449"}
    out["ground"] = {"comp": "commercial_lobby", "h": round(tiers[0][1], 2) if len(tiers) > 1 else 0, "wall": hexa(colour * 0.86), "y0": 0, "sides": sorted(faces, key=NAMES.index)}
    out["tiers"], seen = [], {}
    for y0, y1, fh, sure, got, pics in raw:
        t = {"y": [round(y0, 2), round(y1, 2)], "asm": "recessed_utility_stack", "fit": 3, "want": None, **look, "fh": round(fh, 2), "bw": 3.0, "win": None, "sides": {}}
        good = {}
        for k, q in got.items():
            w = sides[k][3]
            if q["sure"] >= 0.22 and q["photo"] >= 0.45:
                near = q.pop("near")
                front = np.where(np.isfinite(near).any(1), np.where(np.isfinite(near), near, -1e9).max(1), np.nan)
                def back(a, b, near=near):
                    c = near[:, int(a * PPM):max(int(b * PPM), int(a * PPM) + 1)]
                    d = near[np.isfinite(near)]
                    return float(np.percentile(d, 80) - np.median(c[np.isfinite(c)])) if np.isfinite(c).any() and len(d) else 0.0
                good[k] = spell(kinds(q, fh, w, back), w, fh) | {"sure": q["sure"]}
        for k in NAMES:
            if y1 - y0 <= 5.6 or not got and parts:
                t["sides"][k] = {"blank": True}
                continue
            q = got.get(k, {"bare": 1.0, "sure": 0.0, "photo": 0.0})
            if k in good and k in faces and H < 60 and window_width(good[k], sides[k][3]) < 0.2 * sides[k][3] and good[k]["sure"] < 0.75:
                good.pop(k)                                           # a street front without windows is a bad photo more often than a blank wall
            if k in good:
                t["sides"][k] = good[k]
            elif q["bare"] > 0.6 and k not in faces:
                t["sides"][k] = {"party": True, "want": "plain_punched_wall", "win": None, "unreadable": True}
            else:                                                     # no readable photo: like the building's surest side, or the usual one for its height
                like = max((g for g in good.values() if not g.get("blank") and "columns" not in g), key=lambda g: g["sure"], default=None)
                front = k in faces
                if front and like:
                    g = {x: like[x] for x in ("asm", "want", "win", "bw") if x in like}
                elif front and H < 50:
                    g = {"asm": "recessed_utility_stack", "want": "tenement_strip_window", "win": {"w": 2.9, "h": 1.2, "sill": 1.05}, "bw": 0.8}
                else:
                    g = {"asm": "recessed_utility_stack", "want": "plain_punched_wall", "win": {"w": 0.9, "h": 1.15, "sill": 1.0}, "bw": 3.2}
                t["sides"][k] = g | {"unreadable": True}
        out["tiers"].append(t)
    out["confidence"] = {k: round(max([t[4].get(k, {}).get("sure", 0.0) for t in raw]), 2) for k in NAMES}
    out["photo"] = parts is not None
    return out


# ---------------------------------------------------------------- the street storey
FINE = 24                   # pixels per metre there
READER = SRC / "shop_reader.json"
LOOKS = ("light", "contrast", "colour", "upright edges", "level edges", "light above", "contrast above", "colour above", "upright edges above", "level edges above", "photo", "sharp", "side width", "kerb", "dark", "detail")


def street_picture(parts, s):
    """(picture, sharpness, width) of a street side from its left end at pavement height, as one sees it from the street."""
    a, n, o = (np.array(s[k], float) for k in ("axis", "normal", "origin"))
    right = np.cross(UP, n)
    if a @ right < 0:
        o = o + a * s["width"]
    o[1] = min(s["z_base"])
    sharp = np.zeros((int(round(6.0 * FINE)), max(2, int(round(s["width"] * FINE)))))
    img, _, kind = picture(parts, o, right, n, s["width"], 6.0, FINE, reach=(-3.0, 4.0), facing=0.8, sharp=sharp)
    return img, kind, sharp


def looks(img, kind, sharp, s):
    """What each quarter metre of a street side looks like (LOOKS)."""
    g, step = grey(img), FINE // 4
    gx, gy = (np.abs(ndimage.sobel(g, k)) * FINE / 80 for k in (1, 0))
    fine = np.abs(g - ndimage.uniform_filter(g, 5))
    sat, out = img.max(-1) - img.min(-1), []
    rows = lambda y0, y1: slice(int(y0 * FINE), int(y1 * FINE))
    for i in range(img.shape[1] // step):
        u = slice(i * step, (i + 1) * step)
        c, d = (rows(0.4, 2.5), u), (rows(2.7, 4.3), u)
        out.append([g[c].mean(), g[c].std(), sat[c].mean(), gx[c].mean(), gy[c].mean(), g[d].mean(), g[d].std(), sat[d].mean(), gx[d].mean(), gy[d].mean(),
                    (kind[c] == 1).mean(), math.log(1 + np.median(sharp[c])), min(s["width"], 20) / 20, min(max(s["kerb_dist"][0], 0), 8) / 8, (g[c] < 0.15).mean(), fine[c].mean() / (g[c].mean() + 0.05)])
    return np.array(out).reshape(-1, len(LOOKS))


def is_shop(X, model):
    p = 1 / (1 + np.exp(-(np.c_[(X - model["mean"]) / model["spread"], np.ones(len(X))] @ model["weight"])))
    return ndimage.uniform_filter1d(ndimage.median_filter(p, 5, mode="nearest"), 5, mode="nearest") if len(p) > 5 else p


def shop_runs(p, low=0.2, high=0.5):
    """Where the shops are: a row goes on through less clear stretches (over low) as long as some of it is clearly a shop (over high).
    Learnt on one marked block and tried on two others, this finds 86 to 96 % of the marked length (over 0.5 alone: 61 to 80 %) and is right about as often."""
    part, n = ndimage.label(p > low)
    return np.isin(part, [i for i in range(1, n + 1) if (p[part == i] > high).any()])


def shop_marks(img, kind, sharp, s, model):
    """The shops of a street side with their name boards, [{kind, box: [left, right, bottom, top]}] in metres."""
    p = is_shop(looks(img, kind, sharp, s), model)
    w, out = s["width"], []
    g, sat = grey(img), img.max(-1) - img.min(-1)
    edge = np.abs(ndimage.sobel(ndimage.gaussian_filter(g, 1), 1))[int(0.4 * FINE):int(2.4 * FINE)].mean(0)
    on = ndimage.binary_closing(np.pad(shop_runs(p), 4), np.ones(4))[4:-4] if len(p) else p > 1
    for a, b in runs(on, 7):
        u0, u1 = a / 4, min(b / 4, w)
        u0, u1 = max(u0, 0.15) if u0 < 0.5 else u0, min(u1, w - 0.15) if u1 > w - 0.5 else u1
        n = max(1, round((u1 - u0) / 4.6))
        cuts = [u0]
        for i in range(1, n):                                          # one shop ends where the picture has its strongest upright line
            m = u0 + (u1 - u0) * i / n
            lo, hi = int((m - 0.9) * FINE), int((m + 0.9) * FINE)
            cuts.append((lo + int(edge[lo:hi].argmax())) / FINE)
        cuts.append(u1)
        for q0, q1 in zip(cuts, cuts[1:]):
            q0, q1 = q0 + (0.08 if q0 > u0 else 0), q1 - (0.08 if q1 < u1 else 0)
            if q1 - q0 < 1.4:
                continue
            c = slice(int(q0 * FINE), int(q1 * FINE))
            row = (np.abs(ndimage.sobel(g, 1))[:, c] / 4 + 0.8 * sat[:, c]).mean(1)
            size = int(0.85 * FINE)
            band = ndimage.uniform_filter1d(row, size, mode="nearest")
            lo, hi = int(3.0 * FINE), int(3.9 * FINE)
            y = (lo + int(band[lo:hi].argmax())) / FINE - 0.425            # the band of letters and colour over the shop
            y = float(np.clip(y, 2.6, 3.4))
            out.append({"kind": "shopfronts", "box": [round(q0, 2), round(q1, 2), 0, round(y - 0.08, 2)]})
            if band[int((y + 0.42) * FINE)] > 0.06:
                out.append({"kind": "shop name", "box": [round(q0, 2), round(q1, 2), round(y, 2), round(y + 0.85, 2)]})
    return out


def hanging(shell, s, centre):
    """The survey's hanging signs of a street side, [left, right, bottom, top, from, to] as one reads it (a long thin box that stands out)."""
    import build_frontage as F
    w, y0 = s["width"], min(s["z_base"])
    a, n, o = (np.array(s[k], float) for k in ("axis", "normal", "origin"))
    fr = [o + a * u + n * 1.2 + UP * (y0 - o[1] + v) - centre for u in np.linspace(0.15, w - 0.15, max(5, int(w))) for v in (0.4, 0.9, 1.4)]
    d = 1.2 - F.ray_hits(shell, fr, -n)
    d = d[np.isfinite(d) & (d > -0.8) & (d < 1.0)]
    bay = {"from": 0.0, "to": w, "wp": float(np.median(d)) if len(d) else 0.0, "y0": y0, "H": max(s["shop_top"] - y0, 7.5), "id": "all", "kind": "shop"}
    turned = a @ np.cross(UP, n) < 0
    out = []
    for q in F.survey_boxes(shell, s, centre, [bay]):
        if q["kind"] == "blade":
            u = (w - q["u"][1], w - q["u"][0]) if turned else q["u"]
            out.append([round(float(v), 3) for v in (*u, *q["v"], *q["w"])])
    return out


def reachable(marks, shell, s, centre):
    """Only the shops (each with its name board) one can walk up to: a wall is there at street level, on a street or lane
    7 m wide or more: nothing in a narrower one is seen from the bus."""
    import build_frontage as F
    a, n, o, w = np.array(s["axis"], float), np.array(s["normal"], float), np.array(s["origin"], float), s["width"]
    turned, y = a @ np.cross(UP, n) < 0, min(s["z_base"])
    us = np.arange(0.1, w, 0.2)
    at = np.array([o + a * ((w - u) if turned else u) + UP * (y - o[1] + 1.3) - centre for u in us]).reshape(-1, 3)
    if not len(at):
        return []
    d = 1.0 - F.ray_hits(shell, at + n * 1.0, -n)                              # the wall, m out from the side's plane
    ok = np.isfinite(d) & (d > -3.5) & (d < 0.95)
    free = F.ray_hits(shell, at + n * (np.where(ok, d, 0) + 0.06)[:, None], n)
    ok &= ~(free + np.where(ok, d, 0) < 7)                                     # a lane so narrow that the street work does not see its walls
    out = []
    for m in marks:
        if m["kind"] != "shopfronts":
            continue
        u0, u1 = m["box"][:2]
        k = np.where((us > u0) & (us < u1))[0]
        runs = np.split(k, np.where(~ok[k])[0]) if len(k) else []
        run = max(([j for j in r if ok[j]] for r in runs), key=len, default=[])
        if len(run) * 0.2 < max(1.6, 0.5 * (u1 - u0)):
            continue
        lo, hi = (u0 if run[0] == k[0] else us[run[0]]), (u1 if run[-1] == k[-1] else us[run[-1]])
        for q in marks:
            if q is m or q["kind"] == "shop name" and q["box"][0] < (u0 + u1) / 2 < q["box"][1]:
                out.append(q | {"box": [round(float(max(lo, q["box"][0])), 2), round(float(min(hi, q["box"][1])), 2), *q["box"][2:]]})
    return out


def clear_of(signs, marks):
    """Hanging signs of some size; none in the middle of a shop front or its name board."""
    tops = {}
    for m in marks:
        tops[(m["box"][0], m["box"][1])] = m["box"][3]
    inside = lambda q: any(q[1] > a + 0.3 and q[0] < b - 0.3 and q[2] < t + 0.05 for (a, b), t in tops.items())
    return [q for q in signs if q[3] - q[2] >= 0.6 and not inside(q)]


def marks_of(job):
    """{street side: what is on it} of one building."""
    row, socks, model, shell, centre = job
    parts, out = photo_model(row), {}
    near = shell[np.linalg.norm(shell.mean(1) + centre - T_mid(row), axis=1) < 90]
    for s in socks:
        if s["width"] < 1.5:
            continue
        found = reachable(shop_marks(*street_picture(parts, s), s, model) if parts else [], near, s, centre)
        signs = clear_of(hanging(near, s, centre), found)
        if found or signs:
            out[s["socket_id"]] = {"pavement": round(float(s["origin"][1] - min(s["z_base"])), 3), "marks": found} | ({"hanging": signs} if signs else {})
    return out


def T_mid(row):
    return np.array([row["x"], row["ground"] + 5, row["z"]])


def train(block="block_-7_-2"):
    """Learns from the block marked by hand what a shop looks like, tells how well it knows a building it was not shown, and saves the numbers."""
    rows = {r["id"]: r for r in B.placements.manifest(block)["buildings"]}
    marks = json.loads((SRC / f"marks/{block}.json").read_text())["sides"]
    X, Y, who, seen = [], [], [], {}
    for s in json.loads((ROOT / f"assets/city/frontage/{block}_sockets.json").read_text())["sockets"]:
        if s["width"] < 1.2:
            continue
        b = s["building"]
        seen[b] = seen[b] if b in seen else photo_model(rows[b])
        x = looks(*street_picture(seen[b], s), s)
        y = np.zeros(len(x), bool)
        for m in marks.get(s["socket_id"], {"marks": []})["marks"]:
            if m["kind"] == "shopfronts":
                y[int(m["box"][0] * 4):int(m["box"][1] * 4)] = True
        X.append(x), Y.append(y), who.append(b)

    def fit(x, y):
        mean, spread = x.mean(0), x.std(0) + 1e-6
        Z, w = np.c_[(x - mean) / spread, np.ones(len(x))], np.zeros(x.shape[1] + 1)
        for _ in range(30):
            p = 1 / (1 + np.exp(-Z @ w))
            w -= np.linalg.solve((Z * (p * (1 - p))[:, None]).T @ Z + 2 * np.eye(len(w)), Z.T @ (p - y) + 2 * w)
        return {"mean": mean, "spread": spread, "weight": w}
    hit = said = real = 0
    for b in set(who):
        k = [i for i, c in enumerate(who) if c != b]
        m = fit(np.concatenate([X[i] for i in k]), np.concatenate([Y[i] for i in k]).astype(float))
        for i in set(range(len(who))) - set(k):
            p = is_shop(X[i], m) > 0.5
            hit, said, real = hit + (p & Y[i]).sum(), said + p.sum(), real + Y[i].sum()
    print(f"shops, each building judged without having been shown it: {hit / real:.0%} of the marked length found, {hit / said:.0%} of what it says is right ({real / 4:.0f} m marked)")
    m = fit(np.concatenate(X), np.concatenate(Y).astype(float))
    READER.write_text(json.dumps({"about": "What a shop front looks like on the Lands Department photo models, learnt from tools/source/city/marks/" + block + ".json by describe_facades.py --train", "looks": LOOKS,
                                  **{k: np.round(v, 5).tolist() for k, v in m.items()}}, indent=1) + "\n")


def one(job):
    row, streets = job
    try:
        return row["id"], describe(row, streets)
    except Exception as e:                                             # one odd model must not stop a block
        raise RuntimeError(f"{row['id']}: {type(e).__name__}: {e}") from e


def streets_of(block):
    """{building: normals of its street sides}"""
    f = ROOT / f"assets/city/frontage/{block}_sockets.json"
    out = {}
    for s in json.loads(f.read_text())["sockets"] if f.exists() else []:
        if s["width"] > 1.5:
            out.setdefault(s["building"], []).append(np.array(s["normal"], float))
    return out


def draft(block, jobs=8):
    rows, st = B.placements.manifest(block)["buildings"], streets_of(block)
    with multiprocessing.get_context("fork").Pool(jobs) as p:
        return dict(p.map(one, [(r, st.get(r["id"], [])) for r in rows], chunksize=1))


def street_marks(block, jobs=8):
    import build_frontage as F
    man = B.placements.manifest(block)
    f = ROOT / f"assets/city/frontage/{block}_sockets.json"
    model = {k: np.array(v) if k in ("mean", "spread", "weight") else v for k, v in json.loads(READER.read_text()).items()}
    by = {}
    for s in json.loads(f.read_text())["sockets"] if f.exists() else []:
        by.setdefault(s["building"], []).append(s)
    shell, centre, out = F.shell_triangles(block), np.array(man["center"], float), {}
    by_hand = hand_marks(block, [s for q in by.values() for s in q], centre)
    if by_hand:                                                                # a person has marked this block: that counts, not the reader
        return by_hand
    census = ROOT / f"assets/city/frontage/{block}_frontage.json"              # these buildings have finished shops in the game
    by = {k: v for k, v in by.items() if not census.exists() or k not in {q["side"].split(":")[0] for q in json.loads(census.read_text())["bays"]}}
    with multiprocessing.get_context("fork").Pool(jobs) as p:
        for q in p.map(marks_of, [(r, by[r["id"]], model, shell, centre) for r in man["buildings"] if r["id"] in by], chunksize=1):
            out |= q
    return out


def hand_marks(block, socks, centre):
    """The panels a person marked in the block's shell rules (tools/source/city/shells, "marks"), per street side; {} where there are none."""
    import integrity
    out = {}
    for kind, c, n in integrity.placeholders(B.OUT / f"{block}.glb", centre):
        m, best = c.reshape(-1, 3).mean(0), None
        for s in socks:
            a, sn, o, w = np.array(s["axis"], float), np.array(s["normal"], float), np.array(s["origin"], float), s["width"]
            hung = abs(n @ sn) < 0.3 and kind == "signs"
            out_, u = float((m - o) @ sn), (c.reshape(-1, 3) - o) @ a
            if (n @ sn > 0.9 or hung) and -4.5 < out_ < 4 and 0 < u.mean() < w and (best is None or abs(out_) < best[0]):
                best = (abs(out_), s, u, hung, (c.reshape(-1, 3) - o) @ sn)
        if best:
            _, s, u, hung, deep = best
            w, y0 = s["width"], min(s["z_base"])
            if np.array(s["axis"], float) @ np.cross(UP, np.array(s["normal"], float)) < 0:
                u = w - u
            v = c.reshape(-1, 3)[:, 1] - y0
            q = out.setdefault(s["socket_id"], {"pavement": round(float(s["origin"][1] - y0), 3), "marks": []})
            lo, hi = max(0.0, u.min()), min(w, u.max())
            if hung:
                q.setdefault("hanging", []).append([round(float(x), 3) for x in (u.mean() - 0.06, u.mean() + 0.06, v.min(), v.max(), deep.min(), deep.max())])
            elif hi - lo > 0.4:
                q["marks"].append({"kind": kind, "box": [round(float(x), 2) for x in (lo, hi, v.min() if v.min() > 1 else 0, v.max())]})
    return out


MADE = "tools/city/describe_facades.py"


def laid_over(a, b):
    """b over a: dictionaries key by key, everything else replaced. {"tiers": {"1": {...}}} changes one entry of a list."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a | {k: laid_over(a[k], v) if k in a else v for k, v in b.items()}
    if isinstance(a, list) and isinstance(b, dict):
        a = list(a)
        for k, v in b.items():
            a[int(k)] = laid_over(a[int(k)], v)
        return a
    return b


def write(block, out, jobs):
    for kind, make in (("parametric", draft), ("marks", street_marks)):
        f = out / kind / f"{block}.json"
        if f.exists() and json.loads(f.read_text()).get("made_by") != MADE:
            print(f"{block}: {kind} was made by hand, left as it is")
            continue
        got = make(block, jobs)
        source = "Lands Department 3D Visualisation Map, individualised models with photos, and the survey models; (c) Lands Department, HKSAR Government, via DATA.GOV.HK / CSDI Portal"
        doc = {"block": block, "made_by": MADE, "source": source, "buildings" if kind == "parametric" else "sides": got}
        edits = SRC / f"parametric/edits/{block}.json"
        if edits.exists():                                             # changes by a person: {"why": ..., "parametric": {...}, "marks": {...}}
            doc = laid_over(doc, json.loads(edits.read_text()).get(kind, {}))
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(doc, indent=None, separators=(",", ":")).replace('"B3', '\n"B3') + "\n")
        if kind == "parametric":
            v = [c for b in got.values() for c in b["confidence"].values()]
            print(f"{block}: {len(got)} buildings, {sum(not b['photo'] for b in got.values())} without photos, {np.mean(np.array(v) >= 0.22):.0%} of the sides read", end="; ")
        else:
            print(f"{sum(m['kind'] == 'shopfronts' for s in got.values() for m in s['marks'])} shops, {sum(len(s.get('hanging', [])) for s in got.values())} bits of hanging signs")


# ---------------------------------------------------------------- against the hand-made description
CLASS = {"plain_punched_wall": "punched", "tenement_strip_window": "strip", "curtain_transom_grid": "glass", "balcony_band_rail": "strip", "bay_window": "strip", "mezzanine_commercial_band": "glass",
         "cantilever_bay_windows": "strip", "commercial_wide_ribbon": "strip", "shophouse_ribbon_10": "strip"}


def kind_at(t, side, u):
    q = {k: v for k, v in t.items() if k != "sides"} | t.get("sides", {}).get(side, {})
    if q.get("blank") or q.get("party"):
        return "plain"
    for z in q.get("columns", []):
        if z[0] <= u < z[1]:
            k = z[2].lower()
            return ("glass" if "curtain" in k or "glass" in k else "strip" if any(x in k for x in ("strip", "ribbon", "balcon", "bay window")) else
                    "punched" if any(x in k for x in ("punched", "window", "slot")) and not k.startswith("blank,") else "plain")
    if "columns" in q:
        return "plain"
    k = q.get("want") if q.get("want") in CLASS else q["asm"]
    return CLASS.get(k, "plain") if q.get("win") or k not in CLASS else "plain"


def check(block="block_-7_-2"):
    hand, auto = json.loads((SRC / f"parametric/{block}.json").read_text())["buildings"], draft(block)
    M, order = {}, ["plain", "punched", "strip", "glass"]
    fh, col, front = [], [], {}
    streets = streets_of(block)
    for b, h in hand.items():
        a = auto[b]
        if h["tiers"][-1]["y"][1] < 3:
            continue
        main = max(h["tiers"], key=lambda t: t["y"][1] - t["y"][0])
        mid = sum(main["y"]) / 2
        mine = next(t for t in a["tiers"] if t["y"][0] <= mid <= t["y"][1])
        fh.append((mine["fh"] - main["fh"], b))
        rgb = lambda x: np.array([int(x[i:i + 2], 16) / 255 for i in (1, 3, 5)])
        col.append((rgb(main["wall"]), rgb(mine["wall"]), a["raw_wall"], b))
        for k in NAMES:
            w = h["width"].get(k, 0)
            unread = main.get("sides", {}).get(k, {}).get("unreadable")
            for u in np.arange(0.25, w, 0.5):
                key = kind_at(main, k, u), kind_at(mine, k, u)
                if not unread and not main.get("sides", {}).get(k, {}).get("party"):
                    M[key] = M.get(key, 0) + 0.5 * (main["y"][1] - main["y"][0])
                    if k in a["ground"]["sides"]:
                        front[key] = front.get(key, 0) + 0.5 * (main["y"][1] - main["y"][0])
    for name, m in (("all readable walls", M), ("street sides", front)):
        tot = sum(m.values())
        same = sum(v for (p, q), v in m.items() if p == q) / tot
        win = sum(v for (p, q), v in m.items() if (p == "plain") == (q == "plain")) / tot
        print(f"{name}: same kind {same:.0%}, window or no window right {win:.0%}, of {tot:.0f} m2")
        print("  by hand \\ script" + "".join(f"{x:>9}" for x in order))
        for p in order:
            print(f"  {p:16}" + "".join(f"{m.get((p, q), 0):9.0f}" for q in order))
    d = np.array([x[0] for x in fh])
    print(f"storey height: middle error {np.median(np.abs(d)):.2f} m, within 0.15 m {np.mean(np.abs(d) < 0.151):.0%}; far off:", [(b[:7], round(float(e), 2)) for e, b in fh if abs(e) > 0.3])
    e = np.array([x[1] - x[0] for x in col])
    print("colour: mean error of red, green, blue", np.round(np.abs(e).mean(0), 3), "bias", np.round(e.mean(0), 3))
    return hand, auto, col


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("blocks", nargs="*")
    ap.add_argument("--out", type=Path, default=SRC)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--train", action="store_true", help="learn again what a shop looks like, from the block marked by hand")
    a = ap.parse_args()
    if a.train:
        train()
    if a.check:
        check()
    for b in a.blocks:
        write(b, a.out, a.jobs)
