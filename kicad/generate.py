"""Build the two-layer passive carrier with KiCad 10's bundled Python."""
from collections import defaultdict
from functools import lru_cache
from heapq import heappop, heappush
import math
import os
from pathlib import Path

import pcbnew as k
from cat_silkscreen import add_cats
from mechanical import geometry
from profile_geometry import MOUNTS, SW1_Y, passive_profile, passive_routable

HERE = Path(__file__).resolve().parent
LIB = Path(os.environ.get("KICAD10_FOOTPRINT_DIR", r"C:\Program Files\KiCad\10.0\share\kicad\footprints"))
BOARD = HERE / "flower.kicad_pcb"
REVISION = "TF V3 / standard J4"
BRAND = "PangMiaoMiao TalkingFlower"
HOLES = tuple(MOUNTS.values())
RF = (-26.22, 14.9, -15.02, 40)
LAYERS = (k.F_Cu, k.B_Cu)
ROUTE_WIDTHS = {
    "5V": .9, "3V3": .55, "TF_MISO": .25, "TF_MOSI": .25, "TF_CS": .25,
    "TF_CLK": .25, "BCLK": .25, "WS": .25, "AMP_SD": .25, "KEY": .25,
    "AMP_GAIN": .25, "AMP_DIN": .25, "MIC_SD": .25,
}
SOCKETS = {
    "J1": (-28.22, -2.3, 0, "ESP32-C3 left", ("5V", "GND", "3V3", "KEY", "AMP_SD", "AMP_GAIN", "TF_CLK", "BCLK", "WS")),
    "J2": (-12.98, -2.3, 0, "ESP32-C3 right", ("TF_MOSI", "TF_MISO", "", "", "", "", "TF_CS", "MIC_SD", "AMP_DIN")),
    "J3": (28.15, 7.02, 180, "MAX98357A", ("WS", "BCLK", "AMP_DIN", "AMP_GAIN", "AMP_SD", "GND", "5V")),
    "J4": (5.7, 2, -90, "PM254-1-06-Z-8.5 / TF V3 3.3V SPI", ("GND", "3V3", "TF_CS", "TF_CLK", "TF_MOSI", "TF_MISO")),
    "J6": (27.5, 15.46, 0, "INMP441 SCK / WS / L/R", ("BCLK", "WS", "GND")),
    "J7": (19.88, 15.46, 0, "INMP441 SD / VDD / GND", ("MIC_SD", "3V3", "GND")),
}
LEGENDS = {
    "J1": (("5V IN","GND","3V3","io0","io1","io2","io3","io4","io5"), (1, -1)),
    "J2": (("io21","io20","io19","io18","io10","io9","io8","io7","io6"), (-1, 1)),
    "J3": (("LRC io5","BCLK io4","DIN io6","GAIN io2","SD io1","GND","VIN 5V"), (-1, 1)),
    "J4": (("GND","3V3","CS io8","CLK io3","MOSI io21","MISO io20"), (1, -1)),
    "J6": (("SCK io4","WS io5","L/R"), (-1, 1)),
    "J7": (("SD io7","VDD 3V3","GND"), (-1, 1)),
}
mm = k.FromMM


def pos(x, y):
    return k.VECTOR2I(mm(100+x), mm(100+y))


def xy(v):
    return round(k.ToMM(v.x)-100, 5), round(k.ToMM(v.y)-100, 5)


def add_text(board, label, x, y):
    t = k.PCB_TEXT(board)
    t.SetText(label)
    t.SetTextSize(k.VECTOR2I(mm(.8), mm(.8)))
    t.SetTextThickness(mm(.15))
    t.SetLayer(k.F_SilkS)
    t.SetPosition(pos(x, y))
    board.Add(t)
    return t


def set_outline(board):
    title = board.GetTitleBlock()
    title.SetTitle("Talking Flower low-cost module carrier")
    title.SetRevision(REVISION)
    board.SetTitleBlock(title)
    for a, mid, c in passive_profile():
        edge = k.PCB_SHAPE(board)
        if mid is None:
            edge.SetShape(k.SHAPE_T_SEGMENT)
            edge.SetStart(pos(a.real, a.imag))
            edge.SetEnd(pos(c.real, c.imag))
        else:
            edge.SetShape(k.SHAPE_T_ARC)
            edge.SetArcGeometry(*(pos(p.real, p.imag) for p in (a, mid, c)))
        edge.SetLayer(k.Edge_Cuts)
        edge.SetWidth(mm(.05))
        board.Add(edge)


def build():
    b = k.BOARD()
    b.SetCopperLayerCount(2)
    set_outline(b)
    nets, footprints = {}, {}

    def net(name):
        if name not in nets:
            nets[name] = k.NETINFO_ITEM(b, name)
            b.Add(nets[name])
        return nets[name]

    def part(ref, lib, name, value, x, y, orientation, pins):
        source = HERE if lib == "Flower" else LIB
        f = k.FootprintLoad(str(source / (lib+".pretty")), name)
        if not f:
            raise ValueError(f"Missing footprint {lib}:{name}")
        f.SetFPIDAsString(lib+":"+name)
        f.SetReference(ref)
        f.SetValue(value)
        f.SetPosition(pos(x, y))
        f.SetOrientationDegrees(orientation)
        for field in (f.Reference(), f.Value()):
            field.SetVisible(False)
        b.Add(f)
        for p in f.Pads():
            if p.GetNumber() and (name := pins[int(p.GetNumber())-1]):
                p.SetNet(net(name))
        footprints[ref] = f

    def zone(points, layer, label=None):
        z = k.ZONE(b)
        z.SetLayer(layer)
        if label:
            z.SetZoneName(label)
            z.SetIsRuleArea(True)
            z.SetDoNotAllowTracks(True)
            z.SetDoNotAllowVias(True)
            z.SetDoNotAllowZoneFills(True)
            z.SetDoNotAllowPads(False)
            z.SetDoNotAllowFootprints(False)
        else:
            z.SetNet(net("GND"))
            z.SetLocalClearance(mm(.25))
            z.SetPadConnection(k.ZONE_CONNECTION_FULL)
        z.Outline().NewOutline()
        for x, y in points:
            z.Outline().Append(mm(100+x), mm(100+y))
        b.Add(z)

    for i, (x, y) in enumerate(HOLES, 1):
        part(f"H{i}", "MountingHole", "MountingHole_3mm", "D3.0 NPTH", x, y, 0, ())
        for layer in LAYERS:
            zone([(x+3*math.cos(j*math.tau/48), y+3*math.sin(j*math.tau/48)) for j in range(48)],
                 layer, f"H{i} screw head")
    x, y, X, Y = RF
    for layer in LAYERS:
        zone([(x,y), (X,y), (X,Y), (x,Y)], layer, "C3 antenna")
    for ref, (x, y, angle, value, pins) in SOCKETS.items():
        name = f"PinSocket_1x{len(pins):02d}_P2.54mm_Vertical"
        lib = "Connector_PinSocket_2.54mm"
        if ref in ("J1", "J2"):
            name += "_CloseFit"
            lib = "Flower"
        part(ref, lib, name, value, x, y, angle, pins)
    part("SW1", "Flower", "SW_SAMZO_28115181DM", "SAMZO single MX-style key", 2.2, SW1_Y, 0, ("GND", "KEY"))
    part("J10", "Flower", "KF350_3.5_2P", "KF350-3.5-2P / 5V GND", -13.3, 24.0, 0, ("5V", "GND"))
    for label, x, y in (("J3 MAX98357A",17.1,9.2),
                        ("TF V3",-1.9,-3),
                        ("INMP441",16.5,24),("L/R=GND",16.5,26.2),("J6",27.5,11.9),("J7",19.88,11.9),
                        ("+5V",-13.3,19.65),("GND",-9.65,19.65),("J10",-11.55,28.25),("SW1 KEY io0",5,11.05)):
        add_text(b, label, x, y)
    obstacles = []
    for ref,f in footprints.items():
        if ref.startswith("H"):
            p=f.GetPosition()
            obstacles.append(k.BOX2I(k.VECTOR2I(p.x-mm(2.55),p.y-mm(2.55)),k.VECTOR2I(mm(5.1),mm(5.1))))
        else:
            obstacles.append(f.GetBoundingBox(False, False))
    obstacles += [t.GetBoundingBox() for t in b.GetDrawings() if t.GetLayer() == k.F_SilkS]
    for i, label in enumerate(LEGENDS["J4"][0], 1):
        x, y = xy(footprints["J4"].FindPadByNumber(str(i)).GetPosition())
        t = add_text(b, label, x, y)
        t.SetTextSize(k.VECTOR2I(mm(.75),mm(.8)))
        t.SetTextAngle(k.EDA_ANGLE(90,k.DEGREES_T))
        t.SetPosition(pos(x, y+1.65+t.GetBoundingBox().GetHeight()/2e6))
        obstacles.append(t.GetBoundingBox())
    for ref in ("J6", "J7", "J3", "J1", "J2"):
        labels, sides = LEGENDS[ref]
        for i, label in enumerate(labels, 1):
            x, y = xy(footprints[ref].FindPadByNumber(str(i)).GetPosition())
            t = add_text(b, label, x, y)
            if ref in ("J3","J6","J7") and " " in label:
                t.SetTextSize(k.VECTOR2I(mm(.55),mm(.8)))
            for angle, delta, gap, sign in ((a,d,g,s) for a in (0,90)
                                         for d in (0,-.55,.55,-.85,.85)
                                         for g in (1.55,1.7,1.85,2.1,2.4,2.8,3.2,3.7) for s in sides):
                t.SetTextAngle(k.EDA_ANGLE(angle, k.DEGREES_T))
                box = t.GetBoundingBox()
                t.SetPosition(pos(x+sign*(gap+box.GetWidth()/2e6),y+delta))
                box = t.GetBoundingBox()
                box.Inflate(mm(.14))
                if any(box.Intersects(other) for other in obstacles) or not all(
                    passive_routable(k.ToMM(px)-100,k.ToMM(py)-100,.4)
                    for px in (box.GetLeft(),box.GetRight()) for py in (box.GetTop(),box.GetBottom())
                ):
                    continue
                obstacles.append(box)
                break
            else:
                raise ValueError(f"No legend space for {ref}-{i} {label}")

    add_cats(b)
    for layer,x in ((k.F_SilkS,-7.5),(k.B_SilkS,0)):
        brand = add_text(b, BRAND, x, -8.7)
        brand.SetLayer(layer)
        brand.SetMirrored(layer==k.B_SilkS)
        brand.SetTextSize(k.VECTOR2I(mm(1.05), mm(1.05)))
        brand.SetTextThickness(mm(.18))
    route(b, footprints, nets)
    geometry(b, overlay=True)
    # Tie the two return paths around the crossed TF and audio traces.
    for x,y in ((-14.5,4),(-7.5,14.5)):
        via = k.PCB_VIA(b)
        via.SetPosition(pos(x,y))
        via.SetWidth(mm(.75))
        via.SetDrill(mm(.35))
        via.SetNet(nets["GND"])
        b.Add(via)
    for layer in LAYERS:
        zone([(-40,-40),(40,-40),(40,40),(-40,40)], layer)
    k.ZONE_FILLER(b).Fill(b.Zones())
    k.SaveBoard(str(BOARD), b)
    libs = sorted({str(f.GetFPID().GetLibNickname()) for f in footprints.values()})
    (HERE/"fp-lib-table").write_text("(fp_lib_table (version 7)\n"+"".join(
        f'  (lib (name "{lib}") (type "KiCad") (uri "${{{"KIPRJMOD" if lib=="Flower" else "KICAD10_FOOTPRINT_DIR"}}}/{lib}.pretty") (options "") (descr ""))\n'
        for lib in libs)+")\n")


def route(board, footprints, nets):
    """Route pad-to-pad on the front first, using the rear only for crossovers."""
    step = .25
    occupied = [defaultdict(set), defaultdict(set)]
    pads = defaultdict(list)

    def cells(x,y,r):
        return ((i,j) for i in range(math.ceil((x-r)/step),math.floor((x+r)/step)+1)
                for j in range(math.ceil((y-r)/step),math.floor((y+r)/step)+1)
                if math.hypot(i*step-x,j*step-y)<=r)

    def mark(layer, points, name):
        for pt in points:
            occupied[layer][pt].add(name)

    for f in footprints.values():
        for p in f.Pads():
            name = p.GetNetname()
            if name:
                pads[name].append(xy(p.GetPosition()))
            box = p.GetBoundingBox()
            (x,y),(X,Y) = xy(box.GetOrigin()),xy(box.GetEnd())
            for layer in range(len(LAYERS)):
                mark(layer, ((i,j) for i in range(math.ceil((x-.42)/step),math.floor((X+.42)/step)+1)
                             for j in range(math.ceil((y-.42)/step),math.floor((Y+.42)/step)+1)), name)

    def find(start, end, width, name, start_layer=0):
        a,c = [tuple(round(x/step) for x in p) for p in (start,end)]
        widen = math.ceil(max(0,width-.25)/(2*step))

        @lru_cache(maxsize=None)
        def free(i,j,layer):
            x,y = i*step,j*step
            if not passive_routable(x,y,.65+width/2) or any(math.hypot(x-X,y-Y)<3.2+width/2 for X,Y in HOLES):
                return False
            if RF[0]-.35<=x<=RF[2]+.35 and RF[1]-.35<=y<=RF[3]+.35:
                return False
            return all(not occupied[layer].get((i+dx,j+dy),set()).difference((name,))
                       for dx,dy in ((0,0),(widen,0),(-widen,0),(0,widen),(0,-widen)))

        origin = (*a,start_layer)
        header_run = min(start[0],end[0]) < -26
        queue, best, prev = [(0,0,origin)], {origin:0}, {}

        def enqueue(q,d,p):
            if d>=best.get(q,math.inf):
                return
            best[q],prev[q] = d,p
            dx,dy = abs(c[0]-q[0]),abs(c[1]-q[1])
            heappush(queue,(d+10*max(dx,dy)+4*min(dx,dy),d,q))

        while queue:
            _,d,p = heappop(queue)
            if d!=best[p]:
                continue
            i,j,layer = p
            if (i,j)==c:
                path = [p]
                while p!=origin:
                    p=prev[p]
                    path.append(p)
                return path[::-1]
            for dx,dy in ((1,0),(0,1),(-1,0),(0,-1),(1,1),(-1,1),(1,-1),(-1,-1)):
                q = i+dx,j+dy,layer
                if free(*q):
                    last = prev.get(p)
                    bend = 8 if header_run and last and last[2]==layer and (i-last[0],j-last[1])!=(dx,dy) else 0
                    enqueue(q,d+(14 if dx and dy else 10)+(2 if layer else 0)+bend,p)
            if free(i,j,1-layer):
                x,y = i*step,j*step
                if (passive_routable(x,y,1.2) and all(math.hypot(x-X,y-Y)>=4 for X,Y in HOLES)
                    and not any(pt in mask for pt in cells(x,y,.65) for mask in occupied)):
                    enqueue((i,j,1-layer),d+150,p)

    def draw(path, start, end, width, name):
        points = [(i*step,j*step,layer) for i,j,layer in path]
        points = [(*start,points[0][2]), *points, (*end,points[-1][2])]
        runs = [points[0]]
        for a,p,c in zip(points,points[1:],points[2:]):
            if p[2]!=a[2] or p[2]!=c[2] or (p[0]-a[0],p[1]-a[1])!=(c[0]-p[0],c[1]-p[1]):
                runs.append(p)
        runs.append(points[-1])
        for (x,y,layer),(X,Y,dest) in zip(runs,runs[1:]):
            if layer!=dest:
                via = k.PCB_VIA(board)
                via.SetPosition(pos(x,y))
                via.SetWidth(mm(.75))
                via.SetDrill(mm(.35))
                via.SetNet(nets[name])
                board.Add(via)
                for l in range(len(LAYERS)):
                    mark(l,cells(x,y,.8),name)
            elif (x,y)!=(X,Y):
                track = k.PCB_TRACK(board)
                track.SetStart(pos(x,y))
                track.SetEnd(pos(X,Y))
                track.SetLayer(LAYERS[layer])
                track.SetWidth(mm(width))
                track.SetNet(nets[name])
                board.Add(track)
                samples = max(1,math.ceil(math.hypot(X-x,Y-y)/.125))
                for i in range(samples+1):
                    mark(layer,cells(x+(X-x)*i/samples,y+(Y-y)*i/samples,width/2+.42),name)

    for name,width in ROUTE_WIDTHS.items():
        remaining = pads[name][:]
        connected = [remaining.pop()]
        while remaining:
            start,end = min(((a,c) for a in connected for c in remaining),key=lambda p:math.dist(*p))
            path = find(start,end,width,name) or find(start,end,width,name,start_layer=1)
            if not path:
                raise RuntimeError(f"Cannot route {name}: {start} to {end}")
            draw(path,start,end,width,name)
            connected.append(end)
            remaining.remove(end)


if __name__ == "__main__":
    build()
