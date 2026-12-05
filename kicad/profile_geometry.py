"""Carrier profile in mm, board +Y down."""
import cmath
import math

RADIUS=38.0
POSTS=(complex(35.1,5.1),complex(-35.1,5.1))
SIDE=29.9
FRONT=28.9
REAR=-16.5
SW1_Y=20
H2=(5.2,-12)
H3=(14.4,11.5)
BLEND=3.
STEP_X=11.5
STEP_Y=-11.35
STEP_RADIUS=1.2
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
    rear=[-SIDE+10j,complex(-SIDE,REAR),complex(STEP_X,REAR),
          complex(STEP_X,STEP_Y),complex(SIDE,STEP_Y),SIDE+10j]
    rounds=[fillet(a,b,c,r) for (a,b,c),r in zip(zip(rear,rear[1:],rear[2:]),
                                                (BLEND,2.,STEP_RADIUS,BLEND))]
    shapes=[rounds[0]]
    for curve in rounds[1:]:
        shapes += [(shapes[-1][-1],None,curve[0]),curve]
    _,(p,q,c)=chord(1,SIDE)
    shapes += [(rounds[-1][-1],None,q),arc(q,p,c)]
    tail=p
    (p,q,c),(P,Q,C)=chord(1j,FRONT)
    shapes += [arc(tail,p),arc(p,q,c),(q,None,Q),arc(Q,P,C)]
    (p,q,c),_=chord(-1,SIDE)
    shapes += [arc(P,p),arc(p,q,c),(q,None,shapes[0][0])]
    return shapes


def passive_routable(x,y,margin):
    if not (math.hypot(x,y)<=RADIUS-margin and abs(x)<=SIDE-margin and REAR+margin<=y<=FRONT-margin):
        return False
    if x>STEP_X-margin and y<STEP_Y+margin:
        return False
    for X,Y,r,side in ((-SIDE+BLEND,REAR+BLEND,BLEND,-1),
                       (STEP_X-2,REAR+2,2,1),
                       (SIDE-BLEND,STEP_Y+BLEND,BLEND,1)):
        if side*(x-X)>0 and y<Y and math.hypot(x-X,y-Y)>r-margin:
            return False
    return True
