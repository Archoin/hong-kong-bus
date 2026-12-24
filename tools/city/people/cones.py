"""The variations of the ball and cone. The model is always the same: cone.glsl reshapes it with six numbers.

  python tools/city/people/cones.py      write captures/people/cones.json
"""
import json
from people import PEOPLE, OUT, cone
#   id, name, look [ball, height, width, curve], look2 [tuck at the foot, waist], what it is like
VARIANTS = [
 ('1','As it was',[1,1,1,0],[0,0],'The first version, for comparison.'),
 ('2','Small ball, tall',[.78,1.08,1,0],[0,0],'Closest to a chess piece. Elegant, but the face gets small.'),
 ('3','Big ball',[1.28,1,1,0],[0,0],'Same height, much more face.'),
 ('4','Big ball, short',[1.42,.84,1.12,0],[0,0],'Child-like. Every face is easy to read.'),
 ('5','Short and wide',[1.12,.76,1.38,0],[0,0],'Sturdy, like a traffic cone. Takes the most room on the pavement.'),
 ('6','Bell',[1.18,.95,1.22,.95],[0,0],'Curves inward and flares at the foot, like a skirt.'),
 ('7','Dome',[1.18,.95,.98,-.95],[0,0],'Curves outward, with round shoulders. Bags sit well on it.'),
 ('8','Pear',[1.18,.95,1.12,-.6],[.32,0],'Fullest at the hips and tucked in at the foot. Soft and a bit wobbly.'),
 ('9','Waist',[1.18,.97,1.12,-.45],[0,1],'A gentle waist at the belt, so top and bottom read as two parts.'),
 ('10','Big ball, soft bell',[1.32,.95,1.2,.55],[0,0],'A mix of 3 and 6. The big face, and a light curve that still reads as a cone.'),
 ('11','Chosen',[1.33,.94,1.05,-.6],[.12,0],'Your numbers: a big ball on a soft dome, slightly tucked in at the foot. It hops.')]
CHOSEN = '11'      # picked by the owner on 24 December 2026, with the hop. Use this shape for every person
HOPS = {CHOSEN}    # the others waddle
def dims(): return {p['id']: [round(v, 4) for v in cone(p).dims] for p in PEOPLE}
if __name__ == '__main__':
    (OUT/'cones.json').write_text(json.dumps(dict(body=dims(), looks={'v'+v[0]: v[2]+v[3] for v in VARIANTS}, hops=['v'+i for i in HOPS]))); print(dims())
