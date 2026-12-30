// Lists every place the constructor keeps for artwork (shop fronts, street windows, name boards, awnings, doors, hanging signs) with its position.
// node tools/city/windows/slots.mjs region.json out.json      (stores.py calls it)
import { createRequire } from "module"; import { readFileSync, writeFileSync } from "fs"; import { inflateSync } from "zlib"; import { fileURLToPath } from "url";
const R = fileURLToPath(new URL("../constructor/", import.meta.url)), require = createRequire(R + "export.mjs");
const B = require(R + "builder.js"), { sites } = require(R + "site.js"), tuned = require(R + "tuned.json"), un = s => inflateSync(Buffer.from(s, "base64"));
const [file, out] = process.argv.slice(2), D = JSON.parse(readFileSync(file)), h = un(D.ground.h);
const S = sites(D, new Uint16Array(h.buffer.slice(h.byteOffset, h.byteOffset + h.length)), new Uint8Array(un(D.ground.c)));
writeFileSync(out, JSON.stringify(D.buildings.flatMap(b => {
  const s = S.site(b), t = tuned[b.id], m = B.build(s, t ? { ...B.settle(t.settings), style: t.settings.style } : B.guess(s));   // the same call as export.mjs
  return m.slots.map((q, i) => ({ id: b.id, block: b.block, i, ...q }));
})));
