/* Builds outlines with many settings and looks for faults. Nothing here uses the rules of builder.js: it only looks at the finished shapes.
     hole      a line of sight from outside that meets the back of a face first
     cross     an edge of one part goes through a face of another part, unless the two belong together (JOINED, or one hangs on the other)
     flicker   two faces of different colour in one plane, one over the other
     inside    a part that reaches into a neighbour
     bad       a face without size, a number that is none, a face that looks the wrong way
     wall      a marked place without width or height, or below the pavement
   node test.mjs [part of n, n] [settings per outline] [first building id]        node test.mjs 0 1 2 */
import { createRequire } from "module";
import { readFileSync } from "fs";
import { inflateSync } from "zlib";
import { fileURLToPath } from "url";
const require = createRequire(import.meta.url), B = require("./builder.js"), { sites } = require("./site.js");
const ROOT = fileURLToPath(new URL("../../../", import.meta.url)), D = JSON.parse(readFileSync(ROOT + "captures/constructor/data.json")), un = s => inflateSync(Buffer.from(s, "base64"));
const h = un(D.ground.h), S = sites(D, new Uint16Array(h.buffer.slice(h.byteOffset, h.byteOffset + h.length)), new Uint8Array(un(D.ground.c)));
const [part = 0, of = 1, times = 4, only] = process.argv.slice(2).map((v, i) => i < 3 ? +v : v);
const J = (a, ...b) => b.map(x => [a, x].sort().join("+"));
// what is built into each other on purpose
const JOINED = new Set([...J("rib", "hood", "ledge", "coping", "roof", "canopy", "rain shelter"), ...J("pipe", "hood", "ledge"), ...J("balcony", "ledge"), ...J("roof house", "roof house"), ...J("hut", "hut"), ...J("sign", "sign"), ...J("inner wall", "roof"), ...J("rail", "balcony"), ...J("plant", "plant", "rack")]);
const tuned = require("./tuned.json");
let seed = 7 + part * 1000; const rnd = () => { seed = Math.imul(seed ^ seed >>> 15, 2246822519) + 0x9e3779b9 | 0; let t = Math.imul(seed ^ seed >>> 13, 3266489917); return ((t ^ t >>> 16) >>> 0) / 4294967296; };

function randomSettings(b) {
  const p = {}; for (const q of B.ITEMS) p[q.k] = q.o ? q.o[Math.floor(rnd() * q.o.length)][0] : q.col ? "#" + Array.from({ length: 3 }, () => (40 + Math.floor(rnd() * 200)).toString(16)).join("") : q.c ? rnd() < 0.5 : rnd() < 0.12 ? q.a : rnd() < 0.12 ? q.b : q.a + rnd() * (q.b - q.a);
  p.floors = Math.floor(rnd() * (rnd() < 0.15 ? 30 : 9)); return p;
}
export function faults(m, site) {
  const out = [], P = m.P, N = m.N, n = m.n / 3, K = B.KN, kind = i => K[m.parts[i].k], add = (t, what, at) => out.push([t, what, at && at.map(v => +v.toFixed(2))]);
  const V = (i, k) => [P[i * 9 + k * 3], P[i * 9 + k * 3 + 1], P[i * 9 + k * 3 + 2]], sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], X = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const T = [], box = m.parts.map(() => [1e9, 1e9, 1e9, -1e9, -1e9, -1e9]), of_ = m.parts.map(() => []);
  for (let i = 0; i < n; i++) {
    const a = V(i, 0), b = V(i, 1), c = V(i, 2), g = X(sub(b, a), sub(c, a)), l = Math.hypot(...g), k = m.I[i * 3], q = box[k];
    if (![...a, ...b, ...c].every(Number.isFinite)) { add("bad", "number " + kind(k)); continue; }
    if (l < 1e-9) add("bad", "no size " + kind(k), a);
    const nn = [0, 1, 2].map(j => (N[i * 12 + j] + N[i * 12 + 4 + j] + N[i * 12 + 8 + j]) / 381);
    if (l > 1e-6 && dot(nn, g) / l < 0.3) add("bad", "looks the wrong way " + kind(k), [...a, ...b, ...c, ...nn, l / 2]);
    T.push({ a, u: sub(b, a), v: sub(c, a), g: l ? g.map(x => x / l) : g, A: l / 2, k, i }); of_[k].push(T.length - 1);
    for (const p of [a, b, c]) for (let j = 0; j < 3; j++) { q[j] = Math.min(q[j], p[j]); q[j + 3] = Math.max(q[j + 3], p[j]); }
  }
  const hit = (s, d, t) => { const p = X(d, t.v), e = dot(t.u, p); if (Math.abs(e) < 1e-12) return null; const w = sub(s, t.a), u = dot(w, p) / e; if (u < 0.004 || u > 0.996) return null; const q = X(w, t.u), v = dot(d, q) / e; if (v < 0.004 || u + v > 0.996) return null; return dot(t.v, q) / e; };
  // --- holes
  const all = box.reduce((a, b) => a.map((v, i) => i < 3 ? Math.min(v, b[i]) : Math.max(v, b[i])), [1e9, 1e9, 1e9, -1e9, -1e9, -1e9]);
  for (let r = 0; r < 220; r++) {
    const to = [all[0] + rnd() * (all[3] - all[0]), m.base + 0.4 + rnd() * (all[4] - m.base - 0.4), all[2] + rnd() * (all[5] - all[2])], az = rnd() * 6.283, el = -0.9 + rnd() * 2, d = [Math.cos(az) * Math.cos(el), -Math.sin(el), Math.sin(az) * Math.cos(el)];
    let s = [to[0] - d[0] * 120, to[1] - d[1] * 120, to[2] - d[2] * 120];
    if (s[1] < m.base + 0.5) { const k = (m.base + 0.5 - to[1]) / (s[1] - to[1]); s = s.map((v, i) => to[i] + (v - to[i]) * k); if (s[0] > all[0] - 1 && s[0] < all[3] + 1 && s[2] > all[2] - 1 && s[2] < all[5] + 1) continue; }
    let best = 1e9, f = null, second = 1e9; for (const t of T) { const p = X(d, t.v), e = dot(t.u, p); if (Math.abs(e) < 1e-12) continue; const w = sub(s, t.a), u = dot(w, p) / e; if (u < 0 || u > 1) continue; const q = X(w, t.u), v = dot(d, q) / e; if (v < 0 || u + v > 1) continue; const x = dot(t.v, q) / e; if (x > 0 && x < best) { second = best; best = x; f = t; } else if (x > 0 && x < second) second = x; }
    if (f && kind(f.k) !== "plant" && dot(f.g, d) > 1e-3 && second - best > 1e-3) add("hole", "back of " + kind(f.k), s.map((v, i) => v + d[i] * best));
  }
  // --- parts through each other
  const cells = new Map(), W = 2.5, top = i => m.parts[i].of != null ? top(m.parts[i].of) : i;
  box.forEach((b, i) => { if (b[0] > 1e8) return; for (let x = Math.floor(b[0] / W); x <= Math.floor(b[3] / W); x++) for (let y = Math.floor(b[1] / W); y <= Math.floor(b[4] / W); y++) for (let z = Math.floor(b[2] / W); z <= Math.floor(b[5] / W); z++) { const k = x + "," + y + "," + z; cells.has(k) ? cells.get(k).push(i) : cells.set(k, [i]); } });
  const seen = new Set(), DEEP = 0.02;
  const pierce = (A, C, bc, deep) => { for (const i of of_[A]) { const t = T[i], c = [t.a, t.a.map((v, j) => v + t.u[j]), t.a.map((v, j) => v + t.v[j])]; for (let e = 0; e < 3; e++) { const s = c[e], z = c[(e + 1) % 3], d = sub(z, s), L = Math.hypot(...d); if (L < 2 * DEEP || [0, 1, 2].some(j => Math.max(s[j], z[j]) < bc[j] || Math.min(s[j], z[j]) > bc[j + 3])) continue; for (const j of of_[C]) { const x = hit(s, d, T[j]); const z_ = Math.abs(dot(d, T[j].g)); if (x != null && x * L > DEEP && (1 - x) * L > DEEP && x * z_ > deep && (1 - x) * z_ > deep) return s.map((v, k) => v + d[k] * x); } } } return null; };
  for (const list of cells.values()) for (let p = 0; p < list.length; p++) for (let q = p + 1; q < list.length; q++) {
    const i = Math.min(list[p], list[q]), j = Math.max(list[p], list[q]), a = box[i], b = box[j]; if (i === j || [0, 1, 2].some(k => a[k] > b[k + 3] - 0.005 || b[k] > a[k + 3] - 0.005)) continue;
    const key = i * 1e6 + j; if (seen.has(key)) continue; seen.add(key);
    if (top(i) === top(j) || JOINED.has([kind(i), kind(j)].sort().join("+"))) continue;
    const deep = /wall|roof/.test(kind(i) + kind(j)) && !(/wall/.test(kind(i)) && /wall/.test(kind(j))) ? 0.04 : 0.005, x = (deep < 0.01 || !/wall|roof/.test(kind(i))) && pierce(i, j, b, deep) || (deep < 0.01 || !/wall|roof/.test(kind(j))) && pierce(j, i, a, deep); if (x) add("cross", [kind(i), kind(j)].sort().join(" x "), x);
  }
  // --- flicker
  const planes = new Map(); T.forEach((t, i) => { if (t.A < 0.004) return; const o = dot(t.g, t.a), k = t.g.map(v => Math.round(v * 60)).join() + "," + Math.round(o * 50); planes.has(k) ? planes.get(k).push(i) : planes.set(k, [i]); });
  const col = t => [0, 1, 2, 3].map(j => m.C[t.i * 12 + j]);
  for (const g of planes.values()) for (let p = 0; p < g.length; p++) for (let q = p + 1; q < g.length; q++) {
    const s = T[g[p]], t = T[g[q]]; if (s.k === t.k && kind(s.k) !== "wall") { if (col(s).join() === col(t).join()) continue; } if (Math.abs(dot(s.g, sub(t.a, s.a))) > 0.002 || dot(s.g, t.g) < 0.999 || col(s).join() === col(t).join()) continue;
    const e = Math.abs(s.g[1]) < 0.9 ? [s.g[2], 0, -s.g[0]] : [1, 0, 0], f = X(s.g, e), pt = w => [w.a, w.a.map((v, j) => v + w.u[j]), w.a.map((v, j) => v + w.v[j])].map(c => [dot(sub(c, s.a), e), dot(sub(c, s.a), f)]); let A = pt(s); const C = pt(t), sg = (C[1][0] - C[0][0]) * (C[2][1] - C[0][1]) - (C[1][1] - C[0][1]) * (C[2][0] - C[0][0]) > 0 ? 1 : -1;
    for (let k = 0; k < 3 && A.length; k++) { const a = C[k], b = C[(k + 1) % 3], F = c => sg * ((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])), R = []; A.forEach((c, i) => { const d = A[(i + 1) % A.length], x = F(c), y = F(d); if (x >= 0) R.push(c); if (x * y < 0) R.push([c[0] + (d[0] - c[0]) * x / (x - y), c[1] + (d[1] - c[1]) * x / (x - y)]); }); A = R; }
    let ar = 0; A.forEach((c, i) => { const d = A[(i + 1) % A.length]; ar += c[0] * d[1] - c[1] * d[0]; }); if (Math.abs(ar) / 2 > 0.004) add("flicker", [kind(s.k), kind(t.k)].sort().join(" on "), s.a);
  }
  // --- into a neighbour
  for (const t of T) { if (["wall", "shop wall", "roof", "inner wall", "coping", "pier", "soffit"].includes(kind(t.k))) continue; const p = t.a.map((v, j) => v + (t.u[j] + t.v[j]) / 3); for (const o of site.others) if (p[1] < o.top - 0.1 && B.inside([p[0], p[2]], o.ring)) { let d = 1e9; o.ring.forEach((a, i) => { const b = o.ring[(i + 1) % o.ring.length], x = b[0] - a[0], z = b[1] - a[1], k = Math.min(1, Math.max(0, ((p[0] - a[0]) * x + (p[2] - a[1]) * z) / (x * x + z * z || 1))); d = Math.min(d, Math.hypot(p[0] - a[0] - k * x, p[2] - a[1] - k * z)); }); if (d > 0.12) { add("inside", kind(t.k), p); break; } } }
  for (const s of m.slots) if (!(s.w > 0.25 && s.h > 0.15) || s.corner[1] < m.base - 6) add("wall", "place " + s.kind + " " + s.w + "x" + s.h, s.corner);
  return out;
}
if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const total = {}, t0 = Date.now(); let builds = 0, tris = 0, most = 0, broken = 0;
  D.buildings.forEach((b, i) => {
    if (only ? !b.id.startsWith(only) : i % of !== part) return;
    const site = S.site(b);
    for (let k = 0; k < times; k++) {
      const p = k ? randomSettings(b) : tuned[b.id]?.settings || B.guess(site); let m; builds++;
      try { m = B.build(site, p); } catch (e) { const w = "stop " + e.stack.split("\n").slice(0, 2).join(" "); (total[w] ||= [0, b.id, p])[0]++; continue; }
      tris += m.n / 3; most = Math.max(most, m.n / 3); const f = faults(m, site); if (f.length) { broken++; console.log("SAVE " + JSON.stringify([b.id, f[0].slice(0, 2).join(" "), m.settings])); }
      for (const [t, w, at] of f) (total[t + "  " + w] ||= [0, b.id.slice(0, 13) + " #" + k, at])[0]++;
    }
  });
  console.log(`${builds} buildings, ${broken} with a fault, ${Math.round(tris / builds)} triangles each, most ${most}, ${((Date.now() - t0) / 1000).toFixed(0)} s`);
  for (const [k, [n, id, at]] of Object.entries(total).sort((a, b) => b[1][0] - a[1][0]).slice(0, 40)) console.log(String(n).padStart(6), k, " e.g.", id, JSON.stringify(at).slice(0, only || k.startsWith("bad") || k.startsWith("stop") ? 200 : 60));
}
