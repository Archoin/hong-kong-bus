"""The newer shop titles: a joke in the name, and ten ways of making the board, after photos of 2021 to 2025 (docs/SHOP_TITLES.html).

Hong Kong shops really do this (食字): a name that sounds like a phrase, a Chinese and an English line that say different things, a letter drawn as a picture.
Rules for a joke: one per shop, understood in two seconds, about the trade, and never at the cost of a person, a real shop or a real brand.
"""
# trade: (Chinese name, English name, small line, picture, why it is funny)
JOKES = {
 'burger':[('包青天','JUDGE BUN','每個包 秉公辦理','judge','Judge Bao of the old court dramas. 包 is also a bun, so the bun wears his crescent moon.'),
  ('包你遲到','LATE AGAIN','食完先返工','clock','“Guaranteed to make you late.” 包 means both guarantee and bun.'),
  ('包唔飽','STILL HUNGRY','唔飽唔好賴我','bun','“Not guaranteed to fill you.”'),
  ('包底','BOTTOM BUN','上面嗰塊唔見咗','bun','包底 means to cover all losses. It also reads as the bottom of the bun; the top has gone missing.'),
  ('包場','PRIVATE BUNCTION','今晚淨係得你','bun','包場 is to book the whole venue.')],
 'bar':[('開會中','IN A MEETING','老細搵我？開緊會','tie','What to tell the boss when he calls.'),
  ('早啲返','HOME BY NINE','飲埋呢杯就走','clock','“Home early.” The small line: just this one, then I go.'),
  ('醉後決定','FINAL DECISION','聽日先後悔','glass','“Final” and “drunk” sound the same: 最後, 醉後.'),
  ('最後一杯','LAST ONE, PROMISE','講咗三次','glass','“Last glass.” The small line: said three times already.'),
  ('加班','OVERTIME','七點後先開工','tie','“Working late tonight.”')],
 'italian':[('批准','PIZZA APPROVED','唔使填表','stamp','批 is a pizza, 批准 is official approval. No form needed.'),
  ('意外','HAPPY ACCIDENT','本來想開麵包店','slice','意 is Italy, 意外 is an accident. “We meant to open a bakery.”'),
  ('意猶未盡','NOT PASTA IT','再嚟一碟','bowl','“Not had enough yet”, starting with the 意 of Italy.'),
  ('批評家','THE PIZZA CRITIC','每塊都有意見','slice','A critic, with a pizza in the word.'),
  ('有意思','HOW INTERESTING','其實係意粉','bowl','“Interesting”, which literally has Italy in it. “It is just pasta.”')],
 'sushi':[('司機壽司','SUSHI DRIVER','請勿與司機談話','bus','Driver sushi. The small line is the notice on every bus: do not talk to the driver.'),
  ('魚生日','HAPPY FISHDAY','日日都生日','fish','魚生 is raw fish, 生日 is a birthday.'),
  ('芥末日','WASABI DOOMSDAY','喊出嚟就啱','doom','芥末 is wasabi, 末日 is doomsday. “If you cry, it is right.”'),
  ('飯團圓','RICE REUNION','一家大細','rice','飯團 is a rice ball, 團圓 is a family reunion.')],
 'wine':[('酒店','NOT A HOTEL','有酒 冇房','key','酒店 means hotel, but the characters say wine shop. “Wine yes, rooms no.”'),
  ('酒後真言','TRUTH AFTER WINE','唔好打俾前度','glass','“Truth after wine.” The small line: do not phone your ex.')],
 'fashion':[('冇衫著','NOTHING TO WEAR','個衣櫃係滿嘅','hanger','“Nothing to wear.” The small line: the wardrobe is full.'),
  ('衫窮水盡','LAST SHIRT','最後一件 日日都係','hanger','“End of the road”, with 山 mountain swapped for 衫 shirt.')],
 'cafe':[('多士多啲','MORE TOAST PLEASE','一塊唔夠','toast','多士 is toast, 多啲 is a bit more. “One slice is not enough.”'),
  ('例牌','THE USUAL','唔使睇餐牌','cup','What a regular says. “No need to read the menu.”'),
  ('早晨全日','GOOD MORNING ALL DAY','三點半都係早晨','cup','“Half past three is still morning.”')],
 'bakery':[('發酵中','STILL RISING','唔好嘈醒個包','zzz','“Please do not wake the bread.”'),('方包圍','SURROUNDED BY BREAD','出唔到去','bread','方包 is sliced bread, 包圍 is to surround. “Cannot get out.”')],
 'salon':[('髮生咩事','WHAT HAPPENED','話咗剪短少少','comb','“What happened?” with 發 swapped for 髮 hair. “I said just a little shorter.”'),],
 'optician':[('睇真啲','LOOK AGAIN','睇唔到就入嚟','specs','“Look closer.” Made as an eye chart. “If you cannot read this, come in.”')],
 'dimsum':[],
 'noodle':[('粉絲會','NOODLE FAN CLUB','入會送蔥','bowl','粉絲 is both glass noodles and fans. “Join and get spring onion.”')],
 'laundry':[('洗心革面','CLEAN START','其他嘢都洗','sock','“Turn over a new leaf”, which starts with wash. “We wash other things too.”')],
 'tea':[('茶唔多','MORE OR LESS TEA','差唔多啦','cup','差唔多 is “more or less”; 差 and 茶 sound nearly the same.')],
 'grocery':[('乜都有','ALMOST EVERYTHING','除咗你想要嗰樣','bag','“We have everything.” The small line: except the one you want.')],
 'antiques':[('全新古董','BRAND NEW ANTIQUES','上星期先做好','vase','“Finished only last week.”')]}
MORE = {
 'burger':[('包拗頸','ALWAYS ARGUES','加唔加芝士都拗','bun','Slang for someone who disagrees with everything, and it starts with 包. “We even argue about the cheese.”'),
  ('包尾','LAST IN LINE','最遲嗰個請食','bun','包尾 is to come last. “The last one pays.”'),('包租','RENT INCLUDED','月租 連薯條','key','Rented out, by the month, fries included.'),
  ('唔包生仔','NO MIRACLES','只包好味','bun','“We do not guarantee you a son”, the old saying for a promise nobody can make. “Only that it tastes good.”'),
  ('荷包','LIGHT WALLET','食完會輕咗','wallet','A wallet, which has 包 in it. “Lighter after you eat.”'),('沙包','PUNCH BUN','打完先食','glove','A punching bag. “Hit it first, then eat.”'),('書包','SCHOOL BUN','功課自己做','bag','A school bag. “Do your own homework.”')],
 'bar':[('飲水思源','DRINK WATER FIRST','水係免費嘅','drop','“When you drink water, think of its source.” Here: the water is free.'),('聽日請假','SICK DAY TOMORROW','今晚未病','date','“Taking tomorrow off. Not ill yet.”'),
  ('電話冇電','BATTERY DEAD','我真係收唔到','phone','“The phone died. I really did not get your message.”'),('塞緊車','STUCK IN TRAFFIC','就到 就到','car','“Nearly there, nearly there.”'),
  ('淨飲雙計','DRINKS ONLY, PAY DOUBLE','講笑啫','glass','The notice in old restaurants: guests who only drink pay double. “Just kidding.”'),('半杯','HALF FULL','定係半空','glass','“Or is it half empty?”'),
  ('傾公事','BUSINESS TALKS','一句都冇講過','tie','“Talking business. Not one word of it was said.”'),('收唔到','NO SIGNAL','你大聲啲','phone','“Cannot hear you. Speak up.”')],
 'italian':[('意見箱','SUGGESTION BOX','投訴請投薄餅','box','A suggestion box, starting with the 意 of Italy. “Please post pizza, not complaints.”'),('大意','CARELESS WITH CHEESE','落多咗芝士','slice','大意 is careless, and also “big Italy”. “Too much cheese went in.”'),
  ('故意','ON PURPOSE','蒜係特登咁多','bowl','“On purpose. The garlic is meant to be that much.”'),('批發','PIZZA WHOLESALE','一塊起批','slice','批發 is wholesale. 批 is also pizza. “From one slice.”'),
  ('三心兩意','CANNOT DECIDE','揀極都揀唔到','slice','“In two minds”, with Italy in it.'),('批中','CALLED IT','早知你想食批','stamp','“Predicted it. We knew you wanted pizza.”')],
 'sushi':[('魚片刻','A FISHY MOMENT','等一陣就有','plain','魚片 is sliced fish, 片刻 is a moment.'),('卷土重來','RETURN OF THE ROLL','第二轉','rice','“To make a comeback”, written with 卷, a roll. “Second time round.”'),('蝦碌','OOPS, SHRIMP','跌咗落醋度','shrimp','Slang for a blunder, and 蝦 is shrimp. “It fell in the vinegar.”'),
  ('貝多分','CLAM SONATA','第九碟','shell','Sounds like 貝多芬, Beethoven, but means “an extra portion of shellfish”. The small line is “plate no. 9”.'),('三文唔治','NOT A SANDWICH','係魚嚟㗎','plain','三文治 is a sandwich and 三文魚 is salmon. “It is a fish.”'),('鰻鰻嚟','EEL BE A WHILE','唔使急','eel','Sounds like 慢慢嚟, take your time, with 鰻 eel. “No hurry.”')],
 'wine':[('紅白大戰','RED VERSUS WHITE','年年打和','glass','“A draw every year.”'),('唔夠酒','NOT ENOUGH WINE','永遠都係','glass','Sounds like 唔夠久, not long enough. “It never is.”'),('放咗廿年','TWENTY YEARS LATE','終於開得','key','“Left for twenty years. We can open it at last.”')],
 'fashion':[('穿窿','THE HOLE STORY','係設計嚟㗎','jeans','“Has a hole in it. That is the design.”'),('著數','WEAR THE BARGAIN','著咗先計數','tag','著數 is a good deal; 著 is also to wear. “Wear it now, do the sums later.”'),('裙帶關係','FAMILY DISCOUNT','老細個表妹','dress','“Skirt ties” is the word for getting favours through family. “The boss’s cousin.”'),
  ('最後三日','LAST THREE DAYS','已經三年','date','“Last three days of the sale. It has been three years.”'),('襪都冇','NO SOCKS EITHER','淨係得衫','sock','Sounds like 乜都冇, there is nothing. “Only shirts.”')],
 'cafe':[('少甜','LESS SWEET','老細都係','cup','“Less sweet. So is the boss.”'),('飛沙走奶','NO SUGAR, NO MILK','即係齋啡','cup','Real order slang: flying sand, runaway milk. “That is, black coffee.”'),('搭枱','SHARE A TABLE','唔好望我碟嘢','cup','“Please do not look at my plate.”'),
  ('加三蚊','THREE DOLLARS MORE','凍飲先加','cold','Cold drinks always cost three dollars more.'),('茶走先','LEAVING WITH TEA','唔該埋單','cup','茶走 is tea with condensed milk, 走先 is “I am off”. “Bill, please.”')],
 'bakery':[('冇菠蘿','NO PINEAPPLE INSIDE','菠蘿包真係冇','pine','A pineapple bun has no pineapple in it. It really does not.'),('冇老婆','NO WIFE INCLUDED','淨係得餅','bread','Same joke about 老婆餅, wife cake. “Only cake.”'),('包醒','WAKE-UP BUN','七點出爐','clock','“Guaranteed to wake you. Out of the oven at seven.”'),
  ('剩返一個','ONE LEFT','你啱啱遲咗','tart','“One left. You are just too late.”'),('麵懵懵','EMBARRASSED DOUGH','搓得太耐','bread','Sounds like 面懵懵, embarrassed, with 麵 dough. “Kneaded for too long.”')],
 'salon':[('剪多咗','A BIT TOO SHORT','會再長返','comb','“Cut too much. It will grow back.”'),('電到你','SHOCKING PERM','電髮啫','comb','電 is electricity and also a perm.'),('唔識剪','NEVER CUT BEFORE','講笑啫','comb','“Do not know how to cut. Just kidding.”')],
 'optician':[('門口喺度','THE DOOR IS HERE','入嚟驗眼','door','“Come in for an eye test.”'),('邊個叫我','WHO SAID THAT','除咗眼鏡聽唔到','specs','“I cannot hear without my glasses.”')],
 'dimsum':[('點算','WHAT NOW','最後一粒燒賣','steam','“What do we do? The last siu mai.”'),('燒賣晒','SIU MAI SOLD OUT','聽日請早','steam','燒賣 is the dumpling, 賣晒 is sold out. “Come earlier tomorrow.”'),('唔好追車','DO NOT CHASE THE TROLLEY','佢會返嚟','trolley','The dim sum trolley. “It will come back.”'),('鳳爪功','CHICKEN FEET KUNG FU','練足三籠','steam','“Trained for three whole baskets.”')],
 'noodle':[('撈亂','ALL MIXED UP','撈麵嚟㗎','bowl','撈亂 is mixed up, 撈麵 is tossed noodles.'),('走青','NO SPRING ONION','師傅又落咗','onion','The order for no spring onion. “The cook put it in again.”'),('麵不改容','STRAIGHT FACE','大辣都唔喊','bowl','“Without changing expression”, with 麵 noodles for 面 face. “Not even at extra spicy.”'),('過橋收費','TOLL BRIDGE NOODLES','連湯','bowl','Crossing-the-bridge noodles. “Toll to cross, soup included.”')],
 'laundry':[('洗咗紙巾','THERE WAS A TISSUE','成機都係','tissue','“A tissue went in the wash. It is everywhere.”'),('爭一隻襪','ONE SOCK MISSING','隻襪去咗邊','sock','“Where did the sock go?”'),('縮水','IT SHRANK','定係你大個咗','jeans','“It shrank. Or did you grow?”')],
 'tea':[('茶涼咗','TEA WENT COLD','你又遲到','cup','“The tea went cold. You are late again.”'),('茶探長','INSPECTOR TEA','逐杯查','teapot','A detective who checks every cup. 茶 tea sounds like 查, to inspect.')],
 'grocery':[('執笠大減價','CLOSING DOWN SALE','執咗十年','tag','“Closing down for ten years now.”'),('隔籬抵啲','CHEAPER NEXT DOOR','隔籬都係我哋','door','“Next door is ours too.”'),('膠袋一蚊','BAG COSTS A DOLLAR','條魚自己攞','bag','The plastic bag charge. “Carry the fish yourself.”'),('買乜話','WHAT DID I COME FOR','係豉油','bag','“What was it again? Soy sauce.”')],
 'antiques':[('舊年','LAST YEAR','舊年嘅貨','date','舊年 is last year; the characters say “old year”.'),('阿爺張櫈','GRANDPA'+chr(8217)+'S CHAIR','佢仲坐緊','chair','“He is still sitting on it.”'),('爛咗算你','YOU BREAK IT, YOU BUY IT','已經爛咗','vase','“It is already broken.”'),('明朝','MING, TOMORROW','聽朝先送到','vase','明朝 is the Ming dynasty and also tomorrow morning. “Arrives tomorrow morning.”')]}
FIRST = {k: [q[0] for q in v] for k, v in JOKES.items()}          # the names of the first report
for k, v in MORE.items(): JOKES[k] = JOKES.get(k, [])+v
NOT = {'點都得':'sounds like the chain 點都德','茶煲':'a shop in Tseung Kwan O','壽司機':'one letter from the chain 壽司郎','多士多':'one letter from the chain 喜士多','無髮無天':'too common a joke, some salon is likely to have it'}          # names we may not use, and why
assert not set(NOT) & {q[0] for v in JOKES.values() for q in v}
# which shops are of the newer kind: the part of the shops of a trade. The other trades stay as they are
NEW = {'burger':1,'italian':1,'fashion':1,'bar':.65,'sushi':.7,'wine':.7,'cafe':.6,'bakery':.67,'salon':1,'optician':.5,'dimsum':.34,'noodle':.34,'laundry':.5,'tea':.5,'grocery':.5,'antiques':.5}
WAYS = {'burger':('slab','slim','script','cluster','typed','sign','timber'),'bar':('typed','hand','script','line','slim','metal','timber'),'italian':('script','sun','hand','slim','line','timber','metal'),'sushi':('halo','typed','line','cluster','metal','sign'),'wine':('sun','hand','halo','metal','timber'),'fashion':('halo','slab','sun','metal','sign'),'cafe':('cluster','sun','slab','line','timber','sign'),'bakery':('line','sun','halo','sign','timber'),
 'salon':('hand','slab','typed','sign','metal'),'optician':('chart','halo','metal','sign'),'dimsum':('cluster','typed','sign','slab'),'noodle':('typed','cluster','slab','timber','sign'),'laundry':('slim','halo','sun','sign','cluster'),'tea':('sun','halo','slim','timber','metal'),'grocery':('cluster','slab','hand','sign','timber'),'antiques':('sun','hand','slim','timber','metal')}

# ---------------------------------------------------------------- small pictures, about 100 by 100 round 0,0: (path, colour) from the back to the front
O = lambda x, y, r: f'M{x-r} {y}a{r} {r} 0 1 0 {2*r} 0a{r} {r} 0 1 0 {-2*r} 0Z'
B = lambda x, y, w, h: f'M{x} {y}h{w}v{h}h{-w}Z'
BUN = lambda top: [('M-44 -8 Q-44 -44 0 -44 Q44 -44 44 -8Z',top),('M-48 -6 H48 L40 4 L30 -2 L18 6 L6 -2 L-8 6 L-20 -2 L-32 5Z','#7dbb42'),('M-44 6 H44 Q46 18 38 18 H-38 Q-46 18 -44 6Z','#5a3320'),('M-44 21 H44 Q44 42 28 42 H-28 Q-44 42 -44 21Z','#dc9a4c')]
CUP = [('M-34 -14 H26 V20 Q26 42 4 42 H-12 Q-34 42 -34 20Z','#ffffff'),('M26 -6 H34 Q46 -6 46 8 Q46 24 26 24 V14 Q36 14 36 8 Q36 2 26 2Z','#ffffff'),('M-28 -8 H20 V2 H-28Z','#b9713a'),('M-20 -24 q-8 -10 0 -20 h7 q-8 10 0 20Z','#cfcfcf'),('M2 -24 q-8 -10 0 -20 h7 q-8 10 0 20Z','#cfcfcf')]
LOAF = [('M-44 40 V-6 Q-52 -14 -44 -26 Q-36 -36 -18 -34 H20 Q40 -36 46 -24 Q52 -12 44 -4 V40Z','#c98236'),('M-36 33 V-8 Q-42 -14 -36 -22 Q-30 -28 -16 -27 H18 Q34 -28 38 -20 Q42 -12 36 -7 V33Z','#f6dfae')]
CLOCK = [(O(0,0,44),'#f7f2e4'),(O(0,0,44)+O(0,0,37),'#2b2b2b'),('M-3 -28 H3 V-1 L20 11 L16 17 L-3 4Z','#c5281f')]
ICON = {'judge':BUN('#4a2d20')+[('M4 -37 a11 11 0 1 0 8 18 a12 12 0 0 1 -8 -18Z','#ffd84d')],'bun':BUN('#dc9a4c')+[(O(-18,-28,2.6)+O(0,-34,2.6)+O(18,-28,2.6),'#fff3d6')],'clock':CLOCK,
 'tie':[('M-34 -22 H22 V44 H-34Z','#f2b632'),('M22 -10 H34 Q46 -10 46 6 V18 Q46 32 34 32 H22 V22 H32 Q36 22 36 16 V6 Q36 0 32 0 H22Z','#ffffff'),('M-40 -22 Q-46 -38 -28 -40 Q-20 -50 -6 -44 Q8 -50 16 -40 Q32 -38 28 -22Z','#ffffff'),('M-12 -22 H0 L-2 -12 L6 26 L-6 38 L-18 26 L-10 -12Z','#2a4f9f')],
 'glass':[('M-26 -46 H26 Q32 4 5 10 V34 H20 V43 H-20 V34 H-5 V10 Q-32 4 -26 -46Z','#ffffff'),('M-23 -22 H23 Q22 0 0 2 Q-22 0 -23 -22Z','#b02a3c')],
 'stamp':[(O(0,0,46)+O(0,0,39)+O(0,0,34)+O(0,0,31),'#d8302a'),('M-20 0 L-6 14 L22 -16 L29 -9 L-6 28 L-27 7Z','#d8302a')],
 'slice':[('M-40 -26 Q0 -52 40 -26 L0 46Z','#f3c04a'),('M-44 -24 Q0 -54 44 -24 L39 -15 Q0 -41 -39 -15Z','#c97b35'),(O(-10,-14,7)+O(13,-11,7)+O(1,10,7),'#c5281f')],
 'bowl':[('M-46 -4 H46 Q44 40 14 42 H-14 Q-44 40 -46 -4Z','#ffffff'),('M-46 4 H46 L44 13 H-44Z','#c5281f'),('M-38 -6 Q-34 -24 -18 -18 Q-8 -34 6 -20 Q24 -30 38 -6Z','#f3cf6a'),('M8 -14 L40 -50 L45 -46 L15 -12Z M16 -12 L50 -40 L54 -35 L22 -10Z','#8a5a30')],
 'bus':[('M-50 -14 H46 Q52 -14 52 -6 V28 H-50Z','#fbf7ea'),('M-52 -16 Q-48 -40 -20 -40 H24 Q54 -40 54 -12 Q40 -4 24 -12 Q8 -4 -8 -12 Q-30 -2 -52 -16Z','#f4814f'),('M-36 -38 l12 24 h6 l-12 -25Z M-8 -40 l12 25 h6 l-12 -25Z M20 -40 l10 24 h6 l-10 -23Z','#ffd2b4'),(B(-42,-2,16,13)+B(-20,-2,16,13)+B(2,-2,16,13)+B(26,-2,20,17),'#3f7fae'),(O(-28,30,10)+O(28,30,10),'#24282c')],
 'fish':[('M-46 10 Q-16 -22 26 4 L48 -14 V34 L26 18 Q-16 42 -46 10Z','#f58a4b'),(O(-28,6,4),'#24282c'),('M-22 -10 L-2 -50 L14 -8Z','#5ad1ff'),('M-17 -20 L11 -16 L8 -24 L-13 -28Z','#ffffff'),(O(-2,-50,6),'#ffd84d')],
 'doom':[('M46 -46 Q8 -44 -14 -22 L20 14 Q42 -8 46 -46Z','#ffb02e'),('M34 -34 Q8 -34 -8 -18 L16 8 Q32 -8 34 -34Z','#ff6a2e'),('M-44 14 Q-44 -14 -14 -18 Q14 -16 18 12 Q16 42 -14 42 Q-42 42 -44 14Z','#8fbf3f'),(O(-24,8,4)+O(-6,8,4)+B(-22,22,14,4),'#33491a')],
 'rice':[('M-24 -18 Q-20 -24 -14 -18 L8 22 Q8 32 0 32 H-38 Q-48 32 -46 22Z','#ffffff'),('M24 -2 Q28 -8 32 -2 L48 24 Q50 32 42 32 H14 Q8 32 10 24Z','#ffffff'),(B(-30,12,22,20)+B(22,18,14,14),'#24332a')],
 'key':[(O(-20,-14,24)+O(-20,-14,12),'#f2c84b'),('M-4 2 L4 -6 L42 32 V44 H30 V36 H22 V28 H14 V20Z','#f2c84b')],
 'hanger':[('M-3 -20 Q-3 -26 3 -29 Q9 -33 4 -38 Q-4 -42 -7 -33 L-14 -34 Q-12 -50 2 -47 Q18 -44 13 -31 Q10 -24 4 -21 L48 16 Q52 28 40 28 H-40 Q-52 28 -48 16Z M0 -13 L-38 18 H38Z','#ffffff')],
 'toast':LOAF+[('M-14 -10 H14 V14 H-14Z','#ffdf5e')],'bread':LOAF,'zzz':LOAF+[('M-24 -2 q7 7 14 0 v5 q-7 7 -14 0Z M8 -2 q7 7 14 0 v5 q-7 7 -14 0Z','#7a4a1e'),('M10 -52 h17 v5 l-10 12 h10 v5 h-18 v-5 l10 -12 h-9Z M34 -44 h12 v4 l-7 8 h7 v4 h-13 v-4 l7 -8 h-6Z','#8fd0ff')],'cup':CUP,
 'comb':[('M-46 -20 H46 V-4 H-46Z','#ffffff'),(''.join(B(x,-4,6,34 if x < 10 else 14) for x in range(-46,46,11)),'#ffffff')],
 'specs':[(O(-25,0,22)+O(-25,0,15)+O(25,0,22)+O(25,0,15)+B(-6,-3,12,6),'#24282c')],
 'steam':[('M-46 4 H46 V34 H-46Z','#c98f4a'),('M-46 13 H46 V18 H-46Z','#8a5a2c'),('M-30 4 Q-30 -22 -14 -24 Q2 -22 2 4Z M4 4 Q4 -20 18 -22 Q32 -20 32 4Z','#fffaf0'),('M-16 -24 l2 -9 2 9Z M16 -22 l2 -9 2 9Z','#e7a0a0')],
 'sock':[('M-14 -46 H18 V6 Q18 14 8 20 L-14 36 Q-30 46 -38 34 Q-44 22 -30 14 L-14 4Z','#ffffff'),('M-14 -46 H18 V-36 H-14Z M-14 -30 H18 V-24 H-14Z','#5ad1ff')],
 'bag':[('M-36 -18 H36 L42 44 H-42Z','#f2b632'),('M-20 -18 Q-20 -46 0 -46 Q20 -46 20 -18 H13 Q13 -38 0 -38 Q-13 -38 -13 -18Z','#f2b632'),('M-8 0 q0 -12 12 -8 q10 6 0 14 l-5 4 v5 h-7 v-8 l7 -6 q3 -4 -1 -4 q-2 0 -2 3Z M-8 20 h7 v7 h-7Z','#24282c')],
  'plain':[('M-46 4 Q-16 -30 26 -4 L48 -22 V28 L26 12 Q-16 38 -46 4Z','#ff9a76'),('M-14 -14 Q-6 4 -14 22 L-9 22 Q0 4 -9 -15Z','#ffffff'),(O(-29,0,4),'#24282c')],
 'wallet':[('M-44 -24 H36 Q44 -24 44 -16 V28 Q44 36 36 36 H-36 Q-44 36 -44 28Z','#a9713f'),('M-44 -24 L26 -40 V-24Z','#7a4a26'),('M14 -4 H50 V16 H14 Q4 6 14 -4Z','#c98f4a'),(O(20,6,4),'#ffd84d')],
 'cold':[('M-26 -30 H26 L18 44 H-18Z','#cfe8f5'),('M-22 -10 H22 L17 40 H-17Z','#b9713a'),(B(-14,-6,14,14)+B(2,4,13,13),'#f3dcc0'),('M2 -30 L12 -50 H28 V-45 H15 L7 -30Z','#e0382f')],
 'glove':[('M-30 34 V6 Q-44 -8 -36 -28 Q-26 -46 0 -44 H16 Q40 -42 40 -14 Q40 6 26 14 V34Z','#e0382f'),('M-34 -4 Q-48 -8 -46 -22 Q-42 -34 -30 -28 Q-16 -20 -16 -4 Q-24 4 -34 -4Z','#b9281f'),(B(-32,30,60,14),'#ffffff')],
 'drop':[('M0 -46 Q34 0 34 16 Q34 44 0 44 Q-34 44 -34 16 Q-34 0 0 -46Z','#6ec6ff'),('M-20 16 Q-20 32 -4 34 V28 Q-13 26 -13 16Z','#ffffff')],
 'date':[(B(-40,-34,80,76),'#ffffff'),(B(-40,-34,80,20),'#d8302a'),(B(-24,-44,8,18)+B(16,-44,8,18),'#8a8f94'),('M-22 -2 L-14 -10 L0 4 L14 -10 L22 -2 L8 12 L22 26 L14 34 L0 20 L-14 34 L-22 26 L-8 12Z','#d8302a')],
 'phone':[('M-24 -46 H24 Q30 -46 30 -40 V40 Q30 46 24 46 H-24 Q-30 46 -30 40 V-40 Q-30 -46 -24 -46Z','#dfe4e8'),(B(-23,-36,46,66),'#23303a'),(B(-14,-10,24,14)+B(12,-6,4,6),'#ffffff'),(B(-12,-8,5,10),'#ff4a3d')],
 'car':[('M-48 26 V4 Q-48 -4 -38 -6 L-26 -28 H22 L36 -6 Q48 -4 48 6 V26Z','#e0382f'),('M-28 -8 L-20 -22 H-4 V-8Z M2 -22 H18 L28 -8 H2Z','#cfe8f5'),(O(-26,28,12)+O(26,28,12),'#24282c'),(O(-26,28,5)+O(26,28,5),'#cfd4d8')],
 'box':[(B(-36,-18,72,58),'#2f8a5b'),(B(-42,-30,84,14),'#25704a'),(B(-20,-26,40,5),'#10291c'),('M-16 -26 V-48 H16 V-26Z','#ffffff'),(B(-10,-42,20,3)+B(-10,-35,14,3),'#8a8f94')],
 'shrimp':[('M34 -34 Q-2 -48 -26 -24 Q-46 0 -28 26 Q-14 44 10 38 L22 46 L20 30 L34 24 L14 18 Q-6 22 -12 6 Q-14 -10 4 -14 Q24 -16 36 -26Z','#ff8a5b'),('M-34 -12 L-12 -4 L-13 1 L-38 -5Z M-37 10 L-13 8 L-11 13 L-34 17Z M-18 -31 L-3 -13 L-8 -11 L-23 -27Z','#ffd0b5'),(O(18,-30,4),'#24282c')],
 'shell':[('M0 34 L-46 -6 Q-44 -40 0 -42 Q44 -40 46 -6Z','#ffc9b0'),('M0 34 L-34 -24 L-29 -28 Z M0 34 L-13 -39 L-6 -40Z M0 34 L13 -39 L6 -40Z M0 34 L34 -24 L29 -28Z','#e98a6b'),(B(-16,32,32,9),'#e98a6b')],
 'eel':[('M-46 24 Q-30 2 -14 14 Q4 28 14 6 Q20 -12 4 -22 Q-2 -40 22 -42 Q48 -40 46 -20 Q42 -8 34 -10 Q40 20 20 34 Q-2 46 -20 32 Q-32 24 -46 40Z','#5f7f8f'),(O(32,-28,4),'#ffffff')],
 'jeans':[('M-30 -44 H30 L36 44 H8 L0 -8 L-8 44 H-36Z','#4a7fc0'),(B(-31,-44,62,10),'#33619b'),('M-26 8 h12 l-3 14 h-10Z','#ffd9b8')],
 'tag':[('M-44 -6 L-6 -44 H40 V2 L2 40Z M22 -32 a7 7 0 1 0 .1 0Z','#ffd23e'),('M-14 -2 L-9 -7 L11 13 L6 18Z M-2 -14 L3 -19 L23 1 L18 6Z','#d8302a')],
 'dress':[('M-18 -46 H-8 Q0 -36 8 -46 H18 L14 -14 L42 40 H-42 L-14 -14Z','#e94b8a'),(B(-15,-16,30,7),'#ffffff')],
 'pine':[('M-28 6 Q-28 -20 0 -20 Q28 -20 28 6 Q28 46 0 46 Q-28 46 -28 6Z','#f2b632'),('M-24 -4 L20 36 L16 40 L-28 2Z M24 -4 L-20 36 L-16 40 L28 2Z','#c98a1e'),('M0 -18 L-26 -34 L-10 -34 L-14 -50 L0 -38 L14 -50 L10 -34 L26 -34Z','#4f9a4a')],
 'tart':[('M-44 -8 H44 L32 32 H-32Z','#d9953f'),('M-44 -8 Q-40 -26 0 -26 Q40 -26 44 -8 Q40 4 0 4 Q-40 4 -44 -8Z','#ffdf5e'),('M-24 8 L-20 30 h5 L-18 8Z M-3 8 V30 h6 V8Z M24 8 L20 30 h-5 L18 8Z','#b87628')],
 'door':[(B(-28,-46,56,92),'#8a5a30'),(B(-20,-38,40,34)+B(-20,4,40,34),'#a9713f'),(O(18,2,4.5),'#ffd84d')],
 'trolley':[(B(-40,-22,72,8)+B(-40,4,72,8)+B(-40,-22,6,50)+B(26,-22,6,50),'#cfd4d8'),('M32 -22 L46 -36 L50 -31 L36 -16Z','#cfd4d8'),(B(-30,-38,26,16)+B(0,-38,24,16)+B(-30,-10,26,14)+B(0,-10,24,14),'#c98f4a'),(O(-30,34,8)+O(24,34,8),'#24282c')],
 'onion':[('M-6 44 L-12 6 L-34 -40 L-24 -44 L-4 -6 L-6 -48 H6 L4 -6 L24 -44 L34 -40 L12 6 L6 44Z','#5fae4a'),('M-7 44 L-10 20 H10 L7 44Z','#ffffff')],
 'tissue':[('M-24 -10 Q-34 -40 -8 -34 Q4 -52 14 -34 Q36 -36 24 -10Z','#ffffff'),(B(-42,-10,84,46),'#6ec6ff'),(B(-26,-10,52,7),'#2f6f9f')],
 'teapot':[('M-26 -14 H26 Q36 18 18 36 H-18 Q-36 18 -26 -14Z','#b5652f'),('M-28 0 L-48 -16 L-42 -22 L-26 -12Z M26 -8 Q50 -10 44 12 Q38 24 26 24 V16 Q36 14 36 6 Q36 -2 26 0Z','#b5652f'),('M-18 -16 Q-14 -28 0 -28 Q14 -28 18 -16Z','#8f4a20'),(O(0,-33,5),'#8f4a20')],
 'chair':[(B(-28,-46,8,90)+B(20,-46,8,90),'#a9713f'),(B(-28,-42,56,9),'#c98f4a'),(B(-28,-22,56,8),'#c98f4a'),(B(-34,0,68,11),'#c98f4a')],
 'vase':[('M-12 -46 H12 V-38 L8 -30 Q36 -14 30 14 Q26 34 14 42 H-14 Q-26 34 -30 14 Q-36 -14 -8 -30 L-12 -38Z','#ffffff'),('M-31 -2 H31 L30 6 H-30Z M-27 24 H27 L24 31 H-24Z','#2a5fae'),('M20 -44 h26 v16 h-26Z','#e94b3c')]}
