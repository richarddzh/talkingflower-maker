"""Verify the assembled top-view envelopes against the *placed* board, in mm."""
import math
import pcbnew as k


def point(v):
    return complex(k.ToMM(v.x)-100, k.ToMM(v.y)-100)


def dot(a,b):
    return (a*b.conjugate()).real


def rect(center,w,h):
    return [center+complex(dx*w/2,dy*h/2) for dx,dy in ((-1,-1),(1,-1),(1,1),(-1,1))]


def circle(center,r):
    return center,r


def box(poly):
    return (min(z.real for z in poly),min(z.imag for z in poly),
            max(z.real for z in poly),max(z.imag for z in poly))


def gap(a,b):
    """Signed separation of two axis-aligned rectangles, two disks, or a disk and rectangle."""
    if isinstance(a,tuple) and isinstance(b,tuple):
        return abs(a[0]-b[0])-a[1]-b[1]
    if isinstance(b,tuple):
        lo,top,hi,bot=box(a)
        p,r=b
        return math.hypot(max(lo-p.real,p.real-hi,0),max(top-p.imag,p.imag-bot,0))-r
    if isinstance(a,tuple): return gap(b,a)
    l,t,r,d=box(a); L,T,R,D=box(b)
    x,y=max(l-R,L-r),max(t-D,T-d)
    return max(x,y) if max(x,y)<=0 else math.hypot(max(x,0),max(y,0))


def geometry(board, overlay=False):
    fp={f.GetReference():f for f in board.GetFootprints()}
    def at(ref): return point(fp[ref].GetPosition())
    def pad(ref,n): return point(fp[ref].FindPadByNumber(str(n)).GetPosition())
    def shapes(ref,layer):
        return [s for s in fp[ref].GraphicalItems() if isinstance(s,k.PCB_SHAPE) and s.GetLayer()==layer]
    edge=[s for s in board.GetDrawings() if s.GetLayer()==k.Edge_Cuts]
    assert len(edge)==2
    arc,=filter(lambda s:s.GetShape()==k.SHAPE_T_ARC,edge)
    flat,=filter(lambda s:s.GetShape()==k.SHAPE_T_SEGMENT,edge)
    o=point(arc.GetCenter()); ends=[point(flat.GetStart()),point(flat.GetEnd())]
    assert abs(o)<.002 and abs(k.ToMM(arc.GetRadius())-34)<.002 and abs(arc.GetArcAngle().AsDegrees())>340
    for z in (point(arc.GetStart()),point(arc.GetEnd())): assert min(abs(z-p) for p in ends)<.002
    midpoint=sum(ends)/2
    radial=(midpoint-o)/abs(midpoint-o)
    tangent=(ends[1]-ends[0])/abs(ends[1]-ends[0])
    assert abs(abs(ends[1]-ends[0])-9.2)<.002 and abs(dot(tangent,radial))<.0001
    assert abs(radial+1j)<.0001 and abs(midpoint.real)<.002
    datum,=shapes("J8",k.Dwgs_User)
    mouth=(point(datum.GetStart())+point(datum.GetEnd()))/2
    body,=shapes("J8",k.F_Fab)
    corners=[point(p) for p in (body.GetRectCorners() if body.GetShape()==k.SHAPE_T_RECT else body.GetPolyPoints())]
    assert len(corners)==4
    lips=sorted(corners,key=lambda z:dot(z,radial))[-2:]
    overhang=[dot(z-midpoint,radial) for z in lips]
    margins=[abs(ends[1]-ends[0])/2-abs(dot(z-midpoint,tangent)) for z in lips]
    assert abs(mouth-midpoint)<.002 and abs(mouth-at("J8")-3.675*radial)<.002
    assert abs(abs(lips[1]-lips[0])-8.94)<.002 and max(map(abs,overhang))<.002 and min(margins)>.128
    assert abs(overhang[0]-overhang[1])<.002  # both metal corners flush, not just their midpoint
    if not overlay:
        plane,=[z for z in board.Zones() if not z.GetIsRuleArea() and z.GetNetname()=="GND" and z.GetLayer()==k.In1_Cu]
        anchors=[p for p in fp["J8"].Pads() if p.GetNumber()=="SH"]
        assert len(anchors)==4 and all(p.GetAttribute()==k.PAD_ATTRIB_PTH and p.GetNetname()=="GND" and
            plane.HitTestFilledArea(k.In1_Cu,p.GetPosition()) for p in anchors)

    # C3 drawing: 18 x 23.50, first pad 1.38 from left / 1.59 from top.
    c3=rect(pad("J1",1)+complex(9-1.38,11.75-1.59),18,23.5)
    assert abs(pad("J2",1)-pad("J1",1)-15.24)<.002
    native=rect(complex(sum(z.real for z in c3)/4,box(c3)[1]+1.5),9,7)
    # Amp is a seller-board allowance, not a dimension from the IC datasheet.
    amp=rect((pad("J3",1)+pad("J3",7))/2-7.5j,21,20)
    p=(pad("J4",1)+pad("J4",6))/2
    # Bound V474 using the larger seller dimension on both axes, including 1.5 mm behind pin.
    tf=rect(p+7.75,18.5,18.5)
    slot=rect(p+12.25,16,14.5)  # allow metal lip up to 20.25 mm ahead of the pin row
    mic=circle((pad("J6",2)+pad("J7",2))/2,8)  # purchased width 14; reserve Ø16
    cap=rect(at("SW1"),18,18)  # full 1u skirt, swept at every switch position
    can,=[s for s in shapes("C1",k.F_Fab) if s.GetShape()==k.SHAPE_T_CIRCLE]
    c1=circle(point(can.GetCenter()),k.ToMM(can.GetRadius()))
    j10=shapes("J10",k.F_Fab)
    x0,y0,x1,y1=box([point(p) for s in j10 for p in (s.GetStart(),s.GetEnd())])
    terminal=rect(complex(x0+x1,y0+y1)/2,x1-x0,y1-y0)
    tools=[circle(point(s.GetCenter()),3) for s in j10 if s.GetShape()==k.SHAPE_T_CIRCLE]
    assert len(tools)==2
    bodies={"key":cap,"C3":c3,"amp":amp,"TF":tf,"TF lip":slot,"mic":mic,"C1":c1,"J10":terminal}
    for i,(name,body) in enumerate(bodies.items()):
        for other,obj in list(bodies.items())[i+1:]:
            if (name,other)==("TF","TF lip"): continue
            assert gap(body,obj)>.5, f"{name}/{other}: {gap(body,obj):.3f} mm"
    for tool in tools:
        for name,body in bodies.items():
            if name!="J10": assert gap(tool,body)>.5, f"J10 driver/{name}"
    assert abs(at("H2")-complex(5.2,-21.85))<.002
    northern_tool=circle(at("H2"),3)
    for name,obj in {**bodies,"J8":corners}.items():
        assert gap(northern_tool,obj)>.5, f"H2 6 mm driver/{name}"
    for ref in fp:
        if ref.startswith("H"): continue
        boxes=[s.GetBoundingBox() for s in shapes(ref,k.F_Fab)]
        x0=min(b.GetLeft() for b in boxes)/1e6-100
        x1=max(b.GetRight() for b in boxes)/1e6-100
        y0=min(b.GetTop() for b in boxes)/1e6-100
        y1=max(b.GetBottom() for b in boxes)/1e6-100
        assert gap(northern_tool,rect(complex(x0+x1,y0+y1)/2,x1-x0,y1-y0))>.5, f"H2 driver/{ref}"
    assert 34-abs(at("H2"))-3>.5
    for ref in ("H1","H2","H3"):
        head=circle(at(ref),2.5)  # 5 mm head/tool, straight down; fit H3 BEFORE plugging in TF
        for name,body in bodies.items():
            if ref=="H3" and name in ("TF","TF lip"): continue
            assert gap(head,body)>.45, f"{ref}/{name}"
    # Protect the upper native USB shell from the low external connector even in XY.
    usb_gap=box(native)[1]-max(z.imag for z in corners)
    assert usb_gap>.8
    assert all(abs(z)<34 for poly in (c3,amp,tf,slot,native,terminal) for z in poly)
    if overlay:
        def line(a,b):
            s=k.PCB_SHAPE(board);s.SetShape(k.SHAPE_T_SEGMENT)
            s.SetStart(vec(a));s.SetEnd(vec(b));s.SetLayer(k.User_1);s.SetWidth(k.FromMM(.12));board.Add(s)
        def vec(z): return k.VECTOR2I(k.FromMM(100+z.real),k.FromMM(100+z.imag))
        for body in [cap,c3,native,amp,tf,slot,mic,*tools,northern_tool]:
            if isinstance(body,tuple):
                p,r=body;s=k.PCB_SHAPE(board);s.SetShape(k.SHAPE_T_CIRCLE);s.SetCenter(vec(p));s.SetEnd(vec(p+r))
                s.SetLayer(k.User_1);s.SetWidth(k.FromMM(.12));board.Add(s)
            else:
                for a,b in zip(body,body[1:]+body[:1]): line(a,b)
    else:
        print(f"J8 mouth ({mouth.real:.4f}, {mouth.imag:.4f}), side margin {min(margins):.3f}, "
              f"max lip error {max(map(abs,overhang)):.4f} mm; 4 shell anchors to In1.GND.")
        for a,b in (("key","C3"),("key","TF"),("TF lip","mic"),("C1","mic"),("C1","amp"),("C3","J10")):
            print(f"{a}/{b}: {gap(bodies[a],bodies[b]):.2f} mm")
        print(f"J10 6-mm shaft/C3: {min(gap(t,c3) for t in tools):.2f}; J8/native: {usb_gap:.2f} mm")
        print(f"H2 6-mm shaft/C3: {gap(northern_tool,c3):.2f}; /J8: {gap(northern_tool,corners):.2f} mm")
