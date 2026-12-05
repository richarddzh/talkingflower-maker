"""Finished E profile in mm, board +Y down. All joins have a common tangent."""
import cmath
import json
import math
from pathlib import Path

RADIUS=38.0
MOUTH=-41.7
POSTS=(complex(35.1,5.1),complex(-35.1,5.1))
SIDE=29.9
# Only the placement search writes this input, inside its temporary copy.
trial_file=Path(__file__).with_name(".layout-trial.json")
TRIAL=json.loads(trial_file.read_text(encoding="utf-8")) if trial_file.exists() else {}
FRONT=TRIAL.get("front",28.9)
SW1_Y=TRIAL.get("key_y",20)
H3=tuple(TRIAL.get("h3",(14.4,11.5)))
U3_SHIFT=TRIAL.get("u3_shift",0)
C18_SHIFT=TRIAL.get("c18_shift",0)
BLEND=3.
TIP=.85
ROOT=1.
FLAT=5.3


def arc(a,b,center=0j,ccw=True):
    a0=cmath.phase(a-center)
    span=(cmath.phase(b-center)-a0)%(2*math.pi)
    if not ccw: span-=2*math.pi
    return a,center+abs(a-center)*cmath.exp(1j*(a0+span/2)),b


def tongue():
    face=complex(FLAT,MOUTH)
    side=complex(FLAT+TIP,MOUTH+TIP)
    x=side.real+ROOT
    c=complex(x,-math.sqrt((RADIUS+ROOT)**2-x*x))
    sh=c-ROOT
    outer=c*(RADIUS/(RADIUS+ROOT))
    return [arc(face,side,face+TIP*1j),(side,None,sh),arc(sh,outer,c,False)]


def profile():
    right=tongue()
    mirror=lambda p: -p.conjugate() if p is not None else None
    shapes=[(mirror(b),mirror(m),mirror(a)) for a,m,b in reversed(right)]
    shapes += [(complex(-FLAT,MOUTH),None,complex(FLAT,MOUTH)),*right]
    tail=right[-1][-1]
    # Centres of the convex fillets lie on the R-r inset circle and at
    # signed distance d-r from the origin. No polygonal corner approximations.
    for normal,d in ((1,SIDE),(1j,FRONT),(-1,SIDE)):
        offset=math.sqrt((RADIUS-BLEND)**2-(d-BLEND)**2)
        c0,c1=(normal*complex(d-BLEND,s*offset) for s in (-1,1))
        p0,p1=(c*RADIUS/(RADIUS-BLEND) for c in (c0,c1))
        q0,q1=(c+normal*BLEND for c in (c0,c1))
        shapes += [arc(tail,p0),arc(p0,q0,c0),(q0,None,q1),arc(q1,p1,c1)]
        tail=p1
    shapes.append(arc(tail,shapes[0][0]))
    return shapes


def routable(x,y,margin):
    # The conservative router mask reserves the fillet transition; exact copper
    # and drills are independently checked against routed arcs by KiCad DRC.
    p=complex(x,y)
    on_round=(abs(p)<=RADIUS-margin and abs(x)<=SIDE-margin and y<=FRONT-margin)
    on_tab=abs(x)<=FLAT-margin and MOUTH+margin<=y<0
    return on_round or on_tab
