"""Renders a few lightboxes with the tube bars, to compare. The bars are off in the normal signs for now
(see the note at Box.bars in lightbox.py), and those are not touched.
Result: captures/neon_kit/frames/bars_<id>n0.jpg (straight on) and n1.jpg (from the pavement)."""
import shutil, subprocess, tempfile
from pathlib import Path
import signs as S
from lightbox import Box
IDS = ['R09','L07','L16']
def main():
    out, N = S.OUT, S.names(0); Box.bars = .05
    with tempfile.TemporaryDirectory() as d:
        d = Path(d); [(d/x).mkdir() for x in ('textures','frames','pieces')]
        for f in ('project.godot','signs.json','lights.json','road.json','more.json'): shutil.copy(out/f, d/f)
        S.OUT = d
        for k in IDS: S.build(k, N[k], 0)
        subprocess.run(['/Applications/Godot.app/Contents/MacOS/Godot','--path',d,'--disable-vsync','--script',Path(__file__).with_name('neon.gd'),'--','signs',*IDS], check=True, stdout=subprocess.DEVNULL)
        for k in IDS:
            for v in ('n0','n1'): shutil.copy(d/f'frames/{k}{v}.jpg', out/f'frames/bars_{k}{v}.jpg')
if __name__ == '__main__': main()
