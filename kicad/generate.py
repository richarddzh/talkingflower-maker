"""Build the socket carrier with the Python interpreter bundled with KiCad 10."""
from collections import defaultdict
from heapq import heappop, heappush
import json
import math
import os
from pathlib import Path

import pcbnew as k

HERE = Path(__file__).resolve().parent
LIB = Path(os.environ.get("KICAD10_FOOTPRINT_DIR", r"C:\Program Files\KiCad\10.0\share\kicad\footprints"))
BOARD = HERE / "flower.kicad_pcb"
b = k.BOARD()
b.SetCopperLayerCount(4)
layers = [k.F_Cu, k.In1_Cu, k.In2_Cu, k.B_Cu]
nets, footprints = {}, {}
holes = [(-16, 24), (4, -24), (4, 25)]
rf = (-13, -0.8, -1.8, 7.0)
diameter = 68
mm = k.FromMM


def pos(x, y):
    return k.VECTOR2I(mm(100+x), mm(100+y))


def net(n):
    if n not in nets:
        nets[n] = k.NETINFO_ITEM(b, n)
        b.Add(nets[n])
    return nets[n]


def part(ref, lib, name, val, x, y, pins, ang=0, back=False):
    f = k.FootprintLoad(str(LIB/(lib+".pretty")), name)
    if not f:
        raise ValueError(name)
    f.SetFPIDAsString(lib+":"+name)
    f.SetReference(ref)
    f.SetValue(val)
    b.Add(f)
    f.SetPosition(pos(x, y))
    if back:
        f.Flip(f.GetPosition(), k.FLIP_DIRECTION_LEFT_RIGHT)
    f.SetOrientationDegrees(ang)
    for field in (f.Reference(), f.Value()):
        field.SetVisible(False)
    for p in f.Pads():
        if p.GetNumber() and pins[int(p.GetNumber())-1]:
            p.SetNet(net(pins[int(p.GetNumber())-1]))
    footprints[ref] = f


def socket(ref, x, y, pins, val, ang=0, back=False):
    part(ref, "Connector_PinSocket_2.54mm", f"PinSocket_1x{len(pins):02d}_P2.54mm_Vertical",
         val, x, y, pins, ang, back)


def text(s, x, y, back=False, size=0.9):
    t = k.PCB_TEXT(b)
    t.SetText(s)
    t.SetTextSize(k.VECTOR2I(mm(size), mm(size)))
    t.SetTextThickness(mm(.15))
    t.SetPosition(pos(x, y))
    t.SetLayer(k.B_SilkS if back else k.F_SilkS)
    t.SetMirrored(back)
    b.Add(t)


def outline(points, layer, label=None):
    z = k.ZONE(b)
    z.SetLayer(layer)
    if label:
        z.SetZoneName(label)
        z.SetIsRuleArea(True)
        for setter in (z.SetDoNotAllowTracks, z.SetDoNotAllowVias, z.SetDoNotAllowZoneFills):
            setter(True)
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowFootprints(False)
    else:
        z.SetNet(net("GND"))
        z.SetLocalClearance(mm(.25))
        z.SetPadConnection(k.ZONE_CONNECTION_FULL)
    z.Outline().NewOutline()
    for x, y in points:
        p = pos(x, y)
        z.Outline().Append(p.x,p.y)
    b.Add(z)


def circle(x, y, r, n=96):
    return [(x+r*math.cos(i*math.tau/n), y+r*math.sin(i*math.tau/n)) for i in range(n)]


edge = k.PCB_SHAPE(b)
edge.SetShape(k.SHAPE_T_CIRCLE)
edge.SetCenter(pos(0, 0))
edge.SetEnd(pos(diameter/2, 0))
edge.SetLayer(k.Edge_Cuts)
edge.SetWidth(mm(.05))
b.Add(edge)
for i, (x,y) in enumerate(holes, 1):
    part(f"H{i}", "MountingHole", "MountingHole_3mm", "D3.0 NPTH", x, y, [])
    for layer in layers:
        outline(circle(x,y,3,48), layer, f"H{i} screw head")
for layer in layers:
    x,y,X,Y = rf
    outline([(x,y),(X,y),(X,Y),(x,Y)], layer, "C3 antenna")

# Board top view: USB north. The module's right header is numbered here top to bottom.
socket("J1", -15,-18, [None,"GND","3V3","KEY","TF_CS",None,"TF_CLK","BCLK","WS"], "C3 left (5V NC)")
socket("J2", .24,-18, ["TF_MOSI","TF_MISO",None,None,None,None,None,"MIC_SD","AMP_DIN"], "C3 right")
socket("J3", 6,0, ["WS","BCLK","AMP_DIN",None,None,"GND","3V3"], "MAX98357A 3V3", 90)
# Module body extends toward +X; square pad at the top. No unverified supply pin is hard-wired.
tfpins=[f"TF_PAD{i}" for i in range(1,7)]
socket("J4", -10,10, tfpins, "TF module")
part("J11","Connector_PinHeader_2.54mm","PinHeader_1x06_P2.54mm_Vertical","TF pad breakout", -28,-10,tfpins)
socket("J5", -23,2.5, ["GND","3V3","TF_MISO","TF_MOSI","TF_CLK","TF_CS"], "TF assignment strip",180)
socket("J6", 24.06,11.46, ["BCLK","WS","GND"], "MIC SCK WS L/R")
socket("J7", 16.44,11.46, ["MIC_SD","3V3","GND"], "MIC SD VDD GND")
part("SW1","Button_Switch_Keyboard","SW_Cherry_MX_1.00u_PCB","Single MX key", -16.96,6.92,["KEY","GND"])
# Wire entry faces the USB-side rim, with ferrules parallel to the PCB.
part("J10","TerminalBlock_Phoenix","TerminalBlock_Phoenix_PTSM-0,5-2-2.5-H-THR_1x02_P2.50mm_Horizontal",
     "Phoenix 1770885 / BAT+ GND", -19.8,-20,["BAT+","GND"],180)
part("JP1","Connector_PinHeader_2.54mm","PinHeader_1x02_P2.54mm_Vertical","3V3 RUN shunt", -8,-23,["BUCK_3V3","3V3"],90)
part("F1","Fuse","Fuse_1812_4532Metric","1812L150/16 resettable 1.5A", -13,-26,["BAT+","VBAT_F"])
part("C1","Capacitor_THT","CP_Radial_D6.3mm_P2.50mm","220uF 10V low ESR", 26.3,2,["3V3","GND"])
part("C2","Capacitor_SMD","C_0805_2012Metric","100nF 16V X7R", 13,3.5,["3V3","GND"])
part("C3","Capacitor_SMD","C_0805_2012Metric","10uF 10V X5R", -19,-1,["3V3","GND"],90)
part("C4","Capacitor_SMD","C_0805_2012Metric","100nF X7R", 20.25,12,["3V3","GND"])
part("Q1","Package_TO_SOT_SMD","SOT-23","AO3401A reverse polarity G/S/D", 7,-16,["GND","VIN","VBAT_F"])
part("U1","Package_TO_SOT_SMD","TSOT-23-6","AP63203WU-7 FIXED 3.3V", 14,-15,["BUCK_3V3","VIN","VIN","GND","SW","BST"])
part("C5","Capacitor_SMD","C_1206_3216Metric","10uF 16V X7R input", 14,-11.6,["VIN","GND"])
part("C6","Capacitor_SMD","C_0603_1608Metric","100nF 16V X7R bootstrap", 17.1,-15.5,["SW","BST"],90)
part("L1","Inductor_SMD","L_APV_ANR5040","ANR5040T3R9M 3.9uH", 21.5,-15,["SW","BUCK_3V3"])
for ref,y in [("C7",-9.8),("C8",-6.4)]:
    part(ref,"Capacitor_SMD","C_1210_3225Metric","22uF 10V X7R output", 24.7,y,["BUCK_3V3","GND"])
part("R1","Resistor_SMD","R_0805_2012Metric","10k CS pullup", -19,-9,["TF_CS","3V3"])
for s,x,y in [("USB",-7.4,-17),("C3-ZERO-M",-7.4,-12),("J3 MAX",14,-3),("LRC",6,2.4),
              ("VIN",21.3,-2.8),("J5",-20.6,2.4),("TF",-7,23.8),("MIC",20.25,19.4),
              ("SW1",-19,20.5),("BAT+",-19.8,-24.5),("RUN",-7,-25.5),("F1",-12,-29),
              ("C1",27.5,6.6),("FLOWER B",0,19),("3V3 BUCK",13,-20)]:
    text(s,x,y)

# Single-layer paths between through pads; dedicate In1 to ground. SMT ground
# pads get an adjacent via to this plane. The same clearance mask protects the
# board edge, screw heads and antenna on each routable layer.
step = .25
route_layers = [k.F_Cu,k.In2_Cu,k.B_Cu]
occupied = [dict() for _ in route_layers]
groups = defaultdict(list)


def cells(x,y,r):
    for i in range(math.floor((x-r)/step),math.ceil((x+r)/step)+1):
        for j in range(math.floor((y-r)/step),math.ceil((y+r)/step)+1):
            if math.hypot(i*step-x,j*step-y)<=r:
                yield i,j


def mark(layer, pts, n):
    for pt in pts:
        occupied[layer].setdefault(pt,set()).add(n)


def xy(v):
    return (round(k.ToMM(v.x)-100,5),round(k.ToMM(v.y)-100,5))


def trace(a,c,l,n,w):
    if a==c:
        return
    s=k.PCB_TRACK(b)
    s.SetStart(pos(*a)); s.SetEnd(pos(*c))
    s.SetLayer(route_layers[l]); s.SetWidth(mm(w)); s.SetNet(net(n)); b.Add(s)


def via(p,n):
    v=k.PCB_VIA(b)
    v.SetPosition(pos(*p)); v.SetWidth(mm(.8)); v.SetDrill(mm(.4)); v.SetNet(net(n)); b.Add(v)
    for l in range(3):
        mark(l,cells(*p,.65),n)


for f in footprints.values():
    for p in f.Pads():
        x,y=xy(p.GetPosition()); n=p.GetNetname() or "_"
        ls=[i for i,l in enumerate(route_layers) if p.IsOnLayer(l)]
        bb=p.GetBoundingBox()
        xmin,ymin=xy(bb.GetOrigin()); xmax,ymax=xy(bb.GetEnd())
        for l in ls:
            mark(l,((i,j) for i in range(math.floor((xmin-.25)/step),math.ceil((xmax+.25)/step)+1)
                     for j in range(math.floor((ymin-.25)/step),math.ceil((ymax+.25)/step)+1)),n)
        if n!="_":
            groups[n].append(((x,y),ls))

def padxy(ref,num):
    return xy(footprints[ref].FindPadByNumber(str(num)).GetPosition())


def fixed(n,w,*pts):
    for a,c in zip(pts,pts[1:]):
        trace(a,c,0,n,w)
        steps=max(1,math.ceil(math.dist(a,c)/.15))
        for i in range(steps+1):
            mark(0,cells(a[0]+(c[0]-a[0])*i/steps,a[1]+(c[1]-a[1])*i/steps,w/2+.30),n)


for ref,num,offset in [("C2",2,(0,1.4)),("C3",2,(-1.6,0)),("C4",2,(0,-1.35)),
                       ("C5",2,(1,0)),("C7",2,(1.3,0)),("C8",2,(1.3,0)),("Q1",1,(-1,0))]:
    pad=footprints[ref].FindPadByNumber(str(num))
    p=xy(pad.GetPosition()); q=(p[0]+offset[0],p[1]+offset[1])
    fixed("GND",.45,p,q); via(q,"GND")

# Datasheet Fig.21: hand-place and route the hot input loop, SW and bootstrap.
fixed("VIN",.4,padxy("U1",2),padxy("U1",3))
fixed("VIN",.65,padxy("U1",3),padxy("C5",1))
fixed("GND",.65,padxy("U1",4),padxy("C5",2))
fixed("SW",.5,padxy("U1",5),padxy("C6",1),padxy("L1",1))
fixed("BST",.28,padxy("U1",6),padxy("C6",2))
fixed("BUCK_3V3",.8,padxy("L1",2),padxy("C7",1),padxy("C8",1))
# Keep the feedback sense trace separate from the switching node.
sense=padxy("U1",1)
fixed("BUCK_3V3",.25,sense,(sense[0]-1.3,sense[1]-.5))
via((sense[0]-1.3,sense[1]-.5),"BUCK_3V3")
out=padxy("C8",1); tap=(out[0]-.9,out[1]+.8)
fixed("BUCK_3V3",.65,out,tap); via(tap,"BUCK_3V3")
groups["BUCK_3V3"]=[(tap,[0,1,2]),((sense[0]-1.3,sense[1]-.5),[0,1,2]),(padxy("JP1",1),[0,1,2])]
groups["VIN"]=[(padxy("Q1",2),[0]),(padxy("C5",1),[0])]


def route(start,end,l,n,w):
    a,c = [tuple(round(t/step) for t in p) for p in (start,end)]
    queue=[(0,0,a)]
    best={a:0}; prev={}
    widen=math.ceil((w/2)/step)
    def free(i,j):
        x,y=i*step,j*step
        if math.hypot(x,y)>diameter/2-.8 or any(math.hypot(x-X,y-Y)<3.2+w/2 for X,Y in holes):
            return False
        if rf[0]-.35<=x<=rf[2]+.35 and rf[1]-.35<=y<=rf[3]+.35:
            return False
        return all(not occupied[l].get((i+dx,j+dy),set()).difference([n])
                   for dx,dy in [(0,0),(widen,0),(-widen,0),(0,widen),(0,-widen)])
    while queue:
        _,d,p=heappop(queue)
        if best[p]!=d: continue
        if p==c:
            pts=[p]
            while p!=a:
                p=prev[p]; pts.append(p)
            return pts[::-1]
        for dx,dy in [(1,0),(0,1),(-1,0),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)]:
            q=(p[0]+dx,p[1]+dy); diagonal=dx!=0 and dy!=0; nd=d+(14 if diagonal else 10)
            if best.get(q,1e9)<=nd or not free(*q): continue
            best[q]=nd;prev[q]=p
            ax,ay=abs(c[0]-q[0]),abs(c[1]-q[1])
            heappush(queue,(nd+10*max(ax,ay)+4*min(ax,ay),nd,q))


def draw(path,start,end,l,n,w):
    coords=[(i*step,j*step) for i,j in path]
    corners=[start,coords[0]]
    for i in range(1,len(coords)-1):
        a,p,c=coords[i-1:i+2]
        if (p[0]-a[0],p[1]-a[1])!=(c[0]-p[0],c[1]-p[1]):
            corners.append(p)
    corners += [coords[-1],end]
    for a,c in zip(corners,corners[1:]): trace(a,c,l,n,w)
    for p in coords: mark(l,cells(*p,w/2+.33),n)


for n in ["BAT+","VBAT_F","VIN","TF_CS","BUCK_3V3","3V3","BCLK","WS","MIC_SD","AMP_DIN","TF_CLK","TF_MOSI","TF_MISO","KEY",*tfpins]:
    points=groups[n]
    connected=[points[0]]; todo=points[1:]
    w=.75 if n in ["BAT+","VBAT_F","VIN","BUCK_3V3","3V3"] else .25
    while todo:
        candidates=sorted((math.dist(a,c),ia,ic) for ia,(a,_) in enumerate(connected) for ic,(c,_) in enumerate(todo))
        for _,ia,ic in candidates:
            (a,al),(c,cl)=connected[ia],todo[ic]
            for l in ([1,0,2] if w>.4 else [0,2,1]):
                if l in al and l in cl:
                    path=route(a,c,l,n,w)
                    if path:
                        draw(path,a,c,l,n,w); break
            else: continue
            connected.append(todo.pop(ic)); break
        else: raise RuntimeError(f"Cannot route {n}: {todo}")
outline(circle(0,0,diameter/2,160),k.In1_Cu)
k.ZONE_FILLER(b).Fill(b.Zones())
k.SaveBoard(str(BOARD),b)
# Empty project sections inherit the KiCad factory defaults.
pro=BOARD.with_suffix(".kicad_pro")
if not pro.exists():
    pro.write_text(json.dumps({"meta":{"filename":pro.name,"version":1}},indent=2)+"\n")
libs = sorted({str(f.GetFPID().GetLibNickname()) for f in footprints.values()})
(HERE/"fp-lib-table").write_text("(fp_lib_table (version 7)\n"+ "".join(
    f'  (lib (name "{lib}") (type "KiCad") (uri "${{KICAD10_FOOTPRINT_DIR}}/{lib}.pretty") (options "") (descr ""))\n'
    for lib in libs)+")\n")
