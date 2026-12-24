"""Fictional names for independent Hong Kong shops.

  python tools/city/neon/shop_names.py --trade pawn --count 10 --seed 7
  python tools/city/neon/shop_names.py --all --count 5

Names follow the usual local pattern: a two-character lucky stem plus the trade word
(福昌 + 大押). A name is thrown away when a real shop in Hong Kong already uses that stem in
the same trade, when it matches a chain (real or ours), or when it was already handed out.
"""
import argparse, csv, functools, json, random, re, zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REAL = ROOT / 'tools/source/city/neon/real_names_osm.txt'

# Cantonese romanisation as used on Hong Kong signs. (characters by position)
FIRST = {'福':'FUK','昌':'CHEONG','永':'WING','德':'TAK','廣':'KWONG','寶':'PO','金':'KAM','祥':'CHEUNG','萬':'MAN','興':'HING','華':'WAH','同':'TUNG','安':'ON','和':'WO','泰':'TAI','裕':'YUE','順':'SHUN','合':'HOP','鴻':'HUNG','瑞':'SUI','義':'YEE','協':'HIP','聯':'LUEN','恆':'HANG','麗':'LAI','翠':'CHUI','錦':'KAM','榮':'WING','達':'TAT','富':'FU'}
LAST = {'昌':'CHEONG','隆':'LUNG','盛':'SHING','記':'KEE','豐':'FUNG','發':'FAT','利':'LEE','和':'WO','安':'ON','泰':'TAI','祥':'CHEUNG','興':'HING','源':'YUEN','來':'LOI','成':'SHING','榮':'WING','生':'SANG','信':'SHUN','誠':'SHING','茂':'MAU','滿':'MUN','城':'SHING','輝':'FAI','亨':'HANG'}
NIGHT1 = {'金':'KAM','銀':'NGAN','紅':'HUNG','紫':'TSZ','星':'SING','夜':'YE','麗':'LAI','彩':'CHOI','碧':'PIK','艷':'YIM','玉':'YUK','花':'FA'}
NIGHT2 = {'宮':'KUNG','都':'TO','輝':'FAI','晶':'CHING','鑽':'TSUEN','影':'YING','虹':'HUNG','濤':'TO','霞':'HA','雲':'WAN','鳳':'FUNG','蝶':'TIP'}
FOOD1 = {'海':'HOI','金':'KAM','翠':'CHUI','龍':'LUNG','漁':'YUE','江':'KONG','珠':'CHU','荷':'HO','鳳':'FUNG','瓊':'KING','桂':'KWAI','雅':'NGA'}
FOOD2 = {'濤':'TO','苑':'YUEN','庭':'TING','灣':'WAN','軒':'HIN','閣':'KOK','舫':'FONG','湖':'WU','香':'HEUNG','園':'YUEN','殿':'TIN','月':'YUET'}
# trade: suffixes (Chinese, English), key characters that identify the trade in a real name, name pool, sub lines
TRADES = {
 'pawn':      ([('大押','PAWN SHOP')], '押當', 'luck', ['保密快捷']),
 'mahjong':   ([('麻雀','MAHJONG')], '雀', 'luck', ['娛樂公司']),
 'seafood':   ([('海鮮酒家','SEAFOOD RESTAURANT'),('大酒樓','RESTAURANT')], '酒樓酒家海鮮', 'food', ['生猛海鮮','婚宴壽宴']),
 'chiuchow':  ([('潮州酒樓','CHIU CHOW RESTAURANT')], '潮酒樓', 'food', ['滷水鵝片','馳名凍蟹']),
 'peking':    ([('京菜館','PEKING RESTAURANT')], '京菜館', 'food', ['北京填鴨']),
 'cafe':      ([('冰室','CAFE'),('餐廳','RESTAURANT')], '冰室餐廳', 'food', ['咖啡奶茶','常餐快餐']),
 'noodle':    ([('粥麵','CONGEE & NOODLES')], '粥麵', 'luck', ['生滾魚粥']),
 'herbal':    ([('涼茶','HERBAL TEA')], '涼茶堂', 'luck', ['廿四味','五花茶']),
 'optician':  ([('眼鏡','OPTICAL')], '眼鏡', 'luck', ['驗眼配鏡']),
 'tailor':    ([('洋服','TAILOR')], '洋服裁', 'luck', ['度身訂造']),
 'jewellery': ([('金行','JEWELLERY')], '金行珠寶', 'luck', ['足金首飾']),
 'pharmacy':  ([('藥房','DISPENSARY')], '藥房', 'luck', ['中西成藥']),
 'driedsea':  ([('海味','DRIED SEAFOOD')], '海味參茸', 'luck', ['參茸燕窩']),
 'hardware':  ([('五金','HARDWARE')], '五金', 'luck', ['油漆工具']),
 'sports':    ([('體育用品','SPORTING GOODS')], '體育運動', 'luck', ['球衣球鞋']),
 'nightclub': ([('夜總會','NIGHT CLUB')], '夜總會', 'night', ['卡拉OK']),
 'sauna':     ([('桑拿','SAUNA')], '桑拿浴', 'night', ['芬蘭浴']),
 'hotel':     ([('賓館','GUEST HOUSE')], '賓館酒店', 'luck', ['冷氣套房']),
 'arcade':    ([('遊樂城','GAME CENTRE')], '遊戲遊樂', 'night', ['電子遊戲']),
 'electric':  ([('電器','ELECTRICAL')], '電器', 'luck', ['家庭電器']),
 'watch':     ([('鐘錶','WATCHES')], '鐘錶表行', 'luck', ['名錶維修']),
 'club':      ([('聯誼會','CLUB')], '聯誼會', 'luck', ['會員有禮']),
 'grand':     ([('酒店','HOTEL')], '酒店賓館', 'luck', ['客房']),
 'karaoke':   ([('卡拉OK','KARAOKE')], '卡拉夜總會', 'night', ['廳房任揀','平靚正']),
 'clinic':    ([('診療所','CLINIC')], '診所診療', 'luck', ['全科']),
 'dental':    ([('牙科','DENTAL')], '牙', 'luck', ['洗牙補牙']),
 'beauty':    ([('美容中心','BEAUTY CENTRE')], '美容', 'night', ['面部護理']),
 'property':  ([('地產','PROPERTY')], '地產物業', 'luck', ['買賣租售']),
 'internet':  ([('網吧','PC GAMES')], '網吧電腦', 'night', ['高速上網']),
 'centre':    ([('中心','CENTRE')], '中心商場', 'luck', ['商場']),
 'school':    ([('書局','BOOKS')], '書局書店', 'luck', ['文具圖書']),
 'billiard':  ([('桌球','BILLIARDS')], '桌球', 'luck', ['英式桌球']),
 'massage':   ([('足浴','FOOT MASSAGE')], '足浴按摩', 'luck', ['腳底按摩']),
 'fashion':   ([('服裝','FASHION')], '服裝時裝', 'night', ['新款到店']),
}
# English names only, for bars: a real 1970s-80s pattern in Wan Chai and Tsim Sha Tsui.
BAR = (['Velvet','Paper Moon','Lucky Star','Blue Lantern','Silver Tram','Red Junk','Neon Tiger','Tin Drum'], ['Club','Bar','Lounge'])
POOLS = {'luck':(FIRST,LAST),'night':(NIGHT1,NIGHT2),'food':(FOOD1,FOOD2)}
# Signs drawn on for reference. Never reproduce them.
SEEN = '同豐 偉華 大發 明星 花園 紅珊瑚 勝利 友朋 德興 百寶 日山 凱悅 豐澤 亞洲 世紀 輝煌 煌府 金沙 開心 文明 好好 雞記 天鵝 悅香 醉瓊 恆興 潮流'.split()

# Well-known Hong Kong businesses that the map data may miss.
FAMOUS = '永記 順豐 和昌 合和 恆昌 恆安 恆生 永安 永隆 永亨 永發 萬寧 裕華 華潤 金門 協興 同德 福臨門 鏞記 金寶 大昌 德昌 聯合 富豪 麗晶 麗都 麗宮 金都 銀都 星光 海城 金龍 珠城 富臨 鴻星 鴻福 翠園 金滿 瑞興 榮華 奇華 恆香 安興 泰昌'.split()

def norm(s): return re.sub(r'[\W_]+', '', s).casefold()

@functools.lru_cache(1)
def taken():
    real = [norm(l) for l in REAL.read_text().splitlines() if l and not l.startswith('#')]
    chains = set()
    with (ROOT/'docs/brand_alternatives.csv').open() as f:
        for row in list(csv.reader(f))[1:]:
            for cell in row[1:4]:
                chains.update(norm(p) for p in re.split(r'[（()）/]', cell) if len(norm(p)) > 1)
    ours = set()
    for rows in json.loads((ROOT/'tools/source/city/facades/hk_brands.json').read_text()).values():
        if isinstance(rows, list): ours.update(norm(r['zh']) for r in rows if 'zh' in r)
    return tuple(r for r in real if len(r) > 1), frozenset(chains), frozenset(ours)

def clash(stem, zh, trade):
    """Why a name cannot be used, or None."""
    real, chains, ours = taken()
    keys = TRADES[trade][1]
    n = norm(zh)
    if stem in SEEN: return 'reference photo'
    if stem in FAMOUS: return 'famous business'
    if n in ours: return 'already in hk_brands.json'
    if any(c in n for c in chains): return 'chain'
    for r in real:
        if n in r or (stem in r and any(k in r for k in keys)): return 'real shop: ' + r
        if r.startswith(stem): return 'real name, other trade: ' + r
    return None

class Names:
    """One instance per street or district keeps names unique."""
    def __init__(self, seed=0):
        self.seed, self.used, self.rejected = seed, set(), []
    def make(self, trade, suffix=0, key=''):
        suffixes, _, pool, subs = TRADES[trade]
        rng = random.Random(zlib.crc32(f'{self.seed}/{trade}/{key}'.encode()))
        a, b = POOLS[pool]
        combos = [(x, y) for x in a for y in b if x != y]
        rng.shuffle(combos)
        zs, es = suffixes[suffix % len(suffixes)]
        for x, y in combos:
            stem = x + y
            if stem in self.used: continue
            why = clash(stem, stem + zs, trade)
            if why:
                self.rejected.append((stem + zs, why)); continue
            self.used.add(stem)
            return dict(trade=trade, zh=stem+zs, stem=stem, suffix=zs, en=f'{a[x]} {b[y]} {es}', stem_en=f'{a[x]} {b[y]}', suffix_en=es, sub=rng.choice(subs))
        raise RuntimeError('no free name left for ' + trade)
    def bar(self, key=''):
        rng = random.Random(zlib.crc32(f'{self.seed}/bar/{key}'.encode()))
        real = taken()[0]
        opts = [(a, b) for a in BAR[0] for b in BAR[1] if norm(a) not in self.used and not any(norm(a) in r for r in real)]
        a, b = rng.choice(opts); self.used.add(norm(a))
        return dict(trade='bar', stem=a, suffix=b, en=f'{a} {b}', zh='')

if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--trade', choices=sorted(TRADES)); p.add_argument('--all', action='store_true')
    p.add_argument('--count', type=int, default=5); p.add_argument('--seed', type=int, default=0); p.add_argument('--json', action='store_true')
    a = p.parse_args(); n = Names(a.seed); out = []
    for t in (sorted(TRADES) if a.all or not a.trade else [a.trade]):
        for i in range(a.count): out.append(n.make(t, i, i))
    if a.json: print(json.dumps(out, ensure_ascii=False, indent=1))
    else:
        for r in out: print(f"{r['trade']:10} {r['zh']:9} {r['en']}")
        print(f'{len(out)} names, {len(n.rejected)} candidates rejected as already in use')
