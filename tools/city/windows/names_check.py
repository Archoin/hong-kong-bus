"""Checks the made-up shop names of titles_new.py against real ones, by letter and by sound. 點都得 got through a check of letters only: the chain 點都德 sounds almost the same.

  python tools/city/windows/names_check.py [file with trade|Chinese|English lines]

Sound is Mandarin without tones, because macOS can do that by itself; it is only close to Cantonese. The list of real names is not complete either, so every name also needs a web search before it is used.
"""
import re, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(ROOT/'tools/city/neon'))
import shop_names as N
HAN = re.compile(r'[㐀-鿿]+')
def sounds(words):
    code = 'import Foundation\nwhile let l = readLine() { let s = NSMutableString(string: l); CFStringTransform(s, nil, kCFStringTransformMandarinLatin, false); CFStringTransform(s, nil, kCFStringTransformStripDiacritics, false); print(s) }\n'
    with tempfile.TemporaryDirectory() as d:
        (Path(d)/'p.swift').write_text(code); out = subprocess.run(['swift', str(Path(d)/'p.swift')], input='\n'.join(' '.join(w) for w in words)+'\n', capture_output=True, text=True, check=True).stdout.splitlines()
    assert len(out) == len(words), (len(out), len(words)); return [tuple(o.split()) for o in out]
def close(a, sa, b, sb):
    """Why b, a real name, is too close to a; None if it is not."""
    n, m = len(a), len(b)
    if n >= 2 and a == b[:n] and (n > 2 or m == n): return 'same letters'
    if n > 2 and a in b: return 'inside'
    if n > 2 and any(sa == sb[i:i+n] for i in range(m-n+1)): return 'same sound'
    if n > 2 and m >= n and sum(x == y for x, y in zip(a, b)) == n-1: return 'one letter different'
if __name__ == '__main__':
    if len(sys.argv) > 1: L = [l.split('|')[:3] for l in Path(sys.argv[1]).read_text().splitlines() if l]
    else:
        sys.path.insert(0, str(Path(__file__).parent)); from titles_new import JOKES; L = [(k, q[0], q[1]) for k, v in JOKES.items() for q in v]
    raw = [l for f in (N.REAL, N.REAL.with_name('real_names_food.txt')) for l in f.read_text().splitlines() if l and not l.startswith('#')]; real = sorted({h for l in raw for h in HAN.findall(l) if len(h) > 1}); S = sounds([q[1] for q in L]+real); mine, S = S[:len(L)], S[len(L):]; latin = {re.sub('[^A-Z]', '', l.upper()) for l in raw}; bad = 0
    for (k, z, e), s in zip(L, mine):
        hit = [(w, r) for r, t in zip(real, S) if (w := close(z, s, r, t))]; en = re.sub('[^A-Z]', '', e) in latin
        if hit or en: bad += 1; print(k, z, e, '|', '; '.join(f'{w}: {r}' for w, r in hit[:5]), '| English name exists' if en else '')
    print(len(L), 'names,', bad, 'too close to a real one, of', len(real))
