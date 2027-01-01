/* The rules that turn a map outline and a list of settings into a building. See README.md for the references.
   Works in the browser (window.Builder) and in node (module.exports). World: x east, y up, z south, metres. */
(function (root) {
"use strict";
const { min, max, abs, hypot, round, floor, ceil, PI, sqrt, tan, acos, sin, cos } = Math;
const clamp = (v, a, b) => min(max(v, a), b);

// ------------------------------------------------------------------ settings
const FLAT = [["strip", "Window strip"], ["pair", "Two windows"], ["single", "One window"], ["bay", "Bay window"], ["balcony", "Balcony and door"], ["curtain", "Glass wall"]];
const MATS = [["paint", "Painted"], ["mosaic", "Small tiles"], ["tile", "Strip tiles"], ["stone", "Stone panels"], ["brick", "Brick"], ["concrete", "Concrete"], ["metal", "Metal panels"]];
const SCHEMA = [
  { g: "Shape", items: [
    { k: "floors", t: "Floors above the shops", a: 0, b: 50, s: 1 }, { k: "floorH", t: "Floor height", a: 2.6, b: 4.2, s: 0.05, u: "m" }, { k: "groundH", t: "Shop floor height", a: 2.8, b: 7, s: 0.1, u: "m" },
    { k: "podium", t: "Podium floors", a: 0, b: 6, s: 1 }, { k: "setback", t: "Tower set back", a: 0, b: 6, s: 0.25, u: "m", on: p => p.podium > 0 },
    { k: "cover", t: "Where the outline covers a pavement", o: [["auto", "Flats hang over it"], ["back", "Whole front moves back"], ["stay", "Leave it"]] },
    { k: "recess", t: "Shops set back under the flats", a: 0, b: 1.5, s: 0.1, u: "m" }, { k: "topFloors", t: "Smaller top floors", a: 0, b: 6, s: 1 }, { k: "topIn", t: "Top floors set back", a: 0.5, b: 4, s: 0.25, u: "m", on: p => p.topFloors > 0 },
    { k: "corner", t: "Street corners", o: [["sharp", "Sharp"], ["chamfer", "Cut off"], ["round", "Rounded"]] }, { k: "cornerR", t: "Corner size", a: 0.5, b: 5, s: 0.25, u: "m", on: p => p.corner !== "sharp" },
    { k: "tidy", t: "Tidy the outline", a: 0, b: 2.5, s: 0.1, u: "m" }] },
  { g: "Flats", items: [
    { k: "flat", t: "Flat style", o: FLAT }, { k: "second", t: "Every other flat", o: [["same", "The same"], ...FLAT, ["small", "Small window"]] }, { k: "sides", t: "Side and back walls", o: [["small", "Small windows"], ["same", "Like the front"], ["blank", "Bare"]] },
    { k: "flatW", t: "Flat width", a: 1.8, b: 9, s: 0.1, u: "m" }, { k: "pier", t: "Wall at the ends", a: 0.3, b: 2.5, s: 0.05, u: "m" },
    { k: "winW", t: "Window width", a: 0.25, b: 1, s: 0.01, pc: 1 }, { k: "winH", t: "Window height", a: 0.7, b: 2.9, s: 0.05, u: "m" }, { k: "sill", t: "Window above floor", a: 0.3, b: 1.5, s: 0.05, u: "m" },
    { k: "paneW", t: "Pane width", a: 0.4, b: 2, s: 0.05, u: "m" }, { k: "transom", t: "Top panes", c: 1 }, { k: "depth", t: "Bay or balcony depth", a: 0.4, b: 1.6, s: 0.05, u: "m", on: p => [p.flat, p.second].some(q => q === "bay" || q === "balcony") },
    { k: "rail", t: "Balcony railing", o: [["glass", "Glass"], ["bars", "Bars"], ["solid", "Solid"]], on: p => p.flat === "balcony" || p.second === "balcony" }] },
  { g: "Walls", items: [
    { k: "mat", t: "Material", o: MATS }, { k: "wall", t: "Wall", col: 1 }, { k: "accent", t: "Second colour", col: 1 }, { k: "trim", t: "Ledges and copings", col: 1 }, { k: "frame", t: "Window frames", col: 1 }, { k: "glass", t: "Glass", col: 1 },
    { k: "panel", t: "Under the windows", o: [["none", "Plain wall"], ["panel", "Coloured panel"], ["band", "Coloured band"]] },
    { k: "ribs", t: "Upright ribs", a: 0, b: 0.6, s: 0.05, u: "m" }, { k: "ledge", t: "Floor ledges", a: 0, b: 0.4, s: 0.02, u: "m" },
    { k: "hood", t: "Window hoods", o: [["none", "None"], ["each", "One per window"], ["line", "One long hood"]] }, { k: "hoodD", t: "Hood depth", a: 0.15, b: 0.8, s: 0.05, u: "m", on: p => p.hood !== "none" }] },
  { g: "Street", items: [
    { k: "front", t: "Street floor", o: [["auto", "Shops, a plain wall on a steep street"], ["shops", "Shops"], ["plain", "Plain wall"]] }, { k: "shopW", t: "Shop width", a: 2.4, b: 12, s: 0.1, u: "m" }, { k: "canopy", t: "Canopy over the shops", a: 0, b: 2.2, s: 0.1, u: "m" }, { k: "awnings", t: "Shop awnings", a: 0, b: 1, s: 0.05, pc: 1 }, { k: "split", t: "Shops that end at a sign", a: 0, b: 1, s: 0.05, pc: 1 },
    { k: "signBy", t: "Hanging signs", o: [["street", "As many as its street has"], ["own", "Own number"]] }, { k: "signs", t: "Signs on 10 m of front", a: 0, b: 12, s: 0.1, u: "", on: p => p.signBy === "own" },
    { k: "base", t: "Shop floor wall", col: 1 }, { k: "podFront", t: "Podium front", o: [["glass", "Glass bands"], ["louvre", "Louvres"], ["windows", "Windows"]], on: p => p.podium > 0 }] },
  { g: "Added by owners", items: [
    { k: "ac", t: "Air conditioners", a: 0, b: 1, s: 0.05, pc: 1 }, { k: "acType", t: "Kind", o: [["window", "In the window"], ["split", "On brackets"], ["mixed", "Both"]], on: p => p.ac > 0 },
    { k: "shelter", t: "Rain shelters", a: 0, b: 1, s: 0.05, pc: 1 }, { k: "racks", t: "Flower racks", a: 0, b: 1, s: 0.05, pc: 1 }, { k: "washing", t: "Washing", a: 0, b: 1, s: 0.05, pc: 1 }, { k: "open", t: "Open windows", a: 0, b: 1, s: 0.05, pc: 1 }, { k: "pipes", t: "Drain pipes", a: 0, b: 1, s: 0.05, pc: 1 }] },
  { g: "Roof", items: [
    { k: "parapet", t: "Roof wall", a: 0.3, b: 1.6, s: 0.1, u: "m" }, { k: "house", t: "Stair or lift house", a: 0, b: 12, s: 0.5, u: "m" }, { k: "tanks", t: "Water tanks", a: 0, b: 4, s: 1 }, { k: "huts", t: "Roof huts", a: 0, b: 4, s: 1 }, { k: "green", t: "Planting", c: 1 }] },
  { g: "Chance", items: [{ k: "seed", t: "Variation", a: 1, b: 99, s: 1 }] }];
const ITEMS = SCHEMA.flatMap(g => g.items);

const BASE = { floors: 5, floorH: 3, groundH: 4.6, podium: 0, setback: 3, cover: "auto", front: "auto", recess: 0, topFloors: 0, topIn: 1.5, corner: "sharp", cornerR: 2, tidy: 0.6, flat: "strip", second: "same", sides: "small", flatW: 4.4, pier: 0.4, winW: 0.96, winH: 1.5, sill: 0.95,
  paneW: 0.7, transom: true, depth: 0.6, rail: "bars", mat: "paint", wall: "#cfc6b4", accent: "#b9614f", trim: "#d9d5ca", frame: "#d8dbd9", glass: "#3f5660", panel: "none", ribs: 0, ledge: 0, hood: "none", hoodD: 0.4, shopW: 4.2, canopy: 0, awnings: 0.3, split: 0.3, signBy: "street", signs: 1,
  base: "#a59f94", podFront: "glass", ac: 0.4, acType: "mixed", shelter: 0.1, racks: 0.12, washing: 0.1, open: 0.12, pipes: 0.6, parapet: 1, house: 2.6, tanks: 1, huts: 0, green: false, seed: 1 };
const STYLES = {
  strip: { t: "Strip tenement", p: { flat: "strip", panel: "panel", wall: "#d8d2c4", accent: "#d08f80", ledge: 0.1, frame: "#dfe2df", awnings: 0.7 } },
  ribs: { t: "Ribbed tenement", p: { flat: "strip", panel: "panel", wall: "#a9a8a2", accent: "#8e2f39", ribs: 0.3, flatW: 3.2, trim: "#b5b4ae", canopy: 0.9 } },
  pair: { t: "Paired tenement", p: { flat: "pair", winW: 0.78, winH: 1.45, flatW: 5, wall: "#c39a8a", mat: "mosaic", accent: "#a87665", trim: "#cbb5a8", pipes: 0.9, ac: 0.55, awnings: 0.6 } },
  box: { t: "Box-front tenement", p: { flat: "strip", recess: 0.9, wall: "#e9e8e2", accent: "#4a63b0", panel: "panel", trim: "#efeee8", ledge: 0.06, washing: 0.25, huts: 1 } },
  corner: { t: "Corner house", p: { flat: "single", winW: 0.72, winH: 1.35, flatW: 4.6, wall: "#efeee9", trim: "#2f6f7b", accent: "#2f6f7b", hood: "each", hoodD: 0.35, corner: "chamfer", cornerR: 2.4, canopy: 0.9, sides: "same", ac: 0.25, racks: 0.05 } },
  round: { t: "Rounded corner house", p: { flat: "strip", corner: "round", cornerR: 3.5, wall: "#e7d9b8", accent: "#7fae9a", panel: "band", trim: "#f1e9d3", ledge: 0.16, canopy: 1.1, sides: "same", winW: 1, ac: 0.3 } },
  composite: { t: "Composite block", p: { flat: "strip", floors: 15, floorH: 2.9, wall: "#a98a7c", accent: "#8a5a48", trim: "#93513f", hood: "line", hoodD: 0.4, ac: 0.75, shelter: 0.2, racks: 0.2, house: 4, tanks: 2, flatW: 4.2, mat: "mosaic" } },
  estate: { t: "Banded slab block", p: { flat: "pair", floors: 22, floorH: 2.8, winW: 0.72, winH: 1.25, flatW: 6, wall: "#eceeed", accent: "#8f9fb4", panel: "band", podium: 1, setback: 2.5, podFront: "windows", ac: 0.5, sides: "same", house: 5, ledge: 0, frame: "#e6e9ea" } },
  bay: { t: "Bay-window tower", p: { flat: "bay", second: "small", floors: 26, floorH: 2.8, winW: 0.66, winH: 1.5, sill: 0.6, flatW: 3.4, depth: 0.5, transom: false, paneW: 1, wall: "#dcd6c8", mat: "mosaic", accent: "#cbbf9f", trim: "#e6e1d4", glass: "#1f7f6c", podium: 2, setback: 2, podFront: "windows", ac: 0.35, acType: "split", shelter: 0, racks: 0, washing: 0.05, open: 0.03, house: 7, sides: "small", awnings: 0.1, frame: "#e8ebe8" } },
  balcony: { t: "Balcony tower", p: { flat: "balcony", second: "single", floors: 32, floorH: 3.1, winW: 0.8, winH: 1.85, sill: 0.5, flatW: 3.8, depth: 1.3, rail: "glass", transom: false, paneW: 1.1, wall: "#ebe9e2", mat: "tile", accent: "#c9b594", panel: "panel", trim: "#f2f0ea", glass: "#33505a", podium: 3, setback: 3, podFront: "glass", ac: 0.08, acType: "split", shelter: 0, racks: 0, washing: 0, open: 0.02, pipes: 0, house: 8, tanks: 0, green: true, awnings: 0, split: 0.1, topFloors: 3, topIn: 1.5, frame: "#6f7577" } },
  dark: { t: "Dark tower", p: { flat: "strip", floors: 22, floorH: 3.2, winW: 0.98, winH: 2.1, sill: 0.5, flatW: 3.4, transom: false, paneW: 1, wall: "#3a3b40", mat: "metal", accent: "#2b2c31", trim: "#4a4b51", frame: "#1f2023", glass: "#4a6070", panel: "panel", ribs: 0.4, podium: 1, setback: 1, podFront: "louvre", ac: 0, shelter: 0, racks: 0, washing: 0, open: 0, pipes: 0, house: 5, tanks: 0, awnings: 0, split: 0.1, base: "#3f4045" } },
  office: { t: "Glass office", p: { flat: "curtain", floors: 14, floorH: 3.6, winW: 1, flatW: 4.5, paneW: 1.4, transom: false, wall: "#b9bfc2", mat: "stone", accent: "#50717d", trim: "#c8cccd", frame: "#aeb6ba", glass: "#4b7688", ac: 0, shelter: 0, racks: 0, washing: 0, open: 0, pipes: 0, house: 5, tanks: 0, awnings: 0, split: 0.1, sides: "same", groundH: 5.2, canopy: 1 } } };
const PALETTES = [["#d8d2c4", "#d08f80", "#e4dfd2"], ["#e8e4da", "#5f9a7c", "#f0ede4"], ["#b8cbd6", "#5b87ad", "#e2e8ea"], ["#e6cf9d", "#b9744f", "#efe3c6"], ["#c39a8a", "#8e4c42", "#d9c3b6"], ["#efeee9", "#2f6f7b", "#d3d6d2"], ["#cfd3c0", "#7d8f62", "#e3e5d8"],
  ["#d9b6a6", "#a8564b", "#ead7cc"], ["#c9c4d6", "#7a6a9b", "#e2dfe8"], ["#f0e3c0", "#3d8c86", "#f5ecd4"], ["#b9b4a8", "#8b2f38", "#cfcbc0"], ["#e9e8e2", "#4a63b0", "#efeee8"]];

/** Settings kept inside their limits, unknown ones dropped. */
function settle(p) {
  const out = { ...BASE };
  for (const q of ITEMS) {
    const v = p && p[q.k];
    if (v == null) continue;
    if (q.o) { if (q.o.some(x => x[0] === v)) out[q.k] = v; }
    else if (q.col) { if (/^#[0-9a-f]{6}$/i.test(v)) out[q.k] = v.toLowerCase(); }
    else if (q.c) out[q.k] = !!v;
    else if (isFinite(+v)) out[q.k] = +clamp(round(+v / q.s) * q.s, q.a, q.b).toFixed(4);
  }
  return out;
}
const styled = (name, more) => settle({ ...BASE, ...STYLES[name].p, ...more });

function hash(...a) {
  let h = 2166136261;
  for (const c of a.join("|")) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  h ^= h >>> 15; h = Math.imul(h, 2246822507); h ^= h >>> 13; h = Math.imul(h, 3266489909); h ^= h >>> 16;
  return (h >>> 0) / 4294967296;
}

/** What the map alone says: outline, height, how many sides are on a street. */
function guess(site) {
  const A = abs(area(site.ring)), H = realHeight(site), r = t => hash(site.id, t), corner = streetCorners(site) > 0;
  const pick = l => l[floor(r("style") * l.length)];
  let s;
  if (H < 9) s = "strip";
  else if (H < 34) s = A > 380 ? pick(["office", "corner"]) : corner ? pick(["corner", "round", "strip"]) : pick(["strip", "strip", "ribs", "pair", "pair", "box"]);
  else if (r("style") > 0.95) s = "dark";                                         // black towers are rare, and two side by side look like a mistake
  else if (H < 62) s = A > 500 ? "estate" : r("style") > 0.5 && r("style") < 0.75 ? "ribs" : "composite";
  else s = r("style") < 0.45 ? "bay" : "balcony";
  const p = { ...BASE, ...STYLES[s].p, seed: 1 + floor(r("seed") * 98) };
  if (["strip", "pair", "box", "ribs", "round"].includes(s)) { const c = PALETTES[floor(r("colour") * PALETTES.length)]; p.wall = c[0]; p.accent = c[1]; p.trim = c[2]; if (s === "ribs") { p.wall = "#a9a8a2"; p.trim = "#b5b4ae"; } }
  if (s === "composite") { const c = [["#a98a7c", "#93513f"], ["#d9b77c", "#b06a3c"], ["#9fb3a4", "#4d7a63"], ["#c9b9a4", "#8a5a48"]][floor(r("colour") * 4)]; p.wall = c[0]; p.trim = c[1]; }
  if (H < 9) { p.house = 0; p.tanks = 0; p.podium = 0; }
  if (A < 45) { p.shopW = 3; p.house = min(p.house, 2.5); }
  const c = site.ring.reduce((a, q) => [a[0] + q[0] / site.ring.length, a[1] + q[1] / site.ring.length], [0, 0]);
  if (site.stand != null || (site.others || []).some(o => o.top < (site.base || 0) + site.height - 6 && inside(c, o.ring))) p.podium = 0;                // the map already has a podium under it
  p.style = s;
  if (site.stand != null) { p.groundH = 2.8; p.tidy = 1.2; fitHeight(p, H + 2.5); } else fitHeight(p, H);
  return { ...settle(p), style: s };
}
/** As many floors as fit the measured height, roof house included. */
function fitHeight(p, H) {
  if (H < p.groundH + 3.4) { p.parapet = H < 5 ? 0.4 : 0.8; p.groundH = clamp(H - p.parapet, 2.8, 7); p.floors = 0; p.podium = 0; p.house = 0; p.tanks = 0; p.recess = 0; p.topFloors = 0; return p; }
  const rest = H - p.groundH - (p.house || p.parapet) - p.podium * 4;
  if (rest < 6 && p.podium) { p.podium = 0; return fitHeight(p, H); }
  p.floors = clamp(round(rest / p.floorH), 1, 50);
  p.topFloors = min(p.topFloors, max(0, p.floors - 2));
  return p;
}

// ------------------------------------------------------------------ flat geometry: points are [x, z]; an outline runs left to right as seen from outside
const area = r => { let s = 0; for (let i = 0; i < r.length; i++) { const [a, b] = r[i], [c, d] = r[(i + 1) % r.length]; s += a * d - c * b; } return s / 2; };
const outward = r => area(r) > 0 ? r.slice().reverse() : r.slice();
function cross(p, q, a, b) {                                                    // do two pieces of line cross?
  const d = (o, u, v) => (u[0] - o[0]) * (v[1] - o[1]) - (u[1] - o[1]) * (v[0] - o[0]);
  const s = d(p, q, a), t = d(p, q, b), u = d(a, b, p), v = d(a, b, q);
  return s * t < -1e-12 && u * v < -1e-12;
}
function inside(p, r) {
  let c = false;
  for (let i = 0, j = r.length - 1; i < r.length; j = i++) if ((r[i][1] > p[1]) !== (r[j][1] > p[1]) && p[0] < (r[j][0] - r[i][0]) * (p[1] - r[i][1]) / (r[j][1] - r[i][1]) + r[i][0]) c = !c;
  return c;
}
const segDist = (p, a, b) => { const x = b[0] - a[0], z = b[1] - a[1], t = clamp(((p[0] - a[0]) * x + (p[1] - a[1]) * z) / (x * x + z * z || 1), 0, 1); return hypot(p[0] - a[0] - t * x, p[1] - a[1] - t * z); };
const ringDist = (p, r) => { let d = 1e9; for (let i = 0; i < r.length; i++) d = min(d, segDist(p, r[i], r[(i + 1) % r.length])); return d; };
function simple(r) {
  const n = r.length;
  for (let i = 0; i < n; i++) for (let j = i + 2; j < n; j++) if (!(i === 0 && j === n - 1) && cross(r[i], r[(i + 1) % n], r[j], r[(j + 1) % n])) return false;
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) if (j !== i && (j + 1) % n !== i && segDist(r[i], r[j], r[(j + 1) % n]) < 0.05) return false;      // nor may it touch itself
  return n > 2;
}
function hull(r) {
  const p = r.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1]), C = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const half = q => { const h = []; for (const c of q) { while (h.length > 1 && C(h[h.length - 2], h[h.length - 1], c) <= 0) h.pop(); h.push(c); } h.pop(); return h; };
  return outward([...half(p), ...half(p.slice().reverse())]);
}
/** Steps smaller than tol go; what is left is still a clean outline, or the outline stays as it was. */
function tidy(ring, tol) {
  let r = outward(ring).filter((p, i, a) => hypot(p[0] - a[(i + 1) % a.length][0], p[1] - a[(i + 1) % a.length][1]) > 0.05);
  const A = abs(area(r)), least = 0.02 + tol; let whole = simple(r);            // a survey outline can cross itself: small loops go first
  for (let guard = 0; guard < 400 && r.length > 4; guard++) {
    let best = null;
    for (let i = 0; i < r.length; i++) {
      const a = r[(i + r.length - 1) % r.length], b = r[i], c = r[(i + 1) % r.length], h = segDist(b, a, c);
      if ((h < least || !whole) && (!best || h < best[1])) best = [i, h];
      const x = a[0] - b[0], z = a[1] - b[1], X = c[0] - b[0], Z = c[1] - b[1], cos = (x * X + z * Z) / (hypot(x, z) * hypot(X, Z) || 1);
      if (tol > 0 && cos > 0.985 && (!best || best[1] >= 0)) best = [i, -1];      // a spike, thinner than 10 degrees: no room fits in it, and no window either
    }
    if (!best) break;
    const q = r.filter((_, i) => i !== best[0]);
    if (whole && !simple(q) || abs(abs(area(q)) - A) > 0.15 * A) break;
    r = q; whole = simple(r);
  }
  return whole ? r : hull(r);
}
/** The outline moved inwards by d[i] at wall i; null when it would fold. */
function inset(r, d) {
  const n = r.length, dir = r.map((p, i) => { const q = r[(i + 1) % n], l = hypot(q[0] - p[0], q[1] - p[1]) || 1; return [(q[0] - p[0]) / l, (q[1] - p[1]) / l]; }), D = i => typeof d === "number" ? d : d[i];
  const out = r.map((p, i) => {
    const h = (i + n - 1) % n, a = dir[h], b = dir[i], na = [a[1], -a[0]], nb = [b[1], -b[0]], k = a[0] * b[1] - a[1] * b[0];      // inward normals
    if (abs(k) < 0.03) { const m = max(D(h), D(i)); return [p[0] + nb[0] * m, p[1] + nb[1] * m]; }
    const x = p[0] + na[0] * D(h), z = p[1] + na[1] * D(h), X = p[0] + nb[0] * D(i), Z = p[1] + nb[1] * D(i), t = ((X - x) * b[1] - (Z - z) * b[0]) / k;
    return [x + a[0] * t, z + a[1] * t];
  });
  for (let i = 0; i < n; i++) { const p = out[i], q = out[(i + 1) % n]; if ((q[0] - p[0]) * dir[i][0] + (q[1] - p[1]) * dir[i][1] < 0.12) return null; }
  return simple(out) && area(out) < 0 ? out : null;
}
function insetSafe(r, d, least = 0) {
  for (const k of [1, 0.8, 0.6, 0.4, 0.2]) {
    if (typeof d === "number" && d * k < 0.5) break;                            // too narrow for a roof wall and its coping
    const q = inset(r, typeof d === "number" ? d * k : d.map(v => v * k)); if (q && abs(area(q)) >= least) return [q, k]; }
  return [r, 0];
}
/** Does outline q stay inside outline r? */
function within(q, r) {
  const near = p => r.some((a, i) => { const b = r[(i + 1) % r.length], x = b[0] - a[0], z = b[1] - a[1], t = clamp(((p[0] - a[0]) * x + (p[1] - a[1]) * z) / (x * x + z * z || 1), 0, 1); return hypot(a[0] + x * t - p[0], a[1] + z * t - p[1]) < 0.03; });
  return q.every((a, i) => { const b = q[(i + 1) % q.length], n = max(2, ceil(hypot(b[0] - a[0], b[1] - a[1]) / 0.5)); for (let k = 0; k < n; k++) { const p = [a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n]; if (!inside(p, r) && !near(p)) return false; } return true; });
}
/** Walls moved in by a distance each. A short wall that gets lost on the way (a pier, a nib) is dropped and its neighbours meet. Gives the new outline and which old wall each new one was. */
function offset(r, d) {
  const n = r.length;
  let W = r.map((p, i) => { const q = r[(i + 1) % n], l = hypot(q[0] - p[0], q[1] - p[1]) || 1, u = [(q[0] - p[0]) / l, (q[1] - p[1]) / l], m = [u[1], -u[0]]; return { i, u, m, p: [p[0] + m[0] * d[i], p[1] + m[1] * d[i]], q: [q[0] + m[0] * d[i], q[1] + m[1] * d[i]] }; });
  for (let guard = 0; guard < 2 * n && W.length > 2; guard++) {
    const k = W.length; let lost = -1, worst = 0.12;
    const V = W.map((b, j) => {
      const a = W[(j + k - 1) % k], c = a.u[0] * b.u[1] - a.u[1] * b.u[0];
      if (abs(c) < 0.03) {                                                      // one straight run: the deeper of the two walls takes over
        const deep = (b.p[0] - a.q[0]) * a.m[0] + (b.p[1] - a.q[1]) * a.m[1];
        if (a.u[0] * b.u[0] + a.u[1] * b.u[1] < 0 || abs(deep) > 0.02) { lost = deep > 0 ? (j + k - 1) % k : j; worst = -1e9; }
        return b.p;
      }
      const t = ((b.p[0] - a.p[0]) * b.u[1] - (b.p[1] - a.p[1]) * b.u[0]) / c; return [a.p[0] + a.u[0] * t, a.p[1] + a.u[1] * t];
    });
    if (lost < 0) W.forEach((w, j) => { const q = V[(j + 1) % k], l = (q[0] - V[j][0]) * w.u[0] + (q[1] - V[j][1]) * w.u[1]; if (l < worst) { worst = l; lost = j; } });
    if (lost < 0) return simple(V) && area(V) < 0 && within(V, r) ? { ring: V, from: W.map(w => w.i) } : null;
    W.splice(lost, 1);
  }
  return null;
}
/** Metres of wall with less than 1.6 m of building behind them. */
function fins(r) {
  let sum = 0;
  for (const e of edgesOf(r)) { if (e.L < 0.8) continue; for (const k of [0.2, 0.5, 0.8]) { const p = [e.a[0] + e.r[0] * e.L * k, e.a[1] + e.r[1] * e.L * k]; if (![0.05, 0.6, 1.1, 1.6].every(d => inside([p[0] - e.n[0] * d, p[1] - e.n[1] * d], r))) sum += round(e.L * 10) / 30; } }
  return sum + 0.4;
}
/** The same, and a wall that cannot go all the way does not hold back the others. The last value is the share of its way the worst wall went. */
function offsetEach(r, d, least = 0) {
  const thin = fins(r), ok = q => q && abs(area(q.ring)) >= least && fins(q.ring) <= thin, all = offset(r, d); if (ok(all)) return [all, 1];
  const got = d.map(() => 0); let best = { ring: r, from: r.map((_, i) => i) }, worst = 1;
  for (const i of d.map((_, i) => i).filter(i => d[i] > 0).sort((a, b) => d[a] - d[b] || a - b)) {
    for (let k = 1; k > 0.1; k -= 0.15) { const q = offset(r, got.map((v, j) => j === i ? d[i] * k : v)); if (ok(q)) { got[i] = d[i] * k; best = q; break; } }
    worst = min(worst, got[i] / d[i]);
  }
  return [best, worst];
}
function triangles(r) {                                                         // ear clipping
  const idx = r.map((_, i) => i), out = [], C = (a, b, c) => (r[b][0] - r[a][0]) * (r[c][1] - r[a][1]) - (r[b][1] - r[a][1]) * (r[c][0] - r[a][0]);
  for (let guard = 0; idx.length > 3 && guard < 5000; guard++) {
    let best = -1, bestQ = -1;
    for (let i = 0; i < idx.length; i++) {
      const a = idx[(i + idx.length - 1) % idx.length], b = idx[i], c = idx[(i + 1) % idx.length], k = C(a, b, c);
      if (k >= -1e-9) { if (abs(k) < 1e-7) { best = i; bestQ = 9; break; } continue; }
      if (idx.some(q => q !== a && q !== b && q !== c && C(a, b, q) < 1e-9 && C(b, c, q) < 1e-9 && C(c, a, q) < 1e-9)) continue;
      const q = -k / (hypot(r[a][0] - r[c][0], r[a][1] - r[c][1]) ** 2 + 1e-6);
      if (q > bestQ) { best = i; bestQ = q; }
    }
    if (best < 0) break;
    if (bestQ !== 9) out.push([idx[(best + idx.length - 1) % idx.length], idx[best], idx[(best + 1) % idx.length]]);
    idx.splice(best, 1);
  }
  if (idx.length === 3) out.push(idx);
  return out;
}

// ------------------------------------------------------------------ parts and mesh
const KINDS = {
  wall: ["Wall", "外牆", "The solid part of a front, from floor to floor."], "shop wall": ["Shop floor wall", "地舖牆身", "Wall of the storey at the pavement."], "inner wall": ["Roof wall", "天台圍牆", "Low wall round a roof, so nobody falls."],
  roof: ["Roof", "天台", "The flat top of the building or podium."], soffit: ["Underside", "底面", "Underside of floors that stand out over the pavement."], coping: ["Coping", "壓頂", "The cap on a roof wall. Keeps rain out of it."],
  window: ["Window", "窗", "An opening with panes in a frame, set back in the wall."], sill: ["Window sill", "窗台", "Sheds rain below a window."], sash: ["Open window", "打開的窗", "A pane that somebody has opened."], "bay window": ["Bay window", "窗台凸窗", "A window box that stands out from the wall."],
  balcony: ["Balcony", "露台", "A floor slab with a railing and a door."], "glass wall": ["Glass wall", "玻璃幕牆", "Glass from floor to floor in a metal grid."], panel: ["Panel under a window", "窗下牆板", "The painted or tiled field below a window."],
  rib: ["Upright rib", "直柱", "A shallow upright between two rows of windows."], ledge: ["Floor ledge", "簷線", "A thin line of concrete at a floor."], hood: ["Window hood", "窗簷", "A thin slab over a window against rain and sun."], canopy: ["Canopy", "簷篷", "A slab over the pavement, above the shops."],
  "rain shelter": ["Rain shelter", "雨篷", "A corrugated sheet on brackets over a window."], "air conditioner": ["Air conditioner", "冷氣機", "A window unit, or a condenser on triangular brackets."], rack: ["Flower rack", "花架", "A steel cage under a window for plants."], plant: ["Plants", "植物", "Pots in a rack, or planting along an edge."],
  washing: ["Washing", "晾衫", "Clothes on a pole below a window."], pipe: ["Drain pipe", "渠管", "Takes rain and waste water down the wall."], louvre: ["Louvres", "百葉", "Slats in front of plant rooms and car parks."],
  shop: ["Place for a shop", "店面位置", "Marked place. A shop front from the game goes here."], name: ["Place for a shop name", "招牌位置", "Marked place on its board. A name from the game goes here."], door: ["Place for a stair door", "樓梯門位置", "Marked place for the door to the flats."],
  sign: ["Hanging sign", "懸臂招牌", "A neon sign or lightbox over the street, fixed to the pier between two shops."], "sign steel": ["Sign steel", "招牌鐵架", "Arms, posts and stays that carry a sign."], awning: ["Place for a shop awning", "帆布篷位置", "Marked place for the cloth over a shop."], column: ["Column", "柱", "Holds up the floors over the pavement. Only where the survey shows one."], pier: ["Shop pier", "舖間柱", "The strip of wall between two shops."],
  "roof house": ["Stair or lift house", "梯屋", "Covers the stairs or the lift machines."], tank: ["Water tank", "水缸", "Holds water for the flats below."], hut: ["Roof hut", "天台屋", "A light hut with a sheet roof."], rail: ["Railing", "欄杆", "Bars or glass at an edge."],
  street: ["Place for a street window", "街窗位置", "Marked place beside a flight of steps, where no shop can stand. A comic window from the game goes here."] };
const KN = Object.keys(KINDS), KI = Object.fromEntries(KN.map((k, i) => [k, i]));
const M = { paint: 0, mosaic: 1, tile: 2, stone: 3, brick: 4, concrete: 5, metal: 6, glass: 7, bar: 8, louvre: 9, sheet: 10, leaf: 11, cloth: 12, mark: 13, roof: 14, rail: 15 };
const MARK = { shop: ["#1c86e0", 0, "shopfronts"], name: ["#f08a1d", 1, "shop name"], sign: ["#e667ad", 2, "signs"], door: ["#56a832", 3, "doors"], awning: ["#1aa391", 4, "awnings"], street: ["#efc02e", 5, "street windows"] };
const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
const tint = (c, k) => c.map(v => clamp(round(v * k), 0, 255));

class Mesh {
  constructor() { this.n = 0; this.cap = 0; this.grow(6000); this.parts = []; this.slots = []; this.part = -1; }
  grow(cap) {
    const g = (T, w, old) => { const a = new T(cap * w); if (old) a.set(old.subarray(0, this.n * w)); return a; };
    this.P = g(Float32Array, 3, this.P); this.N = g(Int8Array, 4, this.N); this.C = g(Uint8Array, 4, this.C); this.T = g(Float32Array, 2, this.T); this.I = g(Float32Array, 1, this.I); this.cap = cap;
  }
  begin(kind, floor = 0, more) { this.parts.push({ k: KI[kind], f: floor, ...more }); return this.part = this.parts.length - 1; }
  vert(p, n, c, m, u, v) {
    if (this.n === this.cap) this.grow(this.cap * 2);
    const i = this.n++;
    this.P[i * 3] = p[0]; this.P[i * 3 + 1] = p[1]; this.P[i * 3 + 2] = p[2]; this.N[i * 4] = n[0] * 127; this.N[i * 4 + 1] = n[1] * 127; this.N[i * 4 + 2] = n[2] * 127;
    this.C[i * 4] = c[0]; this.C[i * 4 + 1] = c[1]; this.C[i * 4 + 2] = c[2]; this.C[i * 4 + 3] = m; this.T[i * 2] = u; this.T[i * 2 + 1] = v; this.I[i] = this.part;
  }
  /** a, b, c, d run round the face against the clock, as one looks at it. n: one normal, or one for each corner. */
  quad(a, b, c, d, n, col, mat, uv) {
    const N = Array.isArray(n[0]) ? n : [n, n, n, n], t = uv || [[0, 0], [hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]), 0], [hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]), hypot(d[0] - a[0], d[1] - a[1], d[2] - a[2])], [0, hypot(d[0] - a[0], d[1] - a[1], d[2] - a[2])]];
    const V = [a, b, c, d];
    for (const i of [0, 1, 2, 0, 2, 3]) this.vert(V[i], N[i], col, mat, t[i][0], t[i][1]);
  }
  tri(a, b, c, col, mat) {
    const u = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], v = [c[0] - a[0], c[1] - a[1], c[2] - a[2]], n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]], l = hypot(...n) || 1, m = n.map(x => x / l);
    this.vert(a, m, col, mat, 0, 0); this.vert(b, m, col, mat, 1, 0); this.vert(c, m, col, mat, 1, 1);
  }
  flat(ring, y, up, col, mat) {
    for (const [a, b, c] of triangles(ring)) {
      const v = (up ? [a, b, c] : [a, c, b]).map(i => [ring[i][0], y, ring[i][1]]);
      const s = (v[1][2] - v[0][2]) * (v[2][0] - v[0][0]) - (v[1][0] - v[0][0]) * (v[2][2] - v[0][2]);
      const w = (s > 0) === up ? v : [v[0], v[2], v[1]];
      for (const p of w) this.vert(p, [0, up ? 1 : -1, 0], col, mat, p[0], p[2]);
    }
  }
  /** A box between two points of its axis, w wide and h high across it. */
  beam(a, b, w, col, mat = M.bar, h = w) {
    const d = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], l = hypot(...d);
    if (l < 1e-3) return;
    const e = d.map(v => v / l), up = abs(e[1]) > 0.99 ? [1, 0, 0] : [0, 1, 0];
    let s = [e[1] * up[2] - e[2] * up[1], e[2] * up[0] - e[0] * up[2], e[0] * up[1] - e[1] * up[0]]; const k = hypot(...s); s = s.map(v => v / k);
    const t = [s[1] * e[2] - s[2] * e[1], s[2] * e[0] - s[0] * e[2], s[0] * e[1] - s[1] * e[0]], at = (p, x, y) => p.map((v, i) => v + s[i] * x * w / 2 + t[i] * y * h / 2), neg = v => v.map(q => -q);
    this.quad(at(a, 1, -1), at(b, 1, -1), at(b, 1, 1), at(a, 1, 1), s, col, mat); this.quad(at(b, -1, -1), at(a, -1, -1), at(a, -1, 1), at(b, -1, 1), neg(s), col, mat);
    this.quad(at(a, 1, 1), at(b, 1, 1), at(b, -1, 1), at(a, -1, 1), t, col, mat); this.quad(at(a, -1, -1), at(b, -1, -1), at(b, 1, -1), at(a, 1, -1), neg(t), col, mat);
    this.quad(at(b, 1, -1), at(b, -1, -1), at(b, -1, 1), at(b, 1, 1), e, col, mat); this.quad(at(a, -1, -1), at(a, 1, -1), at(a, 1, 1), at(a, -1, 1), neg(e), col, mat);
  }
  /** An upright box on a rectangle given by its four corners. */
  block(q, y0, y1, col, mat, topCol, noTop) {
    q = outward(q);
    for (let i = 0; i < q.length; i++) {
      const a = q[i], b = q[(i + 1) % q.length], l = hypot(b[0] - a[0], b[1] - a[1]), n = [-(b[1] - a[1]) / l, 0, (b[0] - a[0]) / l];
      this.quad([a[0], y0, a[1]], [b[0], y0, b[1]], [b[0], y1, b[1]], [a[0], y1, a[1]], n, col, mat, [[0, y0], [l, y0], [l, y1], [0, y1]]);
    }
    if (!noTop) this.flat(q, y1, true, topCol || col, mat === M.glass ? M.glass : M.paint);
  }
}

// ------------------------------------------------------------------ the building
function edgesOf(ring) {
  return ring.map((a, i) => {
    const b = ring[(i + 1) % ring.length], L = hypot(b[0] - a[0], b[1] - a[1]), r = [(b[0] - a[0]) / L, (b[1] - a[1]) / L];
    return { a, b, L, r, n: [-r[1], r[0]] };
  });
}
/** How far one can look straight out of a wall: the hits of rays from it, with the height of what they hit. */
function looks(e, ring, others, step = 0.4) {
  const n = max(2, ceil(e.L / step)), out = [];
  for (let i = 0; i <= n; i++) {
    const u = clamp(e.L * i / n, 0.06, e.L - 0.06), p = [e.a[0] + e.r[0] * u, e.a[1] + e.r[1] * u], hits = [];
    const cast = (r, top, foot = -1e9) => {
      let best = 99, near = false;
      for (let j = 0; j < r.length; j++) {
        const a = r[j], b = r[(j + 1) % r.length], x = b[0] - a[0], z = b[1] - a[1], k = e.n[0] * z - e.n[1] * x;
        if (abs(k) < 1e-9) continue;
        const t = ((a[0] - p[0]) * z - (a[1] - p[1]) * x) / k, s = ((a[0] - p[0]) * e.n[1] - (a[1] - p[1]) * e.n[0]) / k;
        if (t > (top === Infinity ? 0.03 : 0.06) && t < 30 && s >= 0 && s <= 1) { best = min(best, t); near = true; }      // a neighbour flush with this wall is beside it, not in front of it
      }
      if (near && best < 30) hits.push([best, top, foot]);
    };
    cast(ring, Infinity);
    for (const o of others) if (inside([p[0] + e.n[0] * 0.06, p[1] + e.n[1] * 0.06], o.ring)) hits.push([0, o.top, o.foot ?? -1e9]); else {
      if (inside([p[0] - e.n[0] * 0.1, p[1] - e.n[1] * 0.1], o.ring)) hits.push([0, o.top, o.from ?? o.foot ?? -1e9]);      // it overlaps this building and ends at this wall: up to its top, its wall is the one to be seen
      cast(o.ring, o.top, o.foot);
    }
    let behind = 30;
    for (let j = 0; j < ring.length; j++) {
      const a = ring[j], b = ring[(j + 1) % ring.length], x = b[0] - a[0], z = b[1] - a[1], k = -e.n[0] * z + e.n[1] * x; if (abs(k) < 1e-9) continue;
      const t = ((a[0] - p[0]) * z - (a[1] - p[1]) * x) / k, v = (-(a[0] - p[0]) * e.n[1] + (a[1] - p[1]) * e.n[0]) / k;
      if (t > 0.01 && t < behind && v >= 0 && v <= 1) behind = t;
    }
    out.push({ u, hits, behind });
  }
  return out;
}
const thick = (e, u0, u1) => e.looks.every(s => s.u < u0 - 0.05 || s.u > u1 + 0.05 || s.behind > 0.3);
const room = (e, u0, u1, y) => { let d = 30; if (!thick(e, u0, u1)) return 0; for (const s of e.looks) if (s.u > u0 - 0.25 && s.u < u1 + 0.25) for (const [t, top, foot] of s.hits) if (top > y + 0.15 && foot < y + 3) d = min(d, t); return d; };

/** The longest stretch between u0 and u1 with d metres of air in front of it at height y, or null. A blocked end does not cost the whole flat its windows. */
function open_(g, u0, u1, y, d, least = 0.8) {
  if (g.room(u0, u1, y) >= d) return [u0, u1];
  const n = max(1, ceil((u1 - u0) / 0.2)), w = (u1 - u0) / n; let best = null, a = null;
  for (let i = 0; i <= n; i++) { const ok = i < n && g.room(u0 + i * w, u0 + (i + 1) * w, y) >= d; if (ok) a ??= i; else if (a != null) { if (!best || i - a > best[1] - best[0]) best = [a, i]; a = null; } }
  return best && (best[1] - best[0]) * w >= least ? [u0 + best[0] * w, u0 + best[1] * w] : null;
}

function wallsOf(site, ring, y) {
  const E = edgesOf(ring), S = site.street || (() => false);
  for (const e of E) {
    e.looks = looks(e, ring, site.others || []);
    let k = 0, w = 0;
    for (const s of e.looks) {
      w++;
      const p = d => [e.a[0] + e.r[0] * s.u + e.n[0] * d, e.a[1] + e.r[1] * s.u + e.n[1] * d], free = min(30, ...s.hits.filter(h => h[1] > y + 2 && h[2] < y + 6).map(h => h[0]));
      if (free > 3.4 && [1.2, 2.4, 3.6, 5].some(d => d < free && S(...p(d)))) k++;
    }
    e.street = k > 0.55 * w && e.L > 0.4;
  }
  if (site.stand != null) for (const e of E) e.street = false;
  else if (!E.some(e => e.street)) {                                                 // no street known: the wall with the most room in front
    const best = E.slice().sort((a, b) => min(room(b, 0, b.L, y), 12) * b.L - min(room(a, 0, a.L, y), 12) * a.L)[0];
    best.street = true;
  }
  return E;
}
const turn = (e, f) => { const c = clamp(e.r[0] * f.r[0] + e.r[1] * f.r[1], -1, 1), s = e.r[0] * f.r[1] - e.r[1] * f.r[0]; return s <= 0 ? acos(c) : -acos(c); };      // above 0: an outer corner
function streetCorners(site) {
  const E = wallsOf(site, tidy(site.ring, 0.6), site.base || 0);
  return E.filter((e, i) => { const f = E[(i + 1) % E.length]; return e.street && f.street && turn(e, f) > 0.9 && e.L > 4 && f.L > 4; }).length;
}

/** How far the pavement and the road reach in under each wall of the outline. The map draws many buildings by their upper floors. */
const SET_BACK = 0.8, SLIGHT = 0.3, OVERHANG = 0.7, HANG = 1.2, CARRY = 0.8;                              // docs/CITY_BLOCK_GUIDELINE.md, "Set-back ground floors"; less than OVERHANG is a map error, not a floor over the pavement
function covered(site, ring) {
  const C = site.cover, stays = n => (site.keep || []).includes(abs(n[0]) > abs(n[1]) ? (n[0] > 0 ? "E" : "W") : n[1] > 0 ? "S" : "N");
  return edgesOf(ring).map(e => {
    if (!C || site.stand != null || e.L < 0.5 || stays(e.n)) return { road: 0, pavement: 0 };
    const road = [], pave = [], m = max(3, ceil(e.L / 0.5));
    for (let i = 0; i < m; i++) {
      const u = min(0.6, e.L * 0.2) + (e.L - 2 * min(0.6, e.L * 0.2)) * i / (m - 1); let r = 0, q = 0;
      for (let d = 0.15, miss = 0; d < 8 && miss < 4; d += 0.25) {
        const p = [e.a[0] + e.r[0] * u - e.n[0] * d, e.a[1] + e.r[1] * u - e.n[1] * d], c = inside(p, ring) ? C(p[0], p[1]) : null;
        if (!c) { miss++; continue; } miss = 0; q = d + 0.15; if (c === "road") r = d + 0.15;
      }
      road.push(r); pave.push(q);
    }
    const high = a => a.sort((x, y) => x - y)[floor((a.length - 1) * 0.9)], part = pave.filter(v => v > SLIGHT).length / m;
    if (part < 0.15) return { road: 0, pavement: 0 };
    const held = (site.posts || []).some(c => { const x = (c.ring[0][0] + c.ring[2][0]) / 2 - e.a[0], z = (c.ring[0][1] + c.ring[2][1]) / 2 - e.a[1], u = x * e.r[0] + z * e.r[1], d = -(x * e.n[0] + z * e.n[1]); return u > 0 && u < e.L && d > 0 && d < 3; });
    return { road: held ? 0 : high(road), pavement: high(pave), held };                // surveyed columns at the kerb: the floors above really do stand out that far
  });
}
/** Pavement level: the highest point of the ground in front of the street walls, and how deep the walls must go. */
function levels(ring, flags, ground) {
  const gs = [], F = edgesOf(ring), g = (e, k, d) => ground(e.a[0] + e.r[0] * e.L * k + e.n[0] * d, e.a[1] + e.r[1] * e.L * k + e.n[1] * d);
  for (const e of F) for (const k of [0.02, 0.25, 0.5, 0.75, 0.98]) gs.push(g(e, k, 0.5));
  const street = F.flatMap((e, i) => flags[i].street ? [0.1, 0.5, 0.9].map(k => g(e, k, 0.8)) : []);
  return { gMax: street.length ? max(...street) : max(...gs), foot: min(...gs, ...street) - 0.8 };
}
/** The measured height, counted from the pavement in front: on a slope the survey counts from the lowest corner. */
function realHeight(site) {
  if (site.stand != null) return site.height;
  const ring = tidy(site.ring, 0.6), g = levels(ring, wallsOf(site, ring, site.base || 0), site.ground || (() => 0)).gMax;
  return site.height == null ? 0 : max(3, site.base + site.height - g);
}

function build(site, settings) {
  const P = settle(settings), mb = new Mesh(), hoodD = P.hoodD + (abs(P.hoodD - P.ribs) < 0.01 ? 0.015 : 0), chance = (...a) => hash(P.seed, site.id, ...a), notes = [];
  const col = { wall: rgb(P.wall), accent: rgb(P.accent), trim: rgb(P.trim), frame: rgb(P.frame), glass: rgb(P.glass), base: rgb(P.base), roof: [168, 165, 157], steel: [96, 102, 106], dark: [52, 56, 60] }, mat = M[P.mat];
  const others = site.others || [], ground = site.ground || (() => 0);
  // --- 1. the outline
  let ring = tidy(site.ring, P.tidy), under = ring.map((_, i) => i);
  if (P.cover !== "stay") {                                                       // nothing stands on a public pavement, nothing hangs over a road
    const C = covered(site, ring), hang = P.cover === "auto" && P.floors + P.podium > 0;
    // floors hang over by HANG at most, and the shop floor keeps CARRY of the floor area above: what is left of the way, the whole front moves back. Only surveyed columns carry more.
    const way = C.map(c => max(c.road, hang && c.pavement >= OVERHANG ? 0 : c.pavement)).map(d => d > SLIGHT ? d : 0), out = C.map((c, i) => hang && c.pavement >= OVERHANG && c.pavement > way[i] + SLIGHT ? c.pavement - way[i] + SET_BACK : 0);
    for (const most of [HANG, 0.8, 0.4, 0]) {
      const over = out.map((d, i) => C[i].held ? d : min(d, most)), back = way.map((d, i) => { const v = d + max(0, out[i] - over[i] - (most ? 0 : SET_BACK)); return v > 0.05 ? v : 0; });
      let next = { ring, from: under }, k = 1; if (back.some(Boolean)) [next, k] = offsetEach(ring, back, 0.6 * abs(area(ring)));
      const lift = next.from.map(i => over[i]), low = lift.some(Boolean) ? offsetEach(next.ring, lift, 0.4 * abs(area(next.ring)))[0] : next;
      if (most && !C.some(c => c.held) && abs(area(low.ring)) < CARRY * abs(area(next.ring))) continue;
      ring = next.ring; under = lift; if (k < 1) notes.push("part of the outline still covers a pavement or road"); break;
    }
  }
  let E = wallsOf(site, ring, site.base || 0), flags = E.map((e, i) => ({ street: e.street, under: P.cover === "stay" ? 0 : under[i] }));
  if (P.corner !== "sharp") {
    const r2 = [], f2 = [];
    E.forEach((e, i) => {
      const h = E[(i + E.length - 1) % E.length], a = turn(h, e);
      if (h.street && e.street && a > 0.7 && a < 2.4 && min(h.L, e.L) > 3) {
        const t = min(P.corner === "round" ? P.cornerR * tan(a / 2) : P.cornerR * 0.8, 0.4 * h.L, 0.4 * e.L), p = [e.a[0] - h.r[0] * t, e.a[1] - h.r[1] * t], q = [e.a[0] + e.r[0] * t, e.a[1] + e.r[1] * t];
        if (P.corner === "chamfer") { r2.push(p, q); const both = max(flags[i].under, flags[(i + E.length - 1) % E.length].under); f2.push({ street: true, soft: "cut", under: both }, flags[i]); return; }
        const R = t / tan(a / 2), c = [p[0] - h.n[0] * R, p[1] - h.n[1] * R], n = max(3, ceil(a / 0.26));
        for (let k = 0; k <= n; k++) {
          const v = a * k / n, x = p[0] - c[0], z = p[1] - c[1];                // turns from one wall's normal to the next
          r2.push([c[0] + x * cos(v) + z * sin(v), c[1] - x * sin(v) + z * cos(v)]);
          f2.push(k < n ? { street: true, soft: "arc", under: max(flags[i].under, flags[(i + E.length - 1) % E.length].under) } : flags[i]);
        }
        return;
      }
      r2.push(e.a); f2.push(flags[i]);
    });
    if (simple(r2)) { ring = r2; flags = f2; } else notes.push("corner left sharp");
  }
  // a front that bends in short steps on the map is one curved front, not many narrow ones
  { const F = edgesOf(ring), n = F.length, bend = F.map((e, i) => { const f = F[(i + 1) % n], a = abs(turn(e, f)), j = (i + 1) % n; return flags[i].street && flags[j].street && !flags[i].soft && !flags[j].soft && a > 0.02 && a < 0.45 && min(e.L, f.L) < 3.5 && max(e.L, f.L) < 6; });
    if (!bend.every(Boolean)) flags = flags.map((f, i) => bend[i] || bend[(i + n - 1) % n] ? { ...f, soft: "arc" } : f); }
  // buildings that touch never have a face in the same place, or the two flicker: each stands a few centimetres further back than its neighbour
  if (site.probe) return ring;                                                   // only the outline is asked for (site.js)
  if (site.joint) for (const k of [1, 1.4, 0.7]) { const q = inset(ring, site.joint * k); if (q) { ring = q; break; } }
  const A0 = abs(area(ring)), up = site.stand != null, { gMax, foot } = up ? { gMax: site.stand, foot: site.stand - 1.5 } : levels(ring, flags, ground), yG = gMax + (up ? 0.3 : P.groundH) + (site.joint || 0);       // on a podium the flats start at once
  // --- 2. the volumes, from the ground up
  const V = [];
  let shopRing = ring, shopFrom = ring.map((_, i) => i);
  const deep = flags.map(f => P.floors + P.podium ? max(f.under, f.street && P.recess > 0.05 ? P.recess : 0) : 0);
  if (deep.some(Boolean)) {
    const [q, k] = offsetEach(ring, deep, flags.some(f => f.under > HANG + 0.01) ? 0.4 * A0 : CARRY * A0); shopRing = q.ring; shopFrom = q.from;
    if (k < 1) notes.push("shops set back less than asked");
  }
  V.push({ kind: "shops", from: shopFrom, ring: shopRing, y0: foot, y1: yG });
  let y = yG, body = ring;
  if (P.podium) { V.push({ kind: "podium", ring, y0: y, y1: y + P.podium * 4, n: P.podium, fh: 4 }); y += P.podium * 4; const [q, k] = insetSafe(ring, P.setback, max(40, 0.3 * A0)); body = q; if (k < 1 && P.setback) notes.push("tower set back less than asked"); }
  const top = max(0, min(P.topFloors, P.floors - 1));
  if (P.floors) V.push({ kind: "body", ring: body, y0: y, y1: y + (P.floors - top) * P.floorH, n: P.floors - top, fh: P.floorH, f0: P.podium });
  y += (P.floors - top) * P.floorH;
  if (top > 0) { const [q, k] = insetSafe(body, P.topIn, 0.35 * abs(area(body))); if (k < 1) notes.push("top floors set back less than asked"); V.push({ kind: "body", ring: q, y0: y, y1: y + top * P.floorH, n: top, fh: P.floorH, f0: P.podium + P.floors - top }); y += top * P.floorH; }

  // --- 3. space: whatever stands out must ask for its place here
  const taken = new Map(), solids = [...others.map(o => ({ ring: o.ring, y0: o.foot ?? -1e9, y1: o.top, box: bounds(o.ring) }))], own = V.map(v => ({ ring: v.ring, y0: v.y0, y1: v.y1 + 0.05, own: v, box: bounds(v.ring) }));
  function bounds(r) { return [min(...r.map(p => p[0])), min(...r.map(p => p[1])), max(...r.map(p => p[0])), max(...r.map(p => p[1]))]; }
  const sat = (A, B, gap) => {                                                  // do two upright convex pieces overlap in plan?
    for (const Q of [A, B]) for (let i = 0; i < Q.length; i++) {
      const a = Q[i], b = Q[(i + 1) % Q.length], l = hypot(b[0] - a[0], b[1] - a[1]) || 1, n = [-(b[1] - a[1]) / l, (b[0] - a[0]) / l];
      const f = R => { let lo = 1e9, hi = -1e9; for (const p of R) { const v = p[0] * n[0] + p[1] * n[1]; lo = min(lo, v); hi = max(hi, v); } return [lo, hi]; }, [p, q] = f(A), [r, s] = f(B);
      if (p > s + gap || r > q + gap) return false;
    }
    return true;
  };
  const bands = [];
  V.forEach((v, i) => { const n = V[i + 1]; if (n && (n.ring === v.ring || i === 0)) return; const o = inset(v.ring, -0.05) || v.ring, q = inset(v.ring, 0.26) || inset(v.ring, 0.21) || inset(v.ring, 0.16); if (q) bands.push({ o, q, y0: v.y1, y1: v.y1 + P.parapet + 0.1 }); });
  /** Is there room for this piece? quads: its plan as convex pieces. ok: kinds it may touch. */
  function free(quads, y0, y1, ok = [], gap = 0.03) {
    const f0 = floor(y0 / 3), f1 = floor(y1 / 3);
    for (const q of quads) {
      const b = bounds(q);
      for (const s of [...solids, ...own]) {
        if (s.y1 <= y0 + 0.01 || s.y0 >= y1 - 0.01 || s.box[0] > b[2] + gap || s.box[2] < b[0] - gap || s.box[1] > b[3] + gap || s.box[3] < b[1] - gap) continue;
        const c = [(q[0][0] + q[2][0]) / 2, (q[0][1] + q[2][1]) / 2];
        if (inside(c, s.ring) || q.some(p => inside(p, s.ring))) return false;
        for (let i = 0; i < s.ring.length; i++) for (let j = 0; j < q.length; j++) if (cross(q[j], q[(j + 1) % q.length], s.ring[i], s.ring[(i + 1) % s.ring.length])) return false;
      }
      for (const s of bands) if (s.y0 < y1 && s.y1 > y0) {
        if (q.some(p => inside(p, s.o) && !inside(p, s.q))) return false;
        for (const R of [s.o, s.q]) for (let i = 0; i < R.length; i++) for (let j = 0; j < q.length; j++) if (cross(q[j], q[(j + 1) % q.length], R[i], R[(i + 1) % R.length])) return false;
      }
      for (let f = f0; f <= f1; f++) for (const t of taken.get(f) || []) if (t.y0 < y1 - 0.005 && t.y1 > y0 + 0.005 && !ok.includes(t.kind) && sat(q, t.q, gap)) return false;
    }
    return true;
  }
  function ask(quads, y0, y1, kind, ok = [], gap = 0.03) {
    if (!free(quads, y0, y1, ok, gap)) return false; const f0 = floor(y0 / 3), f1 = floor(y1 / 3);
    for (const q of quads) for (let f = f0; f <= f1; f++) { if (!taken.has(f)) taken.set(f, []); taken.get(f).push({ q, y0, y1, kind }); }
    return true;
  }

  const high = max(...ring.flatMap((a, i) => { const b = ring[(i + 1) % ring.length], n = max(1, ceil(hypot(b[0] - a[0], b[1] - a[1]) / 2)), l = hypot(b[0] - a[0], b[1] - a[1]) || 1; return Array.from({ length: n }, (_, k) => ground(a[0] + (b[0] - a[0]) * k / n - (b[1] - a[1]) / l * 0.9, a[1] + (b[1] - a[1]) * k / n + (b[0] - a[0]) / l * 0.9)); })) + 0.5;      // the highest ground against the walls
  // --- 4. walls. A wall is a run of stations: p on the wall, m the way out (longer at a corner, so both sides meet)
  const st2 = (e, u0, u1) => [u0, u1].map(u => ({ p: [e.a[0] + e.r[0] * u, e.a[1] + e.r[1] * u], m: e.n, u, n: e.n }));
  const at = (s, d, y) => [s.p[0] + s.m[0] * d, y, s.p[1] + s.m[1] * d], xz = (s, d) => [s.p[0] + s.m[0] * d, s.p[1] + s.m[1] * d], v3 = n => [n[0], 0, n[1]];
  const plan = (S, d0, d1) => S.slice(1).map((b, i) => [xz(S[i], d0), xz(b, d0), xz(b, d1), xz(S[i], d1)]);
  function face(S, d, y0, y1, c, m) {                                           // a strip of wall
    for (let i = 0; i + 1 < S.length; i++) {
      const a = S[i], b = S[i + 1], r = [b.p[0] - a.p[0], b.p[1] - a.p[1]], l = hypot(...r), n = [-r[1] / l, r[0] / l], N = a.sm && b.sm ? [v3(a.sm), v3(b.sm), v3(b.sm), v3(a.sm)] : v3(n);
      mb.quad(at(a, d, y0), at(b, d, y0), at(b, d, y1), at(a, d, y1), N, c, m, [[a.u, y0], [b.u, y0], [b.u, y1], [a.u, y1]]);
    }
  }
  /** A solid bar along a wall. skip: faces nobody sees. */
  function bar(S, d0, d1, y0, y1, c, m, { caps = true, back = false, topC, light = false } = {}) {
    face(S, d1, y0, y1, c, m);
    if (light) return;
    for (let i = 0; i + 1 < S.length; i++) {
      const a = S[i], b = S[i + 1], uv = [[a.u, d1], [b.u, d1], [b.u, d0], [a.u, d0]];
      mb.quad(at(a, d1, y1), at(b, d1, y1), at(b, d0, y1), at(a, d0, y1), [0, 1, 0], topC || c, m, uv); mb.quad(at(a, d0, y0), at(b, d0, y0), at(b, d1, y0), at(a, d1, y0), [0, -1, 0], c, m, uv);
      if (back) mb.quad(at(b, d0, y0), at(a, d0, y0), at(a, d0, y1), at(b, d0, y1), v3([-a.n[0], -a.n[1]]), c, m);
    }
    if (caps) {
      const a = S[0], b = S[S.length - 1], uv = [[d0, y0], [d1, y0], [d1, y1], [d0, y1]];
      mb.quad(at(a, d0, y0), at(a, d1, y0), at(a, d1, y1), at(a, d0, y1), [-a.n[1], 0, a.n[0]], c, m, uv);
      mb.quad(at(b, d1, y0), at(b, d0, y0), at(b, d0, y1), at(b, d1, y1), [b.n[1], 0, -b.n[0]], c, m, uv);
    }
  }

  /** The two upright sides of an opening that is r deep. */
  function jambs(a, b, r, y0, y1, c) {
    mb.quad(at(a, 0, y0), at(a, -r, y0), at(a, -r, y1), at(a, 0, y1), [a.n[1], 0, -a.n[0]], c, M.paint); mb.quad(at(b, -r, y0), at(b, 0, y0), at(b, 0, y1), at(b, -r, y1), [-b.n[1], 0, b.n[0]], c, M.paint);
  }

  /** The walls of a volume as groups: one straight wall, or all the facets of a rounded corner together. */
  function groups(v) {
    const W = edgesOf(v.ring), n = W.length, out = [];
    W.forEach((e, i) => { Object.assign(e, flags[v.from ? v.from[i] : i]); if (v.kind === "shops") delete e.soft; e.looks = looks(e, v.ring, others); e.front = e.street || P.sides === "same" || (P.floors > 8 && e.L > 2 && room(e, 0.3, e.L - 0.3, v.y0 + (v.y1 - v.y0) * 0.6) > 5); });        // high up, open air on any side counts as a front
    v.W = W;
    const dry = (g, room_) => { g.room = (u0, u1, y) => { if (up || v.kind === "shops" || y > high) return room_(u0, u1, y); for (const q of [0, 0.5, 1]) { const s = g.st(clamp(u0 + (u1 - u0) * q, 0, g.L - 0.002), clamp(u0 + (u1 - u0) * q, 0, g.L - 0.002) + 0.001)[0]; for (const d of [0.4, 0.9]) { const x = xz(s, d); if (ground(x[0], x[1]) > y + 0.3) return 0; } } return room_(u0, u1, y); }; return g; };
    let s0 = W.findIndex((e, i) => e.soft !== "arc" || W[(i + n - 1) % n].soft !== "arc"); if (s0 < 0) s0 = 0;
    let U = 0;
    for (let q = 0; q < n;) {
      const i = (s0 + q) % n, e = W[i];
      if (e.soft === "arc") {
        const es = []; while (q < n && W[(s0 + q) % n].soft === "arc") es.push(W[(s0 + q++) % n]);
        const L = es.reduce((a, b) => a + b.L, 0), base = U; let c = 0; const cs = es.map(f => (c += f.L) - f.L);
        const st = (u0, u1) => {
          const S = [], put = (f, u, m, sm) => S.push({ p: [f.a[0] + f.r[0] * u, f.a[1] + f.r[1] * u], m, sm, n: f.n });
          es.forEach((f, j) => {
            const a = max(u0 - cs[j], 0), b = min(u1 - cs[j], f.L);
            if (b - a < 0.02) return;                                              // a sliver would turn inside out behind the wall
            const g = es[j - 1], h = es[j + 1], mit = (x, w) => { const k = 1 + x.n[0] * w.n[0] + x.n[1] * w.n[1]; return [(x.n[0] + w.n[0]) / k, (x.n[1] + w.n[1]) / k]; }, un = m => { const l = hypot(...m); return [m[0] / l, m[1] / l]; };
            const nA = g ? un(mit(g, f)) : f.n, nB = h ? un(mit(f, h)) : f.n, mix = t => un([nA[0] * (1 - t) + nB[0] * t, nA[1] * (1 - t) + nB[1] * t]);
            if (!S.length) { put(f, a, a < 1e-6 && g ? mit(g, f) : f.n, mix(a / f.L)); S[0].u = base + max(u0, 0); }
            put(f, b, b > f.L - 1e-6 && h && u1 - cs[j] > f.L + 1e-6 ? mit(f, h) : f.n, mix(b / f.L)); S[S.length - 1].u = base + cs[j] + b;
          });
          return S;
        };
        out.push(dry({ v, arc: true, L, st, street: true, front: true, es, U }, (u0, u1, y) => min(...es.map((f, j) => u1 > cs[j] && u0 < cs[j] + f.L ? room(f, max(0, u0 - cs[j]), min(f.L, u1 - cs[j]), y) : 30))));
        U += L;
      } else { const base = U; out.push(dry({ v, L: e.L, e, i, street: e.street, front: e.front, st: (u0, u1) => st2(e, u0, u1).map(s => ({ ...s, u: s.u + base })), U }, (u0, u1, y) => room(e, u0, u1, y))); U += e.L; q++; }
    }
    out.forEach((g, i) => g.id = `${v.kind}${v.f0 || 0}_${i}`);
    return out;
  }
  /** Runs for ledges, hoods and canopies: neighbouring walls joined round outer corners; at an inner corner a run stops short. use: which walls take part. */
  const ribEnds = [], clear = (e, u, k) => { while (ribEnds.some(p => { const x = p[0] - e.a[0], z = p[1] - e.a[1]; return abs(x * e.r[0] + z * e.r[1] - u) < 0.015 && abs(x * e.n[0] + z * e.n[1]) < 0.3; })) u += k * 0.03; return u; };   // never end in line with a rib
  function runs(W, d, use) {
    const n = W.length, ok = W.map(use), J = i => { const e = W[i], f = W[(i + 1) % n], a = turn(e, f); return ok[i] && ok[(i + 1) % n] && a > -0.12 && a < 2; }, out = [];
    const mit = (x, w) => { const k = 1 + x.n[0] * w.n[0] + x.n[1] * w.n[1]; return [(x.n[0] + w.n[0]) / k, (x.n[1] + w.n[1]) / k]; };
    let s0 = W.findIndex((_, i) => !J((i + n - 1) % n)); const closed = s0 < 0; if (closed) s0 = 0;
    let U = 0;
    for (let q = 0; q < n;) {
      const i = (s0 + q) % n;
      if (!ok[i]) { q++; continue; }
      const es = [W[i]]; q++;
      while (q < n && J((s0 + q - 1) % n)) { es.push(W[(s0 + q) % n]); q++; }
      let cutA = closed ? 0 : stop(W[(s0 + q - es.length - 1 + n) % n], es[0]), cutB = closed ? 0 : stop(es[es.length - 1], W[(s0 + q) % n]);
      if (es[0].L < cutA + 0.3 || es[es.length - 1].L < cutB + 0.3 || es.length === 1 && es[0].L < cutA + cutB + 0.4) continue;
      if (cutA) cutA = clear(es[0], cutA, 1); if (cutB) { const e = es[es.length - 1]; cutB = e.L - clear(e, e.L - cutB, -1); }
      const S = [];
      es.forEach((e, j) => {
        const g = j ? es[j - 1] : closed ? es[es.length - 1] : null, h = es[j + 1] || (closed ? es[0] : null);
        if (!j) S.push({ p: [e.a[0] + e.r[0] * cutA, e.a[1] + e.r[1] * cutA], m: g ? mit(g, e) : e.n, n: e.n, u: U + cutA });
        U += e.L; const c = h ? 0 : cutB;
        S.push({ p: [e.b[0] - e.r[0] * c, e.b[1] - e.r[1] * c], m: h ? mit(e, h) : e.n, n: e.n, u: U - c });
      });
      out.push({ S, closed, one: es.length === 1 ? es[0] : null });
    }
    return out;
    function stop(e, f) { return turn(e, f) < -0.12 ? d + 0.06 : 0.02; }
  }

  /** Runs where there is room, and pieces of them on walls that are blocked in part. */
  function lines(W, d, y, use) {
    const ok = e => room(e, 0, e.L, y) > d + 0.4, out = runs(W, d, e => use(e) && ok(e));
    for (const e of W) if (use(e) && !ok(e) && e.L > 1.5) {
      let a = null, last = 0;
      const end = () => { if (a != null && last - a > 1.2) out.push({ S: st2(e, clear(e, max(a, 0.02) + 0.083, 1), clear(e, min(last, e.L - 0.02) - 0.083, -1)), closed: false, one: e }); a = null; };
      for (const s of e.looks) if (room(e, s.u, s.u, y) > d + 0.6) { a ??= s.u; last = s.u; } else end();
      end();
    }
    return out;
  }

  /** A long hood on one wall: only as long as the windows under it. */
  function overWindows(v, e, S, y) {
    const g = v.gr.find(q => q.e === e), c = g ? layouts.get(g).filter(q => g.room(q.u0, q.u1, y) >= 0.9) : []; if (!c.length) return null;
    const at_ = s => (s.p[0] - e.a[0]) * e.r[0] + (s.p[1] - e.a[1]) * e.r[1], u0 = max(at_(S[0]), c[0].u0 - 0.06), u1 = min(at_(S[1]), c[c.length - 1].u1 + 0.06);
    return u1 - u0 > 0.6 ? st2(e, clear(e, u0, -1), clear(e, u1, 1)) : null;
  }
  const small = 0.72;
  function layout(g, main, second, w, pier) {                                    // the flats along a wall, each with its style
    const free = g.L - 2 * pier;
    if (g.arc) {
      if (g.L < 1.4) return [];
      const n = max(1, round((g.L - 0.4) / w)), c = (g.L - 0.4) / n, s = main === "balcony" || main === "bay" ? "single" : main;
      return Array.from({ length: n }, (_, i) => ({ u0: 0.2 + i * c, u1: 0.2 + (i + 1) * c, style: s }));
    }
    if (free < 0.7) return [];
    if (free < 1.5) return [{ u0: pier, u1: g.L - pier, style: "small" }];
    const n = max(1, round(free / w)), c = free / n;
    return Array.from({ length: n }, (_, i) => ({ u0: pier + i * c, u1: pier + (i + 1) * c, style: second !== "same" && (n % 2 ? i % 2 : (i < n / 2 ? i : n - 1 - i) % 2) ? second : main }));
  }
  const fall = { balcony: "single", bay: "single", single: "small", pair: "small", strip: "small", curtain: "small", small: null };
  const need = s => s === "balcony" ? P.depth + 1.6 : s === "bay" ? P.depth + 1.1 : s === "small" ? 0.9 : 1.5;

  function pane(S, y0, y1, f, tag, opt = {}) {                                   // glass, frame and reveals of one opening; S on the wall face
    const r = opt.r ?? 0.12, L = S[S.length - 1].u - S[0].u, m = opt.wallMat ?? mat, c = opt.wallCol || col.wall, id = mb.begin(opt.kind || "window", f, { c: tag, w: +L.toFixed(2), h: +(y1 - y0).toFixed(2) });
    const cut = (a, b) => { const g = opt.g; return g.st(opt.u0 + a, opt.u0 + b); }, fr = opt.frame || col.frame, t = 0.055;
    for (let i = 0; i + 1 < S.length; i++) {
      const a = S[i], b = S[i + 1];
      mb.quad(at(a, -r, y1), at(b, -r, y1), at(b, 0, y1), at(a, 0, y1), [0, -1, 0], c, M.paint); mb.quad(at(a, 0, y0), at(b, 0, y0), at(b, -r, y0), at(a, -r, y0), [0, 1, 0], c, M.paint);
    }
    const a = S[0], b = S[S.length - 1];
    jambs(a, b, r, y0, y1, c);
    face(S, -r, y0, y1, opt.glass || col.glass, M.glass);
    const n = max(1, round(L / (opt.pane || P.paneW))), b0 = -r + 0.004, b1 = -r + 0.05;
    bar(cut(0, L), b0, b1, y0, y0 + t, fr, M.bar, { caps: false }); bar(cut(0, L), b0, b1, y1 - t, y1, fr, M.bar, { caps: false });
    for (let i = 0; i <= n; i++) { const u = clamp(L * i / n, t / 2, L - t / 2), w = i && i < n ? t * 0.8 : t; bar(cut(max(u - w / 2, 0), min(u + w / 2, L)), b0, b1 + 0.002, y0 + t, y1 - t, fr, M.bar); }
    if ((opt.transom ?? P.transom) && y1 - y0 > 1.05) bar(cut(t, L - t), b0, b1 - 0.004, y0 + (y1 - y0) * 0.7, y0 + (y1 - y0) * 0.7 + t * 0.8, fr, M.bar, { caps: false });
    return { id, n, L };
  }
  function sillUnder(g, u0, u1, y0, f, of) { const S = g.st(max(u0 - 0.06, 0.01), min(u1 + 0.06, g.L - 0.01)); if (!ask(plan(S, 0.02, 0.07), y0 - 0.06, y0, "sill", ["sill"])) return; mb.begin("sill", f, { of }); bar(S, 0, 0.07, y0 - 0.06, y0, col.trim, M.paint); }

  /** One storey of one wall: openings cut out of it, then what belongs to them. */
  function storey(g, cells, y0, f, fh, tag0) {
    const holes = [], todo = [], y1 = y0 + fh;
    cells.forEach((c, i) => {
      let s = c.style;
      while (s && g.room(c.u0, c.u1, y0) < need(s)) s = fall[s];
      if (!s) { const q = open_(g, c.u0, c.u1, y0, 0.9); if (!q) return; c = { ...c, u0: q[0], u1: q[1] }; s = q[1] - q[0] > 1.5 && g.room(q[0], q[1], y0) >= 1.5 && c.style !== "small" ? "single" : "small"; }
      const w = c.u1 - c.u0, mid = (c.u0 + c.u1) / 2, tag = i + 1, lo = y0 + P.sill, hi = min(lo + P.winH, y1 - 0.28), W = (a, b, p, q, o = {}) => { holes.push([a, b, p, q]); todo.push({ s, a, b, p, q, tag, c, ...o }); };
      if (hi - lo < 0.5) return;
      const gap = P.ribs > 0.02 ? 0.42 : 0.14;
      if (s === "small") { const k = min(w > 2.2 ? 0.95 : small, w - max(gap, 0.3)); if (k > 0.35) W(mid - k / 2, mid + k / 2, y0 + 1.15, min(y0 + 2.1, y1 - 0.3)); return; }
      if (s === "strip") { const k = clamp((w - gap) * (P.winW > 0.95 ? 1 : P.winW), 0.6, w - gap); W(mid - k / 2, mid + k / 2, lo, hi); return; }
      if (s === "single") { const k = clamp(w * P.winW, 0.5, w - max(gap, 0.3)); W(mid - k / 2, mid + k / 2, lo, hi); return; }
      if (s === "pair") {
        const k = clamp(w * P.winW, 1.2, w - max(gap, 0.4)), m = clamp((w - k) * 0.35, 0.22, 0.8), q = (k - m) / 2;
        if (q < 0.5) W(mid - k / 2, mid + k / 2, lo, hi); else { W(mid - m / 2 - q, mid - m / 2, lo, hi); W(mid + m / 2, mid + m / 2 + q, lo, hi, { twin: true }); }
        return;
      }
      if (s === "curtain") { const l = todo[todo.length - 1]; if (l && l.s === s && abs(l.b - c.u0) < 1e-6) { l.b = c.u1; holes[holes.length - 1][1] = c.u1; } else W(c.u0, c.u1, y0 + 0.012, y1 - 0.012); return; }
      if (s === "balcony") {
        const k = clamp(w * P.winW, 1.2, w - 0.35), S = g.st(mid - k / 2 - 0.12, mid + k / 2 + 0.12);
        if (ask(plan(S, 0.02, P.depth), y0 - 0.15, y0 + 1.15, "balcony", ["ledge"])) W(mid - k / 2, mid + k / 2, y0 + 0.06, min(y0 + 2.25, y1 - 0.3), { k }); else { s = "single"; const j = clamp(w * P.winW, 0.5, w - max(gap, 0.35)); W(mid - j / 2, mid + j / 2, lo, hi, { s: "single" }); }
        return;
      }
      if (s === "bay") {
        const k = clamp(w * P.winW, 0.9, w - max(gap, 0.35)), b0 = lo - 0.12, b1 = hi + 0.12;
        if (ask(plan(g.st(mid - k / 2, mid + k / 2), 0.02, P.depth), b0, b1, "bay")) todo.push({ s, a: mid - k / 2, b: mid + k / 2, p: b0, q: b1, tag, c }); else W(mid - k / 2, mid + k / 2, lo, hi, { s: "single" });
      }
    });
    holes.sort((a, b) => a[0] - b[0]);
    (g.open ??= []).push(...holes);
    // the wall round the openings
    mb.begin("wall", f);
    let u = 0;
    const band = P.panel === "band" && g.v.kind === "body" && cells.length && g.front;
    const put = (a, b, p, q) => {
      if (b - a < 1e-3 || q - p < 1e-3) return;
      const S = g.st(a, b), cutY = y0 + P.sill - 0.06, lowY = y0 + 0.12;
      if (!band || q <= lowY || p >= cutY) return face(S, 0, p, q, col.wall, mat);
      if (p < lowY) face(S, 0, p, lowY, col.wall, mat);
      face(S, 0, max(p, lowY), min(q, cutY), col.accent, mat);
      if (q > cutY) face(S, 0, cutY, q, col.wall, mat);
    };
    for (const [a, b, p, q] of holes) { put(u, a, y0, y1); put(a, b, y0, p); put(a, b, q, y1); u = b; }
    put(u, g.L, y0, y1);
    for (const t of todo) {
      const S = g.st(t.a, t.b), tag = t.tag, key = [tag0, f, tag, t.twin ? 1 : 0], ch = q => chance(...key, q), base = { g, u0: t.a };
      if (t.s === "curtain") {
        const o = pane(S, t.p, t.q, f, tag, { ...base, kind: "glass wall", r: 0.07, transom: false });
        const sp = y0 + 0.85; mb.begin("panel", f, { of: o.id }); face(g.st(t.a, t.b), -0.045, t.p + 0.055, sp, tint(col.accent, 0.9), M.rail); bar(g.st(t.a, t.b), -0.06, -0.012, sp, sp + 0.06, col.frame, M.bar, { caps: false });
        continue;
      }
      if (t.s === "bay") { bayBox(g, t, f, ch); continue; }
      const o = pane(S, t.p, t.q, f, tag, { ...base, ...(t.s === "balcony" ? { transom: false, pane: 1 } : t.s === "small" ? { pane: 0.8, transom: false } : {}) });
      if (t.s === "balcony") { balcony(g, t, y0, f, o.id); continue; }
      sillUnder(g, t.a, t.b, t.p, f, o.id);
      if (P.panel === "panel" && t.s !== "small" && P.sill > 0.35) { mb.begin("panel", f, { of: o.id }); bar(S, 0, 0.03, y0 + 0.2, t.p - 0.075, col.accent, mat === M.paint ? M.paint : mat); }
      extras(g, t, S, y0, f, ch, o);
    }
  }
  function balcony(g, t, y0, f, of) {
    const a = t.a - 0.12, b = t.b + 0.12, d = P.depth, S = g.st(a, b), h0 = y0 + 0.02, h1 = y0 + 1.1;
    mb.begin("balcony", f, { of, w: +(b - a).toFixed(2), d });
    bar(S, 0, d, y0 - 0.14, h0, col.trim, M.paint);
    mb.begin("rail", f, { of: mb.part });
    const e = 0.05;
    if (P.rail === "solid") { bar(S, d - 0.1, d - 0.002, h0, h1, col.accent, M.paint, { back: true }); for (const [p, q] of [[a + 0.002, a + 0.1], [b - 0.1, b - 0.002]]) bar(g.st(p, q), 0, d - 0.1, h0, h1, col.accent, M.paint); return; }
    const c = P.rail === "glass" ? col.steel : col.frame, front = g.st(a + e, b - e);
    bar(front, d - e - 0.03, d - e + 0.02, h1 - 0.05, h1, c, M.bar, { back: true });
    for (const p of [a + e, b - e]) bar(g.st(p - 0.02, p + 0.02), 0, d - e - 0.03, h1 - 0.05, h1, c, M.bar);
    if (P.rail === "glass") {
      bar(g.st(a + e, b - e), d - e - 0.012, d - e, h0, h1 - 0.05, [150, 185, 190], M.rail, { back: true });
      for (const p of [a + e, b - e]) bar(g.st(p - 0.006, p + 0.006), 0, d - e - 0.012, h0, h1 - 0.05, [150, 185, 190], M.rail);
    } else {
      const n = max(2, round((b - a - 2 * e) / 0.16)), m = max(2, round(d / 0.2));
      for (let i = 0; i <= n; i++) { const u = a + e + (b - a - 2 * e) * i / n; bar(g.st(u - 0.01, u + 0.01), d - e - 0.015, d - e + 0.005, h0, h1 - 0.05, c, M.bar, { back: true }); }
      for (let i = 1; i < m; i++) for (const p of [a + e, b - e]) bar(g.st(p - 0.01, p + 0.01), (d - e) * i / m - 0.01, (d - e) * i / m + 0.01, h0, h1 - 0.05, c, M.bar, { back: true });
    }
  }
  function bayBox(g, t, f, ch) {
    const d = P.depth, S = g.st(t.a, t.b), id = mb.begin("bay window", f, { c: t.tag, w: +(t.b - t.a).toFixed(2), h: +(t.q - t.p).toFixed(2), d }), y0 = t.p + 0.12, y1 = t.q - 0.12, e = g.e, w = 0.09;
    bar(S, 0, d, t.p, y0, col.trim, M.paint); bar(S, 0, d, y1, t.q, col.trim, M.paint);
    for (const [p, q] of [[t.a, t.a + w], [t.b - w, t.b]]) bar(g.st(p, q), d - w, d, y0, y1, col.wall, mat, { back: true });
    face(g.st(t.a + w, t.b - w), d - 0.06, y0, y1, col.glass, M.glass);
    const side = (u, k) => { const s = g.st(u, u + 0.001)[0], R = [s.n[1] * k, -s.n[0] * k], p = q => at(s, q, 0); const A = p(0), B = p(d - w), Q = (y, z) => [z[0], y, z[2]]; k < 0 ? mb.quad(Q(y0, A), Q(y0, B), Q(y1, B), Q(y1, A), [-R[0] * -1, 0, -R[1] * -1], col.glass, M.glass) : mb.quad(Q(y0, B), Q(y0, A), Q(y1, A), Q(y1, B), v3(R), col.glass, M.glass); };
    side(t.a + 0.03, -1); side(t.b - 0.03, 1);
    const L = t.b - t.a - 2 * w, n = max(1, round(L / P.paneW)), c = col.frame;
    for (let i = 0; i <= n; i++) { const u = clamp(t.a + w + L * i / n, t.a + w + 0.025, t.b - w - 0.025); bar(g.st(u - 0.025, u + 0.025), d - 0.056, d - 0.015, y0, y1, c, M.bar); }
    for (const y of [y0, y1 - 0.05]) bar(g.st(t.a + w, t.b - w), d - 0.056, d - 0.018, y, y + 0.05, c, M.bar, { caps: false });
    if (ch("ac") < P.ac && P.acType !== "window") condenser(g, (t.a + t.b) / 2, t.p - 0.72, f, id);
  }
  function brackets(g, us, y, d, drop = 0.3) { for (const u of us) { const s = g.st(u - 0.001, u + 0.001)[0]; mb.beam(at(s, 0, y - 0.02), at(s, d, y - 0.02), 0.035, col.steel); mb.beam(at(s, 0, y - drop), at(s, d * 0.85, y - 0.03), 0.03, col.steel); } }
  function condenser(g, u, y, f, of) {
    const w = 0.8, h = 0.55;
    if (u - w / 2 < 0.05 || u + w / 2 > g.L - 0.05 || g.room(u - w / 2, u + w / 2, y) < 1 || !ask(plan(g.st(u - w / 2, u + w / 2), 0.02, 0.46), y - 0.32, y + h, "ac")) return false;
    mb.begin("air conditioner", f, { of });
    bar(g.st(u - w / 2, u + w / 2), 0.1, 0.42, y, y + h, [225, 226, 220], M.bar, { back: true }); face(g.st(u - w / 2 + 0.06, u + w / 2 - 0.26), 0.436, y + 0.06, y + h - 0.06, [70, 76, 80], M.louvre);
    brackets(g, [u - 0.28, u + 0.28], y, 0.42);
    return true;
  }
  function extras(g, t, S, y0, f, ch, o) {
    if (t.s === "small") { if (ch("ac") < P.ac * 0.5) condenser(g, (t.a + t.b) / 2, t.p - 0.72, f, o.id); return; }
    const w = t.b - t.a, pw = w / o.n; let hooded = false, busy = -1;
    if (P.hood === "each") { const a = max(t.a - 0.12, 0.03), b = min(t.b + 0.12, g.L - 0.03), T = g.st(a, b); if (ask(plan(T, 0.02, hoodD), t.q + 0.07, t.q + 0.16, "hood", ["rib"])) { mb.begin("hood", f, { of: o.id }); bar(T, 0, hoodD, t.q + 0.07, t.q + 0.16, col.trim, M.paint); hooded = true; } }
    if (!hooded && P.hood !== "line" && ch("shelter") < P.shelter) {
      const a = max(t.a - 0.15, 0.03), b = min(t.b + 0.15, g.L - 0.03), d = 0.65, T = g.st(a, b), h1 = min(t.q + 0.42, y0 + (g.v.fh || 3) - 0.06), h0 = h1 - 0.24;
      if (!g.arc && h0 > t.q && ask(plan(T, 0.02, d), t.q - 0.05, h1 + 0.03, "shelter", ["rib"])) sheet(g, a, b, d, h0, h1, f, o.id, ch("tone"));
    }
    if (!g.arc && w > 1.3 && ch("ac") < P.ac && P.acType !== "split" && (P.acType === "window" || ch("kind") < 0.55)) {
      const i = ch("where") < 0.5 ? 0 : o.n - 1, u = clamp(t.a + pw * (i + 0.5), t.a + 0.36, t.b - 0.36);
      if (g.room(u - 0.3, u + 0.3, t.p) > 1 && ask(plan(g.st(u - 0.31, u + 0.31), 0.02, 0.42), t.p - 0.2, t.p + 0.46, "ac")) {
        busy = i; mb.begin("air conditioner", f, { of: o.id }); bar(g.st(u - 0.31, u + 0.31), -0.11, 0.4, t.p + 0.03, t.p + 0.45, [226, 226, 218], M.bar, { back: true });
        face(g.st(u - 0.25, u + 0.08), 0.416, t.p + 0.08, t.p + 0.4, [64, 70, 76], M.louvre); brackets(g, [u - 0.22, u + 0.22], t.p + 0.03, 0.36, 0.2);
      }
    } else if (!g.arc && ch("ac") < P.ac && P.acType !== "window" && P.sill > 0.8) condenser(g, clamp((t.a + t.b) / 2 + (ch("off") - 0.5) * w * 0.5, t.a + 0.4, t.b - 0.4), t.p - 0.72, f, o.id);
    if (g.arc) return;
    if (P.sill > 0.6 && w > 1 && ch("rack") < P.racks) rack(g, clamp((t.a + t.b) / 2 + (ch("roff") - 0.5) * w * 0.6, t.a + 0.55, t.b - 0.55), t.p - 0.07, min(1.1, w), f, ch, o.id);
    if (P.sill > 0.8 && w > 1.2 && ch("wash") < P.washing) washing(g, (t.a + t.b) / 2, t.p - 0.12, min(1.7, w), f, ch, o.id);
    for (let i = 0; i < o.n; i++) if (i !== busy && pw < 1.1 && ch("open" + i) < P.open) { openSash(g, t, i, pw, f, ch, o.id); break; }
  }
  function sheet(g, a, b, d, h0, h1, f, of, tone) {
    mb.begin("rain shelter", f, { of, w: +(b - a).toFixed(2), d });
    const n = max(4, round((b - a) / 0.16)), c = [[98, 128, 116], [150, 92, 78], [138, 146, 150], [104, 126, 150]][floor(tone * 3.99)], q = 0.025;
    for (let i = 0; i < n; i++) {
      const s = g.st(a + (b - a) * i / n, a + (b - a) * (i + 1) / n), l = i % 2 ? q : 0, r = i % 2 ? 0 : q, A = (y, j, k) => at(s[j], k ? d : 0.01, y + (k ? h0 : h1)), T = 0.012;
      const N = s[0].n, R = [N[1], -N[0]], tilt = (h1 - h0) / d, k = (r - l) / ((b - a) / n), up = [N[0] * tilt - R[0] * k, 1, N[1] * tilt - R[1] * k], L = hypot(...up), nn = up.map(v => v / L);
      mb.quad(A(l, 0, 1), A(r, 1, 1), A(r, 1, 0), A(l, 0, 0), nn, c, M.sheet); mb.quad(A(l - T, 0, 0), A(r - T, 1, 0), A(r - T, 1, 1), A(l - T, 0, 1), nn.map(v => -v), tint(c, 0.8), M.sheet);
      mb.quad(A(l - T, 0, 1), A(r - T, 1, 1), A(r, 1, 1), A(l, 0, 1), v3(N), c, M.sheet);
    }
    for (const [u, k] of [[a, -1], [b, 1]]) { const s = g.st(u - 0.0005, u + 0.0005)[0], R = [s.n[1] * k, -s.n[0] * k], p = [at(s, d, h0 - 0.012), at(s, 0.01, h1 - 0.012), at(s, 0.01, h1 + 0.012), at(s, d, h0 + 0.012)]; k > 0 ? mb.quad(...p, v3(R), c, M.sheet) : mb.quad(p[1], p[0], p[3], p[2], v3(R), c, M.sheet); }
    for (const u of [a + 0.12, b - 0.12]) { const s = g.st(u - 0.001, u + 0.001)[0], e = (k, o) => at(s, d * k, h1 + (h0 - h1) * k - o); mb.beam(e(0, 0.035), e(0.92, 0.035), 0.03, col.steel); mb.beam(at(s, 0, h0 - 0.16), e(0.8, 0.045), 0.025, col.steel); }
  }
  function rack(g, u, y, w, f, ch, of) {
    const a = u - w / 2, b = u + w / 2, d = 0.36, h = 0.3;
    if (a < 0.05 || b > g.L - 0.05 || g.room(a, b, y) < 1 || !ask(plan(g.st(a, b), 0.02, d + 0.02), y - h - 0.02, y + 0.35, "rack")) return;
    const id = mb.begin("rack", f, { of }), c = [88, 84, 80], B = (p, q, d0, d1, y0, y1) => bar(g.st(p, q), d0, d1, y0, y1, c, M.bar, { back: true }), t = 0.018;
    for (const y1 of [y - h, y - h / 2, y - t]) { B(a, b, d - t, d, y1, y1 + t); for (const p of [a, b - t]) B(p, p + t, 0, d - t, y1, y1 + t); }
    const n = max(3, round(w / 0.2)); for (let i = 0; i <= n; i++) { const p = a + (w - t) * i / n; B(p, p + t, d - t, d - 0.001, y - h + t, y - t); if (i && i < n) B(p, p + t, 0, d - t, y - h, y - h + t * 0.7); }
    const k = max(1, floor(w / 0.3)); for (let i = 0; i < k; i++) if (ch("pot" + i) < 0.8) pot(g, a + w * (i + 0.5) / k, y - h + t, 0.19, f, q => ch("p" + i + q), id);
  }
  function pot(g, u, y, d, f, ch, of) {
    mb.begin("plant", f, { of });
    const s = g.st(u - 0.001, u + 0.001)[0], c = at(s, d, 0), r = 0.075, h = 0.13, n = 7, clay = [[186, 96, 62], [170, 110, 80], [208, 200, 188]][floor(ch("c") * 2.99)], P0 = (k, R, Y) => [c[0] + cos(k / n * 2 * PI) * R, Y, c[2] - sin(k / n * 2 * PI) * R];
    for (let k = 0; k < n; k++) { mb.tri(P0(k, r * 0.72, y), P0(k + 1, r * 0.72, y), P0(k + 1, r, y + h), clay, M.paint); mb.tri(P0(k, r * 0.72, y), P0(k + 1, r, y + h), P0(k, r, y + h), clay, M.paint); mb.tri(P0(k, r, y + h), P0(k + 1, r, y + h), [c[0], y + h - 0.02, c[2]], [84, 62, 46], M.paint); }
    bush([c[0], y + h + 0.1, c[2]], 0.12, 0.14, ch, ch("b") < 0.7);
  }
  function bush(c, r, h, ch, bloom) {
    const n = 7, tone = 0.85 + ch("g") * 0.35, green = [92 * tone, 142 * tone, 70 * tone].map(round), fl = [[226, 88, 110], [240, 196, 70], [238, 236, 230], [196, 96, 190]][floor(ch("f") * 3.99)];
    const R = (k, l) => r * (0.78 + 0.44 * ch("r" + (k % n) + l)), pt = (k, l) => { const a = (k + l * 0.5) / n * 2 * PI; return [c[0] + cos(a) * R(k, l), c[1] + (l ? 0.42 : -0.32) * h * 1.3, c[2] - sin(a) * R(k, l)]; }, T = [c[0], c[1] + h, c[2]], B = [c[0], c[1] - h * 0.75, c[2]];
    for (let k = 0; k < n; k++) {
      const a = pt(k, 0), b = pt(k + 1, 0), d = pt(k, 1), e = pt(k + 1, 1), g2 = tint(green, 0.88 + 0.24 * ch("t" + k));
      mb.tri(B, b, a, tint(green, 0.7), M.leaf); mb.tri(a, b, d, g2, M.leaf); mb.tri(b, e, d, green, M.leaf); mb.tri(d, e, T, tint(g2, 1.12), M.leaf);
      if (bloom && ch("s" + k) < 0.55) { const o = [d[0], d[1] + 0.01, d[2]], q = 0.028; for (const [x, z] of [[q, 0], [0, q]]) { const w = [[o[0] - x, o[1] - q, o[2] - z], [o[0] + x, o[1] - q, o[2] + z], [o[0] + x, o[1] + q, o[2] + z], [o[0] - x, o[1] + q, o[2] - z]]; mb.tri(w[0], w[1], w[2], fl, M.leaf); mb.tri(w[0], w[2], w[3], fl, M.leaf); mb.tri(w[2], w[1], w[0], fl, M.leaf); mb.tri(w[3], w[2], w[0], fl, M.leaf); } }
    }
  }
  function washing(g, u, y, w, f, ch, of) {
    const a = u - w / 2, b = u + w / 2, d = 0.52;
    if (a < 0.05 || b > g.L - 0.05 || g.room(a, b, y) < 1.4 || !ask(plan(g.st(a, b), 0.02, d + 0.06), y - 0.72, y + 0.05, "washing")) return;
    mb.begin("washing", f, { of });
    for (const p of [a + 0.03, b - 0.03]) { const s = g.st(p - 0.001, p + 0.001)[0]; mb.beam(at(s, 0, y - 0.14), at(s, d + 0.02, y), 0.022, col.steel); }
    const s = g.st(a + 0.005, b - 0.005); mb.beam(at(s[0], d, y + 0.012), at(s[1], d, y + 0.012), 0.022, [170, 172, 170]);
    let p = a + 0.12, i = 0; const C = [[214, 224, 232], [66, 88, 140], [206, 82, 78], [240, 214, 120], [112, 160, 140], [54, 58, 66], [232, 170, 180]];
    while (p < b - 0.4) { const q = 0.24 + 0.24 * ch("w" + i), h = 0.34 + 0.32 * ch("h" + i), c = C[floor(ch("k" + i) * 6.99)], S = g.st(p, min(p + q, b - 0.05)); bar(S, d - 0.008, d + 0.008, y - h, y + 0.005, c, M.cloth, { back: true }); p += q + 0.05 + 0.1 * ch("v" + i++); }
  }
  function openSash(g, t, i, pw, f, ch, of) {
    const left = ch("l" + i) < 0.5, u = t.a + pw * (left ? i : i + 1) + (left ? 0.03 : -0.03), y0 = t.p + 0.06, y1 = P.transom && t.q - t.p > 1.05 ? t.p + (t.q - t.p) * 0.7 - 0.01 : t.q - 0.06, w = pw - 0.07, k = left ? 1 : -1, a = 1.05;
    const s = g.st(clamp(u, 0.01, g.L - 0.01) - 0.001, clamp(u, 0.01, g.L - 0.01) + 0.001)[0], R = [s.n[1], -s.n[0]], q = (x, z = 0) => [s.p[0] + R[0] * k * x * cos(a) + s.n[0] * (x * sin(a) + 0.01 + z), s.p[1] + R[1] * k * x * cos(a) + s.n[1] * (x * sin(a) + 0.01 + z)];
    const A = q(0.02), B = q(w), nx = [-(B[1] - A[1]), B[0] - A[0]], l = hypot(...nx), n = [nx[0] / l * 0.018, nx[1] / l * 0.018], Q = [[A[0] - n[0], A[1] - n[1]], [B[0] - n[0], B[1] - n[1]], [B[0] + n[0], B[1] + n[1]], [A[0] + n[0], A[1] + n[1]]];
    if (g.room(max(t.a, u - pw), min(t.b, u + pw), y0) < 1.6 || !ask([Q], y0, y1, "sash")) return;
    mb.begin("sash", f, { of });
    const V = (p, y) => [p[0], y, p[1]], c = col.frame;
    for (const y of [y0 + 0.025, y1 - 0.025]) mb.beam(V(A, y), V(B, y), 0.045, c);
    for (const p of [A, B]) mb.beam(V(p, y0 + 0.048), V(p, y1 - 0.048), 0.045, c);
    const N = [nx[0] / l, 0, nx[1] / l]; mb.quad(V(A, y0 + 0.05), V(B, y0 + 0.05), V(B, y1 - 0.05), V(A, y1 - 0.05), N, col.glass, M.glass); mb.quad(V(B, y0 + 0.05), V(A, y0 + 0.05), V(A, y1 - 0.05), V(B, y1 - 0.05), N.map(v => -v), col.glass, M.glass);
  }

  // --- 5. put it together
  const spans = v => v.gr = groups(v);
  V.forEach(spans);
  const slot = (kind, S, d, y0, y1, f, more = {}, tag = {}) => {                           // a marked place for artwork
    const [c, row, name] = MARK[kind], a = S[0], b = S[S.length - 1], w = b.u - a.u; mb.begin(kind, f, { w: +w.toFixed(2), h: +(y1 - y0).toFixed(2), ...more });
    const A = at(a, d, y0), B = at(b, d, y0), r = [(B[0] - A[0]) / hypot(B[0] - A[0], B[2] - A[2]), 0, (B[2] - A[2]) / hypot(B[0] - A[0], B[2] - A[2])];
    mb.quad(A, B, at(b, d, y1), at(a, d, y1), v3(a.n), rgb(c), M.mark, [[0, row], [w, row], [w, row + y1 - y0], [0, row + y1 - y0]].map(([u, q], i) => [i === 1 || i === 2 ? 1 : 0, row + (i > 1 ? 0.999 : 0.001)]));
    mb.slots.push({ kind: name, corner: A.map(v => +v.toFixed(3)), right: r.map(v => +v.toFixed(4)), normal: v3(a.n).map(v => +v.toFixed(4)), w: +hypot(B[0] - A[0], B[2] - A[2]).toFixed(3), h: +(y1 - y0).toFixed(3), ...tag });
  };
  const shopV = V[0], boundaries = [];
  // ribs and pipes go first: they run over many floors, the rest finds its place round them
  const layouts = new Map(), body0 = V.filter(v => v.kind === "body");
  for (const v of V.slice(1)) for (const g of v.gr) {
    const front = v.kind === "podium" ? P.podFront : null, likeFront = g.front;
    let cells;
    if (v.kind === "podium") {                                                  // a podium shows the same face on every side that has air in front of it
      const airy = g.street || g.room(g.L * 0.3, g.L * 0.7, v.y0 + 2) > 4, n = max(1, round((g.L - 0.5) / 7)), c = (g.L - 0.5) / n;
      cells = !airy ? layout(g, "small", "same", 2.7, 0.6) : front === "windows" ? layout(g, "pair", "same", 5, 0.5) : g.L > 1.4 ? Array.from({ length: n }, (_, i) => ({ u0: 0.25 + i * c + (i ? 0.15 : 0), u1: 0.25 + (i + 1) * c - (i < n - 1 ? 0.15 : 0), style: front })) : [];
    }
    else if (likeFront) cells = layout(g, P.flat, P.second, P.flatW, P.pier);
    else cells = P.sides === "blank" ? [] : layout(g, "small", "same", 2.7, max(0.6, min(P.pier, 1)));
    layouts.set(g, cells);
  }
  for (const v of body0) for (const g of v.gr) {
    const cells = layouts.get(g), us = [];
    if (!g.arc) { for (let i = 1; i < cells.length; i++) us.push(cells[i].u0); if (cells.length) us.push(max(0.18, cells[0].u0 - 0.17), min(g.L - 0.18, cells[cells.length - 1].u1 + 0.17)); }
    const start = u => { let y = v.y0; for (const s of g.e ? g.e.looks : []) if (abs(s.u - u) < 0.6) for (const [t, tp, ft] of s.hits) if (ft > v.y1 - 0.5) continue; else if (t < 0.9 && isFinite(tp)) y = max(y, tp + 0.05); else if (t < 0.9 && tp === Infinity) y = 1e9; return y; };
    if (P.ribs > 0.02 && g.front) for (const u of us) {
      const y0 = max(start(u), v.y0), y1 = v.y1; if (y1 - y0 < 3 || u < 0.17 || u > g.L - 0.17) continue;
      if (ask(plan(g.st(u - 0.13, u + 0.13), 0.02, P.ribs), y0, y1, "rib")) { mb.begin("rib", 0, { d: P.ribs }); ribEnds.push(...g.st(u - 0.13, u + 0.13).map(s => s.p)); bar(g.st(u - 0.13, u + 0.13), 0, P.ribs, y0 + (y0 > v.y0 ? 0 : 0.002), y1 - 0.002, tint(col.trim, 0.97), M.paint); }
    }
    if (P.pipes > 0 && !(P.ribs > 0.02 && g.front) && !g.arc) {
      const room_ = i => i ? (P.flat === "strip" && g.front ? 0 : 1) : 1;
      const list = g.front ? us.slice(0, -2).filter((_, i) => room_(i + 1) && P.winW < 0.93) : us.length ? [...us.slice(0, -2), us[us.length - 1]] : [g.L / 2];
      for (const u of list) if (chance("pipe", g.id, u.toFixed(1)) < P.pipes * (g.front ? 0.5 : 1) && u > 0.2 && u < g.L - 0.2) {
        const y0 = start(u), y1 = v.y1 - 0.12; if (y1 - y0 < 4) continue;
        if (ask(plan(g.st(u - 0.07, u + 0.07), 0.02, 0.17), y0, y1, "pipe")) pipe(g, u, y0, y1);
      }
    }
  }
  function pipe(g, u, y0, y1) {
    mb.begin("pipe", 0);
    const s = g.st(u - 0.001, u + 0.001)[0], c = at(s, 0.1, 0), r = 0.055, n = 6, tone = [[126, 130, 128], [196, 192, 180], [110, 98, 90]][floor(chance("tone") * 2.99)];
    const ring_ = (R, a, b) => { for (let k = 0; k < n; k++) { const p = k / n * 2 * PI, q = (k + 1) / n * 2 * PI, A = [cos(p), 0, -sin(p)], B = [cos(q), 0, -sin(q)], X = (v, y) => [c[0] + v[0] * R, y, c[2] + v[2] * R]; mb.quad(X(A, a), X(B, a), X(B, b), X(A, b), [A, B, B, A], tone, M.bar); if (R > r) for (const [y, w] of [[b, 1], [a, -1]]) w > 0 ? mb.tri(X(A, y), X(B, y), [c[0], y, c[2]], tone, M.bar) : mb.tri(X(B, y), X(A, y), [c[0], y, c[2]], tone, M.bar); } };
    ring_(r, y0, y1); { const m0 = [c[0], y0, c[2]]; for (let k = 0; k < n; k++) { const X = q => [c[0] + cos(q / n * 2 * PI) * r, y0, c[2] - sin(q / n * 2 * PI) * r]; mb.tri(X(k + 1), X(k), m0, tone, M.bar); } const m = [c[0], y1, c[2]]; for (let k = 0; k < n; k++) { const X = q => [c[0] + cos(q / n * 2 * PI) * r, y1, c[2] - sin(q / n * 2 * PI) * r]; mb.tri(X(k), X(k + 1), m, tone, M.bar); } }
    for (let y = y0 + 1.4; y < y1 - 0.4; y += 3) ring_(0.075, y, y + 0.12);
  }
  // columns, only those that stand in the survey, and only where they are free of the shops
  for (const c of site.posts || []) {
    const q = outward(c.ring), m = [(q[0][0] + q[2][0]) / 2, (q[0][1] + q[2][1]) / 2], fat = max(1, 0.6 / min(hypot(q[1][0] - q[0][0], q[1][1] - q[0][1]), hypot(q[2][0] - q[1][0], q[2][1] - q[1][1]))), Q = q.map(p => [m[0] + (p[0] - m[0]) * fat, m[1] + (p[1] - m[1]) * fat]);      // the survey's posts are thinner than what is built
    if (!V[1] || !inside(m, ring) || shopRing === ring || inside(m, shopRing) || !ask([Q], foot, yG - 0.02, "column")) continue;
    mb.begin("column", 0, { survey: 1 }); mb.block(Q, foot, yG, col.base, M.paint, null, true);
  }
  // canopy over the shops
  if (P.canopy > 0.15) {
    const cd = P.canopy + 0.013, over = V[1] || V[0], W = over.W.map((e, i) => ({ ...e, street: flags[i].street }));
    for (const { S, closed } of lines(W, cd, yG, e => e.street)) if (ask(plan(S, 0.02, cd), yG - 0.02, yG + 0.16, "canopy", ["rib"])) { mb.begin("canopy", 0, { d: P.canopy }); bar(S, 0, cd, yG - 0.02, yG + 0.16, col.trim, M.paint, { caps: !closed }); }
  }
  // the shops
  let doors = 0;
  // rule 25: the first door is the main entrance, as wide as the building is tall; the others are plain stair doors. A narrower one is tried where a wide one has no room
  // a podium counts as tall as the tower that stands on it: the map has them as two buildings
  const rise_ = max(realHeight(site), ...others.filter(o => o.foot > -1e8 && o.ring.filter(p => inside(p, ring)).length > o.ring.length / 2).map(o => o.top - gMax)), LEVEL = 0.35, doorWidths = () => doors ? [1.05] : rise_ < 34 ? [1.05] : rise_ < 62 ? [1.75, 1.4, 1.05] : [2.4, 1.9, 1.5, 1.05];      // LEVEL: m the pavement may fall along a door
  const STEP = 1, NARROW = 2.6 + 0.28;                                             // m between a shop's floor and the pavement at its low end; the narrowest shop with its pier
  const level = (g, u) => { const v = clamp(u, 0, g.L - 0.001), x = xz(g.st(v, v + 0.001)[0], 0.5); return ground(x[0], x[1]); }, drop = (g, a, b) => { const l = [0, 0.25, 0.5, 0.75, 1].map(q => level(g, a + (b - a) * q)); return max(...l) - min(...l); };
  const steepest = (g, w) => { let d = 0; for (let u = 0; u + w <= g.L + 1e-6; u += 0.5) d = max(d, drop(g, u, u + w)); return d; };
  const houses = g => { const m = xz(g.st(g.L / 2, g.L / 2 + 0.001)[0], 0); return others.filter(o => { const A = abs(area(o.ring)); return A > 25 && A < 160 && ringDist(m, o.ring) < 25 + g.L / 2; }).length; };      // small plots nearby: a street of shop houses
  /** The flight of steps, or the ledge across the pavement, in front of a front at u, or null. It looks across the first pavement met and at least as far out as an awning reaches; u may lie past the ends of the front. */
  const stepAt = (g, u) => {
    if (!site.flight) return null; const v = clamp(u, 0, g.L - 0.001), s = g.st(v, v + 0.001)[0], e = u - v, q = d => { const x = xz(s, d); return [x[0] + s.n[1] * e, x[1] - s.n[0] * e]; }; let end = 2;
    for (let d = 0.1, met = false; d <= end + 1e-6; d += 0.15) { const x = q(d), f = site.flight(...x, [s.n[1], -s.n[0]]); if (f) return f; const k = site.kind(...x); if (k === 1) return null; if (!met && (k === 2 || k === 6)) { met = true; end = max(d + 0.9, 1.2); } } return null;
  };
  const CLEAR = 0.3;                                                               // from the edge of the steps to anything of a shop: opening, frame, name board, awning
  /** A shop or a door may stand from a to b only if the whole of it, and CLEAR on both sides, has no step in front. */
  const fits = (g, a, b) => { const l = a - CLEAR + 0.03, n = ceil((b - a + 2 * CLEAR - 0.06) / 0.05); for (let i = 0; i <= n; i++) if (stepAt(g, l + (b - a + 2 * CLEAR - 0.06) * i / n)) return false; return true; };
  /** What runs along the foot of a front: landings (or plain level pavement), and flights of steps with their rise. Any step, however short, ends a landing. */
  const beside = g => {
    const n = max(1, round(g.L / 0.05)), out = []; for (let i = 0; i < n; i++) { const steps = !!stepAt(g, (i + 0.5) * g.L / n), l = out[out.length - 1], b = (i + 1) * g.L / n; if (l && l.steps === steps) l.b = b; else out.push({ steps, a: i * g.L / n, b }); }
    for (const r of out) if (r.steps) r.rise = drop(g, r.a, r.b); return out;
  };
  const gr0 = shopV.gr.slice().sort((a, b) => b.L - a.L), fronts = [];
  const above = m0 => { const fh = P.floorH, rows = []; for (let y = yG - fh; y + P.sill >= m0; y -= fh) rows.unshift([y + P.sill, min(y + P.sill + P.winH, y + fh - 0.28)]); const m1 = min((rows.length ? rows[0][0] - 0.5 : yG - 0.35), m0 + 1.5); if (m1 - m0 > (rows.length ? 1.1 : 0.5)) rows.unshift([m0, m1]); return rows; };
  for (const g of gr0) {
    const holes = [], fill = [], bare = [];
    // a shop needs a pavement at its door: a front on a stair street or a planted slope has none, and a long front of a large plot on a steep street stands on a plain wall (photos of block_-1_3, README)
    const lean = drop(g, 0, g.L), paved = !site.kind || [0.1, 0.3, 0.5, 0.7, 0.9].filter(q => {
      const t = g.st(g.L * q, g.L * q + 0.001)[0], k = d => site.kind(...xz(t, d)), near = [0.8, 1.6, 2.4, 3.2].map(k), road = near.includes(1) || [4, 5, 6, 7, 8, 10, 12].some(d => k(d) === 1);
      return near.some(c => c === 1 || c === 2) && (road || A0 < 180) || near.includes(7) && road;      // steps in a pavement beside a road still lead to shops; a path with no road beside it has them only at small plots
    }).length > 2;
    const plain = P.front === "plain" || P.front === "auto" && g.street && (!paved || lean > 2.5 && lean / g.L > 0.13 && g.L > 13 && A0 > 180 && houses(g) < 8);
    if (g.street && !up && !g.arc && g.L > 1.7 && !plain) {
      const pier = 0.28, runs = beside(g), wantDoor = doors < ceil(A0 / 260) && (g.L > 5.5 || runs.length > 1 || !doors && g.L > 4.2) ? 1 : 0, dw = 1.05;
      const place = (kind, a, b, i, edge = 0, ask_ = false) => {  // ask_: only says if it can stand there.                                // edge: how far from its sides the floor is measured, so that a step beside a landing does not count
        const k = b - a, over = [0, 0.25, 0.5, 0.75, 1].map(q => a + edge + (k - 2 * edge) * q);
        let gy = -1e9; for (const u of over) { const s = g.st(u, min(u + 0.001, g.L))[0]; for (const d of [0.1, 0.35, 0.6]) gy = max(gy, ground(...xz(s, d))); }
        if (!fits(g, a, b)) return false;
        if (edge) { let low = gy; for (const u of over) { const s = g.st(u, min(u + 0.001, g.L))[0]; low = min(low, ground(...xz(s, 0.35))); } for (const u of [a, b]) for (const d of [0.12, 0.35]) { const s = g.st(u, min(u + 0.001, g.L))[0], x = xz(s, d); if (!site.kind(...x)) gy = max(gy, ground(...x)); } if (gy - low > STEP) return false; }      // a strip of bare land between the landing and the wall does count
        const H = yG - gy; if (H < 2.75 || k < 0.7 || drop(g, a + edge, b - edge) > STEP || g.room(a, b, gy) < 1.2 || kind === "door" && drop(g, a, b) > LEVEL) return false;
        if (ask_) return true;
        const nameH = kind === "door" ? 0 : clamp((H - 2.2) * 0.55, 0.5, 0.95), t = min(gy + 2.95, yG - 0.18 - nameH - 0.12, yG - 0.4);
        // over the name board: the floors that a slope lays bare, each level with the floors above; or, where no whole floor fits, a low band of windows
        const rows = above(t + 0.12 + nameH + 0.25); holes.push([a, b, gy - 0.02, t, rows]); fill.push({ kind, a, b, gy, t, nameH, i, rows, main: kind === "door" && !doors }); if (kind === "door") doors++; return true;
      };
      if (runs.length === 1 && !runs[0].steps) {                                   // no steps in front: shops side by side
        const lay = d => { const free = g.L - pier - (d && d + pier); let n = max(1, round(free / P.shopW)); for (const m = floor(free / NARROW); n < m && steepest(g, free / n - pier) > STEP; n++); return { d, n, w: free / n - pier }; };      // on a steep street the shops are narrower, so each has a level floor
        let L = null, spot = 0;
        if (wantDoor) for (const d of doorWidths()) {                              // between which shops: near the place the dice give, where the pavement is level enough
          const l = lay(d), m = clamp(round(l.n / 2 + (chance("door") - 0.5) * l.n), 0, l.n); if (d > dw && l.w < NARROW - pier) continue;
          const j = Array.from({ length: l.n + 1 }, (_, k) => k).sort((a, b) => abs(a - m) - abs(b - m) || a - b).find(k => { const a = pier + k * (l.w + pier); return place("door", a, a + d, k, 0, true); }); if (j != null) { L = l; spot = j; break; }
        }
        L ??= lay(0); const { w, n } = L, order = Array(n).fill("shop"); if (L.d) order.splice(spot, 0, "door");
        let p = pier;
        for (const [i, kind] of order.entries()) { const a = p, b = p + (kind === "door" ? L.d : w); p = b + pier; boundaries.push([g, b + pier / 2]); if (!place(kind, a, b, i)) bare.push([a, b]); }
      }
      else {                                                                       // steps in the pavement come first: shops and doors only on the landings between them, street windows beside the flights
        const SMALL = 1.6, inset = (r, e) => { const a = r.a < 0.01 ? pier : r.a + e, b = r.b > g.L - 0.01 ? g.L - pier : r.b - e; return { a, b, w: b - a }; };
        const bays = runs.map(r => ({ ...r, ...inset(r, r.steps ? pier / 2 : CLEAR), wide: inset(r, pier / 2), end: r.b })), flat = bays.filter(r => !r.steps);      // wide: what a window may use
        const EDGE = 0.2, big = flat.filter(r => r.w >= SMALL), door = (r, d, at) => { const a = at === "mid" ? (r.a + r.b - d) / 2 : at === "low" ? r.a : r.b - d; return d <= r.w && place("door", a, a + d, 0, min(EDGE, d / 4), true) ? { r, a, d, at } : null; };
        // the door takes a landing too short for a shop, or an end of a long one, or a whole landing if there are others for the shops
        const tries = [...flat.filter(r => r.w >= 0.95 && r.w < SMALL).sort((x, y) => y.w - x.w).map(r => [r, "mid"]), ...flat.filter(r => r.w >= SMALL + dw + pier).sort((x, y) => y.w - x.w).flatMap(r => [[r, "low"], [r, "high"]]), ...(big.length > 1 ? big.slice().sort((x, y) => x.w - y.w).map(r => [r, "mid"]) : [])];
        let spot = null; if (wantDoor) for (const [r, at] of tries) if (spot = doorWidths().map(d => at === "mid" ? min(d, max(r.w, 0.95)) : d).filter(d => at === "mid" || d <= max(dw, r.w - NARROW)).map(d => door(r, d, at)).find(Boolean)) break;
        let i = 0;
        const street = (a, b) => {                                                 // sill and head level, above the highest step beside it
          if (b - a < 0.7) return false; const gy = max(...[0, 0.2, 0.4, 0.6, 0.8, 1].map(q => { const u = a + (b - a) * q, s = g.st(u, min(u + 0.001, g.L))[0]; return max(...[0.35, 0.8, 1.2].map(d => ground(...xz(s, d)))); })), y0 = gy + 0.5, t = min(gy + 2.6, yG - 0.4);
          if (t - y0 < 1 || g.room(a, b, y0) < 0.9) return false; const rows = above(t + 0.4); holes.push([a, b, y0, t, rows]); fill.push({ kind: "street", a, b, gy: y0, t, nameH: 0, i: i++, rows }); return true;
        };
        const put_ = (kind, a, b) => { if (place(kind, a, b, i, min(EDGE, (b - a) / 4))) i++; else if (!street(a, b)) bare.push([a, b]); };
        for (const r of bays) {
          if (r.wide.w < 0.5) continue; if (r.end < g.L - 1) boundaries.push([g, r.end]);
          if (r.steps) { const n = max(1, ceil((r.w + pier) / 3.4), ceil((r.rise - 0.1) / 0.95)), w = (r.w + pier) / n - pier; if (w < 0.7) { bare.push([r.a, r.b]); continue; } for (let k = 0; k < n; k++) { const a = r.a + k * (w + pier); if (!street(a, a + w)) bare.push([a, a + w]); } }
          else if (spot && r === spot.r && spot.at === "mid") put_("door", spot.a, spot.a + spot.d);
          else if (r.w >= SMALL) {
            let a = r.a, z = r.b; if (spot && r === spot.r) { put_("door", spot.a, spot.a + spot.d); if (spot.at === "low") a += spot.d + pier; else z -= spot.d + pier; }
            const free = z - a + pier; let n = max(1, min(round(free / P.shopW), floor(free / (SMALL + pier)))); for (const m = floor(free / (SMALL + pier)), a0 = a; n < m && Array.from({ length: n }, (_, k) => drop(g, a0 + k * free / n, a0 + (k + 1) * free / n - pier)).some(d => d > 0.45); n++);      // narrow enough that no floor hangs high over its landing
            const w = free / n - pier; for (let k = 0; k < n; k++, a += w + pier) { if (k) boundaries.push([g, a - pier / 2]); put_("shop", a, a + w); }
          }
          else if (!street(r.wide.a, r.wide.b)) bare.push([r.wide.a, r.wide.b]);      // a landing too short for a shop
        }
      }
    }
    else if (!up && g.L > 1.4) {                                                 // no shops: a plain wall, with one door if the building has none yet
      const w = g.street ? 3.6 : 3, e = g.street ? 0.35 : 0.5, n = max(1, round((g.L - 2 * e) / w)), c = (g.L - 2 * e) / n;
      for (let i = 0; i < n; i++) bare.push([e + i * c, e + (i + 1) * c]);
      if (g.street && plain) for (const steep of [false, true]) if (!doors) for (const i of bare.map((_, i) => i).sort((a, b) => abs(a - n / 2) - abs(b - n / 2))) {      // steep: rather a door on a slope than a building without one
        const m = (bare[i][0] + bare[i][1]) / 2, floor_ = d => max(...[0, 0.5, 1].map(q => level(g, m + d * (q - 0.5)))), can = d => c >= d + 0.8 && yG - floor_(d) >= 2.75 && drop(g, m - d / 2, m + d / 2) <= (steep ? 0.5 : LEVEL) && g.room(m - d / 2, m + d / 2, floor_(d)) >= 1.2 && fits(g, m - d / 2, m + d / 2);      // never beside a flight of steps
        const d = doorWidths().map(d => max(d, 1.1)).find(can); if (!d) continue; const a = m - d / 2, b = m + d / 2, gy = floor_(d);
        const t = min(gy + (d > 1.2 ? 2.95 : 2.4), yG - 0.3); const rows = []; for (let y = yG - P.floorH; y + 1.15 > t + 0.5; y -= P.floorH) if (g.room(a, b, y) >= 0.9) rows.unshift([y + 1.15, y + 2.1]);      // the floors over the door have their windows too
        holes.push([a, b, gy - 0.02, t, rows]); fill.push({ kind: "door", a, b, gy, t, nameH: 0, i, rows, main: !doors }); doors++; bare.splice(i, 1); break;
      }
    }
    fronts.push({ g, holes, fill, bare, plain });
  }
  const shops = align(fronts);
  for (const { g, holes, fill, bare, plain } of fronts) {
    let u = 0;
    for (const [i, [a0, b0]] of bare.entries()) {                                 // openings high in the wall, level with the floors above, on every floor the slope lays bare
      const gy = max(...[0, 0.25, 0.5, 0.75, 1].map(q => level(g, a0 + (b0 - a0) * q))), rows = []; let span = [a0, b0];
      for (let y = yG - P.floorH, k = 0; y + 1.15 >= gy + 1.9 && k < 12; y -= P.floorH, k++) { const q = open_(g, a0 + 0.15, b0 - 0.15, y, 0.9, 0.6); if (!q) continue; const w = [max(q[0], span[0]), min(q[1], span[1])]; if (w[1] - w[0] < 0.6) continue; span = w; rows.unshift([y + 1.15, y + 2.1]); }
      if (!rows.length) continue;
      const m = (span[0] + span[1]) / 2, w = min(span[1] - span[0], plain ? (b0 - a0) * 0.62 : 1), a = m - w / 2, b = m + w / 2; if (w < 0.5) continue;
      holes.push([a, b, rows[0][0], rows[0][1], rows.slice(1)]); fill.push({ kind: "bare", a, b, i, rows });
    }
    holes.sort((a, b) => a[0] - b[0]);
    mb.begin("shop wall", 0);
    const put = (a, b, p, q) => {
      if (b - a < 1e-3 || q - p < 1e-3) return;
      if (!plain) return face(g.st(a, b), 0, p, q, col.base, P.podium && mat !== M.paint ? M.stone : M.paint);
      for (let k = floor((yG - q) / 0.9 + 1e-6), t = q; t > p + 1e-3; k++) { const l = max(p, yG - (k + 1) * 0.9); if (t - l > 1e-3) face(g.st(a, b), 0, l, t, tint(col.base, k % 2 ? 0.93 : 1), M.stone); t = l; }      // level courses, counted down from the floor above
    };
    for (const [a, b, p, q, z] of holes) { put(u, a, foot, yG); put(a, b, foot, p); let v = q; for (const [c, d] of z) { put(a, b, v, c); v = d; } put(a, b, v, yG); u = b; }
    put(u, g.L, foot, yG);
    if (plain && P.canopy < 0.15 && !deep.some(Boolean) && g.L > 1.4) { const S = g.st(0.03, g.L - 0.03); if (ask(plan(S, 0.02, 0.14), yG - 0.2, yG - 0.02, "ledge", ["ledge", "rib"])) { mb.begin("ledge", 0); bar(S, 0, 0.14, yG - 0.2, yG - 0.02, col.trim, M.paint); } }
    for (const s of fill) {
      const S = g.st(s.a, s.b), r = 0.14, y0 = s.gy - 0.02, c = tint(col.base, 0.8);
      if (s.kind === "bare") { for (const [j, [p, q]] of s.rows.entries()) if (plain && !j) louvre(S, p, q, 0, col.dark); else pane(S, p, q, 0, 90 + s.i + 40 * j, { g, u0: s.a, wallMat: M.paint, wallCol: col.base, transom: false, pane: 0.9 }); continue; }
      mb.begin("pier", 0); const A = S[0], B = S[1];
      mb.quad(at(A, -r, s.t), at(B, -r, s.t), at(B, 0, s.t), at(A, 0, s.t), [0, -1, 0], c, M.paint); mb.quad(at(A, 0, y0), at(B, 0, y0), at(B, -r, y0), at(A, -r, y0), [0, 1, 0], c, M.paint);
      jambs(A, B, r, y0, s.t, c);
      slot(s.kind, S, -r, y0, s.t, 0, {}, s.kind === "door" ? { main: s.main, tall: +rise_.toFixed(1) } : s.n == null ? {} : { place: s.n });
      if (s.kind === "street" && ask(plan(S, 0.02, 0.1), y0 - 0.08, y0, "sill")) { mb.begin("sill", 0); bar(g.st(s.a - 0.05, s.b + 0.05), 0, 0.09, y0 - 0.09, y0 - 0.01, col.trim, M.paint); }
      for (const [j, [p, q]] of s.rows.entries()) pane(S, p, q, 0, 90 + s.i + 40 * j, { g, u0: s.a, wallMat: M.paint, wallCol: col.base });
    }
  }
  for (const q of shops) for (const l of q.levels) { boards(q, l); cloths(q, l); }
  /** Rule 23. A shop has one height: the openings end at one level and one board runs over all of them, whatever the pavement does (62 and 70 Peel Street, Pottinger Street: README).
      The highest floor decides, so a lower opening gets taller. Only where the floors differ by more than SPREAD does the shop go on at a second level. Shops side by side whose heights nearly agree take the same height.
      site.shops says which places make one shop: [{ places }]. Without it every place is a shop of its own. */
  function align(fronts) {
    const SPREAD = 1.1, LINE = 0.3, DOWN = 0.7, LOW_SHOP = 2.3, LOW_STREET = 1.5, all = []; let n = 0;
    for (const { g, fill, holes } of fronts) for (const s of fill) if (s.kind === "shop" || s.kind === "street") { s.n = n++; s.g = g; s.hole = holes.find(h => h[0] === s.a && h[1] === s.b); all.push(s); }
    const way = s => shopV.gr.indexOf(s.g) * 1000 + s.a, given = site.shops || all.map(s => ({ places: [s.n] }));
    const out = given.map(q => {
      let L = q.places.map(k => all[k]).sort((a, b) => way(a) - way(b)); const k = L.findIndex((s, i) => i && !touch(L[i - 1], s)); if (k > 0) L = [...L.slice(k), ...L.slice(0, k)];      // a shop may lie across the point where the walls start to be counted
      const levels = []; for (const s of L) { const l = levels[levels.length - 1], f = [...(l || []), s].filter(x => x.kind === "shop").map(x => x.gy); if (l && (!f.length || max(...f) - min(...f) <= SPREAD)) l.push(s); else levels.push([s]); }
      return { levels: levels.map(L => height({ L, F: L.filter(s => s.kind === "shop") })) };
    });
    // shops side by side
    const row = out.flatMap(q => q.levels).filter(l => l.F.length).sort((a, b) => way(a.L[0]) - way(b.L[0])); let run = [];
    const fits_ = R => { const t = max(...R.map(l => l.t)), h = min(...R.map(l => l.nameH)); return t - min(...R.map(l => l.t)) <= LINE && t <= yG - 0.3 - h + 1e-6 && R.every(l => rows_(l, t) || !rows_(l, l.t)); };
    const close = () => { if (run.length > 1) { const t = max(...run.map(l => l.t)), h = min(...run.map(l => l.nameH)); for (const l of run) { l.t = t; l.nameH = h; } } run = []; };
    for (const l of row) { if (run.length && (run[0].L[0].g !== l.L[0].g || !fits_([...run, l]))) close(); run.push(l); } close();
    for (const q of out) for (const l of q.levels) {
      for (const s of l.L) if (l.t - s.gy >= 1) { s.t = s.hole[3] = l.t; s.level = true; }      // a window high beside a flight of steps may start too high for the level of the shop: it keeps its own
      // one board over every opening that ends at this level, unless somebody on the steps would hit it
      l.over = []; if (l.F.length) for (const s of l.L) { const ok = s.level && (s.kind === "shop" || l.t - (s.gy - 0.5) > 2.35), c = l.over[l.over.length - 1]; if (!ok) { if (c && c.length) l.over.push([]); } else if (c && (!c.length || touch(c[c.length - 1], s))) c.push(s); else l.over.push([s]); }
      l.over = l.over.filter(c => c.some(s => s.kind === "shop")); const under = new Set(l.over.flat());
      for (const s of l.L) { const rows = above(s.t + (under.has(s) ? 0.12 + l.nameH + 0.25 : 0.4)); s.rows = rows; s.hole[4] = rows; }
    }
    return out;
    function height(l) {
      if (!l.F.length) { l.t = min(max(...l.L.map(s => s.t)), yG - 0.4); l.nameH = 0; return l; }
      l.nameH = min(...l.F.map(s => s.nameH)); const top = yG - 0.3 - l.nameH, floor_ = min(...l.F.map(s => s.gy)); l.t = max(...l.F.map(s => s.t));
      for (const s of l.L) if (s.kind === "street" && s.t > l.t && s.t - floor_ <= 2.95 + SPREAD) l.t = s.t;
      l.t = min(l.t, top); if (rows_(l, l.t)) return l;
      // so high, the board would take the windows over the shop: it goes down until they fit again, if every opening stays tall enough
      const least = max(...l.L.map(s => s.gy + (s.kind === "shop" ? LOW_SHOP : LOW_STREET)));
      for (let t = l.t - 0.02; t >= max(least, l.t - DOWN); t -= 0.02) if (rows_(l, t)) { l.t = t; return l; }
      return l;
    }
    /** Do the openings of a level keep as many rows of windows above them as each would have with its own height? */
    function rows_(l, t) { return l.L.every(s => above(t + (s.kind === "shop" ? 0.12 + l.nameH + 0.25 : 0.4)).length >= (s.own ??= s.rows.length)); }
  }
  /** Does b go on where a ends, straight on or round an outer corner? */
  function touch(a, b) { return a.g === b.g ? b.a - a.b < 0.95 && b.a > a.a : !!corner(a.g, b.g) && a.g.L - a.b + b.a < 0.95; }
  /** The walls between two walls that meet at an outer corner: a rounded or a short cut-off piece. null: they do not meet so. */
  function corner(g, h) {
    const G = shopV.gr, n = G.length, o = []; let i = G.indexOf(g), last = g;
    for (let k = 0; k < 3; k++) { i = (i + 1) % n; const q = G[i], a = last.st(last.L - 0.002, last.L)[0], b = q.st(0, 0.002)[0], z = a.n[0] * b.n[1] - a.n[1] * b.n[0], c = a.n[0] * b.n[0] + a.n[1] * b.n[1]; if (Math.atan2(z, c) > 0.12 || c < -0.6) return null; if (q === h) return o; if (q.L > 0.95 && !q.arc) return null; o.push(q); last = q; }
    return null;
  }
  /** One path over openings side by side, on one wall or round corners, with the corners mitred. */
  function path(C, e) {
    const parts = []; for (const s of C) { const p = parts[parts.length - 1]; if (p && p.g === s.g) p.b = s.b; else { if (p) { p.b = p.g.L; for (const q of corner(p.g, s.g)) parts.push({ g: q, a: 0, b: q.L, extra: true }); } parts.push({ g: s.g, a: p ? 0 : s.a, b: s.b }); } }
    parts[0].a += e; parts[parts.length - 1].b -= e; for (const p of parts) p.S = p.g.st(p.a, p.b).map(s => ({ ...s }));
    for (let i = parts.length - 1; i >= 0; i--) if (parts[i].S.length < 2) parts.splice(i, 1);      // a sliver of a rounded corner
    for (let i = 1; i < parts.length; i++) { const A = parts[i - 1].S, B = parts[i].S, a = A[A.length - 1], b = B[0], x = A.length > 1 ? A[A.length - 2].n : a.n, y = b.n, k = 1 + x[0] * y[0] + x[1] * y[1], m = [(x[0] + y[0]) / k, (x[1] + y[1]) / k]; a.m = m; b.m = m; b.p = a.p; }
    return parts;
  }
  function boards(q, l) {
    const BOX = [44, 47, 51];                                                     // the metal of the box; the picture covers its front
    const put = C => {
      const parts = path(C, 0.02), y = l.t + 0.12, S = parts.flatMap(p => p.S), over = C.map(s => s.n); if (!ask(parts.flatMap(p => plan(p.S, 0.02, 0.2)), y, y + l.nameH, "board")) return false;
      mb.begin("pier", 0); const faced = p => !p.g.arc && hypot(p.S[1].p[0] - p.S[0].p[0], p.S[1].p[1] - p.S[0].p[1]) > 0.1;
      for (const p of parts) bar(p.S, 0, faced(p) ? 0.18 : 0.19, y, y + l.nameH, BOX, M.paint, { caps: false });      // as far out as the faces beside it
      const a = S[0], b = S[S.length - 1], c = BOX, y1 = y + l.nameH;
      mb.quad(at(a, 0, y), at(a, 0.18, y), at(a, 0.18, y1), at(a, 0, y1), [-a.n[1], 0, a.n[0]], c, M.paint); mb.quad(at(b, 0.18, y), at(b, 0, y), at(b, 0, y1), at(b, 0.18, y1), [b.n[1], 0, -b.n[0]], c, M.paint);
      for (const [i, p] of parts.entries()) if (faced(p)) {                          // a face for each straight wall; at a corner the faces meet
        const F = p.S.map(s => ({ ...s, p: [...s.p] })), k = 0.015, r_ = [F[1].p[0] - F[0].p[0], F[1].p[1] - F[0].p[1]], d = hypot(...r_);
        if (!i) F[0].p = F[0].p.map((v, j) => v + r_[j] / d * k); if (i === parts.length - 1) F[1].p = F[1].p.map((v, j) => v - r_[j] / d * k);
        slot("name", F, 0.19, y + k, y1 - k, 0, {}, { over, part: i });
      }
      return true;
    };
    for (const C of l.over) if (!put(C)) { const by = []; for (const s of C) if (by.length && by[by.length - 1][0].g === s.g) by[by.length - 1].push(s); else by.push([s]); for (const D of by) if (!put(D)) for (const s of D) if (s.kind === "shop") put([s]); }      // something stands in the way of the long board
  }
  function cloths(q, l) {                                                           // one awning over the fronts of a shop on a wall, or none if it would hang too low at one of them
    const low = s => !s.nameH || l.t - s.gy <= 2.55, F = l.F.filter(s => !l.F.some(q => q.g === s.g && low(q))); if (!F.length || !F.some(s => chance("awn", s.g.id, s.i) < P.awnings)) return;
    const by = []; for (const s of F) { const c = by[by.length - 1], k = c && c[c.length - 1]; if (c && k.g === s.g && s.a - k.b < 0.5) c.push(s); else by.push([s]); }
    for (const C of by) if (!awning(C[0].g, C[0].a + 0.03, C[C.length - 1].b - 0.03, l.t + 0.06, 1.05, C.map(s => s.n)) && C.length > 1) for (const s of C) awning(s.g, s.a + 0.03, s.b - 0.03, l.t + 0.06, 1.05, [s.n]);
  }
  function awning(g, a, b, y, d, over) {
    if (g.room(a, b, y) < d + 1 || !ask(plan(g.st(a, b), 0.02, d + 0.03), y - 0.78, y + 0.02, "awning")) return false;
    const S = g.st(a, b), h = y - 0.42, c = [[86, 128, 108], [176, 92, 74], [118, 132, 146], [196, 164, 110]][floor(chance("cloth", g.id, a.toFixed(1)) * 3.99)], n = S[0].n, k = hypot(0.42, d), N = [n[0] * 0.42 / k, d / k, n[1] * 0.42 / k], R = [n[1], 0, -n[0]], t = 0.012;
    mb.begin("awning", 0);
    const q = [at(S[0], d, h), at(S[1], d, h), at(S[1], 0.01, y), at(S[0], 0.01, y)], lo = p => [p[0], p[1] - t, p[2]];
    mb.quad(...q, N, c, M.cloth); mb.quad(lo(q[3]), lo(q[2]), lo(q[1]), lo(q[0]), N.map(v => -v), tint(c, 0.75), M.cloth);
    for (const [i, s] of [[0, -1], [1, 1]]) { const p = [at(S[i], d, h), at(S[i], 0.01, h), at(S[i], 0.01, y)]; mb.tri(p[0], p[1], p[2], tint(c, 0.9), M.cloth); mb.tri(p[2], p[1], p[0], tint(c, 0.9), M.cloth); }
    bar(S, d - 0.012, d + 0.004, h - 0.3, h, tint(c, 0.85), M.cloth, { back: true }); slot("awning", g.st(a + 0.05, b - 0.05), d + 0.014, h - 0.27, h - 0.03, 0, {}, { over }); return true;
  }
  // floors
  for (const v of V.slice(1)) {
    const f0 = (v.f0 || 0) + 1;
    for (let k = 0; k < v.n; k++) {
      const yb = v.y0 + k * v.fh, f = f0 + k;
      if (v.kind === "body" && P.ledge > 0.02 && k > 0) {
        const d = P.ribs > 0.02 ? min(P.ledge, P.ribs - 0.03) : P.ledge;
        if (d > 0.02) for (const { S, closed } of lines(v.W, d, yb, e => e.front)) if (ask(plan(S, 0.02, d), yb - 0.12, yb - 0.01, "ledge", ["rib", "pipe", "balcony"])) { mb.begin("ledge", f); bar(S, 0, d, yb - 0.12, yb - 0.01, col.trim, M.paint, { caps: !closed }); }
      }
      if (v.kind === "body" && P.hood === "line") {
        const y = min(yb + P.sill + P.winH, yb + v.fh - 0.28) + 0.07;
        if (y + 0.1 < yb + v.fh - 0.12) for (let { S, closed, one } of lines(v.W, hoodD, yb, e => e.front)) if ((!one || (S = overWindows(v, one, S, yb))) && ask(plan(S, 0.02, hoodD), y, y + 0.09, "hood", ["rib", "pipe"])) { mb.begin("hood", f, { d: hoodD }); bar(S, 0, hoodD, y, y + 0.09, col.trim, M.paint, { caps: !closed }); }
      }
      for (const g of v.gr) {
        const cells = layouts.get(g);
        if (v.kind === "podium" && cells[0] && (cells[0].style === "glass" || cells[0].style === "louvre")) podium(g, cells, yb, f, k); else storey(g, cells, yb, f, v.fh, g.id);
      }
    }
  }
  function podium(g, cells, y0, f, k) {
    const y1 = y0 + 4, h0 = y0 + 0.7, h1 = y1 - 0.45, bays = cells.map(c => { const q = open_(g, c.u0, c.u1, y0, 1.5, 1.2); return q && { u0: q[0], u1: q[1], style: c.style }; }).filter(Boolean); (g.open ??= []).push(...bays.map(c => [c.u0, c.u1, h0, h1])); mb.begin("wall", f);
    const w = (a, b, p, q) => { if (b - a > 1e-3) face(g.st(a, b), 0, p, q, tint(col.wall, 0.97), mat === M.paint ? M.stone : mat); }; let u = 0;
    for (const c of bays) { w(u, c.u0, y0, y1); w(c.u0, c.u1, y0, h0); w(c.u0, c.u1, h1, y1); u = c.u1; } w(u, g.L, y0, y1);
    bays.forEach((c, i) => {
      const S = g.st(c.u0, c.u1);
      if (c.style === "glass" && k % 2 === 0 || c.style === "louvre" && k % 2) pane(S, h0, h1, f, 1 + i, { g, u0: c.u0, kind: "glass wall", pane: 1.6, transom: false }); else louvre(S, h0, h1, f);
    });
  }
  function louvre(S, h0, h1, f, dark) {
    const r = 0.1, a = S[0], b = S[S.length - 1], c2 = dark || tint(col.trim, 0.82); mb.begin("louvre", f); face(S, -r, h0, h1, tint(c2, 0.6), M.louvre);
    for (let i = 1, n = max(3, round((h1 - h0) / 0.2)); i < n; i++) bar(S, -r + 0.01, -0.02, h0 + (h1 - h0) * i / n - 0.03, h0 + (h1 - h0) * i / n + 0.03, dark ? tint(c2, 1.5) : c2, M.bar, { caps: false });
    for (let i = 0; i + 1 < S.length; i++) { mb.quad(at(S[i], -r, h1), at(S[i + 1], -r, h1), at(S[i + 1], 0, h1), at(S[i], 0, h1), [0, -1, 0], c2, M.paint); mb.quad(at(S[i], 0, h0), at(S[i + 1], 0, h0), at(S[i + 1], -r, h0), at(S[i], -r, h0), [0, 1, 0], c2, M.paint); }
    jambs(a, b, r, h0, h1, c2);
  }
  // hanging signs: at the wall between two shops, over the canopy
  const within = (g, u) => shops.some(q => { const L = q.levels.flatMap(l => l.L).filter(s => s.g === g); return L.some(s => s.b < u) && L.some(s => s.a > u); });      // never in the middle of a shop (owner)
  const ends = g => fronts.find(f => f.g === g)?.fill.some(s => s.kind === "shop"), sideOf = g => { const s = g.st(0, 0.002)[0], n = s.n, r = [n[1], -n[0]]; return { o: s.p, n, r, L: g.L }; };
  // nor at a corner that a shop goes round: the sign would cut its name board in two
  const round_ = (g, u) => { const at = (h, v) => { const s = sideOf(h); return [s.o[0] + s.r[0] * v, s.o[1] + s.r[1] * v]; }, p = at(g, u); return shops.some(q => { const L = q.levels.flatMap(l => l.L), near = s => [s.a, s.b].some(v => { const c = at(s.g, clamp(v, 0, s.g.L)); return hypot(c[0] - p[0], c[1] - p[1]) < 1.6; }); return L.some(s => s.g === g && near(s)) && L.some(s => s.g !== g && near(s)); }); };
  if (!site.shops) for (const [g, u] of boundaries) if (u > 0.4 && !within(g, u) && u < g.L - 0.4 && chance("sign", g.id, u.toFixed(1)) < P.split) {      // before the shops are dealt out: the piers at which one shop has to end, because signs go there
    const up = V[1] || V[0], G = up.gr.find(q => q.i === shopFrom[g.i] && !q.arc); if (!G) continue;
    const uu = clamp(u * G.L / g.L, 0.4, G.L - 0.4), cells = layouts.get(G) || [], edge = [...cells.map(c => c.u0), ...cells.slice(-1).map(c => c.u1)].sort((a, b) => abs(a - uu) - abs(b - uu))[0] ?? uu, h = 1.2 + 1.2 * chance("sh", g.id, u.toFixed(1)), w = 0.8 + 0.6 * chance("sw", g.id, u.toFixed(1)), y0 = yG + 0.55, d0 = max(0.22, P.ledge + 0.04, P.hood === "line" ? hoodD + 0.04 : 0);
    const e = clamp(edge, 0.3, G.L - 0.3); if (G.room(e - 0.3, e + 0.3, y0) < d0 + w + 1.4 || !free(plan(G.st(e - 0.1, e + 0.1), 0.02, d0 + w), y0 - 0.02, y0 + h + 0.02, P.hood === "line" ? ["ledge", "hood"] : ["ledge"])) continue;
    const s = G.st(e - 0.001, e + 0.001)[0], a = at(s, d0 + 0.03, y0); mb.slots.push({ kind: "sign pier", corner: a.map(x => +x.toFixed(3)), right: v3(s.n).map(x => +x.toFixed(4)), normal: [s.n[1], 0, -s.n[0]].map(x => +x.toFixed(4)), w: +(w - 0.06).toFixed(3), h: +h.toFixed(3) });
  }
  // where the street's signs may be fixed (hang.js): the piers between two shops and at both ends of a front
  const hang = { gaps: [], fronts: [], free, claim: (quads, y0, y1) => ask(quads, y0, y1, "sign", ["sign"]), mb, site, yG, tall: V[1] ? V[1].y1 : yG, P };
  for (const { g, fill, holes } of fronts) if (g.street && !up && !g.arc && ends(g)) {
    const low = sideOf(g), G = V[1] && V[1].gr.filter(q => !q.arc && q.L > 1).map(q => ({ q, ...sideOf(q) })).filter(q => q.n[0] * low.n[0] + q.n[1] * low.n[1] > 0.98).map(q => ({ ...q, off: abs((q.o[0] - low.o[0]) * low.n[0] + (q.o[1] - low.o[1]) * low.n[1]) })).filter(q => q.off < 2.5).sort((a, b) => a.off - b.off)[0];
    Object.assign(low, { room: g.room, open: holes.flatMap(([a, b, p, q, rows]) => [[a, b, p, q], ...rows.map(r => [a, b, ...r])]), y0: gMax - 1, y1: yG - 0.1 });
    const high = G && { o: G.o, n: G.n, r: G.r, L: G.L, room: G.q.room, get open() { return G.q.open || []; }, y0: V[1].y0 + 0.1, y1: V[1].y1 - 0.15 };
    hang.fronts.push({ L: g.L, at: [low.o[0] + low.r[0] * g.L / 2, low.o[1] + low.r[1] * g.L / 2], n: low.n });
    const us = [0.16, ...boundaries.filter(b => b[0] === g).map(b => b[1]), g.L - 0.16].sort((a, b) => a - b).filter((u, i, l) => !i || u - l[i - 1] > 0.6);
    for (const u of us) if (!within(g, u) && !round_(g, u) && !holes.some(h => u > h[0] - 0.02 && u < h[1] + 0.02)) hang.gaps.push({ u, low, high, id: `${g.id}:${u.toFixed(1)}`, front: hang.fronts.length - 1, at: [low.o[0] + low.r[0] * u, low.o[1] + low.r[1] * u] });
  }
  // undersides, roofs and roof walls
  V.forEach((v, i) => {
    const next = V[i + 1];
    if (i === 0 && next && v.ring !== next.ring) { mb.begin("soffit", 0); mb.flat(next.ring, next.y0, false, tint(col.wall, 0.8), M.paint); }
    if (next && (i === 0 || next.ring === v.ring)) return;
    mb.begin("roof", 0); mb.flat(v.ring, v.y1, true, col.roof, M.roof);
    const t = 0.16, h = P.parapet, inn = inset(v.ring, t), W = v.W, y = v.y1;
    if (!inn) return;
    const out = v.ring, n = out.length;
    mb.begin("inner wall", 0);
    for (let k = 0; k < n; k++) {
      const a = out[k], b = out[(k + 1) % n], c = inn[k], d = inn[(k + 1) % n], e = W[k];
      mb.quad([a[0], y, a[1]], [b[0], y, b[1]], [b[0], y + h, b[1]], [a[0], y + h, a[1]], v3(e.n), col.wall, mat, [[0, y], [e.L, y], [e.L, y + h], [0, y + h]]); mb.quad([d[0], y, d[1]], [c[0], y, c[1]], [c[0], y + h, c[1]], [d[0], y + h, d[1]], [-e.n[0], 0, -e.n[1]], tint(col.wall, 0.95), M.paint);
    }
    const o2 = inset(out, -0.04) || out, i2 = inset(out, t + 0.04) || inn, y0 = y + h, y1 = y0 + 0.08; mb.begin("coping", 0);
    for (let k = 0; k < n; k++) {
      const e = W[k], A = o2[k], B = o2[(k + 1) % n], C = i2[k], D = i2[(k + 1) % n], q = (p, Y) => [p[0], Y, p[1]];
      mb.quad(q(A, y1), q(B, y1), q(D, y1), q(C, y1), [0, 1, 0], col.trim, M.paint); mb.quad(q(A, y0), q(B, y0), q(B, y1), q(A, y1), v3(e.n), col.trim, M.paint);
      mb.quad(q(D, y0), q(C, y0), q(C, y1), q(D, y1), [-e.n[0], 0, -e.n[1]], col.trim, M.paint); mb.quad(q(C, y0), q(D, y0), q(B, y0), q(A, y0), [0, -1, 0], tint(col.trim, 0.85), M.paint);
    }
    // planting on the podium edge
    if (P.green && next) for (const e of W) if (e.street && e.L > 3) { const s = st2(e, 0.6, e.L - 0.6).map(q => ({ ...q })), Q = plan(s, -0.95, -0.3); if (!inside(Q[0][0], next.ring) && !inside(Q[0][1], next.ring) && Q[0].every(p => ringDist(p, next.ring) > 0.2) && ask(Q, y, y + 1.5, "plant")) {
      mb.begin("plant", 0); bar(s, -0.95, -0.3, y, y + 0.55, [150, 146, 138], M.paint, { back: true }); const m = max(2, round(e.L / 0.8)); for (let j = 0; j < m; j++) { const a = xz(st2(e, 0.6 + (e.L - 1.2) * (j + 0.5) / m, e.L)[0], -0.62); bush([a[0], y + 0.95, a[1]], 0.34, 0.5, q => chance("green", v.kind, e.a[0].toFixed(1), j, q), false); } } }
  });
  // on the roof
  const last = V[V.length - 1], put = [], yR = last.y1;
  const long = last.W.slice().sort((a, b) => b.L - a.L)[0], X = long.r, Z = long.n, C0 = last.ring.reduce((a, p) => [a[0] + p[0] / last.ring.length, a[1] + p[1] / last.ring.length], [0, 0]);
  const safe = inset(last.ring, 0.34);
  function spot(w, l, gap, near, tag) {                                         // a free rectangle on the roof, square to the longest wall
    let best = null;
    for (let i = -24; i <= 24; i++) for (let j = -24; j <= 24; j++) {
      const c = [C0[0] + X[0] * i * 0.75 + Z[0] * j * 0.75, C0[1] + X[1] * i * 0.75 + Z[1] * j * 0.75]; if (!inside(c, last.ring)) continue;
      const q = [[-w, -l], [w, -l], [w, l], [-w, l]].map(([a, b]) => [c[0] + X[0] * a / 2 + Z[0] * b / 2, c[1] + X[1] * a / 2 + Z[1] * b / 2]);
      if (!q.every(p => inside(p, last.ring) && ringDist(p, last.ring) > gap) || last.ring.some(p => ringDist(p, q) < gap) || last.ring.some(p => inside(p, q)) || put.some(o => sat(q, o, 0.5)) || others.some(o => o.top > yR && (q.some(p => inside(p, o.ring)) || o.ring.some(p => inside(p, q) || ringDist(p, q) < 0.2) || q.some(p => ringDist(p, o.ring) < 0.2)))) continue;
      let cr = false; for (let a = 0; a < 4 && !cr; a++) for (let b = 0; b < last.ring.length; b++) if (cross(q[a], q[(a + 1) % 4], last.ring[b], last.ring[(b + 1) % last.ring.length])) { cr = true; break; } if (cr) continue;
      if (safe && (!q.every(p => inside(p, safe)) || q.some((p, a) => safe.some((o, b) => cross(p, q[(a + 1) % 4], o, safe[(b + 1) % safe.length]))))) continue;      // clear of the coping, also in a sharp corner
      const s = near(c) + 0.3 * hash(P.seed, tag, i, j); if (!best || s < best[0]) best = [s, q, c];
    }
    if (best) put.push(best[1]);
    return best;
  }
  const mid = c => hypot(c[0] - C0[0], c[1] - C0[1]), Ar = abs(area(last.ring)), tall = V.length > 2 || P.floors > 12;
  let house = null;
  if (P.house >= 2) {
    const k = tall ? sqrt(Ar) * 0.42 : clamp(sqrt(Ar) * 0.3, 2.2, 3.4);
    for (const q of [1, 0.8, 0.6, 0.45]) if ((house = spot(max(k * 1.2 * q, 1.8), max(k * q, 1.8), 0.45, tall ? mid : c => -mid(c) * 0.6, "house"))) break;
    if (house) {
      const h = P.house, Q = outward(house[1]), t = [[-0.06], [1.06]]; mb.begin("roof house", 0, { h }); mb.block(Q, yR, yR + h, col.wall, mat, col.roof, true);
      const o = inset(Q, -0.08); if (o) { mb.block(o, yR + h, yR + h + 0.14, col.trim, M.paint); mb.flat(o, yR + h, false, col.trim, M.paint); } else mb.flat(Q, yR + h, true, col.roof, M.paint);
      const e = edgesOf(Q)[0]; if (e.L > 1.5) { mb.begin("roof house", 0); const S = st2(e, e.L / 2 - 0.45, e.L / 2 + 0.45); bar(S, 0, 0.04, yR + 0.02, yR + 2.02, [92, 104, 108], M.bar); }
    }
  }
  for (let i = 0; i < P.tanks; i++) {
    const high = house && P.house >= 2 && i === 0 && !tall, w = 1.5, l = 1.2;
    if (high) { const q = outward(house[1]), e = edgesOf(q); if (min(e[0].L, e[1].L) > 1.7) { const c = house[2], Q = [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([a, b]) => [c[0] + X[0] * a * 0.65 + Z[0] * b * 0.55, c[1] + X[1] * a * 0.65 + Z[1] * b * 0.55]); mb.begin("tank", 0); mb.block(Q, yR + P.house + 0.14, yR + P.house + 1.3, [186, 196, 200], M.metal); continue; } }
    const s = spot(w, l, 0.5, c => -mid(c), "tank" + i); if (!s) break;
    mb.begin("tank", 0); for (const p of s[1]) { const c = [p[0] + (s[2][0] - p[0]) * 0.1, p[1] + (s[2][1] - p[1]) * 0.1]; mb.beam([c[0], yR, c[1]], [c[0], yR + 0.4, c[1]], 0.09, col.steel); } mb.block(s[1], yR + 0.4, yR + 1.6, [186, 196, 200], M.metal); mb.flat(outward(s[1]), yR + 0.4, false, [150, 158, 162], M.metal);
  }
  for (let i = 0; i < P.huts; i++) {
    const s = spot(2.8, 2.3, 0.45, c => -mid(c) * 0.5, "hut" + i); if (!s) break;
    const Q = outward(s[1]), e = edgesOf(Q)[0], c = [[176, 164, 140], [150, 168, 160], [170, 176, 182]][i % 3]; mb.begin("hut", 0); mb.block(Q, yR, yR + 2.15, c, M.paint, c, true);
    const o = inset(Q, -0.2) || Q, y0 = yR + 2.15; mb.block(o, y0, y0 + 0.07, [[120, 142, 156], [152, 98, 82], [110, 138, 122]][i % 3], M.sheet); mb.flat(o, y0, false, [110, 116, 120], M.sheet);
    const S = st2(e, 0.3, 1.1); mb.begin("hut", 0); bar(S, 0, 0.04, yR + 0.02, yR + 1.95, [96, 110, 120], M.bar); if (e.L > 2.5) { mb.begin("hut", 0); bar(st2(e, 1.4, 2.3), 0, 0.03, yR + 1, yR + 1.8, col.glass, M.glass); }
  }
  const H = yR + (house ? P.house + 0.14 : P.parapet + 0.08), out = {}, seal = () => { const N = mb.n, cutTo = (a, w) => a.slice(0, N * w); return Object.assign(out, { n: N, P: cutTo(mb.P, 3), N: cutTo(mb.N, 4), C: cutTo(mb.C, 4), T: cutTo(mb.T, 2), I: cutTo(mb.I, 1) }); };
  seal(); Object.defineProperty(out, "hang", { value: { ...hang, seal, M: out }, enumerable: false });      // hang.js adds the signs of the whole street afterwards
  return Object.assign(out, { stand: up, parts: mb.parts, slots: mb.slots, notes, volumes: V.map(v => ({ kind: v.kind, ring: v.ring, y0: v.y0, y1: v.y1 })), base: gMax, height: H - gMax, roof: yR - gMax, area: A0, ring, walls: (V[1] || V[0]).W.map((e, i) => ({ L: e.L, n: e.n, street: !!flags[i].street, front: !!e.front, room: room(e, 0, e.L, V[0].y1) })), settings: P });
}

/** The mesh as a binary glTF file, colours at the corners. */
function glb(list) {
  const n = list.reduce((a, m) => a + m.n, 0), P = new Float32Array(n * 3), N = new Float32Array(n * 3), C = new Float32Array(n * 3), lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9]; let o = 0;
  const lin = v => (v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  for (const m of list) { for (let i = 0; i < m.n; i++, o++) { const l = hypot(m.N[i * 4], m.N[i * 4 + 1], m.N[i * 4 + 2]) || 1; for (let k = 0; k < 3; k++) { const v = m.P[i * 3 + k]; P[o * 3 + k] = v; lo[k] = min(lo[k], v); hi[k] = max(hi[k], v); N[o * 3 + k] = m.N[i * 4 + k] / l; C[o * 3 + k] = lin(m.C[i * 4 + k]); } } }
  const len = n * 12, js = { asset: { version: "2.0", generator: "building constructor" }, scene: 0, scenes: [{ nodes: [0] }], nodes: [{ mesh: 0 }], materials: [{ pbrMetallicRoughness: { metallicFactor: 0, roughnessFactor: 0.85 } }], meshes: [{ primitives: [{ attributes: { POSITION: 0, NORMAL: 1, COLOR_0: 2 }, material: 0 }] }],
    accessors: [{ bufferView: 0, componentType: 5126, count: n, type: "VEC3", min: lo.map(Math.fround), max: hi.map(Math.fround) }, { bufferView: 1, componentType: 5126, count: n, type: "VEC3" }, { bufferView: 2, componentType: 5126, count: n, type: "VEC3" }], bufferViews: [0, 1, 2].map(i => ({ buffer: 0, byteOffset: i * len, byteLength: len, target: 34962 })), buffers: [{ byteLength: 3 * len }] };
  let t = new TextEncoder().encode(JSON.stringify(js)); const pad = (4 - t.length % 4) % 4, J = new Uint8Array(t.length + pad).fill(32); J.set(t);
  const out = new Uint8Array(28 + J.length + 3 * len), d = new DataView(out.buffer); d.setUint32(0, 0x46546c67, true); d.setUint32(4, 2, true); d.setUint32(8, out.length, true); d.setUint32(12, J.length, true); d.setUint32(16, 0x4e4f534a, true); out.set(J, 20); d.setUint32(20 + J.length, 3 * len, true); d.setUint32(24 + J.length, 0x4e4942, true);
  [P, N, C].forEach((a, i) => out.set(new Uint8Array(a.buffer), 28 + J.length + i * len)); return out;
}

const api = { SCHEMA, ITEMS, BASE, STYLES, PALETTES, KINDS, KN, M, MARK, settle, styled, guess, fitHeight, realHeight, build, glb, tidy, area, simple, inside, outward, triangles, hash, rgb };
if (typeof module !== "undefined" && module.exports) module.exports = api; else root.Builder = api;
})(typeof window !== "undefined" ? window : globalThis);
