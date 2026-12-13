"""Check the passive carrier against the frozen case and add a 1:1 overlay."""
import math

import pcbnew as k
from profile_geometry import BLEND, FRONT, MOUNTS, MODULE, POSTS, REAR, SIDE, SW1_Y, passive_profile

# Conservative XY and Z gauges; see assets/references/README.md.
TF_SIZE = (19, 28.5)
TF_CENTER_FROM_ROW = 10
# Socket at upper tolerance, shoulder, daughterboard, solder, unseated allowance (mm).
TF_STACK_STANDARD = 8.8 + 2.7 + 1.8 + 2.0 + .7
# Bound the old order without relying on *any* of its exposed pins entering
# the short socket. This is a geometric envelope, not a mating specification.
TF_STACK = 18.5  # covers 5.3 socket + 9.3 shoulder/pin + 1.8 board + 2.0 solder

def point(v):
    return complex(k.ToMM(v.x)-100, k.ToMM(v.y)-100)


def gap(a,b):
    x,y = max(a[0]-b[2],b[0]-a[2]),max(a[1]-b[3],b[1]-a[3])
    return math.hypot(max(0,x),max(0,y)) if max(x,y)>0 else max(x,y)


def rect(p,w,h):
    return p.real-w/2,p.imag-h/2,p.real+w/2,p.imag+h/2


def corners(box):
    x,y,X,Y=box
    return [complex(x,y),complex(X,y),complex(X,Y),complex(x,Y)]


def outline_clearance(p, vertices):
    return min(abs(p-a-v*max(0,min(1,((p-a)*v.conjugate()).real/abs(v)**2)))
               for a,b in zip(vertices,vertices[1:]+vertices[:1]) if (v:=b-a))


def geometry(board, overlay=False):
    fp={f.GetReference():f for f in board.GetFootprints()}

    def at(ref):
        return point(fp[ref].GetPosition())

    def pad(ref,n):
        return point(fp[ref].FindPadByNumber(str(n)).GetPosition())

    edges=[s for s in board.GetDrawings() if s.GetLayer()==k.Edge_Cuts]
    expected=passive_profile()
    assert len(edges)==len(expected)
    for a,m,b in expected:
        def matches(s):
            p,q=point(s.GetStart()),point(s.GetEnd())
            return min(max(abs(a-p),abs(b-q)),max(abs(a-q),abs(b-p)))<.002
        edge,=[s for s in edges if matches(s)]
        if m is None:
            assert edge.GetShape()==k.SHAPE_T_SEGMENT
        else:
            assert edge.GetShape()==k.SHAPE_T_ARC and abs(point(edge.GetArcMid())-m)<.002
    profile=k.SHAPE_POLY_SET()
    assert board.GetBoardPolygonOutlines(profile,False) and profile.OutlineCount()==1 and profile.HoleCount(0)==0
    chain=profile.COutline(0)
    vertices=[point(chain.CPoint(i)) for i in range(chain.PointCount())]
    width=max(p.real for p in vertices)-min(p.real for p in vertices)
    height=max(p.imag for p in vertices)-min(p.imag for p in vertices)
    area=abs(sum((a.conjugate()*b).imag for a,b in zip(vertices,vertices[1:]+vertices[:1])))/2
    rear_edges=[(a,b) for edge in edges if edge.GetShape()==k.SHAPE_T_SEGMENT
                for a,b in [(point(edge.GetStart()),point(edge.GetEnd()))]
                if max(abs(a.imag-REAR),abs(b.imag-REAR))<.002]
    assert len(rear_edges)==1 and abs(abs(rear_edges[0][1]-rear_edges[0][0])-2*(SIDE-BLEND))<.002
    assert area<2410 and abs(width-2*SIDE)<.002 and abs(height-(FRONT-REAR))<.002
    for ref,p in {**{r:complex(*xy) for r,xy in MOUNTS.items()},"SW1":complex(2.2,SW1_Y),
                  "J6":27.5+15.46j,"J7":19.88+15.46j}.items():
        assert abs(at(ref)-p)<.002,ref
        if ref.startswith("H"):
            assert outline_clearance(p,vertices)>3.3, f"{ref} screw head support"
            for other,f in fp.items():
                if other in MOUNTS: continue
                for land in f.Pads():
                    bb=land.GetBoundingBox()
                    a,b=point(bb.GetOrigin()),point(bb.GetEnd())
                    d=math.hypot(max(a.real-p.real,p.real-b.real,0),max(a.imag-p.imag,p.imag-b.imag,0))
                    assert d>4.25, f"{ref} pillar vs {other}-{land.GetNumber()}: {d:.2f}"
                box=f.GetBoundingBox(False,False)
                a,b=point(box.GetOrigin()),point(box.GetEnd())
                assert gap(rect(p,0,0),(a.real,a.imag,b.real,b.imag))>3.0, f"{ref} tool vs {other}"

    x,y,X,Y=MODULE
    assert (X-x,Y-y)==(13,17) and Y<REAR
    for p in corners(MODULE):
        assert abs(p)<38.65-.3
        assert not profile.Contains(k.VECTOR2I(k.FromMM(100+p.real),k.FromMM(100+p.imag)),0)

    mic=(pad("J6",2)+pad("J7",2))/2
    terminal=(pad("J10",1)+pad("J10",2))/2
    tf=(pad("J4",1)+pad("J4",6))/2-TF_CENTER_FROM_ROW*1j
    parts={
        "C3":rect(pad("J1",1)+complex(7.62,10.16),18,23.5),
        "amp":rect((pad("J3",1)+pad("J3",7))/2-7.5,20,18.5),
        "TF":rect(tf,*TF_SIZE),
        "key":rect(at("SW1"),18.3,18.3),
        "mic":rect(mic,16,16),
        "J10":rect(terminal-.05j,7.9,6.9),
    }
    for name,box in parts.items():
        assert gap(MODULE,box)>.5, f"power module/{name}"
    for ref,others in (("TF",("J10","amp","C3","key","mic")),("J10",("C3","key"))):
        for other in others:
            assert gap(parts[ref],parts[other])>.5, f"{ref}/{other}"
    c3=parts["C3"]
    plug=rect(complex((c3[0]+c3[2])/2,c3[1]-6),10,12)
    assert gap(plug,parts["J10"])>.5 and gap(plug,parts["TF"])>.5, "Native plug insertion path"
    if overlay:
        def vec(z):
            return k.VECTOR2I(k.FromMM(100+z.real),k.FromMM(100+z.imag))

        def draw_box(box):
            pts=corners(box)
            for a,b in zip(pts,pts[1:]+pts[:1]):
                s=k.PCB_SHAPE(board)
                s.SetShape(k.SHAPE_T_SEGMENT)
                s.SetStart(vec(a))
                s.SetEnd(vec(b))
                s.SetLayer(k.User_1)
                s.SetWidth(k.FromMM(.12))
                board.Add(s)

        for box in (*parts.values(),rect(-22j,30.2,20.2),MODULE,plug):
            draw_box(box)
        for center,radius in [(p,3.65) for p in POSTS]+[(mic,8)]:
            s=k.PCB_SHAPE(board)
            s.SetShape(k.SHAPE_T_CIRCLE)
            s.SetCenter(vec(center))
            s.SetEnd(vec(center+radius))
            s.SetLayer(k.User_1)
            s.SetWidth(k.FromMM(.12))
            board.Add(s)
    else:
        print(f"Centred on case, +Y down on board, +Y rear in case. One straight rear edge at y={REAR:g} mm; ends R{BLEND:g}.")
        print(f"Routed outline: {width:.2f} x {height:.2f} mm; area {area:.0f} mm² before drills.")
        print(f"13 x 17 mm clear rectangle behind PCB: x={x}..{X}, board y={y}..{Y}.")
        for ref in MOUNTS:
            print(f"{ref} centre to routed edge: {outline_clearance(at(ref),vertices):.2f} mm.")
        print(f"TF V3 XY gauge: {TF_SIZE[0]} x {TF_SIZE[1]} mm, "
              f"C3 clearance {gap(parts['TF'],parts['C3']):.2f} mm, "
              f"amp clearance {gap(parts['TF'],parts['amp']):.2f} mm.")
        print("; ".join(f"{ref} ({at(ref).real:.2f},{at(ref).imag:.2f})" for ref in (*MOUNTS,"SW1","J6","J7","J4","J10")))
