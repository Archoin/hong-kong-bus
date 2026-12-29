/* Turns the map data into what build() needs: the outline, its neighbours, the ground and where the streets are. */
(function (root) {
"use strict";
function sites(data, heights, classes) {
  const G = data.ground, all = [...data.buildings, ...data.far];
  const cell = (x, z) => { const i = Math.round(x - G.x0), j = Math.round(z - G.z0); return i < 0 || j < 0 || i >= G.nx || j >= G.nz ? -1 : j * G.nx + i; };
  const ground = (x, z) => {
    const fx = Math.min(Math.max(x - G.x0, 0), G.nx - 1.001), fz = Math.min(Math.max(z - G.z0, 0), G.nz - 1.001), i = Math.floor(fx), j = Math.floor(fz), u = fx - i, v = fz - j, h = (a, b) => heights[(j + b) * G.nx + i + a] / 100;
    return (h(0, 0) * (1 - u) + h(1, 0) * u) * (1 - v) + (h(0, 1) * (1 - u) + h(1, 1) * u) * v;
  };
  const street = (x, z) => { const k = cell(x, z); return k >= 0 && (classes[k] === 1 || classes[k] === 2); };
  const box = r => { let a = 1e9, b = 1e9, c = -1e9, d = -1e9; for (const [x, z] of r) { a = Math.min(a, x); b = Math.min(b, z); c = Math.max(c, x); d = Math.max(d, z); } return [a, b, c, d]; };
  for (const b of all) b.box = box(b.ring);
  /** tops: heights of neighbours that were changed on the page. */
  function site(b, ring = b.ring, tops = {}) {
    const q = box(ring), R = 32;
    const others = all.filter(o => o.id !== b.id && o.box[0] < q[2] + R && o.box[2] > q[0] - R && o.box[1] < q[3] + R && o.box[3] > q[1] - R).map(o => ({ id: o.id, ring: o.ring, top: tops[o.id] ?? o.ground + o.height }));
    // a tower can stand on the podium of another building: the survey then gives a base well above the street
    let high = -1e9; ring.forEach((p, i) => { const n = ring[(i + 1) % ring.length]; for (const t of [0, 0.5]) high = Math.max(high, ground(p[0] + (n[0] - p[0]) * t, p[1] + (n[1] - p[1]) * t)); });
    const stand = !b.own && b.ground > high + 3 ? b.ground : null;
    return { id: b.id, stand, ring, height: b.height, base: b.ground, others, ground, street };
  }
  return { site, ground, street };
}
if (typeof module !== "undefined" && module.exports) module.exports = { sites }; else root.Sites = { sites };
})(typeof window !== "undefined" ? window : globalThis);
