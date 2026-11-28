"""Verify the assembled top-view envelopes against the *placed* board, in mm."""
import math
import pcbnew as k
from profile_geometry import MOUTH, POSTS, RADIUS, SIDE, FRONT, FLAT, profile


def point(v):
    return complex(k.ToMM(v.x)-100, k.ToMM(v.y)-100)


def dot(a,b):
    return (a*b.conjugate()).real


def distance_to_segment(p,a,b):
    return abs(p-a-(b-a)*max(0,min(1,dot(p-a,b-a)/abs(b-a)**2))) if a!=b else abs(p-a)


def vertical_capsule_gap(p,w,h,edges):
    """Exact minimum between a vertical obround land/slot and routed lines/arcs."""
    assert h>=w
    a,b=p-1j*(h-w)/2,p+1j*(h-w)/2
    best=math.inf
    for s in edges:
        u,v=point(s.GetStart()),point(s.GetEnd())
        distances=[distance_to_segment(z,a,b) for z in (u,v)]
        if s.GetShape()==k.SHAPE_T_SEGMENT:
            distances.extend(distance_to_segment(z,u,v) for z in (a,b))
            if u.real!=v.real:
                t=(p.real-u.real)/(v.real-u.real)
                if 0<=t<=1 and a.imag<=(u+t*(v-u)).imag<=b.imag: distances.append(0)
        else:
            c,m=point(s.GetCenter()),point(s.GetArcMid())
            r=abs(u-c)
            def theta(z): return math.atan2(z.imag,z.real)%math.tau
            start=theta(u-c); sweep=(theta(v-c)-start)%math.tau
            if (theta(m-c)-start)%math.tau>sweep: start,sweep=theta(v-c),math.tau-sweep
            def on(z): return (theta(z-c)-start)%math.tau<=sweep+1e-8
            # Nearest arc to either capsule endpoint, transverse extrema, and
            # arc intersections with the interior of the capsule centreline.
            for z in (a,b):
                if on(z): distances.append(abs(abs(z-c)-r))
            for z in (c+r,c-r):
                if on(z): distances.append(distance_to_segment(z,a,b))
            if abs(p.real-c.real)<=r:
                dy=math.sqrt(max(0,r*r-(p.real-c.real)**2))
                for y in (c.imag+dy,c.imag-dy):
                    if a.imag<=y<=b.imag and on(complex(p.real,y)): distances.append(0)
        best=min(best,*distances)
    return best-w/2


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
    expected=profile()
    assert len(edge)==len(expected)
    segments=[s for s in edge if s.GetShape()==k.SHAPE_T_SEGMENT]
    def spans(s,a,b):
        x,y=point(s.GetStart()),point(s.GetEnd())
        return min(max(abs(x-a),abs(y-b)),max(abs(y-a),abs(x-b)))<.002
    tangents=[]
    for a,m,b in expected:
        s,=[s for s in edge if spans(s,a,b)]
        if m is None:
            assert s.GetShape()==k.SHAPE_T_SEGMENT
            tangents.append((b-a,b-a))
        else:
            assert s.GetShape()==k.SHAPE_T_ARC and abs(point(s.GetArcMid())-m)<.002
            c=point(s.GetCenter())
            sign=1j if dot(1j*(a-c),m-a)>0 else -1j
            tangents.append((sign*(a-c),sign*(b-c)))
    for (_,u),(v,_) in zip(tangents,tangents[1:]+tangents[:1]):
        assert dot(u/abs(u),v/abs(v))>.999999,"Non-tangent junction on finished profile"
    flat,=[s for s in segments if spans(s,complex(-FLAT,MOUTH),complex(FLAT,MOUTH))]
    o=0j; ends=[point(flat.GetStart()),point(flat.GetEnd())]
    midpoint=sum(ends)/2
    radial=(midpoint-o)/abs(midpoint-o)
    tangent=(ends[1]-ends[0])/abs(ends[1]-ends[0])
    assert abs(abs(ends[1]-ends[0])-10.6)<.002 and abs(dot(tangent,radial))<.0001
    assert abs(radial+1j)<.0001 and abs(midpoint-MOUTH*1j)<.002
    assert abs(at("J8")-(MOUTH+3.675)*1j)<.002 and abs(abs(fp["J8"].GetOrientationDegrees())-180)<.001
    datum,=shapes("J8",k.Dwgs_User)
    mouth=(point(datum.GetStart())+point(datum.GetEnd()))/2
    body,=shapes("J8",k.F_Fab)
    corners=[point(p) for p in (body.GetRectCorners() if body.GetShape()==k.SHAPE_T_RECT else body.GetPolyPoints())]
    assert len(corners)==4
    lips=sorted(corners,key=lambda z:dot(z,radial))[-2:]
    overhang=[dot(z-midpoint,radial) for z in lips]
    margins=[abs(ends[1]-ends[0])/2-abs(dot(z-midpoint,tangent)) for z in lips]
    assert abs(mouth-midpoint)<.002 and abs(mouth-at("J8")-3.675*radial)<.002
    assert abs(abs(lips[1]-lips[0])-8.94)<.002 and max(map(abs,overhang))<.002 and min(margins)>.828
    assert abs(overhang[0]-overhang[1])<.002  # both metal corners flush, not just their midpoint
    if not overlay:
        plane,=[z for z in board.Zones() if not z.GetIsRuleArea() and z.GetNetname()=="GND" and z.GetLayer()==k.In1_Cu]
        anchors=[p for p in fp["J8"].Pads() if p.GetNumber()=="SH"]
        guides=[p for p in fp["J8"].Pads() if p.GetAttribute()==k.PAD_ATTRIB_NPTH]
        assert plane.GetPadConnection()==k.ZONE_CONNECTION_FULL and len(guides)==2
        fill=plane.GetFilledPolysList(k.In1_Cu)
        assert fill.OutlineCount()==1 and fill.Contains(fp["J10"].FindPadByNumber("2").GetPosition(),0)
        assert len(anchors)==4 and all(p.GetAttribute()==k.PAD_ATTRIB_PTH and p.GetNetname()=="GND" and
            fill.Contains(p.GetPosition(),0) for p in anchors)
        for x,y,w,h,kind in [(4.32,MOUTH+2.6,.6,1.4,"front SH"),(4.32,MOUTH+6.78,.6,1.7,"rear SH"),
                            (2.89,MOUTH+6.28,.65,.65,"locator")]:
            clear=[]; lands=[]
            for sign in (-1,1):
                p,=[p for p in (guides if kind=="locator" else anchors)
                    if abs(point(p.GetPosition())-complex(sign*x,y))<.002]
                assert (k.ToMM(p.GetDrillSize().x),k.ToMM(p.GetDrillSize().y))==(w,h)
                clear.append(vertical_capsule_gap(point(p.GetPosition()),w,h,edge))
                if kind!="locator":
                    sz=p.GetSize()
                    lands.append(vertical_capsule_gap(point(p.GetPosition()),k.ToMM(sz.x),k.ToMM(sz.y),edge))
            assert min(clear)>1.37 and abs(clear[0]-clear[1])<.002
            if lands: assert min(lands)>1.17 and abs(lands[0]-lands[1])<.002
            print(f"J8 {kind} at (±{x:.2f},{y:.3f}), drill {w} x {h}: rim to profile {min(clear):.3f} mm"
                  +(f", land to profile {min(lands):.3f} mm" if lands else ""))

    # C3 drawing: 18 x 23.50, first pad 1.38 from left / 1.59 from top.
    c3=rect(pad("J1",1)+complex(9-1.38,11.75-1.59),18,23.5)
    assert abs(pad("J2",1)-pad("J1",1)-15.24)<.002
    native=rect(complex(sum(z.real for z in c3)/4,box(c3)[1]+1.5),9,7)
    # Amp is a seller-board allowance, not a dimension from the IC datasheet.
    j3=(pad("J3",1)+pad("J3",7))/2
    amp=rect(j3-7.5j,21,20)
    p=(pad("J4",1)+pad("J4",6))/2
    # Bound V474 using the larger seller dimension on both axes, including 1.5 mm behind pin.
    tf=rect(p+7.75,18.5,18.5)
    slot=rect(p+12.25,16,14.5)  # allow metal lip up to 20.25 mm ahead of the pin row
    mic=circle((pad("J6",2)+pad("J7",2))/2,8)  # purchased width 14; reserve Ø16
    cap=rect(at("SW1"),18.3,18.3)
    finger=circle(at("SW1"),14)  # projected access at the lid, not a component at board level
    can,=[s for s in shapes("C1",k.F_Fab) if s.GetShape()==k.SHAPE_T_CIRCLE]
    c1=circle(point(can.GetCenter()),k.ToMM(can.GetRadius()))
    j10=shapes("J10",k.F_Fab)
    x0,y0,x1,y1=box([point(p) for s in j10 for p in (s.GetStart(),s.GetEnd())])
    terminal=rect(complex(x0+x1,y0+y1)/2,x1-x0,y1-y0)
    tools=[circle(point(s.GetCenter()),3) for s in j10 if s.GetShape()==k.SHAPE_T_CIRCLE]
    assert len(tools)==2
    bodies={"key":cap,"C3":c3,"amp":amp,"TF":tf,"TF lip":slot,"mic":mic,"C1":c1,"J10":terminal}
    speaker=rect(-22j,30.2,20.2)
    assert box(speaker)[3]<0 and box(cap)[1]>0 and mic[0].imag-mic[1]>0
    for name,obj in {**bodies,"native USB":native,"finger":finger}.items():
        if name not in ("TF","TF lip","amp"): assert gap(speaker,obj)>.5, f"speaker/{name}: {gap(speaker,obj):.3f}"
    assert gap(native,amp)>.5 and gap(finger,amp)>.5
    for post in POSTS:
        for name,obj in bodies.items(): assert gap(circle(post,3.65),obj)>.45, f"lid post/{name}"
    for i,(name,body) in enumerate(bodies.items()):
        for other,obj in list(bodies.items())[i+1:]:
            if (name,other)==("TF","TF lip"): continue
            assert gap(body,obj)>.5, f"{name}/{other}: {gap(body,obj):.3f} mm"
    for tool in tools:
        for name,body in bodies.items():
            if name!="J10": assert gap(tool,body)>.5, f"J10 driver/{name}"
    for ref,location in {"SW1":-17+21j,"H1":-20+6j,"H2":5.2-21.85j,"H3":19.4+28.9j}.items():
        assert abs(at(ref)-location)<.002,ref
    sw_pads=list(fp["SW1"].Pads())
    contacts=[p for p in sw_pads if p.GetAttribute()==k.PAD_ATTRIB_PTH]
    assert len(sw_pads)==5 and len(contacts)==2 and all(p.GetDrillSize().x==p.GetDrillSize().y for p in sw_pads)
    assert all(p.GetShape(k.F_Cu)==k.PAD_SHAPE_CIRCLE for p in contacts)
    def edge_lower(p):
        return vertical_capsule_gap(p,0,0,edge)
    sw_web=min(edge_lower(point(p.GetPosition()))-k.ToMM(p.GetDrillSize().x)/2 for p in sw_pads)
    sw_land=min(edge_lower(point(p.GetPosition()))-k.ToMM(p.GetSize().x)/2 for p in contacts)
    cap_case=max(abs(p) for p in cap)
    assert sw_web>1.5 and sw_land>3.9 and 40.3-cap_case>.3
    finger_case=abs(at("SW1"))+finger[1]
    assert gap(finger,c3)>.1 and gap(finger,mic)>0
    northern_tool=circle(at("H2"),3)
    for name,obj in {**bodies,"J8":corners}.items():
        if name not in ("TF","TF lip"): assert gap(northern_tool,obj)>.5, f"H2 6 mm driver/{name}"
    for ref in fp:
        if ref.startswith("H"): continue
        boxes=[s.GetBoundingBox() for s in shapes(ref,k.F_Fab)]
        x0=min(b.GetLeft() for b in boxes)/1e6-100
        x1=max(b.GetRight() for b in boxes)/1e6-100
        y0=min(b.GetTop() for b in boxes)/1e6-100
        y1=max(b.GetBottom() for b in boxes)/1e6-100
        assert gap(northern_tool,rect(complex(x0+x1,y0+y1)/2,x1-x0,y1-y0))>.5, f"H2 driver/{ref}"
    assert edge_lower(at("H2"))-3>.5
    for ref in ("H1","H2","H3"):
        head=circle(at(ref),2.5)  # 5 mm head/tool, straight down; fit H3 BEFORE plugging in TF
        assert edge_lower(at(ref))-head[1]>.5, f"{ref} head/rim"
        for name,body in bodies.items():
            if ref=="H2" and name in ("TF","TF lip"): continue
            assert gap(head,body)>.45, f"{ref}/{name}"
    # Protect the upper native USB shell from the low external connector even in XY.
    usb_gap=box(native)[1]-max(z.imag for z in corners)
    assert usb_gap>.8
    assert all(abs(z)<RADIUS for poly in (c3,amp,tf,slot,native,terminal) for z in poly)
    if overlay:
        def line(a,b):
            s=k.PCB_SHAPE(board);s.SetShape(k.SHAPE_T_SEGMENT)
            s.SetStart(vec(a));s.SetEnd(vec(b));s.SetLayer(k.User_1);s.SetWidth(k.FromMM(.12));board.Add(s)
        def vec(z): return k.VECTOR2I(k.FromMM(100+z.real),k.FromMM(100+z.imag))
        for body in [cap,finger,c3,native,amp,tf,slot,mic,*tools,northern_tool,speaker]:
            if isinstance(body,tuple):
                p,r=body;s=k.PCB_SHAPE(board);s.SetShape(k.SHAPE_T_CIRCLE);s.SetCenter(vec(p));s.SetEnd(vec(p+r))
                s.SetLayer(k.User_1);s.SetWidth(k.FromMM(.12));board.Add(s)
            else:
                for a,b in zip(body,body[1:]+body[:1]): line(a,b)
    else:
        print(f"PCB centred on case; +Y down on board, +Y rear in case. R39, chords x=±{SIDE} and y={FRONT}; all joins tangent.")
        for i,p in enumerate(POSTS):
            print(f"L{(2,1,3)[i]} boss radial clearance: {edge_lower(p)-3.65:.3f} mm")
        print(f"J8 footprint ({at('J8').real:.3f},{at('J8').imag:.3f}) at 180 deg; "
              f"case mating plane Y={-mouth.imag:.3f} mm (external rear wall)")
        print("; ".join(f"{r} ({at(r).real:.2f},{at(r).imag:.2f})" for r in ("SW1","H1","H2","H3")))
        print(f"J8 mouth ({mouth.real:.4f}, {mouth.imag:.4f}), side margin {min(margins):.3f}, "
              f"max lip error {max(map(abs,overhang)):.4f} mm; 4 shell anchors to In1.GND.")
        for a,b in (("key","C3"),("key","TF"),("TF lip","mic"),("C1","mic"),("C1","amp"),("C3","J10")):
            print(f"{a}/{b}: {gap(bodies[a],bodies[b]):.2f} mm")
        print(f"J10 6-mm shaft/C3: {min(gap(t,c3) for t in tools):.2f}; J8/native: {usb_gap:.2f} mm")
        print(f"H2 6-mm shaft/C3: {gap(northern_tool,c3):.2f}; /J8: {gap(northern_tool,corners):.2f} mm")
        print(f"H1 5-mm head/key: {gap(circle(at('H1'),2.5),cap):.2f} mm")
        print(f"SW1 ({at('SW1').real:.2f},{at('SW1').imag:.2f}): drill / contact land to rim "
              f"{sw_web:.3f} / {sw_land:.3f} mm (conservative lower limits); 18.3-mm cap corner radius in case {cap_case:.3f} mm")
        print(f"28-mm finger projection/C3: {gap(finger,c3):.3f} mm; finger/40.3-mm inner wall: {40.3-finger_case:.3f} mm")
        for name,body in {**bodies,"speaker":speaker}.items():
            bb=box(body) if not isinstance(body,tuple) else (body[0].real-body[1],body[0].imag-body[1],body[0].real+body[1],body[0].imag+body[1])
            print(f"{name} case XY bounds: x {bb[0]:.2f}..{bb[2]:.2f}, y {-bb[3]:.2f}..{-bb[1]:.2f}")
