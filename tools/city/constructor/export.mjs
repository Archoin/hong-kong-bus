/* Builds the buildings of blocks and writes the finished shapes for to_game.py. Its input is what make_page.py knows of a place, plus the steps already given.
   `shops` in the input says which places make one shop: {building: [{places}]} (rule 23).
   node export.mjs <region.json> <out folder>       writes <block>.bin, <block>.json and steps.json */
import { createRequire } from "module";
import { readFileSync, writeFileSync } from "fs";
import { inflateSync } from "zlib";
const require = createRequire(import.meta.url), B = require("./builder.js"), { sites } = require("./site.js"), tuned = require("./tuned.json"), un = s => inflateSync(Buffer.from(s, "base64"));
const [file, out] = process.argv.slice(2), D = JSON.parse(readFileSync(file)), h = un(D.ground.h);
const S = sites(D, new Uint16Array(h.buffer.slice(h.byteOffset, h.byteOffset + h.length)), new Uint8Array(un(D.ground.c)));
const by = new Map(); for (const b of D.buildings) { if (!by.has(b.block)) by.set(b.block, []); by.get(b.block).push(b); }
for (const [block, list] of by) {
  const made = [], parts = []; let n = 0;
  for (const b of list) {
    const s = S.site(b), t = tuned[b.id]; s.shops = D.shops?.[b.id]; const m = B.build(s, t ? { ...B.settle(t.settings), style: t.settings.style } : B.guess(s));
    made.push({ id: b.id, first: parts.length, volumes: m.volumes, slots: m.slots, posts: s.posts, base: m.base, height: m.height, real: b.height, stand: s.stand, notes: m.notes, ring: b.ring, m }); for (const p of m.parts) parts.push([p.k, made.length - 1]); n += m.n;
  }
  const P = new Float32Array(n * 3), N = new Int8Array(n * 4), C = new Uint8Array(n * 4), T = new Float32Array(n * 2), I = new Uint32Array(n); let o = 0;
  for (const q of made) { const m = q.m; P.set(m.P, o * 3); N.set(m.N, o * 4); C.set(m.C, o * 4); T.set(m.T, o * 2); for (let i = 0; i < m.n; i++) I[o + i] = m.I[i] + q.first; o += m.n; delete q.m; }
  writeFileSync(`${out}/${block}.bin`, Buffer.concat([P, N, C, T, I].map(a => Buffer.from(a.buffer))));
  writeFileSync(`${out}/${block}.json`, JSON.stringify({ n, kinds: B.KN, materials: B.M, parts, buildings: made }));
}
writeFileSync(`${out}/steps.json`, JSON.stringify(Object.fromEntries([...D.buildings, ...D.far].map(b => [b.id, b.step]))));
