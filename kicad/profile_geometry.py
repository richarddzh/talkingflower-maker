"""Carrier profile in mm, board +Y down."""
import cmath
import math

RADIUS=38.0
POSTS=(complex(35.1,5.1),complex(-35.1,5.1))
SIDE=29.9
FRONT=28.9
REAR=-11.35
SW1_Y=20
MOUNTS={"H1":(-25,-7.25), "H2":(21.5,-7.4), "H3":(-23.5,25.15), "H4":(23.5,25.15)}
BLEND=3.
MODULE=(12.5,-28.5,25.5,-11.5)


def arc(a,b,center=0j,ccw=True):
    a0=cmath.phase(a-center)
    span=(cmath.phase(b-center)-a0)%(2*math.pi)
    if not ccw: span-=2*math.pi
    return a,center+abs(a-center)*cmath.exp(1j*(a0+span/2)),b


def chord(normal,d):
    # Centres of the convex fillets lie on the R-r inset circle and at
    # signed distance d-r from the origin.
    offset=math.sqrt((RADIUS-BLEND)**2-(d-BLEND)**2)
    centers=[normal*complex(d-BLEND,s*offset) for s in (-1,1)]
    return [(c*RADIUS/(RADIUS-BLEND),c+normal*BLEND,c) for c in centers]


def fillet(prev,p,nxt,r):
    u=(p-prev)/abs(p-prev)
    v=(nxt-p)/abs(nxt-p)
    turn=cmath.phase(v/u)
    d=r*math.tan(abs(turn)/2)
    a,b=p-u*d,p+v*d
    c=a+(1j if turn>0 else -1j)*u*r
    return arc(a,b,c,turn>0)


def passive_profile():
    left,right=complex(-SIDE,REAR),complex(SIDE,REAR)
    rear_left=fillet(-SIDE+10j,left,right,BLEND)
    rear_right=fillet(left,right,SIDE+10j,BLEND)
    shapes=[rear_left,(rear_left[-1],None,rear_right[0]),rear_right]
    _,(p,q,c)=chord(1,SIDE)
    shapes += [(rear_right[-1],None,q),arc(q,p,c)]
    tail=p
    (p,q,c),(P,Q,C)=chord(1j,FRONT)
    shapes += [arc(tail,p),arc(p,q,c),(q,None,Q),arc(Q,P,C)]
    (p,q,c),_=chord(-1,SIDE)
    shapes += [arc(P,p),arc(p,q,c),(q,None,shapes[0][0])]
    return shapes


def passive_routable(x,y,margin):
    if not (math.hypot(x,y)<=RADIUS-margin and abs(x)<=SIDE-margin and REAR+margin<=y<=FRONT-margin):
        return False
    X,Y=SIDE-BLEND,REAR+BLEND
    return abs(x)<=X or y>=Y or math.hypot(abs(x)-X,y-Y)<=BLEND-margin
