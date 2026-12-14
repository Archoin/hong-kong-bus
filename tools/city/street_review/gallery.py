from atlas_kit import out,ROOT,Image,json
from pathlib import Path
import base64
cases=json.loads((out/'catalog.json').read_text())
assert len(cases)==len({c['id'] for c in cases})==16
def encode(path):
    with Image.open(path) as im:
        assert im.size==(1280,880)
        im.verify()
    return 'data:image/jpeg;base64,'+base64.b64encode(path.read_bytes()).decode()
for item in cases:
    assert (out/'pieces'/(item['id']+'.scn')).stat().st_size>500
frames={c+t+a:encode(out/f'frames/{c}{t}{a}.jpg') for c in ['Street']+[x['id'] for x in cases] for t in 'dn' for a in '01'}
page="""<!DOCTYPE html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Street studies • Neon Bus</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;padding:0 4vw 60px;max-width:1640px;background:#0d121b;color:#f6efe4;font:15px/1.48 system-ui}a{color:#91e4d6}header,nav,footer,.row{display:flex;align-items:center;gap:10px;flex-wrap:wrap;justify-content:space-between}header{padding:25px 0;border-bottom:1px solid #313b49}h1,h2,p{margin:0}h1{font-size:clamp(38px,4.6vw,72px);letter-spacing:-.05em;line-height:1.02;margin:14px 0 20px}h1 span{color:#ff836f}small,b{font:600 12px ui-monospace,monospace;color:#8de2ce;letter-spacing:.08em;text-transform:uppercase}p{color:#bdc7d5}button{font:inherit;border:1px solid #425060;background:#182232;color:inherit;padding:9px 14px;cursor:pointer;border-radius:7px}button:hover{border-color:#90e4cc}button[aria-pressed=true],button.chosen{color:#112029;background:#94e6d0}#hero{display:grid;grid-template-columns:1fr 1.5fr;align-items:center;gap:5vw;margin:26px 0}#hero img{border-radius:10px;max-height:44vh;object-fit:cover;object-position:50% 44%}img{width:100%;display:block;cursor:zoom-in}nav{background:#0d121bf7;position:sticky;top:0;z-index:2;padding:14px 0;border-block:1px solid #343f4f}nav div,.row div{display:flex;gap:6px;flex-wrap:wrap}#grid{display:grid;gap:16px;grid-template-columns:repeat(3,minmax(0,1fr));margin:18px 0}article{border:1px solid #283141;background:#151e2b;border-radius:11px;overflow:hidden}article>div{padding:15px 17px}article h2{font-size:21px;margin:5px 0}article p{margin-top:8px;font-size:14px}article button{padding:6px 12px}article img{aspect-ratio:1280/880}footer{padding:20px 0;border-top:1px solid #343f4f}dialog{max-width:96vw;width:1100px;background:#101823;color:inherit;border:1px solid #334057;padding:14px;border-radius:12px}dialog img{height:66vh;object-fit:contain;cursor:default;margin:8px 0}dialog::backdrop{background:#020610ef}#pick{color:#ffe1a8}#save{white-space:nowrap}.hint{max-width:90ch;font-size:14px;margin-top:14px}#intro{margin:12px 0}#hero button{margin-top:18px}#hero .hint{font-size:13px}#hero p{max-width:49ch}@media(max-width:900px){#grid{grid-template-columns:1fr 1fr}}@media(max-width:650px){#hero,#grid{grid-template-columns:1fr}button{padding:7px;font-size:14px}nav{gap:6px}dialog img{height:48vh}#hero img{max-height:none}}
</style>
<header><b>NEON BUS &nbsp; / &nbsp; 香港</b><a href="../../docs/HONG_KONG_SIGN_ATLAS.html">Research atlas ↗</a><button id=save>Save shortlist ↓</button></header>
<section id=hero><div><small>Street studies &nbsp; / &nbsp; 02</small><h1>Hong Kong<br><span>signs.</span></h1><p>16 signs in Godot. Inspect the tube work from the side, compare the daytime silhouettes and shortlist the pieces you want to keep.</p><button id=street>Inspect the test street ↗</button><p class=hint>Illustrative placements with crafted miniature shops. Select a card image for full resolution.</p></div><img id=streetPic alt="Four shopfronts on the demonstration street"></section>
<nav><div id=tabs></div><div><button id=time></button><button id=angle></button></div></nav><p id=intro></p><main id=grid></main>
<footer><span id=pick></span><a href="#hero">Back to top ↑</a></footer>
<p class=hint>These are design studies. Scene geometry, lettering and dimensions are illustrative. Projecting signs are double-sided; each sign is merged into one multi-surface mesh with no per-sign OmniLight3D.</p>
<dialog><div class=row><strong id=title></strong><div><button id=prev>←</button><button id=next>→</button><button id=close>Close ×</button></div></div><img id=large alt="Expanded render"><div class=row><div><button id=dt></button><button id=da></button></div><button id=add></button></div><p class=hint id=detail></p></dialog>
<script>
const items=ITEMS,frames=FRAMES,$=id=>document.getElementById(id),modal=document.querySelector('dialog'),tabs=['Signs','Shortlist'];
let tab=0,night=true,angle=0,current,selected=new Set();
try{selected=new Set(JSON.parse(localStorage.getItem('neon-bus-study-02')||'[]').filter(id=>items.some(x=>x.id===id)))}catch{}
const src=id=>frames[id+(night?'n':'d')+angle];
const filtered=()=>items.filter(x=>!tab||selected.has(x.id));
function choose(id){if(selected.has(id))selected.delete(id);else selected.add(id);
try{localStorage.setItem('neon-bus-study-02',JSON.stringify([...selected]))}catch{}
draw()}
function star(id,b){b.textContent=selected.has(id)?'✓ Saved':'+ Keep';b.classList.toggle('chosen',selected.has(id));b.onclick=()=>choose(id)}
function view(id){current=id;if(!modal.open)modal.showModal();draw()}
function draw(){
 $('streetPic').src=src('Street');
 $('tabs').replaceChildren();tabs.forEach((name,i)=>{let b=document.createElement('button');b.textContent=name+(i==1?' · '+selected.size:'');b.setAttribute('aria-pressed',i==tab);b.onclick=()=>{tab=i;angle=0;draw();window.scrollTo(0,$('hero').offsetTop+$('hero').offsetHeight+25)};$('tabs').append(b)});
 $('time').textContent=$('dt').textContent=night?'Show day':'Show night';
 $('angle').textContent=$('da').textContent=angle?'Primary view':'Second view';
 $('intro').textContent=[ 'Individual signs · Second view reveals supports, tube relief and cabinet depth.',selected.size?'Your saved designs':'Use + Keep on a card to start a shortlist.'][tab];

 $('grid').replaceChildren();
 for(let x of filtered()){
 let article=document.createElement('article');
 article.innerHTML='<img tabindex=0 alt="'+x.title+'"><div><div class=row><small>'+x.id+' / '+x.form+'</small><button></button></div><h2>'+x.title+'</h2><small>'+x.ref+'</small><p>'+x.detail+'</p></div>';
 let im=article.querySelector('img');im.src=src(x.id);im.onclick=()=>view(x.id);im.onkeydown=e=>{if(e.key=='Enter')view(x.id)};
 star(x.id,article.querySelector('button'));$('grid').append(article)}
 $('pick').textContent='Shortlist · '+([...selected].sort().join('  /  ')||'No selections yet');
 if(modal.open){
 let x=items.find(x=>x.id==current);
 $('large').src=src(current);$('title').textContent=x?x.id+' / '+x.title:'Crafted miniature · test street';
 $('detail').textContent=x?x.detail+'  •  '+x.ref:'Cloud Crane Antiques, Tsui Wan, Wexsons and Hour25 Mart. The street is a mounting study only.';
 for(let k of ['prev','next','add'])$(k).hidden=!x;
 if(x)star(x.id,$('add'))}}
$('streetPic').onclick=$('street').onclick=()=>view('Street');
$('close').onclick=()=>modal.close();
$('time').onclick=$('dt').onclick=()=>{night=!night;draw()};
$('angle').onclick=$('da').onclick=()=>{angle=1-angle;draw()};
function step(d){let ids=filtered().map(x=>x.id);if(ids.length&&current!='Street')view(ids[(ids.indexOf(current)+d+ids.length)%ids.length])}
$('prev').onclick=()=>step(-1);$('next').onclick=()=>step(1);
document.onkeydown=e=>{if(modal.open&&e.key.startsWith('Arrow'))step(e.key=='ArrowLeft'?-1:1)};
$('save').onclick=()=>{let a=document.createElement('a');a.href='data:application/json,'+encodeURIComponent(JSON.stringify({study:2,choices:items.filter(x=>selected.has(x.id))},null,2));a.download='neon-bus-shortlist.json';a.click()};draw()
</script>"""
page=page.replace('ITEMS',json.dumps(cases,ensure_ascii=False)).replace('FRAMES',json.dumps(frames))
(out/'review.html').write_text(page)
from zipfile import ZipFile,ZIP_DEFLATED
with ZipFile(out/'street-kit.zip','w',compression=ZIP_DEFLATED) as z:
    for case in cases:
        path=out/'pieces'/(case['id']+'.scn')
        z.write(path,path.name)
    z.write(out/'catalog.json','catalog.json')
    z.write(Path(__file__).with_name('README.md'),'README.md')
with ZipFile(out/'street-kit.zip') as z:
    assert len(z.namelist())==18 and z.testzip() is None
