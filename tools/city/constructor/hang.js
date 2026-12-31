/* Rule 24: hangs neon signs and lightboxes on the fronts of a street. Runs after build(), over all buildings at once, because signs of one building meet those of the next and of the other side.
   The rules of the crowd come from tools/city/neon/layout.py (photos of Portland Street 2006-2008, Nathan Road 2007-2009); the signs are drawn by signs.py, lightbox.py and roadsigns.py there.
     1 A sign is fixed only at the pier between two shops or at the end of a front, never in front of a shop.
     2 Signs grow in clumps: some piers carry many, most carry few. In a clump the boards almost touch and their ends do not line up.
     3 Wide boards pass the middle of a narrow road. Tall columns hang further out. Small lightboxes hang low over the pavement; the higher up, the more neon.
     4 5.8 m stay clear over a road and 2.8 m over a pavement. Arms are fixed to solid wall, never to a window or to slats.
     5 Nothing touches: every sign and arm asks for its space in its own building, in the buildings round it and among all signs hung before.
     6 The density is a number of signs on 10 m of shop front, for each street (site.signs). Signs are always hung in the same order up to MOST, and the density says how many of them stay:
       a higher number only adds signs, the others keep their place.
     7 A sign is hung to be read. Seen from the road, both ways and from the distances its size is made for, no other sign may hide the middle of it, and it may not hide the middle of another:
       it goes up or down, in or out, or to another pier. Edges may overlap, so a clump stays a clump; only signs that hang at one spot stand over or beside each other, without any overlap. */
(function (root) {
"use strict";
const B = typeof module !== "undefined" && module.exports ? require("./builder.js") : root.Builder;
const { hash, M, rgb } = B, { min, max, abs, floor, round, hypot, ceil } = Math, clamp = (v, a, b) => min(max(v, a), b);
const MOST = 12, OVER_ROAD = 5.95, OVER_WALK = 2.95, AIR = 0.9, FAR = 9.5, STEEL = "#2e3336", ARM = 0.05;
const tri = (r, a, b, c) => { const k = (c - a) / (b - a); return r < k ? a + Math.sqrt(r * (b - a) * (c - a)) : b - Math.sqrt((1 - r) * (b - a) * (b - c)); };
const box = q => [min(...q.map(p => p[0])), min(...q.map(p => p[1])), max(...q.map(p => p[0])), max(...q.map(p => p[1]))];
function meet(A, C, gap) {                                                       // do two upright rectangles overlap in plan?
  for (const Q of [A, C]) for (let i = 0; i < 2; i++) {
    const a = Q[i], b = Q[i + 1], l = hypot(b[0] - a[0], b[1] - a[1]) || 1, n = [-(b[1] - a[1]) / l, (b[0] - a[0]) / l], f = R => { let lo = 1e9, hi = -1e9; for (const p of R) { const v = p[0] * n[0] + p[1] * n[1]; lo = min(lo, v); hi = max(hi, v); } return [lo, hi]; }, [p, q] = f(A), [r, s] = f(C);
    if (p > s + gap || r > q + gap) return false;
  }
  return true;
}
/** How much of the middle of sign B does sign A hide, for each place in B.eyes? A sign: ends [x, z] and [x, z], y0, y1. */
const MIDDLE = 0.2, HIDE = 0.2, ONCE = 0.45, NEXT = 14, SPOT = 1.6;                            // the middle leaves out a fifth on every side; HIDE of it may be hidden on average, ONCE from a single place; SPOT metres along the street are one spot
function hides(A, B) {
  const [a, b] = B.ends, w = hypot(b[0] - a[0], b[1] - a[1]), r = [(b[0] - a[0]) / w, (b[1] - a[1]) / w], n = [-r[1], r[0]], off = p => (p[0] - a[0]) * n[0] + (p[1] - a[1]) * n[1], mid = off([(A.ends[0][0] + A.ends[1][0]) / 2, (A.ends[0][1] + A.ends[1][1]) / 2]), H = B.y1 - B.y0;
  return B.eyes.map(e => {
    const D = e.D * e.side; if (mid * e.side < 0.02 || mid * e.side > min(NEXT, 0.6 * e.D)) return 0;          // behind it, or so far in front that one soon has passed it
    let u0 = 1e9, u1 = -1e9, k = 0; for (const p of A.ends) { const d = off(p), t = D / (D - d); if (t <= 0) return 0; const u = ((e.at[0] + (p[0] - e.at[0]) * t - a[0]) * r[0] + (e.at[1] + (p[1] - e.at[1]) * t - a[1]) * r[1]) / w; u0 = min(u0, u); u1 = max(u1, u); k += t / 2; }
    const v0 = (e.y + (A.y0 - e.y) * k - B.y0) / H, v1 = (e.y + (A.y1 - e.y) * k - B.y0) / H, over = (p, q) => max(0, min(q, 1 - MIDDLE) - max(p, MIDDLE)) / (1 - 2 * MIDDLE);
    return over(u0, u1) * over(v0, v1);
  });
}
/** Do two signs at one spot cover any of each other, seen along the street? */
function same(A, B) {
  const [a, b] = B.ends, w = hypot(b[0] - a[0], b[1] - a[1]), r = [(b[0] - a[0]) / w, (b[1] - a[1]) / w], at = p => [(p[0] - a[0]) * r[0] + (p[1] - a[1]) * r[1], (p[1] - a[1]) * r[0] - (p[0] - a[0]) * r[1]], [p, q] = A.ends.map(at);
  return abs(p[1] + q[1]) / 2 < SPOT && max(p[0], q[0]) > 0 && min(p[0], q[0]) < w && A.y0 < B.y1 && A.y1 > B.y0;
}
const readable = v => { for (let i = 0; i < v.length; i += 4) if (v[i] + v[i + 1] + v[i + 2] + v[i + 3] > 4 * HIDE) return false; return v.every(q => q <= ONCE); };
/** The places a sign is read from: over the road, from a car and from the upper deck, both ways, at 3, 5, 8 and 12 times its size. foot: at the wall, out: away from it, wide: room to the other side. */
function eyes(foot, out, wide, pave, size) {
  const E = []; for (const side of [1, -1]) for (const k of [3, 5, 8, 12]) for (const lat of [0.35, 0.65]) for (const up of [2.6, 6.5]) { const D = clamp(k * size, 8, 45); E.push({ side, D, y: pave + up, at: [0, 1].map(i => foot[i] + out[i] * lat * wide + [-out[1], out[0]][i] * side * D) }); }
  return E;
}
/** ms: finished buildings. stock: [id, width, height, depth, mount, neon, colour, for wide roads]. near: signs that hang already, in blocks beside these: [{ q: plan, y0, y1, id }].
    Returns the signs that stay; they are also added to the buildings' shapes and places. */
function hang(ms, { stock, near = [], seed = 1 }) {
  const rows = stock.map(([id, w, h, d, mount, neon, colour, big]) => ({ id, w, h, d, mount, neon, colour, big, kin: id.slice(0, 3), tall: h > 1.6 * w && h > 3 }));
  const hung = near.map(s => ({ ...s, box: box(s.q) })), seen = near.filter(s => s.id).map(s => { const m = (i, j) => [(s.q[i][0] + s.q[j][0]) / 2, (s.q[i][1] + s.q[j][1]) / 2], a = m(0, 1), b = m(2, 3); return sight(a, b, s.y0, s.y1, a, 2 * hypot(b[0] - a[0], b[1] - a[1]) + 6, s.y0 - OVER_WALK); }), used = new Map(), out = [], groups = new Map(), sites = ms.map(m => ({ m, h: m.hang, box: box(m.ring) }));
  for (const s of near) if (s.id) (used.get(s.id.slice(0, 3)) || used.set(s.id.slice(0, 3), []).get(s.id.slice(0, 3))).push([s.q[0][0], s.q[0][1], s.id]);
  function sight(a, b, y0, y1, foot, wide, pave) { const w = hypot(b[0] - a[0], b[1] - a[1]), E = eyes(foot, [(b[0] - a[0]) / w, (b[1] - a[1]) / w], wide, pave, max(w, y1 - y0)); return { ends: [a, b], y0, y1, eyes: E, hid: E.map(() => 0) }; }
  const about = A => seen.filter(B => hypot(A.ends[0][0] - B.ends[0][0], A.ends[0][1] - B.ends[0][1]) < 24), sum = (a, b) => a.map((v, i) => v + b[i]);
  /** Can the new sign be read, and everything round it still? If so: what it hides of each of them. */
  const view = A => { const own = about(A), take = []; if (own.some(B => same(A, B))) return null; for (const B of own) { A.hid = sum(A.hid, hides(B, A)); if (!readable(A.hid)) return null; } for (const B of own) { const h = hides(A, B); if (h.some(v => v)) { const all = sum(B.hid, h); if (!readable(all)) return null; take.push([B, all]); } } return take; };
  for (const A of seen) for (const B of about(A)) if (A !== B) A.hid = sum(A.hid, hides(B, A));
  // the piers, by street and side
  const todo = [];
  for (const { h } of sites) {
    const own = h.P.signBy === "own", of = h.fronts.map(f => { const s = own ? { street: "own " + h.site.id, side: 0, density: h.P.signs } : h.site.signs?.(f.at[0], f.at[1], f.n) || { street: "", side: 0, density: 0 }, key = `${s.street}|${s.side}`, g = groups.get(key) || groups.set(key, { ...s, key, L: 0, n: 0 }).get(key); g.L += f.L; return g; });
    for (const p of h.gaps) for (let v = 0; v < 14; v++) {
      const r = (...a) => hash(seed, h.site.id, p.id, v, ...a), lively = hash(seed, h.site.id, p.id, "lively") < 0.45;
      todo.push({ key: (v + r("when")) * (lively ? 1 : 2.6), h, p, r, v, group: of[p.front] });
    }
  }
  todo.sort((a, b) => a.key - b.key);
  let beside = hung;                                                             // the signs and arms within reach of the pier at hand
  const nearby = (q, y0, y1) => { const b = box(q); return sites.filter(s => s.box[0] < b[2] + 2.6 && s.box[2] > b[0] - 2.6 && s.box[1] < b[3] + 2.6 && s.box[3] > b[1] - 2.6); };
  const clash = (q, y0, y1, gap = 0.05) => { const b = box(q); let top = null; for (const s of beside) if (s.y0 < y1 + gap && s.y1 > y0 - gap && s.box[0] < b[2] + gap && s.box[2] > b[0] - gap && s.box[1] < b[3] + gap && s.box[3] > b[1] - gap && meet(q, s.q, gap)) top = max(top ?? -1e9, s.y1); return top; };
  const clear = (q, y0, y1) => nearby(q).every(s => s.h.free([q], y0, y1));
  for (const t of todo) {
    const { h, p, r, group } = t; if (group.n >= MOST * group.L / 10) continue;
    beside = hung.filter(s => s.box[0] < p.at[0] + 13 && s.box[2] > p.at[0] - 13 && s.box[1] < p.at[1] + 13 && s.box[3] > p.at[1] - 13);
    const kind = r("kind"), first = t.v === 0, lows = p.lows || 0;
    let what = kind < 0.26 && lows < 2 ? "low" : kind < 0.46 ? "column" : "board"; if (!p.high) { if (lows >= 2) continue; what = "low"; }
    const W = what === "low" ? p.low : p.high, at = (u, d) => [W.o[0] + W.r[0] * u + W.n[0] * d, W.o[1] + W.r[1] * u + W.n[1] * d], rect = (u0, u1, d0, d1) => [at(u0, d0), at(u1, d0), at(u1, d1), at(u0, d1)];
    const u0 = (p.at[0] - W.o[0]) * W.r[0] + (p.at[1] - W.o[1]) * W.r[1]; if (u0 < 0.1 || u0 > W.L - 0.1) continue;
    const pave = h.site.ground(...at(u0, 0.5)), wide = W.room(clamp(u0 - 0.2, 0, W.L), clamp(u0 + 0.2, 0, W.L), pave + (what === "low" ? 3 : 7)); if (wide < 3) continue;
    const ground = d => { let y = -1e9; for (const [a, b] of [[-0.3, 0], [0, 0], [0.3, 0], [0, 0.35]]) { const x = at(u0 + a, d + b), k = h.site.kind(...x); y = max(y, h.site.ground(...x) + (k === 1 ? OVER_ROAD : OVER_WALK)); } return y; };
    // which sign: one of the kind that has not been seen near here
    const high = what === "low" ? 0 : r("height"), neon = r("neon") < (what === "low" ? 0 : what === "column" ? 0.75 : [0.45, 0.65, 0.8][min(2, floor(p.count / 2 || 0))]), ago = q => min(150, ...(used.get(q.kin) || []).map(([x, z, id]) => hypot(x - p.at[0], z - p.at[1]) + (id === q.id ? 0 : 12)));
    const big = what !== "low" && wide > 20 && r("big") < 0.3 && rows.some(q => q.big && q.tall === (what === "column") && ago(q) > 60);      // a big board of the same design only far away
    let pool = rows.filter(q => what === "low" ? q.mount === "low" : q.mount !== "low" && !!q.big === big && q.tall === (what === "column")); if (pool.some(q => !!q.neon === neon)) pool = pool.filter(q => !!q.neon === neon);
    if (big) pool = pool.filter(q => ago(q) > 60).concat(pool.some(q => ago(q) > 60) ? [] : rows.filter(q => q.big && q.mount !== "low" && q.tall === (what === "column") && ago(q) > 60)); if (pool.some(q => ago(q) > 24)) pool = pool.filter(q => ago(q) > 24); if (!pool.length) continue;
    const again = !first && r("again") < 0.1 && pool.find(q => (used.get(q.kin) || []).some(([x, z, id]) => id === q.id && hypot(x - p.at[0], z - p.at[1]) < 22) && used.get(q.kin).every(([x, z]) => hypot(x - p.at[0], z - p.at[1]) > 6) && used.get(q.kin).filter(u => u[2] === q.id).length < 2);
    const choice = again ? [again] : pool.map(q => [q, -ago(q) + 14 * r("pick", q.id)]).sort((a, b) => a[1] - b[1]).slice(0, 3).map(q => q[0]);
    const k = big || what === "low" ? 1 : 0.85 + 0.35 * r("size"), reach0 = what === "low" ? 0.27 + 0.25 * r("reach") : what === "column" ? 1.4 + 3.4 * r("reach") : tri(r("reach"), 0.35, 4.6, 1.7), top = what === "low" ? h.yG + 0.5 : min(W.y1 - 0.3, pave + tri(r("top"), 9, 22, 14));
    let done = null;
    search: for (const q of choice) for (const kk of [k, 0.8 * k]) for (const move of what === "low" ? [0] : [0, -1.3, 1.3]) {
      const w = q.w * kk, hh = q.h * kk, d = q.d; let reach = max(0.35, reach0 + move); if (what === "low") reach = reach0; const most = min(wide - AIR, wide > 9 ? wide * 0.62 : wide * 0.7, FAR);
      if (reach + w > most) reach = max(0.35, most - w); if (reach + w > most || what === "low" && reach + w > 2.9) continue;
      let least = -1e9; for (let x = 0; x <= reach + w + 0.3; x += 0.4) least = max(least, ground(x)); least = max(least, ground(reach + w));
      if (what !== "low") least = max(least, pave + 4.6 + 0.8 * r("base"), what === "column" ? pave + 5.5 + 3.5 * high : -1e9);
      for (const off of what === "low" ? [0] : [0, 0.12, -0.12, 0.25, -0.25, 0.42, -0.42]) {
        const u = clamp(u0 + off, d / 2 + 0.06, W.L - d / 2 - 0.06); if (abs(u - u0) > 0.5) continue;
        const plan = rect(u - d / 2 - 0.03, u + d / 2 + 0.03, reach - 0.07, reach + w + 0.03), arm = rect(u - ARM / 2, u + ARM / 2, 0.02, reach + 0.02);
        for (let y = least, n = 0; y + hh < top && n < 40; n++) {
          const y1 = y + hh, stop = clash(plan, y - 0.03, y1 + 0.09); if (stop != null) { y = max(stop + 0.1 + tri(r("gap", n), 0, 0.5, 0.08), y + 0.05); continue; }
          let fail = false; for (const v of [y, (y + y1) / 2, y1 - 0.2]) if (W.room(clamp(u - 0.2, 0, W.L), clamp(u + 0.2, 0, W.L), v) < reach + w + AIR) fail = true;
          if (fail || !clear(plan, y - 0.03, y1 + 0.09)) { y += 0.3; continue; }
          const arms = fix(W, u, y, y1, arm, reach); if (!arms) { y += 0.25; continue; }
          const sees = sight(at(u, reach), at(u, reach + w), y, y1, at(u, 0), wide, pave), take = view(sees); if (!take) { y += 0.3; continue; }
          for (const [B, all] of take) B.hid = all; seen.push(sees);
          done = { q, k: kk, wide, w, h: hh, d, reach, u, y, y1, plan, arm, arms }; break search;
        }
      }
    }
    if (!done) continue;
    if (what === "low") p.lows = lows + 1; else p.count = (p.count || 0) + 1;
    const { q, u, y, y1, reach, w, plan, arm, arms } = done, claim = (Q, a, b, id) => { h.claim([Q], a, b); hung.push({ q: Q, y0: a, y1: b, box: box(Q), id }); };
    claim(plan, y - 0.03, y1 + 0.09, q.id); for (const a of arms) claim(arm, a - ARM / 2, a + ARM / 2); if (arms[0] < y || arms[1] > y1) claim(rect(u - 0.03, u + 0.03, reach - 0.06, reach + 0.02), min(arms[0], y), max(arms[1], y1));
    (used.get(q.kin) || used.set(q.kin, []).get(q.kin)).push([...p.at, q.id]);
    const state = what !== "low" && r("empty") < 0.035 ? "empty" : r("dark") < 0.075 ? "dark" : "on", rank = group.n++;
    out.push({ ...done, id: q.id, what, state, rank, group, W, m: h, gap: p, colour: q.colour, neon: q.neon });
    function fix(W, u, y, y1, arm, reach) {                                              // two heights at which the arms meet solid wall and nothing else
      const solid = v => v > W.y0 && v < W.y1 && !W.open.some(o => u > o[0] - 0.07 && u < o[1] + 0.07 && v > o[2] - 0.07 && v < o[3] + 0.07), ok = v => solid(v) && clash(arm, v - ARM / 2, v + ARM / 2, 0.02) == null && clear(arm, v - ARM / 2 - 0.02, v + ARM / 2 + 0.02);
      const find = (v0, lo, hi) => { for (let s = 0; s < 1.6; s += 0.08) for (const v of [v0 + s, v0 - s]) if (v >= lo && v <= hi && ok(v)) return v; return null; };
      const H = y1 - y, a = find(y + H * 0.2, y + 0.06, y + H * 0.6), b = a == null ? null : find(y + H * 0.85, a + min(0.5, H * 0.45), y1 + 0.7); const post = rect(u - 0.03, u + 0.03, reach - 0.06, reach + 0.02); return b == null || b > y1 && (clash(post, y1, b + 0.06) != null || !clear(post, y1, b + 0.06)) ? null : [a, b];
    }
  }
  // how many stay
  const stay = out.filter(s => s.rank + hash(seed, "last", s.group.key) < s.group.density * s.group.L / 10), all = out.length;
  for (const s of stay) draw(s, stay);
  for (const { h } of sites) h.seal();
  return { plans: stay.map(s => ({ q: s.plan, y0: s.y, y1: s.y1, id: s.id })), every: out.map(s => ({ id: s.id, what: s.what, neon: s.neon, state: s.state, from: +((s.rank + hash(seed, "last", s.group.key)) / (s.group.L / 10)).toFixed(3), street: s.group.street, at: [0, 1].map(e => [s.W.o[0] + s.W.r[0] * s.u + s.W.n[0] * (s.reach + e * s.w), s.W.o[1] + s.W.r[1] * s.u + s.W.n[1] * (s.reach + e * s.w)].map(v => +v.toFixed(2))), y: [s.y, s.y1].map(v => +v.toFixed(2)) })), all, groups: [...groups.values()].map(g => ({ street: g.street, side: g.side, density: g.density, front: +g.L.toFixed(1), most: g.n, hung: stay.filter(s => s.group === g).length })) };
}
/** The steel, a plain box for the page and the tests, and the place of the sign for hang.py. */
function draw(s, all) {
  const { m: h, W, u, y, y1, reach, w, d, arms } = s, mb = h.mb, steel = rgb(STEEL), at = (u, x, Y) => [W.o[0] + W.r[0] * u + W.n[0] * x, Y, W.o[1] + W.r[1] * u + W.n[1] * x], of = mb.begin("sign", 0, { w: +w.toFixed(2), h: +s.h.toFixed(2) });
  if (s.state !== "empty") mb.block([at(u - d / 2, reach, 0), at(u + d / 2, reach, 0), at(u + d / 2, reach + w, 0), at(u - d / 2, reach + w, 0)].map(p => [p[0], p[2]]), y, y1, rgb(s.colour), M.paint), mb.flat(B.outward([at(u - d / 2, reach, 0), at(u + d / 2, reach, 0), at(u + d / 2, reach + w, 0), at(u - d / 2, reach + w, 0)].map(p => [p[0], p[2]])), y, false, rgb(s.colour), M.paint);
  else { mb.begin("sign steel", 0, { of }); for (const Y of [y + 0.03, y1 - 0.03]) mb.beam(at(u, reach, Y), at(u, reach + w, Y), 0.05, steel); mb.beam(at(u, reach + w - 0.03, y + 0.05), at(u, reach + w - 0.03, y1 - 0.05), 0.05, steel); mb.beam(at(u, reach + w / 2, y + 0.05), at(u, reach + w / 2, y1 - 0.05), 0.04, steel); }
  mb.begin("sign steel", 0, { of });
  for (const a of arms) mb.beam(at(u, -0.15, a), at(u, reach, a), ARM, steel);                         // from inside the wall, as some walls stand a hand further back
  mb.beam(at(u, reach - 0.02, min(arms[0], y) - 0.02), at(u, reach - 0.02, max(arms[1], y1) + 0.02), 0.06, steel);
  if (s.what === "board" && s.state !== "empty") mb.beam(at(u, reach, y1 + 0.035), at(u, reach + w, y1 + 0.035), 0.05, steel);      // the rail a wide board hangs from
  // a stay from the wall over the sign to its outer end, where nothing else is in the way
  if (s.what !== "low" && w > 1.6) for (const up of [1.5, 1.1, 0.8]) {
    const Y = y1 + up, e = reach + w * 0.8, line = [at(u - 0.03, 0.02, 0), at(u + 0.03, 0.02, 0), at(u + 0.03, e, 0), at(u - 0.03, e, 0)].map(p => [p[0], p[2]]);
    if (Y > W.y1 || W.open.some(o => u > o[0] - 0.05 && u < o[1] + 0.05 && Y > o[2] - 0.05 && Y < o[3] + 0.05)) continue;
    if (all.some(o => o !== s && o.y - 0.1 < Y + 0.05 && o.y1 + 0.1 > y1 + 0.1 && (meet(line, o.plan, 0.04) || meet(line, o.arm, 0.04))) || !h.free([line], y1 + 0.1, Y + 0.05, ["sign"])) continue;
    mb.beam(at(u, 0, Y), at(u, e, y1 + 0.05), 0.022, steel); break;
  }
  const c = at(u, reach, y), n = [-W.r[0], 0, -W.r[1]];                             // seen with the wall on the left hand: right points out over the street
  s.slot = { kind: "signs", sign: s.id, state: s.state, mount: s.what, corner: c.map(v => +v.toFixed(3)), right: [W.n[0], 0, W.n[1]].map(v => +v.toFixed(5)), normal: n.map(v => +v.toFixed(5)), w: +w.toFixed(3), h: +s.h.toFixed(3), d: +d.toFixed(3), k: +s.k.toFixed(4), reach: +reach.toFixed(3), wide: +s.wide.toFixed(1), arms: arms.map(v => +v.toFixed(3)), street: s.group.street, building: h.site.id };
  mb.slots.push(s.slot);
}
if (typeof module !== "undefined" && module.exports) module.exports = { hang, MOST }; else root.Hang = { hang, MOST };
})(typeof window !== "undefined" ? window : globalThis);
