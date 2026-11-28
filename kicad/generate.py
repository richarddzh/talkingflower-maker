"""Build the socket carrier with the Python interpreter bundled with KiCad 10."""
from collections import defaultdict
from functools import lru_cache
from heapq import heappop, heappush
import json
import math
import os
import re
from pathlib import Path

import pcbnew as k
from mechanical import geometry
from profile_geometry import MOUTH, RADIUS, profile, routable

HERE = Path(__file__).resolve().parent
LIB = Path(os.environ.get("KICAD10_FOOTPRINT_DIR", r"C:\Program Files\KiCad\10.0\share\kicad\footprints"))
BOARD = HERE / "flower.kicad_pcb"
b = k.BOARD()
b.SetCopperLayerCount(4)
title=k.TITLE_BLOCK()
title.SetTitle("Talking Flower module carrier")
title.SetRevision("D-rear")
b.SetTitleBlock(title)
layers = [k.F_Cu, k.In1_Cu, k.In2_Cu, k.B_Cu]
nets, footprints = {}, {}
holes = [(-20, 6), (5.2, -21.85), (19.65, 29.8)]
# Same Waveshare orientation: translate its antenna keepout with both sockets.
c3_dx,c3_dy=13.58,32.44
rf = (-13+c3_dx,-2.8+c3_dy,-1.8+c3_dx,40)  # open to routed front edge on all four layers
mm = k.FromMM


def usb(x,y):
    """Local launch coordinates: origin at the USB4105 footprint, Y down."""
    return x,MOUTH+3.675+y


def pos(x, y):
    return k.VECTOR2I(mm(100+x), mm(100+y))


def net(n):
    if n not in nets:
        nets[n] = k.NETINFO_ITEM(b, n)
        b.Add(nets[n])
    return nets[n]


def part(ref, lib, name, val, x, y, pins, ang=0, back=False):
    f = k.FootprintLoad(str((HERE if lib=="Flower" else LIB)/(lib+".pretty")), name)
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
        if p.GetNumber():
            name = pins.get(p.GetNumber()) if isinstance(pins,dict) else pins[int(p.GetNumber())-1]
            if name:
                p.SetNet(net(name))
    footprints[ref] = f


def socket(ref, x, y, pins, val, ang=0, back=False):
    name=f"PinSocket_1x{len(pins):02d}_P2.54mm_Vertical"
    lib="Connector_PinSocket_2.54mm"
    if ref in ("J1","J2","J4"):
        # THT-only close-fit variant: 2.54 mm nominal housing + 0.15 mm per side.
        source=(LIB/(lib+".pretty")/(name+".kicad_mod")).read_text(encoding="utf-8")
        def compact(m):
            block=m.group(0)
            if '(layer "F.CrtYd")' not in block: return block
            def coord(c):
                a,y0=map(float,c.groups()[1:])
                return f"({c[1]} {math.copysign(1.42,a):g} {y0+(.35 if y0<0 else -.35):g})"
            return re.sub(r"\((start|end) ([-.\d]+) ([-.\d]+)\)",coord,block)
        name2=name+"_CloseFit"
        source=re.sub(r'\(fp_line\b.*?\n\t\)',compact,source,flags=re.S).replace(f'"{name}"',f'"{name2}"')
        (HERE/"Flower.pretty"/(name2+".kicad_mod")).write_text(source,encoding="utf-8")
        name,lib=name2,"Flower"
    part(ref,lib,name,val,x,y,pins,ang,back)


def text(s, x, y, back=False, size=0.9, angle=0):
    t = k.PCB_TEXT(b)
    t.SetText(s)
    t.SetTextSize(k.VECTOR2I(mm(size), mm(size)))
    t.SetTextThickness(mm(.15))
    t.SetPosition(pos(x, y))
    t.SetTextAngle(k.EDA_ANGLE(angle,k.DEGREES_T))
    t.SetLayer(k.B_SilkS if back else k.F_SilkS)
    t.SetMirrored(back)
    b.Add(t)
    return t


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

def envelope(ref, name, pieces):
    """Original dimensional preview, not manufacturer CAD. VRML units are 0.1 in."""
    modeldir=HERE/"Flower.3dshapes"
    modeldir.mkdir(exist_ok=True)
    lines=["#VRML V2.0 utf8", "# Simplified package envelope; dimensions taken from the part drawing."]
    for outline,z0,z1,color,alpha in pieces:
        points=[f"{x/2.54:.5f} {y/2.54:.5f} {z/2.54:.5f}" for z in (z0,z1) for x,y in outline]
        n=len(outline)
        faces=[list(range(n-1,-1,-1)),list(range(n,2*n))]
        faces += [[i,(i+1)%n,n+(i+1)%n,n+i] for i in range(n)]
        lines += [f"Shape {{ appearance Appearance {{ material Material {{ diffuseColor {color} transparency {alpha} }} }}",
                  "geometry IndexedFaceSet { coord Coordinate { point ["+", ".join(points)+"] }",
                  "coordIndex ["+", ".join(" ".join(map(str,f))+" -1" for f in faces)+"] } }"]
    (modeldir/(name+".wrl")).write_text("\n".join(lines)+"\n",encoding="ascii")
    f=footprints[ref]
    f.Models().clear()
    m=k.FP_3DMODEL()
    m.m_Filename="${KIPRJMOD}/Flower.3dshapes/"+name+".wrl"
    f.Add3DModel(m)

def rect_model(w,h,x=0,y=0):
    return [(x-w/2,y-h/2),(x+w/2,y-h/2),(x+w/2,y+h/2),(x-w/2,y+h/2)]


def vec(z): return pos(z.real,z.imag)
for p,m,q in profile():
    edge = k.PCB_SHAPE(b)
    if m is not None:
        edge.SetShape(k.SHAPE_T_ARC)
        edge.SetArcGeometry(vec(p),vec(m),vec(q))
    else:
        edge.SetShape(k.SHAPE_T_SEGMENT)
        edge.SetStart(vec(p));edge.SetEnd(vec(q))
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
socket("J1", -15+c3_dx,-20+c3_dy, ["SYS","GND",None,"KEY","TF_CS",None,"TF_CLK","BCLK","WS"], "C3 left (5V input, 3V3 NC)")
socket("J2", .24+c3_dx,-20+c3_dy, ["TF_MOSI","TF_MISO","C3_DP","C3_DM",None,None,None,"MIC_SD","AMP_DIN"], "C3 right")
socket("J3", 28.9,7.12, ["WS","BCLK","AMP_DIN",None,None,"GND","3V3"], "MAX98357A 3V3",180)
# V474 solder side up, body/mouth east; both square pin-1 pads are south.
socket("J4",-13,-11.65,["3V3","TF_CS","TF_MOSI","TF_CLK","TF_MISO","GND"],"V474 microSD (square = 3V3)",180)
# Purchased MK025336, solder/port side up; Minibox f2a5e5e J3 rotated 180°.
socket("J6", 28.41,16.46, ["BCLK","WS","GND"], "MIC SCK WS L/R")
socket("J7", 20.79,16.46, ["MIC_SD","3V3","GND"], "MIC SD VDD GND")
part("SW1","Flower","SW_SAMZO_28115181DM","SAMZO single MX-style key", -17,21,["GND","KEY"])
# Bare leads enter horizontally from the USB side; slotted screws face the lid.
part("J10","TerminalBlock_Phoenix","TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal",
     "Phoenix 1715721 screw clamp / BAT+ GND", -20,-13.6,["BAT+","GND"],180)
usb_pins={**dict.fromkeys(("A1","A12","B1","B12","SH"),"GND"),
          **dict.fromkeys(("A4","A9","B4","B9"),"HOST"),
          "A5":"CC1","B5":"CC2","A6":"DP","B6":"DP","A7":"DM","B7":"DM"}
part("J8","Connector_USB","USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal",
     "USB4105-GF-A / USB-C HOST DEVICE PORT",*usb(0,0),usb_pins,180)
part("F1","Fuse","Fuse_1812_4532Metric","1812L150/16 resettable 1.5A", -19,-25.3,["BAT+","VBAT_F"])
part("C1","Capacitor_THT","CP_Radial_D6.3mm_P2.50mm","220uF 16V low ESR", 29,-16.2,["3V3","GND"])
part("C2","Capacitor_SMD","C_0805_2012Metric","100nF 50V X7R", 32.3,-11.4,["3V3","GND"])
part("C3","Capacitor_SMD","C_0805_2012Metric","10uF 25V X5R", -16.3,-4.6,["3V3","GND"],90)
part("C4","Capacitor_SMD","C_0805_2012Metric","100nF X7R", 24.6,17.5,["3V3","GND"])
part("Q1","Package_TO_SOT_SMD","SOT-23","AO3401A reverse polarity G/S/D",-23,-3.3,["GND","BAT_SAFE","VBAT_F"])
def rc(ref,size,value,x,y,pins,ang=0):
    family,kind=("Resistor","R") if ref.startswith("R") else ("Capacitor","C")
    metric={"0603":"1608","0805":"2012","1206":"3216","1210":"3225"}[size]
    part(ref,family+"_SMD",f"{kind}_{size}_{metric}Metric",value,x,y,pins,ang)

def buck(u,l,ci,cb,co1,co2,x,y,ind,value,vin,vout,fb):
    sw,bst=f"SW_{u}",f"BST_{u}"
    part(u,"Package_TO_SOT_SMD","TSOT-23-6",value,x,y,[fb,vin,vin,"GND",sw,bst])
    rc(ci,"1206","10uF input",x,y+3.4,[vin,"GND"])
    rc(cb,"0603","100nF bootstrap",x+3.1,y-.5,[sw,bst],90)
    part(l,"Inductor_SMD","L_Bourns_SRP5030T",ind,x+7.5,y,[sw,vout])
    for r,dy in [(co1,4.7),(co2,7.9)]:
        rc(r,"1210","22uF 16V X7R",x+(9.4 if u=="U1" else 7.3),y+dy,[vout,"GND"])

buck("U1","L1","C5","C6","C7","C8",14,-15,"SRP5030T-6R8M","AP63200WU-7 3V3 peripheral","SYS","3V3","FB")
buck("U3","L2","C10","C11","C12","C13",-13.1,.8,"SRP5030T-4R7M","AP63205WU-7 battery conditioner","BAT_SAFE","BAT_5","BAT_5")
rc("R2","0603","196k upper",9.1,-17.4,["3V3","FB"])
rc("R3","0603","62k lower",12.9,-20.2,["FB","GND"])
rc("C9","0603","100pF C0G feedforward",9.55,-19.05,["3V3","FB"])
part("U2","Package_TO_SOT_SMD","SOT-583-8","TPS2116DRLR USB-priority MUX",6.3,-13,
     ["GND","SYS","HOST","PR1","HOST","BAT_5","SYS","USB_SEL"])
rc("R4","0603","30k USB valid upper",3.3,-8.7,["HOST","PR1"],90)
rc("R5","0805","10k USB valid lower",5.5,-8.7,["PR1","GND"],90)
rc("C14","0603","1uF host bypass",3,-16.2,["HOST","GND"],90)
rc("C15","0603","1uF battery bypass",10.0,-11.8,["BAT_5","GND"],90)
rc("C16","0805","10uF SYS bypass",5.9,-16.7,["SYS","GND"])
rc("R6","0603","5.1k CC1 Rd",*usb(7.6,3.91),["CC1","GND"])
rc("R7","0603","5.1k CC2 Rd",*usb(-4.62,6.70),["CC2","GND"],180)
part("D1","Package_TO_SOT_SMD","SOT-23-6","USBLC6-2SC6",*usb(-.3,6.76),
     ["DP","GND","DM","DM","HOST","DP"])
part("U4","Package_SO","VSSOP-8_2.3x2mm_P0.5mm","74LVC2G66DC-Q100H USB data isolation",-7.35,-15.1,
     ["DP","C3_DP","USB_SEL","GND","DM","C3_DM","USB_SEL","SYS"])
rc("R8","0805","10k ST pullup",10.8,-22.3,["USB_SEL","SYS"])
rc("C17","0603","100nF data switch bypass",-6.38,-17.5,["GND","SYS"])
part("C18","Capacitor_Tantalum_SMD","CP_EIA-7343-31_Kemet-D","TAJD107K016RNJ 100uF 16V SYS hold-up",
     7.3,-4.45,["SYS","GND"])
part("R1","Resistor_SMD","R_0805_2012Metric","10k CS pullup", -8.7,-9.1,["TF_CS","3V3"])
envelope("F1","1812L150-envelope",[
    (rect_model(4.55,3.24),.03,1.20,"0.30 0.43 0.23",0),
    *[(rect_model(.65,3.24,x),0,1.25,"0.72 0.73 0.72",0) for x in (-1.95,1.95)]])
envelope("SW1","SAMZO-28115181DM-envelope",[
    (rect_model(13.95,13.95),0,5,"0.68 0.74 0.75",.25),
    (rect_model(15.6,15.6),5,6,"0.79 0.83 0.84",.18),
    (rect_model(10.8,11.3),6,11,"0.72 0.78 0.80",.35),
    (rect_model(1.1,4.0),11,15.1,"0.80 0.85 0.85",.13),
    (rect_model(4.0,1.3),11,15.1,"0.80 0.85 0.85",.13),
    *[(circle(x,0,r,16),-2.85,0,"0.63 0.69 0.71",.15) for x,r in [(0,1.925),(-5.08,.825),(5.08,.825)]],
    *[(rect_model(.9,.35,x,y),-3.3,0,"0.77 0.69 0.45",0) for x,y in [(-3.8,2.54),(2.54,5.08)]]])
for s,x,y in [("J1 C3 J2",6.2,25),("J3 MAX98357A",18,-1.7),
              ("J4 V474 microSD",-6.8,-28.3),("CARD >",-9,-26.4),("INMP441",24.2,24),
              ("J6",28.41,12.5),("J7",20.79,12.5),("F1",-19,-28.3),("Q1",-27,-3),
              ("U1",14,-17.5),("U2",8.65,-14.9),("U3",-13.1,-2.1),
              ("SW1 MX KEY",-16,30.5),("BAT+",-20,-20),("GND",-25.08,-20),
              ("C1",29,-21),("J8 USB-C",-10.2,-34),("POWER/DATA",-10.8,-32.2)]:
    text(s,x,y)
text("J10 BATTERY",-21.5,-22,size=.85)
# Pad-aligned back legends remain readable after the modules and wiring are fitted.
def row_legend(ref, labels, dx=0, dy=0, angle=0, size=.8):
    for i, label in enumerate(labels,1):
        p=footprints[ref].FindPadByNumber(str(i)).GetPosition()
        ox=dx[i-1] if isinstance(dx,list) else dx
        oy=dy[i-1] if isinstance(dy,list) else dy
        text(label,k.ToMM(p.x)-100+ox,k.ToMM(p.y)-100+oy,True,size,angle)

row_legend("J1",["5V IN","GND","3V3 NC","IO0 KEY","IO1 CS","IO2 NC","IO3 CLK","IO4 BCLK","IO5 WS"],dx=4.2)
row_legend("J2",["IO21 MOSI","IO20 MISO","IO19 USB+","IO18 USB-","IO10 LED","IO9 BOOT","IO8 NC","IO7 MIC","IO6 DIN"],dx=[-4.1,-4.1,-4.6,-4.6,-4.1,-4.1,-4.1,-4.1,-4.1])
row_legend("J3",["LRC IO5","BCLK IO4","DIN IO6","GAIN","SD MODE","GND","VIN 3V3"],dx=-4.2)
row_legend("J4",["3V3","CS IO1","MOSI IO21","CLK IO3","MISO IO20","GND"],dx=4.2)
row_legend("J6",["SCK IO4","WS IO5","LR=GND"],dx=[3.5,3.3,-3.4])
row_legend("J7",["SD IO7","3V3","GND"],dx=-3.3)
row_legend("J10",["BAT+","GND"],dy=-2.7)
text("J8 USB-C",*usb(0,-1),True,.8)
text("HOST 5V",*usb(0,.7),True,.8)
text("CC1/2 Rd 5k1 | D+ IO19 | D- IO18",-.5,-30.5,True,.8)
text("IO = GPIO",-22,-1,True,.9)

for ref in ("J1","J2","J3","J4","J6","J7"):
    p,q=[footprints[ref].FindPadByNumber(str(i)).GetPosition() for i in (1,2)]
    x,y=k.ToMM(p.x)-100,k.ToMM(p.y)-100
    dx,dy=k.ToMM(p.x-q.x)/2.54,k.ToMM(p.y-q.y)/2.54
    if ref=="J2": dx,dy=1,0  # centered USB protection sits directly above pin 1
    tri=k.PCB_SHAPE(b);tri.SetShape(k.SHAPE_T_POLY)
    tri.SetPolyPoints([pos(x+along*dx-side*dy,y+along*dy+side*dx)
                       for along,side in ((1.72,0),(2.44,-.44),(2.44,.44))])
    tri.SetFilled(True);tri.SetWidth(mm(.12));tri.SetLayer(k.F_SilkS);b.Add(tri)

# Keep each front legend on its pad's row/column and outside assembled housings.
obstacles=[f.GetBoundingBox(False,False) for f in footprints.values()]
obstacles += [d.GetBoundingBox() for d in b.GetDrawings() if d.GetLayer()==k.F_SilkS]
def front_pins(ref, labels, directions):
    for i, label in enumerate(labels,1):
        x,y=(k.ToMM(v)-100 for v in footprints[ref].FindPadByNumber(str(i)).GetPosition())
        vertical=False
        t=text(label,x,y,size=.8)
        for angle,offset,gap,sign in ((a,o,g,s) for a in ((90,0) if vertical else (0,90))
                                      for o in (0,-.55,.55,-.85,.85,-1.05,1.05) for g in (1.85,2.1,2.4,2.8,3.2,3.7) for s in directions):
            t.SetTextAngle(k.EDA_ANGLE(angle,k.DEGREES_T))
            half=(t.GetBoundingBox().GetHeight() if vertical else t.GetBoundingBox().GetWidth())/2e6
            delta=sign*(gap+half)
            t.SetPosition(pos(x+offset if vertical else x+delta,y+delta if vertical else y+offset))
            box=t.GetBoundingBox()
            box.Inflate(mm(.14))
            if not all(routable(k.ToMM(px)-100,k.ToMM(py)-100,.4)
                       for px in (box.GetLeft(),box.GetRight()) for py in (box.GetTop(),box.GetBottom())) or any(
                           box.Intersects(other) for other in obstacles): continue
            obstacles.append(box)
            break
        else: raise ValueError(f"No front legend space for {ref}-{i} {label}")

front_pins("J6",["SCK","WS","L/R"],[1,-1])
front_pins("J7",["SD","VDD","GND"],[-1,1])
front_pins("J3",["LRC","BCLK","DIN","GAIN","SD","GND","VIN"],[1,-1])
front_pins("J4",["3V3","CS","MOSI","CLK","MISO","GND"],[1,-1])
front_pins("J1",["5V","GND","NC","IO0","IO1","IO2","IO3","IO4","IO5"],[1,-1])
front_pins("J2",["IO21","IO20","IO19","IO18","IO10","IO9","IO8","IO7","IO6"],[-1,1])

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


def via(p,n,small=False):
    v=k.PCB_VIA(b)
    v.SetPosition(pos(*p)); v.SetWidth(mm(.6 if small else .8)); v.SetDrill(mm(.3 if small else .4)); v.SetNet(net(n)); b.Add(v)
    for l in range(3):
        mark(l,cells(*p,.70 if small else .80),n)


for f in footprints.values():
    for p in f.Pads():
        x,y=xy(p.GetPosition()); n=p.GetNetname() or "_"
        ls=[i for i,l in enumerate(route_layers) if p.IsOnLayer(l)]
        bb=p.GetBoundingBox()
        xmin,ymin=xy(bb.GetOrigin()); xmax,ymax=xy(bb.GetEnd())
        for l in ls:
            # Sample grid *centres* inside the inflated pad box; outward rounding twice
            # falsely seals whole rows of 2.54 mm through pads.
            mark(l,((i,j) for i in range(math.ceil((xmin-.38)/step),math.floor((xmax+.38)/step)+1)
                     for j in range(math.ceil((ymin-.38)/step),math.floor((ymax+.38)/step)+1)),n)
        if n!="_":
            groups[n].append(((x,y),ls))

def padxy(ref,num):
    return xy(footprints[ref].FindPadByNumber(str(num)).GetPosition())


def fixed(n,w,*pts,layer=0):
    for a,c in zip(pts,pts[1:]):
        trace(a,c,layer,n,w)
        steps=max(1,math.ceil(math.dist(a,c)/.15))
        for i in range(steps+1):
            mark(layer,cells(a[0]+(c[0]-a[0])*i/steps,a[1]+(c[1]-a[1])*i/steps,w/2+.40),n)


for ref,num,offset in [("C2",2,(0,1.4)),("C3",2,(-1.6,0)),("C4",2,(0,-1.35)),
                       ("C5",2,(1,0)),("C7",2,(1.3,0)),("C8",2,(1.3,0)),("Q1",1,(-1,0)),
                       ("C10",2,(1.1,0)),("C12",2,(0,-1.4)),("C13",2,(0,1.4)),
                       ("R3",2,(1,0)),("R5",2,(0,-.8)),("R6",2,(0,-1.15)),("R7",2,(-.9,0)),
                       ("C14",2,(0,-1)),("C15",2,(0,-1)),("C16",2,(.2,1.15)),("C17",1,(0,-.9)),("C18",2,(1.8,0))]:
    pad=footprints[ref].FindPadByNumber(str(num))
    p=xy(pad.GetPosition()); q=(p[0]+offset[0],p[1]+offset[1])
    fixed("GND",.45,p,q); via(q,"GND")

all_layers=[0,1,2]
def access(ref,num,tip=None,width=.25):
    p=padxy(ref,num)
    n=footprints[ref].FindPadByNumber(str(num)).GetNetname()
    if tip is None: return next(v for v in groups[n] if v[0]==p)
    fixed(n,width,p,tip); via(tip,n,small=width<.4)
    return (tip,all_layers)

# Hand-route both power stages' input loops, switch nodes and bootstrap.
for u,l,ci,cb,co1,co2,vin,vout in [
    ("U1","L1","C5","C6","C7","C8","SYS","3V3"),
    ("U3","L2","C10","C11","C12","C13","BAT_SAFE","BAT_5")]:
    fixed(vin,.4,padxy(u,2),padxy(u,3))
    fixed(vin,.65,padxy(u,3),padxy(ci,1))
    fixed("GND",.65,padxy(u,4),padxy(ci,2))
    fixed("SW_"+u,.5,padxy(u,5),padxy(cb,1),padxy(l,1))
    fixed("BST_"+u,.28,padxy(u,6),padxy(cb,2))
    a,o=padxy(l,2),padxy(co1,1)
    fixed(vout,.8,a,(a[0],a[1]+1.5),(o[0],o[1]-.9),o,padxy(co2,1))
fixed("FB",.25,padxy("U1",1),padxy("R2",2),padxy("C9",2),padxy("R3",1))
fixed("3V3",.3,padxy("R2",1),padxy("C9",1))
fixed("3V3",.5,padxy("C2",1),padxy("J3",7))
fixed("3V3",.5,padxy("C4",1),padxy("J7",2))

# Symmetric Type-C contacts: join the two orientations on opposite ends of
# the row. The plug shell and both grounds are returned locally to In1.
for n,a,c,dy in [("DP","A6","B6",-.97),("DM","A7","B7",.97)]:
    p,q=padxy("J8",a),padxy("J8",c)
    fixed(n,.20,p,(p[0],p[1]+dy),(q[0],q[1]+dy),q)
for n,a,r in [("CC1","A5","R6"),("CC2","B5","R7")]:
    x,y=padxy("J8",a)
    groups[n]=[access("J8",a,(x,y-1.6),.2),access(r,1)]
for a,x in [("A1",4.32),("A12",-4.32)]:
    p=padxy("J8",a)
    fixed("GND",.38,p,(x,p[1]))
host_contacts=[access("J8","A9",usb(-2.4,5.03),.45)]
fixed("HOST",.45,padxy("J8","A4"),usb(2.4,4.33),usb(3.1,5.03))
via(usb(3.1,5.03),"HOST");host_contacts.append((usb(3.1,5.03),all_layers))
fixed("DP",.23,padxy("J8","B6"),usb(-.75,5.42),padxy("D1",1))
fixed("DM",.23,padxy("J8","B7"),usb(.75,4.71),usb(1.2,5.16),usb(2.00,5.16),
      usb(2.28,5.44),usb(2.28,6.94),usb(1.51,7.71),padxy("D1",4))
access("D1",2,usb(-2.7,6.76))
hp=access("D1",5,usb(-.15,6.66))
for a,c,n in [(1,6,"DP"),(3,4,"DM")]:
    fixed(n,.23,padxy("D1",a),padxy("D1",c))

# Fan out sub-millimetre-pitch pins before the coarse clearance-aware router.
def fan(ref,num,tip,width=.20):
    p=padxy(ref,num); n=footprints[ref].FindPadByNumber(str(num)).GetNetname()
    bend=(p[0]+math.copysign(.65,tip[0]-p[0]),p[1])
    fixed(n,width,p,bend,tip); via(tip,n,small=True)
    return (tip,all_layers)

mp1=fan("U2",2,(3.75,-13.5),.25)
fixed("SYS",.30,padxy("U2",2),padxy("U2",7))
mp2=fan("U2",7,(8.65,-13.5),.25)
mh=[fan("U2",3,(3.75,-12.5),.25),fan("U2",5,(8.4,-11.5),.25)]
mb=fan("U2",6,(8.65,-12.5),.25)
ms=fan("U2",8,(8.4,-14.5))
fan("U2",1,(4.0,-14.5))
pr=fan("U2",4,(4.0,-11.5))
ui={}
for num,tip in [(1,(-10.25,-16.8)),(2,(-10.65,-15.65)),(3,(-10.65,-14.55)),
                (4,(-10.25,-13.45)),(5,(-4.4,-13.45)),(6,(-4.0,-14.55)),
                (7,(-4.0,-15.65)),(8,(-4.4,-16.8))]:
    ui[num]=fan("U4",num,tip)
fixed("SYS",.32,padxy("C17",2),ui[8][0])

def nodes(*spec):
    return [access(*s) for s in spec]

groups["DP"]=[ui[1],access("D1",1,usb(-2.9,5.98))]
groups["DM"]=[ui[5],access("D1",3,usb(-2.3,8.31))]
groups["C3_DP"]=[ui[2],access("J2",3)]
groups["C3_DM"]=[ui[6],access("J2",4)]
groups["PR1"]=[pr,*nodes(("R4",2),("R5",1))]
groups["HOST"]=[*host_contacts,*mh,hp,*nodes(("R4",1,(3.3,-7.0)),("C14",1,(3.0,-14.5),.40))]
groups["SYS"]=[mp1,mp2,ui[8],*nodes(("J1",1),("C5",1,(11.4,-11.6),.65),("C16",1,(4.5,-15.65),.4),("R8",2,(12.6,-22.3)),("C18",1,(2.75,-4.45),.65))]
groups["BAT_SAFE"]=nodes(("Q1",2),("C10",1,(-15.4,4.2),.5))
groups["BAT_5"]=[mb,*nodes(("U3",1,(-15.35,-.75)),("C13",1,(-8.2,9.3),.65),("C15",1))]
groups["USB_SEL"]=[ms,ui[3],ui[7],access("R8",1,(9.75,-23.55))]
groups["3V3"]=[*nodes(("C8",1,(20.9,-6.5),.65),
                       ("J3",7),("J4",1),("J7",2),("C1",1),("C3",1),("R1",2))]
access("C9",1,(8.7,-20.25))
fixed("3V3",.25,(20.9,-6.5),(20.9,-8.65),(9.3,-20.25),(8.7,-20.25),layer=2)  # Kelvin pickoff from C8


def route(start,end,l,n,w,end_layers=None):
    a,c = [tuple(round(t/step) for t in p) for p in (start,end)]
    a=(*a,l)
    queue=[(0,0,a)]
    best={a:0}; prev={}
    widen=max(0,math.ceil((w-.25)/(2*step)))
    @lru_cache(maxsize=None)
    def free(i,j,layer):
        x,y=i*step,j*step
        if not routable(x,y,.7+w/2) or any(math.hypot(x-X,y-Y)<3.2+w/2 for X,Y in holes):
            return False
        if rf[0]-.35<=x<=rf[2]+.35 and rf[1]-.35<=y<=rf[3]+.35:
            return False
        return all(not occupied[layer].get((i+dx,j+dy),set()).difference([n])
                   for dx,dy in [(0,0),(widen,0),(-widen,0),(0,widen),(0,-widen)])
    if not any(free(c[0],c[1],layer) for layer in (end_layers if end_layers is not None else [l])):
        return
    while queue:
        _,d,p=heappop(queue)
        if best[p]!=d: continue
        if p[:2]==c and (p[2] in end_layers if end_layers is not None else p[2]==l):
            pts=[p]
            while p!=a:
                p=prev[p]; pts.append(p)
            return pts[::-1]
        for dx,dy in [(1,0),(0,1),(-1,0),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)]:
            q=(p[0]+dx,p[1]+dy,p[2]); diagonal=dx!=0 and dy!=0; nd=d+(14 if diagonal else 10)
            if best.get(q,1e9)<=nd or not free(*q): continue
            best[q]=nd;prev[q]=p
            ax,ay=abs(c[0]-q[0]),abs(c[1]-q[1])
            heappush(queue,(nd+10*max(ax,ay)+4*min(ax,ay),nd,q))
        if end_layers is not None and p[0]%3==0 and p[1]%3==0:
            x,y=p[0]*step,p[1]*step
            if (not routable(x,y,1.2) or any(math.hypot(x-X,y-Y)<4 for X,Y in holes)
                    or rf[0]-.75<x<rf[2]+.75 and rf[1]-.75<y<rf[3]+.75): continue
            if any(pt in mask for pt in cells(x,y,.5) for mask in occupied): continue
            for dest in range(3):
                q=(*p[:2],dest);nd=d+210
                if best.get(q,1e9)<=nd: continue
                best[q]=nd;prev[q]=p
                heappush(queue,(nd+10*max(abs(c[0]-p[0]),abs(c[1]-p[1])),nd,q))


def draw(path,start,end,l,n,w):
    coords=[(i*step,j*step) for i,j,_ in path]
    corners=[start,coords[0]]
    for i in range(1,len(coords)-1):
        a,p,c=coords[i-1:i+2]
        if (p[0]-a[0],p[1]-a[1])!=(c[0]-p[0],c[1]-p[1]):
            corners.append(p)
    corners += [coords[-1],end]
    for a,c in zip(corners,corners[1:]): trace(a,c,l,n,w)
    for p in coords: mark(l,cells(*p,w/2+.40),n)
    for p,q in zip(coords,coords[1:]):
        mark(l,cells((p[0]+q[0])/2,(p[1]+q[1])/2,w/2+.40),n)


# Carry the long MCU USB leg together on In2 directly against the In1 ground
# plane. Both switch outputs change layer once and finish at the two THT pins.
def route_usb_pair():
    layer=1; dx,dy=-3,2
    a=(-6,-7.25); c=(10.00,16.75)                       # DM centreline
    start,end=[tuple(round(t/step) for t in p) for p in (a,c)]
    prev={start:None}; queue=[(0,start)]
    best={start:0}
    def clear(i,j):
        for ox,oy in ((0,0),(dx,dy)):
            q=i+ox,j+oy; x,y=q[0]*step,q[1]*step
            if (occupied[layer].get(q) or not routable(x,y,.8)
                or any(math.hypot(x-X,y-Y)<3.35 for X,Y in holes)
                or rf[0]-.35<=x<=rf[2]+.35 and rf[1]-.35<=y<=rf[3]+.35): return False
        return True
    while queue:
        _,p=heappop(queue)
        if p==end: break
        for u,v in ((1,1),(1,0),(0,1)):
            q=p[0]+u,p[1]+v
            if q[0]>end[0] or q[1]>end[1] or not clear(*q): continue
            cost=best[p]+(14 if u and v else 10)
            if best.get(q,1e9)<=cost: continue
            best[q]=cost;prev[q]=p
            ex,ey=end[0]-q[0],end[1]-q[1]
            heappush(queue,(cost+max(ex,ey)*10+min(ex,ey)*4,q))
    if end not in prev: raise ValueError("No unobstructed coupled USB corridor")
    path=[]; p=end
    while p is not None:
        path.append(p);p=prev[p]
    for n,off in (("C3_DM",(0,0)),("C3_DP",(dx,dy))):
        pts=[(x+off[0],y+off[1],layer) for x,y in reversed(path)]
        draw(pts,tuple(k0*step for k0 in pts[0][:2]),tuple(k0*step for k0 in pts[-1][:2]),layer,n,.20)
    for n,off in (("C3_DP",(dx,dy)),("C3_DM",(0,0))):
        for o,(x,y) in zip(groups[n],(start,end)):
            src=o[0]; dst=(step*(x+off[0]),step*(y+off[1]))
            path=route(src,dst,layer,n,.20)
            if not path: raise ValueError(f"No {n} USB launch from {src} to {dst}: {occupied[layer].get((x+off[0],y+off[1]))}")
            draw(path,src,dst,layer,n,.20)
route_usb_pair()

for n in ["DP","DM","PR1","USB_SEL","CC1","CC2","BAT+","VBAT_F","BAT_SAFE","BAT_5","SYS","HOST","3V3","BCLK","WS","TF_CLK","MIC_SD","TF_MISO","TF_MOSI","AMP_DIN","KEY","TF_CS"]:
    print("Routing",n,flush=True)
    points=groups[n]
    connected=[points[0]]; todo=points[1:]
    wide=n in ["BAT+","VBAT_F","BAT_SAFE","BAT_5","SYS","HOST","3V3"]
    while todo:
        candidates=sorted((math.dist(a,c),ia,ic) for ia,(a,_) in enumerate(connected) for ic,(c,_) in enumerate(todo))
        for w,(_,ia,ic) in ((w0,c) for w0 in ([.65,.45,.32] if wide else [.25]) for c in candidates):
            (a,al),(c,cl)=connected[ia],todo[ic]
            adjacent=n in ("BCLK","WS","TF_CLK","MIC_SD","AMP_DIN")
            layers=[1,0,2] if w>.4 or adjacent else [0,2,1]
            choices=[]
            for l in layers:
                if l not in al or l not in cl: continue
                path=route(a,c,l,n,w)
                if path:
                    cost=sum(math.dist(p[:2],q[:2]) for p,q in zip(path,path[1:]))
                    choices.append((cost*(1.12 if adjacent and l==2 else 1),l,path))
                    if not adjacent: break
            if choices:
                _,l,path=min(choices,key=lambda ch:ch[0])
                draw(path,a,c,l,n,w)
            else:
                path=next((r for s in al if (r:=route(a,c,s,n,w,end_layers=cl))),None)
                if not path: continue
                begin=0; origin=a
                for j in range(1,len(path)):
                    if path[j][2]==path[j-1][2]: continue
                    p=(path[j][0]*step,path[j][1]*step)
                    draw(path[begin:j],origin,p,path[begin][2],n,w)
                    via(p,n);origin=p;begin=j
                draw(path[begin:],origin,c,path[begin][2],n,w)
            connected.append(todo.pop(ic)); break
        else: raise RuntimeError(f"Cannot route {n}: {connected} -> {todo}")
# A fanout landing only needs a drilled via if routing actually used another layer.
used=defaultdict(set)
for t in b.GetTracks():
    if not isinstance(t,k.PCB_VIA):
        for p in (t.GetStart(),t.GetEnd()):
            used[t.GetNetname(),p.x,p.y].add(t.GetLayer())
for v in list(b.GetTracks()):
    if isinstance(v,k.PCB_VIA) and v.GetNetname()!="GND":
        p=v.GetPosition()
        if len(used[v.GetNetname(),p.x,p.y])<2:
            b.Remove(v)
geometry(b,overlay=True)
# Oversize fill clips to the actual routed profile, including the USB shell's front lugs.
outline([(-40,-43),(40,-43),(40,40),(-40,40)],k.In1_Cu)
k.ZONE_FILLER(b).Fill(b.Zones())
k.SaveBoard(str(BOARD),b)
# Empty project sections inherit the KiCad factory defaults.
pro=BOARD.with_suffix(".kicad_pro")
if not pro.exists():
    pro.write_text(json.dumps({"meta":{"filename":pro.name,"version":1}},indent=2)+"\n")
libs = sorted({str(f.GetFPID().GetLibNickname()) for f in footprints.values()})
(HERE/"fp-lib-table").write_text("(fp_lib_table (version 7)\n"+ "".join(
    f'  (lib (name "{lib}") (type "KiCad") (uri "${{{"KIPRJMOD" if lib=="Flower" else "KICAD10_FOOTPRINT_DIR"}}}/{lib}.pretty") (options "") (descr ""))\n'
    for lib in libs)+")\n")
