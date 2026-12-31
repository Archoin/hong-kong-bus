"""Writes docs/STREET_SIGNS.html: signs over the street as the constructor hangs them (rule 24), on a crowded and a quiet block. Run tools/city/windows/signs.gd for the pictures first (block_21_8 also with tag=d4 and tag=d5)."""
import base64, io, json
from pathlib import Path
from PIL import Image
ROOT = Path(__file__).resolve().parents[3]; SHOTS = ROOT/'captures/windows/signs'
D, PH = json.loads((ROOT/'tools/city/constructor/sign_density.json').read_text()), json.loads((ROOT/'docs/research/sign_layout/street_photos.json').read_text())
rec = {b: json.loads((ROOT/f'tools/source/city/shops/{b}.json').read_text())['signs'] for b in ('block_21_8', 'block_1_3')}
def uri(f, w=1100): im = Image.open(SHOTS/f'{f}.png').convert('RGB'); b = io.BytesIO(); im.resize((w, w*im.height//im.width), Image.LANCZOS).save(b, 'WEBP', quality=84); return 'data:image/webp;base64,'+base64.b64encode(b.getvalue()).decode()
P = {}
def pic(name, alt, w=1100):
    for t in ('day', 'night'): P[f'{name}_{t}'] = uri(f'{name}_{t}', w)
    return f'<img data-n="{name}" alt="{alt}">'
fig = lambda name, cap, w=1100: f'<figure>{pic(name, cap, w)}<figcaption>{cap}</figcaption></figure>'
A, Q = 'block_21_8_', 'block_1_3_'
lock = D['streets']['Lockhart Road']['signs']
# the close-ups that show the most: one of every way to hang, widest first
def close(b, n):
    seen, out = set(), []
    for i, s in sorted(enumerate(rec[b]), key=lambda q: -q[1]['w']*q[1]['h']):
        k = s['mount'], s['sign'][0]
        if s['state'] == 'on' and k not in seen: seen.add(k); out.append(i)
    return ''.join(f'<figure>{pic(f"{b}_close_{i:02d}", "Close view of a sign", 640)}</figure>' for i in out[:n])
rows = ''
for s, v in D['streets'].items():
    for i, p in enumerate(v['photos']):
        how = f"{p['seen']['signs']} signs in the picture. The generator needs {p['low']:.1f} to {p['high']:.1f} for the same picture" if 'seen' in p else p['how']
        rows += f"<tr><td>{s if not i else ''}</td><td>{f'<b>{v['signs']}</b>' if not i else ''}</td><td><a href=\"{p['url']}\">{p['date']}</a></td><td>{p['signs']:.1f}</td><td>{how}</td></tr>"
rows += f"<tr><td>Other streets</td><td><b>{D['other']}</b></td><td>none</td><td></td><td>A guess</td></tr>"
refs = ''.join(f"<li><a href=\"{p['url']}\">{p['street']}, {p['date']}</a>, {p['by']}, {p['licence']}. {p['where']}.</li>" for p in PH['photos'])+''.join(f"<li><a href=\"{p['url']}\">{p['title'].rsplit('.', 1)[0]}</a>, {p['date']}, {p['by']}, {p['licence']}. {p['supports']}.</li>" for p in PH['seen_too'])
COST = json.loads((SHOTS/'cost.json').read_text())
cost = ''.join(f"<tr><td>{c['level']}</td><td>{c['signs']}</td><td>{c['with']:.1f} ms</td><td>{c['without']:.1f} ms</td></tr>" for c in COST)
body = f'''<h1>Signs over the street</h1><p>The building generator now hangs neon signs and lightboxes by itself. How many depends on the street. I tried it on a crowded block (Lockhart Road, Wan Chai) and a quiet one (Peel Street, Central). All pictures are from the game.</p>
<div class="bar" role="group" aria-label="Time of day"><button id="night" aria-pressed="true">Night</button><button id="day" aria-pressed="false">Day</button></div>
<section><h2>Crowded: Lockhart Road</h2><p>{len(rec['block_21_8'])} signs on the block. {lock} signs on 10 m of shop front.</p>{fig(A+'lockhart_east', 'Looking east')}<div class="two">{fig(A+'lockhart_photo', 'From the height of the footbridge, as in the photos')}{fig(A+'jaffe', 'Jaffe Road, behind it: fewer signs')}</div></section>
<section><h2>No sign hides the middle of another</h2><p>Before, signs only had to keep from touching. Now each one is also looked at from the road, both ways. If it hides the middle of another sign, or is hidden itself, it moves up, down, in or out, or to another place between shops. Signs that hang at the same spot no longer overlap at all. Before, 45 of the 64 signs on this block broke this rule. Now none does. From more than about 45 m away, signs can still cover each other.</p><div class="two">{fig(A+'before_lockhart_photo', 'Before')}{fig(A+'lockhart_photo', 'Now')}{fig(A+'before_lockhart_east', 'Before')}{fig(A+'lockhart_east', 'Now')}</div><p>Real streets do the same. I marked 161 signs on old photos of Lockhart Road, Jaffe Road, Portland Street and Nathan Road. 66 pairs overlap, mostly at the edges. Only 8 have their middle clearly hidden.</p></section>
<section><h2>Quiet: Peel Street</h2><p>{len(rec['block_1_3'])} signs on the block, spread over six streets.</p><div class="two">{fig(Q+'peel_up', 'Peel Street, looking up')}{fig(Q+'peel_down', 'Peel Street, from the steps')}{fig(Q+'staunton', 'Staunton Street')}{fig(Q+'hollywood', 'Hollywood Road')}</div></section>
<section><h2>Pick the level for Lockhart Road</h2><p>A higher number only adds signs. The ones already there keep their place. The blue and orange marks belong to blocks that have no shops yet.</p><div class="levels">{fig(A+'lockhart_east', f'{lock} on 10 m: in the game now')}{fig(A+'d4_lockhart_east', '4 on 10 m')}{fig(A+'d5_lockhart_east', '5 on 10 m: about the most that fits')}{fig(A+'lockhart_street', f'{lock} on 10 m, looking west')}{fig(A+'d4_lockhart_street', '4 on 10 m')}{fig(A+'d5_lockhart_street', '5 on 10 m')}</div>
<div class="scroll"><table><tr><th>Signs on 10 m</th><th>Signs on the block</th><th>One frame with signs</th><th>Without</th></tr>{cost}</table></div><p class="small">Night, looking east, 3840 × 2160 on this Mac, middle of three runs. The time includes copying the picture out of the graphics card, so the game itself is faster. The signs make no difference one can measure.</p></section>
<section><h2>Close up</h2><div class="grid">{close('block_21_8', 6)}{close('block_1_3', 3)}</div></section>
<section><h2>Where the numbers come from</h2><p>I marked the hanging signs on photos from Wikimedia Commons. Then the generator put its own signs on the same block, seen from where the photographer stood, and I took the number that gives a picture as full as the photo. No Street View photo was used.</p>
<div class="scroll"><table><tr><th>Street</th><th>Signs on 10 m</th><th>Photo</th><th>This photo says</th><th>How</th></tr>{rows}</table></div><p>These are rough. The two photos of Lockhart Road are three years apart and disagree. Between them they give {D['streets']['Lockhart Road']['read']}. The game keeps {lock} from the first version: signs that hid each other took more to fill the same picture.</p></section>
<section><h2>The rules</h2><ul><li>A sign hangs only between two shops or at the end of a front, never in front of a shop.</li><li>Its arms end in solid wall, not in a window.</li><li>Nothing touches: signs keep clear of buildings and of each other.</li><li>No sign hides the middle of another, seen from the road. Edges may overlap.</li><li>5.8 m stay free over a road, 2.8 m over a pavement.</li><li>Small lightboxes hang low. Columns and boards hang higher, and more of them are neon.</li></ul></section>
<section><h2>What is my own idea</h2><ul><li>Which sign hangs where. No sign stands for a real one, and all names are invented.</li><li>The number for streets without a photo.</li><li>How much of a sign may be hidden: a fifth of its middle.</li></ul></section>
<section><h2>References</h2><ul>{refs}</ul><p>How signs hang also follows the photos in <a href="SIGN_LAYOUT_AND_LIGHTBOXES.html">Sign layout and lightboxes</a>.</p></section>'''
css = ''':root{color-scheme:dark}body{margin:0;background:#14161a;color:#e9e7e1;font:16px/1.55 system-ui,sans-serif}main{max-width:1240px;margin:auto;padding:28px 20px 80px}h1{font-size:1.9rem;line-height:1.2;margin:0 0 8px}h2{margin:52px 0 10px}p,li{max-width:68ch}img{display:block;width:100%;height:auto;aspect-ratio:16/9;object-fit:cover;background:#0b0c0e;border-radius:4px}.grid img{aspect-ratio:4/3}figure{margin:0 0 14px;min-width:0}figcaption,.small{color:#a9adb3;font-size:.88rem;padding:6px 0}.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:14px}.levels,.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));gap:14px}a{color:#8ec5ff}table{border-collapse:collapse;margin:14px 0}th,td{text-align:left;padding:6px 16px 6px 0;border-bottom:1px solid #2c3036;vertical-align:top}.scroll{overflow-x:auto}.bar{position:sticky;top:0;padding:10px 0;background:#14161a;z-index:2;display:flex;gap:8px}button{font:inherit;color:inherit;background:#23262c;border:1px solid #3a3f47;border-radius:6px;padding:6px 18px;cursor:pointer}button[aria-pressed=true]{background:#e9e7e1;color:#14161a}button:focus-visible{outline:2px solid #8ec5ff;outline-offset:2px}'''
js = "const show=k=>{document.querySelectorAll('img[data-n]').forEach(i=>i.src=P[i.dataset.n+'_'+k]);for(const b of ['day','night'])document.getElementById(b).setAttribute('aria-pressed',b===k)};day.onclick=()=>show('day');night.onclick=()=>show('night');show('night')"
(ROOT/'docs/STREET_SIGNS.html').write_text(f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Signs over the street</title><style>{css}</style><main>{body}</main><script>const P={json.dumps(P)};{js}</script></html>\n')
print(round((ROOT/'docs/STREET_SIGNS.html').stat().st_size/1e6, 1), 'MB')
