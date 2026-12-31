/* Turns the map data into what build() needs: the outline, its neighbours, the ground, where the streets are and what of the outline covers them. */
(function (root) {
"use strict";
const B = typeof module !== "undefined" && module.exports ? require("./builder.js") : root.Builder;
function sites(data, heights, classes) {
  const STEP = 0.03, G = data.ground, all = [...data.buildings, ...data.far];
  const kind = (x, z) => { const i = Math.round((x - G.x0) / G.step), j = Math.round((z - G.z0) / G.step); return i < 0 || j < 0 || i >= G.nx || j >= G.nz ? 0 : classes[j * G.nx + i]; };
  const ground = (x, z) => {
    const fx = Math.min(Math.max((x - G.x0) / G.step, 0), G.nx - 1.001), fz = Math.min(Math.max((z - G.z0) / G.step, 0), G.nz - 1.001), i = Math.floor(fx), j = Math.floor(fz), u = fx - i, v = fz - j, h = (a, b) => heights[(j + b) * G.nx + i + a] / 100;
    return (h(0, 0) * (1 - u) + h(1, 0) * u) * (1 - v) + (h(0, 1) * (1 - u) + h(1, 1) * u) * v;
  };
  const street = (x, z) => { const c = kind(x, z); return c === 1 || c === 2 || c === 7; };      // carriageway, pavement, stair street
  const cover = (x, z) => { const c = kind(x, z); return c === 2 ? "pavement" : c === 1 || c === 6 || c === 7 ? "road" : null; };      // what may not be built on: upper floors may hang over a pavement, never over a road
  const box = r => { let a = 1e9, b = 1e9, c = -1e9, d = -1e9; for (const [x, z] of r) { a = Math.min(a, x); b = Math.min(b, z); c = Math.max(c, x); d = Math.max(d, z); } return [a, b, c, d]; };
  for (const b of all) b.box = box(b.ring);
  const steps = (G.flights || []).map(f => ({ ...f, box: box(f.ring) }));
  /** The flight of steps at a point, as the game draws it, or a ledge in the pavement, or null. A ledge that runs along the wall (dir) ends no landing. */
  const flight = (x, z, dir) => steps.find(f => { if (f.along && dir && Math.abs(f.along[0] * dir[0] + f.along[1] * dir[1]) > 0.7) return false; if (x < f.box[0] || z < f.box[1] || x > f.box[2] || z > f.box[3]) return false; let c = false; for (let i = 0, j = f.ring.length - 1; i < f.ring.length; j = i++) { const a = f.ring[i], b = f.ring[j]; if ((a[1] > z) !== (b[1] > z) && x < (b[0] - a[0]) * (z - a[1]) / (b[1] - a[1]) + a[0]) c = !c; } return c; }) || null;
  /** A tower can stand on the podium of another building: the survey then gives a base well above the street. */
  const stands = b => { if (b.up != null) return b.up; let high = -1e9; b.ring.forEach((p, i) => { const n = b.ring[(i + 1) % b.ring.length]; for (const t of [0, 0.5]) high = Math.max(high, ground(p[0] + (n[0] - p[0]) * t, p[1] + (n[1] - p[1]) * t)); }); return b.ground > high + 3; };
  for (const b of all) b.up = stands(b);
  /** Buildings that touch or overlap get different steps, 3 cm apart (see joint in builder.js). */
  const reach = (p, r) => { let d = 1e9, c = false; for (let i = 0, j = r.length - 1; i < r.length; j = i++) { const a = r[j], b = r[i], x = b[0] - a[0], z = b[1] - a[1], t = Math.min(1, Math.max(0, ((p[0] - a[0]) * x + (p[1] - a[1]) * z) / (x * x + z * z || 1))); d = Math.min(d, Math.hypot(p[0] - a[0] - x * t, p[1] - a[1] - z * t)); if ((b[1] > p[1]) !== (a[1] > p[1]) && p[0] < (a[0] - b[0]) * (p[1] - b[1]) / (a[1] - b[1]) + b[0]) c = !c; } return c ? 0 : d; };
  const edges = r => { let A = 0; r.forEach((p, i) => { const q = r[(i + 1) % r.length]; A += p[0] * q[1] - q[0] * p[1]; }); const k = A < 0 ? 1 : -1; return r.map((a, i) => { const b = r[(i + 1) % r.length], l = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, d = [(b[0] - a[0]) / l, (b[1] - a[1]) / l], n = [-d[1] * k, d[0] * k]; return { a, b, l, n, o: a[0] * n[0] + a[1] * n[1] }; }).filter(e => e.l > 0.5); };
  /** Would a wall of b and one of o lie in one plane, side by side or one over the other, when each stands back by its step? */
  const meet = (b, k, o) => b.edges.some(e => o.edges.some(f => {
    if (e.n[0] * f.n[0] + e.n[1] * f.n[1] < 0.995) return false; const d = p => p[0] * e.n[0] + p[1] * e.n[1], t = p => p[0] * -e.n[1] + p[1] * e.n[0], u = [t(e.a), t(e.b)].sort((x, y) => x - y), v = [t(f.a), t(f.b)].sort((x, y) => x - y), lo = Math.max(u[0], v[0]), hi = Math.min(u[1], v[1]); if (hi - lo < -0.7) return false;
    const m = (lo + hi) / 2, w = (m - t(f.a)) / ((t(f.b) - t(f.a)) || 1); return Math.abs(e.o - k * STEP - (d(f.a) + (d(f.b) - d(f.a)) * w - o.step * STEP)) < 0.02;
  }));
  /** The street a wall at a point looks at (n: the way out), which side of it the wall stands on, and how many signs hang there on 10 m of front (sign_density.json). */
  const lines = (data.streets_named || []).map(l => ({ ...l, box: box(l.line) }));
  const signs = (x, z, n) => {
    let best = null; for (const l of lines) if (x > l.box[0] - 32 && x < l.box[2] + 32 && z > l.box[1] - 32 && z < l.box[3] + 32) for (let i = 1; i < l.line.length; i++) {
      const [a, b] = [l.line[i - 1], l.line[i]], p = b[0] - a[0], q = b[1] - a[1], t = Math.min(1, Math.max(0, ((x - a[0]) * p + (z - a[1]) * q) / (p * p + q * q || 1))), u = [a[0] + p * t - x, a[1] + q * t - z], d = Math.hypot(...u); if (d > 32 || d > 1.5 && (u[0] * n[0] + u[1] * n[1]) / d < 0.7) continue;
      const cost = d; if (!best || cost < best.cost) { const along = Math.abs(p) > Math.abs(q) ? [Math.sign(p) * p, Math.sign(p) * q] : [Math.sign(q) * p, Math.sign(q) * q]; best = { cost, street: l.name, density: l.density, side: along[0] * n[1] - along[1] * n[0] > 0 ? 1 : -1 }; }
    }
    return best && { street: best.street, side: best.side, density: best.density };
  };
  /** tops: heights of neighbours that were changed on the page. */
  function site(b, ring = b.ring, tops = {}) {
    const q = box(ring), R = 32;
    const others = all.filter(o => o.id !== b.id && o.box[0] < q[2] + R && o.box[2] > q[0] - R && o.box[1] < q[3] + R && o.box[3] > q[1] - R).map(o => ({ id: o.id, ring: o.ring, top: tops[o.id] ?? o.ground + o.height, foot: stands(o) ? o.ground : -1e9 }));
    // a tower inside this outline stands on this building, whatever its surveyed base: it is not in front of its walls
    const top = tops[b.id] ?? b.ground + b.height, mine = p => { let c = false; for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) if ((ring[i][1] > p[1]) !== (ring[j][1] > p[1]) && p[0] < (ring[j][0] - ring[i][0]) * (p[1] - ring[i][1]) / (ring[j][1] - ring[i][1]) + ring[i][0]) c = !c; return c; };
    for (const o of others) if (o.top > top + 3) { o.from = top - 1;      // a taller one that overlaps this building rises out of its roof
      const n = o.ring.length, m = [0, 1].map(k => o.ring.reduce((a, p) => a + p[k], 0) / n); if (mine(m) && o.ring.filter(p => mine([p[0] * 0.9 + m[0] * 0.1, p[1] * 0.9 + m[1] * 0.1])).length > 0.7 * n) o.foot = Math.max(o.foot, top - 1); }
    const stand = !b.own && stands({ ground: b.ground, ring }) ? b.ground : null;
    return { id: b.id, stand, joint: (b.step || 0) * STEP, ring, height: b.height, base: b.ground, others, ground, street, kind, signs, flight, cover, posts: b.posts || [], keep: b.keep || [] };
  }
  for (const b of all) { const s = site(b); b.edges = edges(B.build({ ...s, probe: true }, B.guess(s))); }
  for (const b of all) {
    if (b.step != null) continue;                                                // given when the block next to it went into the game (steps.json): it stays
    const by = all.filter(o => o !== b && o.step != null && o.box[0] < b.box[2] + 1.2 && o.box[2] > b.box[0] - 1.2 && o.box[1] < b.box[3] + 1.2 && o.box[3] > b.box[1] - 1.2 && (b.ring.some(p => reach(p, o.ring) < 1.2) || o.ring.some(p => reach(p, b.ring) < 1.2)));
    let k = 0; while (k < 9 && by.some(o => o.step === k || meet(b, k, o))) k++; b.step = k;
  }
  return { site, ground, street };
}
if (typeof module !== "undefined" && module.exports) module.exports = { sites }; else root.Sites = { sites };
})(typeof window !== "undefined" ? window : globalThis);
