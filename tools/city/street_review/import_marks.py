"""Extract only fictional artwork, without source trademarks or page scripts."""
import json,re,sys
from pathlib import Path
from build import names,HERE,OUT,cfg
source=Path(sys.argv[1]).read_text()
records=json.JSONDecoder().raw_decode(source.split('const BRANDS = ',1)[1])[0]
art={r['en']:r['svg'].replace(r['cn'],names[r['en']]) for r in records}
assert len(art)==39
(HERE/'marks.json').write_text(json.dumps(art,ensure_ascii=False,indent=2))
sheet='<style>body{margin:0}svg{display:block;width:1400px;height:600px}</style>'
for en,*_ in cfg['bays'][1:]:
    sheet+=art[en]
(OUT/'logos.html').write_text('<meta charset="UTF-8">'+sheet)
if '--slice' in sys.argv:
    from PIL import Image
    sheet=Image.open(OUT/'logos.png').convert('RGB')
    for i,(_,m,*_) in enumerate(cfg['bays'][1:]):
        full=sheet.crop((0,i*600,1400,i*600+600))
        full.save(HERE/f'{m}.png')
