/* Builds outlines with many settings and looks for faults. Nothing here uses the rules of builder.js: it only looks at the finished shapes.
     hole      a line of sight from outside that meets the back of a face first
     cross     an edge of one part goes through a face of another part, unless the two belong together (JOINED, or one hangs on the other)
     flicker   two faces of different colour in one plane, one over the other
     inside    a part that reaches into a neighbour
     bad       a face without size, a number that is none, a face that looks the wrong way
     wall      a marked place without width or height
     buried    a window, balcony or anything fixed to a wall with its middle below the ground in front of it
     step      a shop or door whose sill is below the pavement, too high above it, or over a drop of more than a metre; a door along which the pavement falls more than 0.55 m
     steps     a shopfront, door or awning nearer than 0.25 m to a step, or a name board less than 2.3 m over one
     level     a shop whose openings end at different heights though its floors are within 1.1 m, or with boards at two heights     (random shops of one to three openings)
     pavement  a wall of the shop floor that stands on a public pavement or road, by the metre
     blank     a stretch of wall in open air, 2.6 m wide and 6 m high or more, without any opening     (only with the settings the map gives)
     heavy     a shop floor with less than 79 % of the floor area above it, unless surveyed columns carry the rest     (the same)
     shared    two buildings with more than 0.5 m2 of faces in one place, looking the same way: they flicker in a whole street     (the same)
  make_page.py --test writes the outlines first: six blocks, flat and steep.
   node test.mjs [settings per outline, 4] [first building id]       the work is shared between processes; the first settings are what the map alone gives */
import { createRequire } from "module";
import { readFileSync } from "fs";
import { inflateSync } from "zlib";
import { fileURLToPath } from "url";
import { spawn } from "child_process";
import { cpus } from "os";
const require = createRequire(import.meta.url), B = require("./builder.js"), { sites } = require("./site.js"), { hang } = require("./hang.js"), stock = require("./sign_stock.json"), un = s => inflateSync(Buffer.from(s, "base64"));
const DIR = fileURLToPath(new URL("../../../captures/constructor/test/", import.meta.url)), BLOCKS = ["block_-7_-2", "block_-1_3", "block_1_3", "block_-10_-1", "block_-8_-2", "block_-6_-2"], PARTS = 3;
export function load(block) {
  const D = JSON.parse(readFileSync(DIR + block + ".json")), h = un(D.ground.h);
  return { D, S: sites(D, new Uint16Array(h.buffer.slice(h.byteOffset, h.byteOffset + h.length)), new Uint8Array(un(D.ground.c))) };
}
const J = (a, ...b) => b.map(x => [a, x].sort().join("+"));
// what is built into each other on purpose
const JOINED = new Set([...J("rib", "hood", "ledge", "coping", "roof", "canopy", "rain shelter"), ...J("pipe", "hood", "ledge"), ...J("balcony", "ledge"), ...J("roof house", "roof house"), ...J("hut", "hut"), ...J("sign", "sign"), ...J("sign steel", "sign", "sign steel", "wall", "shop wall", "pier", "panel"), ...J("inner wall", "roof"), ...J("rail", "balcony"), ...J("plant", "plant", "rack")]);
const tuned = require("./tuned.json");
let seed = 7; const rnd = () => { seed = Math.imul(seed ^ seed >>> 15, 2246822519) + 0x9e3779b9 | 0; let t = Math.imul(seed ^ seed >>> 13, 3266489917); return ((t ^ t >>> 16) >>> 0) / 4294967296; };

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
  for (const t of T) { if (["wall", "shop wall", "roof", "inner wall", "coping", "pier", "soffit"].includes(kind(t.k))) continue; const p = t.a.map((v, j) => v + (t.u[j] + t.v[j]) / 3); for (const o of site.others) if (p[1] < o.top - 0.1 && p[1] > o.foot && B.inside([p[0], p[2]], o.ring)) { let d = 1e9; o.ring.forEach((a, i) => { const b = o.ring[(i + 1) % o.ring.length], x = b[0] - a[0], z = b[1] - a[1], k = Math.min(1, Math.max(0, ((p[0] - a[0]) * x + (p[2] - a[1]) * z) / (x * x + z * z || 1))); d = Math.min(d, Math.hypot(p[0] - a[0] - k * x, p[2] - a[1] - k * z)); }); if (d > 0.12) { add("inside", kind(t.k), p); break; } } }
  for (const s of m.slots) if (!(s.w > 0.25 && s.h > 0.15)) add("wall", "place " + s.kind + " " + s.w + "x" + s.h, s.corner);
  if (site.stand == null) onGround(m, site, kind, of_, T, add);
  return out;
}
/** Shops of one to three openings side by side, as tools/city/windows/stores.py would deal them. */
function someShops(site, p) {
  delete site.shops; let q0 = 0; for (const c of site.id) q0 = q0 * 31 + c.charCodeAt(0) | 0; const rnd = () => (q0 = Math.imul(q0, 1103515245) + 12345 | 0, (q0 >>> 8 & 0xffff) / 65536), L = B.build(site, p).slots.filter(s => s.place != null), end = s => [s.corner[0] + s.right[0] * s.w, s.corner[2] + s.right[2] * s.w], out = [], left = new Set(L);
  for (const a of L) { if (!left.delete(a)) continue; const g = [a]; for (let n = Math.floor(rnd() * 3), q = a; n > 0; n--) { const e = end(q), b = [...left].find(b => Math.hypot(b.corner[0] - e[0], b.corner[2] - e[1]) < 0.95 && Math.abs(b.corner[1] - q.corner[1]) < (b.kind === q.kind ? 0.7 : 2)); if (!b) break; left.delete(b); g.push(b); q = b; } out.push(g); }
  site.shops = out.map(g => ({ places: g.map(s => s.place) }));
}
function levels(m, site, add) {
  const at = new Map(m.slots.filter(s => s.place != null).map(s => [s.place, s])), top = s => s.corner[1] + s.h;
  for (const q of site.shops || []) {
    const F = q.places.map(k => at.get(k)); if (F.some(s => !s)) { add("level", "a place is gone", null); continue; }
    const f = F.filter(s => s.kind === "shopfronts"), y = f.map(s => s.corner[1]), t = f.map(top), N = m.slots.filter(s => s.kind === "shop name" && s.over.some(k => q.places.includes(k)));
    if (f.length && Math.max(...y) - Math.min(...y) <= 1.1) { if (Math.max(...t) - Math.min(...t) > 0.002) add("level", "openings end at different heights", f[0].corner); if (N.length && Math.max(...N.map(s => s.corner[1])) - Math.min(...N.map(s => s.corner[1])) > 0.002) add("level", "boards at two heights", f[0].corner); }
    for (const s of f) if (s.h > 4.3) add("level", "opening over 4.3 m high", s.corner);
  }
}
/** Faults between the building and the ground it stands on. */
function onGround(m, site, kind, of_, T, add) {
  const ON_WALL = new Set(["window", "glass wall", "bay window", "balcony", "sash", "air conditioner", "rack", "washing", "rain shelter", "awning", "canopy", "hood", "shop", "door", "name", "street"]);
  m.parts.forEach((q, i) => {
    if (!ON_WALL.has(kind(i)) || !of_[i].length) return;
    const c = [0, 0, 0], n = [0, 0]; let A = 0;
    for (const k of of_[i]) { const t = T[k]; A += t.A; for (let j = 0; j < 3; j++) c[j] += (t.a[j] + (t.u[j] + t.v[j]) / 3) * t.A; n[0] += t.g[0] * t.A; n[1] += t.g[2] * t.A; }
    const l = Math.hypot(...n), p = c.map(v => v / A); if (l < 1e-6) return;
    if (Math.max(...[0.4, 0.8].map(d => site.ground(p[0] + n[0] / l * d, p[2] + n[1] / l * d))) > p[1]) add("buried", kind(i), p);
  });
  for (const s of m.slots) if (s.kind === "shopfronts" || s.kind === "doors") {
    const g = [0.03, 0.25, 0.5, 0.75, 0.97].map(k => site.ground(s.corner[0] + s.right[0] * s.w * k + s.normal[0] * 0.5, s.corner[2] + s.right[2] * s.w * k + s.normal[2] * 0.5)), up = s.corner[1] - Math.max(...g), low = s.corner[1] - Math.min(...g);
    if (up < -0.35) add("step", s.kind + " sunk", s.corner); else if (up > 0.45) add("step", s.kind + " too high", s.corner); else if (low > 1.05) add("step", s.kind + " over a drop", s.corner);
    if (s.kind === "doors" && up >= -0.35 && low - up > 0.55) add("step", "door on a slope", s.corner);
  }
  // rule 19: nothing of a shop or door comes nearer than 0.25 m to a step, along the wall. Looks at the finished places, with its own measure.
  for (const s of m.slots) if (["shopfronts", "doors", "awnings", "shop name"].includes(s.kind)) for (let k = -0.25; k <= s.w + 0.25; k += 0.05) {
    const out = s.kind === "awnings" ? 1.064 : s.kind === "shop name" ? 0.19 : -0.14, at = [0.1, 0.25, 0.4, 0.55, 0.7, 0.85, 1, 1.15].map(d => [s.corner[0] + s.right[0] * k + s.normal[0] * (d - out), s.corner[2] + s.right[2] * k + s.normal[2] * (d - out)]), i = at.findIndex(p => site.kind(...p) === 1), j = at.findIndex(p => site.flight(...p, [s.right[0], s.right[2]]));
    if (j >= 0 && (i < 0 || j < i) && !(s.kind === "shop name" && s.corner[1] - site.ground(...at[j]) > 2.3)) { add("steps", s.kind + " over a step", s.corner); break; }
  }
  if (site.keep.length || m.settings.cover === "stay") return;                                                  // a person looked: this wall does stand there
  let foot = 1e9; for (const t of T) if (kind(t.k) === "shop wall") foot = Math.min(foot, t.a[1], t.a[1] + t.u[1], t.a[1] + t.v[1]);
  for (const t of T) if (kind(t.k) === "shop wall") {
    const low = [t.a, t.a.map((v, j) => v + t.u[j]), t.a.map((v, j) => v + t.v[j])].filter(p => p[1] < foot + 0.01); if (low.length < 2) continue;
    const [a, b] = low, L = Math.hypot(b[0] - a[0], b[2] - a[2]), n = Math.max(1, Math.round(L / 0.5)); let on = 0, at;
    for (let k = 0; k < n; k++) { const q = (k + 0.5) / n, x = a[0] + (b[0] - a[0]) * q - t.g[0] * 0.6, z = a[2] + (b[2] - a[2]) * q - t.g[2] * 0.6; if (site.cover(x, z)) { on++; at = [x, foot, z]; } }
    for (let k = 1; k <= Math.floor(on * L / n); k++) add("pavement", "wall on it, metres", at);
  }
}
const OPEN = new Set(["window", "bay window", "glass wall", "balcony", "louvre", "shop", "name", "door", "street", "sash", "awning", "panel"]), Q = 0.25;
/** What makes a building look broken from the street even when every part is sound: blank columns of wall, and a small base under large floors. */
export function looks(m, site) {
  const out = [], P = m.P, N = m.N, n = m.n / 3, kind = i => B.KN[m.parts[m.I[i * 3]].k], planes = new Map(), solid = []; let low = 1e9;
  for (let i = 0; i < n; i++) {
    const g = [N[i * 12] / 127, N[i * 12 + 1] / 127, N[i * 12 + 2] / 127], w = kind(i); if (w !== "wall" && w !== "shop wall" || Math.abs(g[1]) > 0.1) continue;
    const k = Math.round(Math.atan2(g[2], g[0]) / 0.035) + ":" + Math.round((P[i * 9] * g[0] + P[i * 9 + 2] * g[2]) / 0.1); (planes.get(k) || planes.set(k, []).get(k)).push(i);
    if (w === "shop wall") { solid.push(i); for (let j = 0; j < 3; j++) low = Math.min(low, P[i * 9 + j * 3 + 1]); }
  }
  let A = 0; for (const i of solid) { const c = [0, 1, 2].filter(j => P[i * 9 + j * 3 + 1] < low + 0.001).map(j => [P[i * 9 + j * 3], P[i * 9 + j * 3 + 2]]); if (c.length === 2) { const d = [c[1][0] - c[0][0], c[1][1] - c[0][1]]; A += (d[0] * N[i * 12 + 2] - d[1] * N[i * 12] >= 0 ? 1 : -1) * (c[0][0] * c[1][1] - c[1][0] * c[0][1]) / 2; } }
  if (site.stand == null && m.settings.floors > 0 && Math.abs(A) < 0.79 * m.area && !m.parts.some(q => B.KN[q.k] === "column")) out.push(["heavy", "small base under the floors", [Math.round(Math.abs(A)), Math.round(m.area)]]);
  for (const L of planes.values()) {
    const g = [N[L[0] * 12] / 127, N[L[0] * 12 + 2] / 127], l = Math.hypot(...g), e = [g[0] / l, g[1] / l], r = [e[1], -e[0]], uy = i => [0, 1, 2].map(k => [P[i * 9 + k * 3] * r[0] + P[i * 9 + k * 3 + 2] * r[1], P[i * 9 + k * 3 + 1]]), off = P[L[0] * 9] * e[0] + P[L[0] * 9 + 2] * e[1], pts = L.flatMap(uy);
    const u0 = Math.min(...pts.map(p => p[0])), y0 = Math.min(...pts.map(p => p[1])), nx = Math.ceil((Math.max(...pts.map(p => p[0])) - u0) / Q), ny = Math.ceil((Math.max(...pts.map(p => p[1])) - y0) / Q); if (nx * Q < 2.6 || ny * Q < 6) continue;
    const C = new Uint8Array(nx * ny), paint = (i, v) => {
      const t = uy(i), D = (t[1][0] - t[0][0]) * (t[2][1] - t[0][1]) - (t[1][1] - t[0][1]) * (t[2][0] - t[0][0]); if (Math.abs(D) < 1e-9) return;
      const lo = j => Math.min(t[0][j], t[1][j], t[2][j]), hi = j => Math.max(t[0][j], t[1][j], t[2][j]);
      for (let x = Math.max(0, Math.floor((lo(0) - u0) / Q)); x <= Math.min(nx - 1, Math.floor((hi(0) - u0) / Q)); x++) for (let y = Math.max(0, Math.floor((lo(1) - y0) / Q)); y <= Math.min(ny - 1, Math.floor((hi(1) - y0) / Q)); y++) {
        const p = u0 + (x + 0.5) * Q, q = y0 + (y + 0.5) * Q, a = ((t[1][0] - p) * (t[2][1] - q) - (t[1][1] - q) * (t[2][0] - p)) / D, b = ((t[2][0] - p) * (t[0][1] - q) - (t[2][1] - q) * (t[0][0] - p)) / D; if (a >= -0.01 && b >= -0.01 && a + b <= 1.01) C[y * nx + x] = v;
      }
    };
    for (const i of L) paint(i, 1);
    const at = (x, d) => { const u = u0 + (x + 0.5) * Q; return [r[0] * u + e[0] * (off + d), r[1] * u + e[1] * (off + d)]; };
    for (let x = 0; x < nx; x++) {                                               // not in open air: below the ground, or less than 3 m before a neighbour or the building itself
      const under = Math.max(...[0.4, 1].map(d => site.ground(...at(x, d)))) + 0.3; let hid = -1e9; for (const d of [0.3, 1, 2, 3]) { const p = at(x, d); for (const o of site.others) if (o.top > hid && B.inside(p, o.ring)) hid = o.top; if (d < 2.5 && B.inside(p, m.ring)) hid = 1e9; }
      for (let y = 0; y < ny; y++) { const h = y0 + (y + 0.5) * Q; if (h < under || h < hid) C[y * nx + x] = 0; }
    }
    for (let i = 0; i < n; i++) if (OPEN.has(kind(i)) && (N[i * 12] * e[0] + N[i * 12 + 2] * e[1]) / 127 > 0.5) { const d = [0, 1, 2].reduce((a, k) => a + P[i * 9 + k * 3] * e[0] + P[i * 9 + k * 3 + 2] * e[1], 0) / 3 - off; if (d > -0.6 && d < 2) paint(i, 0); }
    const H = new Int32Array(nx); let best = 0, spot; for (let y = 0; y < ny; y++) { for (let x = 0; x < nx; x++) H[x] = C[y * nx + x] ? H[x] + 1 : 0; for (let x = 0; x < nx; x++) for (let z = x, h = 1e9; z < nx && (h = Math.min(h, H[z])) * Q >= 6; z++) if ((z - x + 1) * Q >= 2.6 && (z - x + 1) * h > best) { best = (z - x + 1) * h; const c = at((x + z) / 2, 0); spot = [c[0], y0 + (y - h / 2) * Q, c[1], (z - x + 1) * Q, h * Q]; } }
    if (best) out.push(["blank", "wall without an opening", spot.map(v => +v.toFixed(1))]);
  }
  return out;
}
/** Faces of two different buildings within 1 cm of each other, looking the same way: area by pair. */
function shared(M) {
  const planes = new Map(), pairs = new Map(), dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  M.forEach((m, i) => { for (let t = 0; t < m.n / 3; t++) {
    const p = [0, 1, 2].map(k => [m.P[t * 9 + k * 3], m.P[t * 9 + k * 3 + 1], m.P[t * 9 + k * 3 + 2]]), u = p[1].map((v, k) => v - p[0][k]), v = p[2].map((v, k) => v - p[0][k]), g = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]], l = Math.hypot(...g); if (l < 0.1) continue;
    const n = g.map(x => x / l), d = dot(n, p[0]), f = { i, p, n, d }, a = n.map(x => Math.round(x * 20)).join(), q = d / 0.1; for (const k of new Set([Math.round(q), Math.round(q + 0.1), Math.round(q - 0.1)])) { const key = a + ":" + k; planes.get(key)?.push(f) || planes.set(key, [f]); }
  } });
  const seen = new Set(); let no = 0;
  for (const L of planes.values()) for (let a = 0; a < L.length; a++) for (let b = a + 1; b < L.length; b++) {
    const A = L[a], C = L[b]; if (A.i === C.i) continue; const id = (A.no ??= no++) * 1e7 + (C.no ??= no++); if (seen.has(id)) continue; seen.add(id);
    const n = A.n, e = Math.abs(n[1]) < 0.9 ? [n[2], 0, -n[0]] : [0, -n[2], n[1]], el = Math.hypot(...e), x = e.map(v => v / el), y = [n[1] * x[2] - n[2] * x[1], n[2] * x[0] - n[0] * x[2], n[0] * x[1] - n[1] * x[0]], flat = f => f.p.map(p => [dot(p, x), dot(p, y)]);
    let Q = flat(A); const T = flat(C), s = (T[1][0] - T[0][0]) * (T[2][1] - T[0][1]) - (T[1][1] - T[0][1]) * (T[2][0] - T[0][0]) > 0 ? 1 : -1;
    for (let k = 0; k < 3 && Q.length; k++) { const p = T[k], q = T[(k + 1) % 3], F = c => s * ((q[0] - p[0]) * (c[1] - p[1]) - (q[1] - p[1]) * (c[0] - p[0])), R = []; Q.forEach((c, j) => { const d = Q[(j + 1) % Q.length], f = F(c), g = F(d); if (f >= 0) R.push(c); if (f * g < 0) R.push([c[0] + (d[0] - c[0]) * f / (f - g), c[1] + (d[1] - c[1]) * f / (f - g)]); }); Q = R; }
    if (!Q.length) continue; const area = Math.abs(Q.reduce((t, c, j) => { const d = Q[(j + 1) % Q.length]; return t + c[0] * d[1] - c[1] * d[0]; }, 0)) / 2; if (area < 0.01) continue;
    const c = [0, 1].map(k => Q.reduce((t, q) => t + q[k], 0) / Q.length), P = x.map((v, k) => v * c[0] + y[k] * c[1] + n[k] * A.d); if (Math.abs(dot(P, C.n) - C.d) > 0.01) continue;
    const k = Math.min(A.i, C.i) + "+" + Math.max(A.i, C.i), o = pairs.get(k) || pairs.set(k, { area: 0, at: P }).get(k); o.area += area;
  }
  return pairs;
}
const [, me, job, ...rest] = process.argv;
if (me === fileURLToPath(import.meta.url) && job === "part") {                    // one share of the work
  const [block, part, times, only] = rest, { D, S } = load(block), found = {}, sum = { builds: 0, tris: 0, most: 0, broken: 0, plain: 0, signs: 0 }; seed += 1000 * ((+part || 0) + PARTS * BLOCKS.indexOf(block));
  D.buildings.forEach((b, i) => {
    if (only ? !b.id.startsWith(only) : i % PARTS !== +part) return;
    const site = S.site(b);
    for (let k = 0; k < +times + (tuned[b.id] ? 1 : 0); k++) {                  // a building tuned by hand is built that way too
      const p = k === +times ? tuned[b.id].settings : k ? randomSettings(b) : B.guess(site); let m; sum.builds++;
      try { someShops(site, p); site.signs = () => ({ street: "test", side: 0, density: k % 2 ? 12 : 3 }); m = B.build(site, p); sum.signs += hang([m], { stock, seed: k + 1 }).plans.length; } catch (e) { const w = "stop " + e.stack.split("\n").slice(0, 2).join(" "); (found[w] ||= [0, b.id, p, 0])[0]++; sum.broken++; continue; }
      sum.tris += m.n / 3; sum.most = Math.max(sum.most, m.n / 3); const f = faults(m, site); levels(m, site, (t, w, at) => f.push([t, w, at])); if (!k) f.push(...looks(m, site)); if (f.length) { sum.broken++; if (!k) sum.plain++; }
      for (const [t, w, at] of f) { const q = found[t + "  " + w] ||= [0, b.id + " #" + k, at, 0]; q[0]++; if (!k) q[3]++; }
    }
  });
  if (part === "all") {                                                          // the whole block at once
    const M = D.buildings.map(b => { const s = S.site(b); return B.build(s, B.guess(s)); });
    for (const [k, o] of shared(M)) if (o.area > 0.5) { const q = found["shared  faces of two buildings in one place"] ||= [0, k.split("+").map(i => D.buildings[i].id).join(" "), [+o.area.toFixed(1), ...o.at.map(v => +v.toFixed(1))], 0]; q[0]++; q[3]++; sum.broken++; }
  }
  console.log(JSON.stringify({ block, sum, found }));
} else if (me === fileURLToPath(import.meta.url)) {
  const times = job || 4, only = rest[0], t0 = Date.now(), jobs = BLOCKS.flatMap(b => (only ? [0] : [...Array(PARTS).keys(), "all"]).map(p => [b, p])), all = {}, by = {}; let failed = 0;
  await Promise.all(Array.from({ length: Math.max(2, Math.min(jobs.length, cpus().length - 4)) }, async () => {
    for (let q; (q = jobs.shift());) await new Promise(done => {
      const c = spawn(process.execPath, [me, "part", q[0], q[1], times, ...(only ? [only] : [])], { stdio: ["ignore", "pipe", "inherit"] }); let text = ""; c.stdout.on("data", d => text += d);
      c.on("close", code => {
        if (code) { failed++; return done(); }
        const { block, sum, found } = JSON.parse(text), t = by[block] ||= { builds: 0, tris: 0, most: 0, broken: 0, plain: 0, signs: 0 }; for (const k in sum) t[k] = k === "most" ? Math.max(t[k], sum[k]) : t[k] + sum[k];
        for (const [k, v] of Object.entries(found)) { const a = all[k] ||= [0, v[1], v[2], 0]; a[0] += v[0]; a[3] += v[3]; } done();
      });
    });
  }));
  let broken = failed; for (const b of BLOCKS) if (by[b]?.builds) { const t = by[b]; broken += t.broken; console.log(`${b}: ${t.builds} buildings, ${t.broken} with a fault (${t.plain} of them with the settings the map gives), ${Math.round(t.tris / t.builds)} triangles each, most ${t.most}, ${t.signs} signs over the street`); }
  console.log(`${((Date.now() - t0) / 1000).toFixed(0)} s${failed ? `, ${failed} parts of the test stopped` : ""}      all   from the map alone`);
  for (const [k, [n, id, at, plain]] of Object.entries(all).sort((a, b) => b[1][0] - a[1][0]).slice(0, 40)) console.log(String(n).padStart(6), String(plain).padStart(6), k, " e.g.", id, JSON.stringify(at).slice(0, k.startsWith("stop") ? 200 : 60));
  process.exitCode = broken ? 1 : 0;
}
