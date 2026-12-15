import wave, math, struct, random, os
random.seed(8); rate=22050

def save(name,secs,fn):
 with wave.open('assets/audio/'+name+'.wav','w') as w:
  w.setparams((1,2,rate,0,'NONE','not compressed'))
  w.writeframes(b''.join(struct.pack('<h',int(max(-1,min(1,fn(i/rate)))*25000)) for i in range(int(secs*rate))))
save('engine',1,lambda t:.28*math.sin(2*math.pi*55*t)+.14*math.sin(2*math.pi*110*t)+.06*math.sin(2*math.pi*165*t))
save('horn',.45,lambda t:(math.sin(2*math.pi*392*t)+.7*math.sin(2*math.pi*493.88*t))*.23*min(1,t*40)*min(1,(.45-t)*20))
save('coin',.45,lambda t:math.sin(2*math.pi*(880 if t<.12 else 1320)*t)*.45*math.exp(-t*8))
save('board',.16,lambda t:math.sin(2*math.pi*660*t)*.22*math.exp(-t*25))
save('bump',.22,lambda t:random.uniform(-1,1)*.38*math.exp(-t*20)+math.sin(2*math.pi*65*t)*.25*math.exp(-t*15))
save('bell',.7,lambda t:(math.sin(2*math.pi*660*t)+.5*math.sin(2*math.pi*990*t))*.3*math.exp(-t*6))
# Build the 3 cozy BGM loops (morning, afternoon, night).
from build_bgm import build_all as build_bgm_all
build_bgm_all()
