"""Rebuild the dimensioned assembly sections from the final binary print STLs.

Run: python docs\\make_sections.py. No CAD application or Python packages needed.
Coordinates are millimetres in flower.scad's assembly frame (+Y rear, +Z up).
"""
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
from math import acos, atan2, ceil, cos, floor, hypot, pi, radians, sin, tau
from pathlib import Path
import re
import struct
from xml.sax.saxutils import escape


MODELS = Path(__file__).resolve().parents[1] / "models"
PCB, RIM, PRINT_Z = 30.9, 47.6, 22.7
JOINT = 44.1
SKIRT_BOTTOM = 36.5
SEAT, MOUNT = 49.7, 51.65
SPEAKER, THROAT, HORN_YAW = (0,22), (2.5,23.5), 0
KEY, KEY_Y = 2.2, -20
FACE = 41.7
SCREWS = ((35.1, -5.1), (-35.1, -5.1))
SCREW_LENGTH = 8


class Mesh:
    def __init__(self, part, shift, yaw=0):
        blob = (MODELS / f"{part}.stl").read_bytes()
        n, = struct.unpack_from("<I", blob, 80)
        if len(blob) != 84 + 50 * n:
            raise ValueError(f"{part}.stl: expected complete binary STL")
        self.tag = sha256(blob).hexdigest()[:10]
        c,s = cos(radians(yaw)),sin(radians(yaw))
        def transformed(x,y,z):
            return (shift[0]+c*x-s*y,shift[1]+s*x+c*y,shift[2]+z)
        self.tris = [tuple(transformed(*row[i:i+3]) for i in (3,6,9))
                     for row in struct.iter_unpack("<12fH", memoryview(blob)[84:])]

    def section(self, axis, level):
        """Join triangle-plane intersections; cancel tangencies and preserve holes."""
        edges = set()
        for tri in self.tris:
            distance = [v[axis] - level for v in tri]
            distance = [0 if abs(d) < 1e-7 else d for d in distance]
            if not min(distance) < 0 <= max(distance):
                continue
            points = []
            for i, d in enumerate(distance):
                j = (i + 1) % 3
                if (d < 0) != (distance[j] < 0):
                    t = d / (d - distance[j])
                    # Preserve near-coincident intersections in the lofted skirt.
                    points.append(tuple(round(tri[i][k] + t * (tri[j][k] - tri[i][k]), 9)
                                        for k in (1 - axis, 2)))
            if points[0] != points[1]:
                edge = tuple(sorted(points))
                edges.symmetric_difference_update((edge,))
        neighbors = defaultdict(set)
        for a, b in edges:
            neighbors[a].add(b)
            neighbors[b].add(a)
        if any(len(v) != 2 for v in neighbors.values()):
            raise ValueError(f"Open or ambiguous mesh cut: plane {axis}={level}")
        loops = []
        while neighbors:
            first = min(neighbors)
            cur = min(neighbors[first])
            loop = [first]
            while cur != first:
                nxt, = neighbors[cur] - {loop[-1]}
                loop.append(cur)
                cur = nxt
            for p in loop:
                del neighbors[p]
            loops.append(loop)
        return loops


def intersections(loops, axis, at):
    """Positions along the other axis at crossings of a section contour."""
    roots = []
    for loop in loops:
        for a, b in zip(loop, loop[1:] + loop[:1]):
            if (a[axis] <= at) != (b[axis] <= at):
                t = (at - a[axis]) / (b[axis] - a[axis])
                roots.append(a[1-axis] + t * (b[1-axis] - a[1-axis]))
    return sorted(roots)


def close(actual, expected, tolerance=.045):
    if abs(actual - expected) > tolerance:
        raise ValueError(f"Measured {actual:.4f}, expected {expected:.4f}; "
                         "regenerate the final STLs or review the drawing")
    return actual


def num(v):
    return f"{v:.2f}".rstrip("0").rstrip(".") if abs(v) > .005 else "0"


INK, MUTED, GRID = "#173239", "#48626a", "#d9e3e3"
BODY, LID, HORN = "#08635c", "#2f58a0", "#995714"
DIM, SPEC, FIT, BOARD = "#194a5a", "#994e16", "#77468b", "#23816a"
W, H = 1440, 892
FACEFONT = "'Microsoft YaHei','Noto Sans CJK SC','PingFang SC',sans-serif"


class Sheet:
    def __init__(self, index, title, subtitle, desc):
        self.out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
                    f'viewBox="0 0 {W} {H}" role="img" aria-labelledby="title desc">',
                    f'<title id="title">{escape(title)}</title><desc id="desc">{escape(desc)}</desc>',
                    f'<style>text{{font-family:{FACEFONT};fill:{INK}}} '
                    '.number{font-variant-numeric:tabular-nums}</style>', '<defs>']
        for name, color, bg, angle in (("body", BODY, "#d5eae4", 38),
                                       ("lid", LID, "#e4ecfc", -38),
                                       ("horn", HORN, "#fae5c4", 38)):
            self.out.append(f'<pattern id="{name}" patternUnits="userSpaceOnUse" width="7" height="7" '
                            f'patternTransform="rotate({angle})"><rect width="7" height="7" fill="{bg}"/>'
                            f'<path d="M0 0V7" stroke="{color}" stroke-width="1" opacity=".56"/></pattern>')
        self.out += ['</defs>']
        self.rect(0, 0, W, H, "#f4f7f6")
        self.rect(0, 0, W, 115, INK)
        self.text(38, 35, f"TALKING FLOWER   /   ENGINEERING SECTIONS   •   {index} / 04", 15,
                  "#a5d9c8", weight=700)
        self.text(36, 85, title, 36, "white", weight=700)
        self.text(1403, 82, subtitle, 18, "#cde1de", anchor="end")
        self.serial = 0

    def rect(self, x, y, w, h, fill, stroke="none", sw=1, radius=0, dash=""):
        self.out.append(f'<rect x="{num(x)}" y="{num(y)}" width="{num(w)}" height="{num(h)}" '
                        f'rx="{radius}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"'
                        + (f' stroke-dasharray="{dash}"' if dash else '') + '/>')

    def line(self, a, b, color=DIM, sw=1.4, dash=""):
        self.out.append(f'<path d="M{num(a[0])},{num(a[1])}L{num(b[0])},{num(b[1])}" '
                        f'fill="none" stroke="{color}" stroke-width="{sw}"'
                        + (f' stroke-dasharray="{dash}"' if dash else '') + '/>')

    def text(self, x, y, txt, size=17, color=INK, anchor="start", weight=400, halo=False, rotate=0):
        self.out.append(f'<text x="{num(x)}" y="{num(y)}" font-size="{size}" text-anchor="{anchor}" '
                        f'font-weight="{weight}" style="fill:{color}" class="number"'
                        + (f' transform="rotate({rotate} {num(x)} {num(y)})"' if rotate else '')
                        + (' stroke="#fff" stroke-width="5" stroke-linejoin="round" paint-order="stroke"'
                           if halo else '') + f'>{escape(str(txt))}</text>')

    def poly(self, points, fill, stroke="none", sw=1.25, dash=""):
        pts = " ".join(f"{num(x)},{num(y)}" for x, y in points)
        self.out.append(f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"'
                        + (f' stroke-dasharray="{dash}"' if dash else '') + '/>')

    def arrow(self, a, b, color=DIM, both=False, size=7):
        self.line(a, b, color, 1.5)
        for p, q in ((a, b), (b, a)) if both else ((b, a),):
            dx, dy = q[0] - p[0], q[1] - p[1]
            d = hypot(dx, dy)
            if not d:
                continue
            ux, uy = dx/d, dy/d
            l = min(size, d*.37)
            self.poly([p, (p[0]+l*(ux+.38*uy), p[1]+l*(uy-.38*ux)),
                       (p[0]+l*(ux-.38*uy), p[1]+l*(uy+.38*ux))], color)

    def vdim(self, a, b, x, label, side=-1):
        """Dimension projected world Z; text rotates beside the parallel arrow."""
        for p in (a, b):
            self.line(p, (x + (3 if p[0] < x else -3), p[1]), MUTED, 1)
        self.arrow((x, a[1]), (x, b[1]), both=True)
        self.text(x - 6 if side < 0 else x + 17, (a[1]+b[1])/2, label, 16, DIM,
                  "middle", 650, halo=True, rotate=-90)

    def hdim(self, a, b, y, label):
        for p in (a, b):
            self.line(p, (p[0], y+(3 if p[1] < y else -3)), MUTED, 1)
        self.arrow((a[0], y), (b[0], y), both=True)
        self.text((a[0]+b[0])/2, y-6, label, 16, DIM, "middle", 650, halo=True)

    def call(self, tip, bend, end_x, label, color=DIM):
        self.arrow(bend, tip, color, size=5)
        self.line(bend, (end_x, bend[1]), color)
        self.text(end_x, bend[1]-6, label, 16, color,
                  "start" if end_x < bend[0] else "end", weight=650, halo=True)

    def panel(self, x, y, w, h, title, sub):
        self.rect(x, y, w, h, "white", "#d3dedd", radius=10)
        self.text(x+19, y+33, title, 22, weight=700)
        self.text(x+19, y+58, sub, 16, MUTED)

    def card(self, x, y, w, title, lines, color=DIM):
        self.rect(x, y, w, 44+len(lines)*25, "#edf3f2", radius=7)
        self.rect(x, y+12, 4, 21, color)
        self.text(x+15, y+29, title, 19, color, weight=700)
        for i, line in enumerate(lines):
            self.text(x+15, y+56+i*25, line, 16)

    def begin_clip(self, box):
        self.serial += 1
        x, y, w, h = box
        self.out.append(f'<defs><clipPath id="c{self.serial}"><rect x="{num(x)}" y="{num(y)}" '
                        f'width="{num(w)}" height="{num(h)}"/></clipPath></defs>'
                        f'<g clip-path="url(#c{self.serial})">')

    def end_clip(self):
        self.out.append('</g>')

    def footer(self, provenance):
        self.line((35, H-42), (W-35, H-42), GRID, 1.5)
        self.text(36, H-16, "单位 mm   ·   正交剖切，横纵等比例   ·   虚线不代表内部构造或实测", 15, MUTED)
        self.text(W-36, H-16, provenance, 14, MUTED, "end")

    def save(self, name):
        out = MODELS / "renders" / f"{name}-section.svg"
        out.parent.mkdir(exist_ok=True)
        out.write_text("\n".join(self.out + ["</svg>", ""]), encoding="utf-8")
        print(out.name)


@dataclass(frozen=True)
class View:
    sheet: Sheet
    scale: float
    x0: float
    y0: float

    def pt(self, u, z):
        return (self.x0 + u*self.scale, self.y0 - z*self.scale)

    def mesh(self, loops, part):
        color = {"body": BODY, "lid": LID, "horn": HORN}[part]
        paths = []
        for loop in loops:
            points = [self.pt(*p) for p in loop]
            paths.append("M" + "L".join(f"{num(x)},{num(y)}" for x,y in points) + "Z")
        self.sheet.out.append(f'<path d="{"".join(paths)}" fill="url(#{part})" stroke="{color}" '
                              'stroke-width="1.45" stroke-linejoin="round" fill-rule="evenodd"/>')

    def box(self, u1, z1, u2, z2, color, fill="none", dash="6 4"):
        x, y = self.pt(u1, z2)
        self.sheet.rect(x, y, (u2-u1)*self.scale, (z2-z1)*self.scale, fill, color, 1.7, dash=dash)

    def grid(self, u1, z1, u2, z2, step=10):
        for u in range(floor(u1/step)*step, int(u2)+1, step):
            if u >= u1:
                self.sheet.line(self.pt(u, z1), self.pt(u, z2), GRID, .75, "2 5")
        for z in range(floor(z1/step)*step, int(z2)+1, step):
            if z >= z1:
                self.sheet.line(self.pt(u1, z), self.pt(u2, z), GRID, .75, "2 5")

    def scale_bar(self, x, y, mm=10):
        right = x + mm*self.scale
        self.sheet.line((x,y), (right,y), INK, 2.4)
        for xx in (x,right):
            self.sheet.line((xx,y-4), (xx,y+4), INK, 1.8)
        self.sheet.text(right+7, y+5, f"{mm} mm", 14, MUTED)


def tags(meshes):
    return "STL SHA256  " + "   /   ".join(f"{name} {mesh.tag}" for name,mesh in meshes.items())


def projected_support_gap(horn_xyz, body):
    """Signed inset from the projected horn to the actual table contact hull."""
    points = {(x,y) for tri in body.tris if all(abs(z)<1e-5 for x,y,z in tri)
              for x,y,z in tri}
    def hull(points):
        chain = []
        for x,y in points:
            while len(chain)>=2:
                a,b = chain[-2:]
                if (b[0]-a[0])*(y-b[1]) > (b[1]-a[1])*(x-b[0]):
                    break
                chain.pop()
            chain.append((x,y))
        return chain
    pts = sorted(points)
    outer = hull(pts)[:-1]+hull(reversed(pts))[:-1]
    points = sorted({(x,y) for x,y,z in horn_xyz})
    horn = hull(points)[:-1]+hull(reversed(points))[:-1]
    gaps = []
    for a,b in zip(outer,outer[1:]+outer[:1]):
        dx,dy = b[0]-a[0],b[1]-a[1]
        gaps.append(min((dx*(y-a[1])-dy*(x-a[0]))/hypot(dx,dy) for x,y in horn))
    return min(gaps)


def board_outline():
    """Actual KiCad router centreline registered to the 100,100 mm board origin."""
    pcb = (MODELS.parent/"kicad"/"flower.kicad_pcb").read_text(encoding="utf-8")
    edges = {}
    for kind,body in re.findall(r"^\t\(gr_(\w+)\b(.*?)^\t\)",pcb,re.S|re.M):
        if '(layer "Edge.Cuts")' not in body:
            continue
        if kind not in ("line","arc"):
            raise ValueError(f"Unsupported router edge {kind}")
        def point(tag):
            return tuple(map(float,re.search(rf"\({tag} ([-.\d]+) ([-.\d]+)\)",body).groups()))
        a,b = point("start"),point("end")
        path = [a,b]
        if kind=="arc":
            p = point("mid")
            ax,ay = a[0]-p[0],a[1]-p[1]
            bx,by = b[0]-p[0],b[1]-p[1]
            d = 2*(ax*by-ay*bx)
            cx = p[0]+((ax*ax+ay*ay)*by-(bx*bx+by*by)*ay)/d
            cy = p[1]+(ax*(bx*bx+by*by)-bx*(ax*ax+ay*ay))/d
            start,middle,end = (atan2(y-cy,x-cx) for x,y in (a,p,b))
            span = (end-start)%tau
            if (middle-start)%tau>span:
                span-=tau
            radius = hypot(a[0]-cx,a[1]-cy)
            steps = max(1,ceil(abs(span)/(2*acos(1-min(.002/radius,1)))))
            path = [a,*[(cx+radius*cos(start+i*span/steps),cy+radius*sin(start+i*span/steps))
                        for i in range(1,steps)],b]
        edges.setdefault(a,[]).append(path)
        edges.setdefault(b,[]).append(path[::-1])
    if not edges or any(len(e)!=2 for e in edges.values()):
        raise ValueError("Expected closed polyarc board outline")
    outlines = []
    while edges:
        start = min(edges)
        path = edges[start][0][:]
        prev,here = start,path[-1]
        del edges[start]
        while here!=start:
            segment, = [e for e in edges.pop(here) if e[-1]!=prev]
            path.extend(segment[1:])
            prev,here = here,path[-1]
        outlines.append([(x-100,100-y) for x,y in path[:-1]])
    return outlines


def draw_board(v, outlines, axis, level):
    crossings = intersections(outlines,axis,level)
    if len(crossings)%2:
        raise ValueError("Unpaired PCB outline crossings")
    for a,b in zip(crossings[::2],crossings[1::2]):
        v.box(a,PCB-1.6,b,PCB,BOARD,"#daeee6","")
    return crossings


def legend(sheet, x, y, parts, extras=()):
    for part, label in parts:
        sheet.rect(x, y-13, 24, 14, f"url(#{part})", {"body":BODY,"lid":LID,"horn":HORN}[part])
        sheet.text(x+31, y, label, 15, MUTED)
        x += 38 + 15*len(label)
    for label, color, dash in extras:
        sheet.line((x,y-6), (x+24,y-6), color, 2.2, dash)
        sheet.text(x+30, y, label, 15, color)
        x += 39 + 15*len(label)


def tf_envelope():
    data=json.loads((MODELS.parent/"kicad/checks/case-interface.json").read_bytes())
    a,*_,b=data["pads"]["J4"]
    dx,dy=(d/2 for d in data["tf_size"])
    return (a[0]+b[0])/2,a[1]+data["tf_center_from_row"],dx,dy,data["tf_stack"]


def amp_port_position():
    pads=json.loads((MODELS.parent/"kicad/checks/case-interface.json").read_bytes())["pads"]["J3"]
    return (pads[0][0]+pads[-1][0])/2-13.55,(pads[0][1]+pads[-1][1])/2+.05


def lead_section(meshes):
    x,port_y = amp_port_position()
    clearances = dict(clearance_rows())
    amp = clearances["功放插座及线尾"]
    terminal = clearances["矮型电源端子"]
    tx,ty = terminal["center"]
    s = Sheet("06", "F—F　喇叭引线与电源端子避让", "尺寸以桌面 Z = 0 为基准",
              "蓝绿轮廓取自打印网格；端子、喇叭、电线为装配包络或示意，非实物测量。")
    outlines = board_outline()
    s.panel(30,132,810,700,"01 / 功放白座 → 喇叭前侧","沿 Y–Z 纵剖，取白座中心 X；右侧为 +Y 后方。")
    v = View(s,14,365,692+30*14)
    s.begin_clip((46,218,776,505))
    v.grid(-20,28,33,65,5)
    for part in ("body","lid"):
        v.mesh(meshes[part].section(0,x),part)
    draw_board(v,outlines,0,x)
    v.box(port_y-8.7,PCB,port_y+9.2,PCB+13,FIT,"#f7f0fa")
    v.box(port_y-3.3,PCB+10.1,port_y+3.3,PCB+16.3,SPEC,"#fff4e3")
    v.box(port_y-5.5,PCB+16.3,port_y+5.5,amp["top"],FIT)
    v.box(11.9,SEAT-7.7,32.1,SEAT-.5,SPEC)
    wire=[(port_y,PCB+16.3),(3,46.6),(8,46),(11.9,46)]
    for a,b in zip(wire,wire[1:]):
        s.line(v.pt(*a),v.pt(*b),SPEC,3,"6 3")
    s.end_clip()
    s.call(v.pt(10.5,48.4),(625,377),795,"喇叭前右侧出线让位",SPEC)
    s.call(v.pt(8,46),(597,430),795,"引线向前接功放",SPEC)
    s.text(60,744,"PCB 顶 Z30.90；排母＋功放板验收上限 Z43.90。",16)
    s.text(60,771,f"白座本体预览顶 Z47.20；腔顶 Z{amp['roof']:.2f}，上方空间 {amp['roof']-47.2:.2f}。",16)
    s.text(60,798,f"含插头与线尾量规顶 Z{amp['top']:.2f}，净空 {amp['clearance']:.2f}；实物需试配。",16)
    s.panel(858,132,552,700,"02 / 键盘轴与电源端子",f"沿 X–Z 横剖，Y = {ty:+.2f}，穿过电源端子。")
    v = View(s,13,1225,690+29*13)
    s.begin_clip((875,218,517,497))
    v.grid(-27,28,13,64,5)
    for part in ("body","lid"):
        v.mesh(meshes[part].section(1,ty),part)
    draw_board(v,outlines,1,ty)
    half_width = terminal["size"][0]/2
    v.box(tx-half_width,PCB,tx+half_width,terminal["top"],SPEC,"#fff4e3")
    v.box(KEY-9.15,37.9,KEY+9.15,46.9,FIT)
    s.end_clip()
    s.text(877,744,f"端子顶 Z{terminal['top']:.2f}，最低盖内面 Z{terminal['roof']:.2f}，净空 {terminal['clearance']:.2f}。",16)
    s.text(877,771,"键孔边盖面下沉 4.20；按到底键帽仍露出 0.40。",16)
    s.text(877,798,"另见 B—B 的 4.30 mm 完整行程和最矮键帽组合。",16)
    s.footer(tags({k:meshes[k] for k in ("body","lid")}))
    return s


def speaker_tf_section(meshes):
    sx,sy = SPEAKER
    x,y,dx,dy,stack = tf_envelope()
    x = (max(x-dx,sx-15.1)+min(x+dx,sx+15.1))/2
    lid = meshes["lid"].section(0,x)
    seat = min(intersections(meshes["lid"].section(1,sy),0,sx-14.4))
    back = seat-.5-7.2
    roof_y = sy+9
    roof = max(intersections(lid,0,roof_y))  # Solid rear rim, not the open throat.
    s = Sheet("07","G—G　喇叭与 TF 叠高","沿重叠区纵剖   /   桌面 Z = 0",
              "外壳轮廓取自打印 STL；喇叭、胶层、排母和 TF 按设计包络显示。")
    s.panel(30,132,880,700,"01 / PCB · TF · 喇叭",f"X = {x:+.2f}，Y–Z 纵剖；右侧为后方。")
    v = View(s,19,170,718+27*19)
    s.begin_clip((48,218,844,530))
    v.grid(-5,27,38,54,5)
    v.mesh(meshes["body"].section(0,x),"body")
    v.mesh(lid,"lid")
    draw_board(v,board_outline(),0,x)
    v.box(y-dy,PCB,y+dy,PCB+stack,FIT,"#f7f0fa")
    v.box(sy-10.1,back,sy+10.1,seat-.5,SPEC,"#fff4e3")
    s.end_clip()
    s.call(v.pt(19,back),(575,441),770,f"喇叭下表面 Z{back:.2f}",SPEC)
    s.call(v.pt(17,PCB+stack),(530,494),760,f"TF 量规顶 Z{PCB+stack:.2f}",FIT)
    s.call(v.pt(7,PCB),(342,633),565,f"PCB 元件面 Z{PCB:.2f}",BODY)
    s.panel(928,132,482,700,"02 / 同一基准下的高度","各尺寸单位 mm，所选切面不代表整个盖面等高。")
    s.card(948,225,442,"PCB 底 / 顶：Z29.30 / Z30.90",
           [f"PCB＋排母＋TF 顶：Z{PCB+stack:.2f}。"],BODY)
    s.card(948,345,442,f"喇叭底 / 顶：Z{back:.2f} / Z{seat-.5:.2f}",
           [f"STL 胶肩 Z{seat:.2f}；喇叭厚 7.20，预留胶层 0.50。"],SPEC)
    s.card(948,465,442,f"局部盖顶：Z{roof:.2f}",
           [f"量在喇叭后框上方 Y={roof_y:+.2f}，避开喉口；平盖 Z50.70。"],LID)
    s.card(948,585,442,f"重叠区垂直净空：{back-PCB-stack:.2f}",
           [f"此纵剖的前后重叠 {min(y+dy,sy+10.1)-max(y-dy,sy-10.1):.2f}。",
            "没有三维重叠；配合余量须由首件确认。"],FIT)
    s.footer(tags({k:meshes[k] for k in ("body","lid")}))
    return s


PORT_HALF_Y = 5.5
COMMON_TOP = 50.7


def acoustic(meshes):
    sx,sy = SPEAKER
    vx,vy = THROAT
    amp_x,amp_y = amp_port_position()
    centre = {k:m.section(0,vx) for k,m in meshes.items()}
    width_cut = {k:m.section(1,sy) for k,m in meshes.items()}
    amp_cut = {k:m.section(0,amp_x) for k,m in meshes.items()}
    lid = width_cut["lid"]
    shoulder = close(min(intersections(lid,0,sx+14.4)),SEAT)
    roof = min(intersections(amp_cut["lid"],0,amp_y))
    close(roof,PCB+28.2)
    for x,y in ((23.69,-13),(-21,-19),(-21,8.75)):
        cover = meshes["lid"].section(0,x)
        close(max(intersections(cover,0,y)),COMMON_TOP)
    pocket = intersections(lid, 1, SEAT-1)
    for stop in (sx-15.8,sx+15.8):
        close(min(pocket, key=lambda u: abs(u-stop)), stop)
    if any(SEAT <= p <= MOUNT+1 for p in intersections(centre["lid"],0,vy)):
        raise ValueError("Unexpected obstruction in the short plenum")
    horn = meshes["horn"]
    vertices = {v for tri in horn.tris for v in tri}
    top = max(z for x,y,z in vertices)
    outer_r = max(hypot(x,y) for x,y,z in vertices)
    support_gap = projected_support_gap(vertices,meshes["body"])
    scale=.86
    lug = [(x,y,z) for x,y,z in vertices if MOUNT-.01<=z<=MOUNT+1.56*scale]
    close(max(y-vy for x,y,z in lug),10.25*scale,.04)
    lip_y,lip_z = vy-43.95573*scale,MOUNT+49.03022*scale
    c,sn = cos(radians(75)),sin(radians(75))
    lip_pts = [(y,z) for x,y,z in vertices
               if abs((z-lip_z)*c-(y-lip_y)*sn)<3.6*scale]
    lip_low = min(lip_pts, key=lambda p:p[1])
    lip_high = max(lip_pts, key=lambda p:p[1])
    close(lip_high[1], top, .001)
    bloom = lip_high[1]-lip_low[1]
    if not 74*scale < bloom < 80*scale:
        raise ValueError(f"Unexpected shallow-wave mouth height {bloom:.2f} mm")
    # Keep the round shoulder, and require an uninterrupted entry above the rear key.
    socket = intersections(centre["lid"],0,vy-8.65*scale)
    close(min(socket,key=lambda p:abs(p-MOUNT)),MOUNT,.06)
    key_path = intersections(centre["lid"],0,vy+10.25*scale+.30)
    close(max(key_path),MOUNT-.30,.01)
    back = SEAT-.5-7.2
    tf_x,tf_y,tf_dx,tf_dy,tf_stack=tf_envelope()
    real_gap = shoulder-.5-7.2-(PCB+tf_stack)
    s = Sheet("01", "A—A　下沉扬声器与独立号筒座", "短声路   /   +Z 向上，+Y 向后",
              "剖面一穿过略向右后偏的喉口，仍落在扬声器发声窗内。其余两图分别剖切扬声器长边与功放白色插座。"
              "打印件均为实际网格剖面，买入器件只标规格与允许包络。")
    s.panel(30,132,546,702,"01  /  短声路与整机高度",f"X = {vx:.2f}　沿 Y–Z 剖开；虚线纵轴为底座 Y = 0")
    legend(s,50,222,(("body","底座"),("lid","前盖"),("horn","号筒")))
    outlines = board_outline()
    v = View(s,min(3.35,498/top),316,757)
    v.grid(-50,0,50,top+1)
    draw_board(v,outlines,0,vx)
    for part in ("body", "lid", "horn"):
        v.mesh(centre[part],part)
    v.box(sy-10.1,back,sy+10.1,SEAT-.5,SPEC,"#fff5e3")
    if abs(vx-tf_x)<=tf_dx:
        v.box(tf_y-tf_dy,PCB,tf_y+tf_dy,PCB+tf_stack,FIT)
    s.line(v.pt(0,-2),v.pt(0,top),MUTED,.9,"8 4 2 4")
    s.vdim(v.pt(-FACE+.4,0), v.pt(*lip_high), 69, f"整机  {top:.2f}", side=1)
    s.vdim(v.pt(*lip_low), v.pt(*lip_high), 139, f"花口投影  {bloom:.2f}")
    s.call(v.pt(*lip_high), (365,245), 545, f"最高点   Z {top:.2f}", HORN)
    s.call(v.pt(vy+10.25*scale,MOUNT),(464,505),550,f"后方键槽直插  Z {MOUNT:.2f}",HORN)
    s.call(v.pt(lip_y,lip_z),(225,359),154,"花口中心",HORN)
    s.call(v.pt(vy,(SEAT+MOUNT)/2),(270,509),156,"偏心短声腔",LID)
    s.call(v.pt(-21,COMMON_TOP),(221,613),153,f"共面 Z {COMMON_TOP:.1f}",LID)
    s.call(v.pt(-40,SKIRT_BOTTOM),(150,641),73,"外裙遮缝",LID)
    s.text(329, 750, "底面 Z 0", 15, MUTED, halo=True)
    s.text(131, 796, "← 前方  −Y", 15, MUTED)
    s.text(511, 796, "+Y  后方 →", 15, MUTED, "end")
    v.scale_bar(266, 792)
    s.panel(590,132,820,359,"02  /  扬声器与浅胶槽",f"Y = {sy:+.2f}　沿 X–Z 横剖；出声面朝上，四周硬框承重。")
    v = View(s,5.25,905-sx*5.25,466+PCB*5.25)
    s.begin_clip((607,200,784,275))
    v.grid(-42,29,59,80)
    for part in ("body","lid","horn"):
        v.mesh(width_cut[part],part)
    draw_board(v,outlines,1,sy)
    if abs(sy-tf_y)<=tf_dy:
        v.box(tf_x-tf_dx,PCB,tf_x+tf_dx,PCB+tf_stack,FIT,"#f7f0fa")
    v.box(sx-15.1,back,sx+15.1,SEAT-.5,SPEC,"#fff4e3")
    for x in (sx-15.1,sx+13.5):
        v.box(x,SEAT-.5,x+1.6,SEAT,SPEC,SPEC,"")
    s.end_clip()
    s.text(*v.pt(sx,back+3.3),"扬声器  +Z",17,SPEC,"middle",700)
    if abs(sy-tf_y)<=tf_dy:
        s.text(*v.pt(tf_x,PCB+5.4),"TF",17,FIT,"middle",700)
    s.hdim(v.pt(sx-15.1,SEAT-.5),v.pt(sx+15.1,SEAT-.5),v.pt(0,MOUNT+6)[1],"30.2")
    s.vdim(v.pt(sx+15.1,back),v.pt(sx+15.1,SEAT-.5),1010,"7.2",side=1)
    if abs(sy-tf_y)<=tf_dy:
        gap_x = v.pt(tf_x-tf_dx+.8,back)[0]
        s.arrow((gap_x,v.pt(0,back)[1]),(gap_x,v.pt(0,PCB+tf_stack)[1]),both=True,size=3)
        s.call((gap_x,v.pt(0,(back+PCB+tf_stack)/2)[1]),(799,365),612,f"净空 {real_gap:.2f}")
    s.arrow(v.pt(sx,SEAT),v.pt(sx,MOUNT),SPEC)
    s.text(1100,282,"H2030Y07　图纸",18,SPEC,weight=700,halo=True)
    s.text(1100,313,"30±0.2 × 20±0.2 × 7±0.2",17,SPEC,halo=True)
    s.text(1100,343,f"承肩   Z {SEAT:.2f}（STL {shoulder:.2f}）",17,halo=True)
    s.text(1100,372,f"安装基准   Z {MOUNT:.2f}",17,halo=True)
    s.text(1100,401,"1.6 mm 浅槽；硬框点胶 ≤0.50。",16,halo=True)
    s.text(1100,430,f"声腔轴向深 {MOUNT-SEAT:.2f}；不横向导声。",16,halo=True)
    s.panel(590,503,820,331,"03  /  功放插头局部凸台",f"X = {amp_x:+.2f}，穿过插座而非 J3 针列；紫色虚线为接受包络，不是内部实物。")
    v = View(s,5.15,860-amp_y*5.15,792+PCB*5.15)
    s.begin_clip((607,573,432,237))
    v.grid(amp_y-45,29,amp_y+34,75)
    for part in ("body","lid","horn"):
        v.mesh(amp_cut[part],part)
    draw_board(v,outlines,0,amp_x)
    v.box(amp_y-PORT_HALF_Y,PCB,amp_y+PORT_HALF_Y,PCB+27,FIT,"#f7f0fa")
    s.end_clip()
    s.text(*v.pt(amp_y,PCB+9),"插头与线",15,FIT,"middle",650)
    s.text(*v.pt(amp_y,PCB+25),"上限 27",15,FIT,"middle",650)
    s.vdim(v.pt(amp_y,roof),v.pt(amp_y,PCB),987,f"局部净高 {roof-PCB:.2f}",side=1)
    s.text(1054,605,f"浅六瓣转半瓣，前伸 {43.95573*scale:.2f}，上仰 15°。",17,HORN,weight=700)
    s.text(1054,640,f"喉口 ({num(vx)}, {num(vy)})；喇叭 ({num(sx)}, {num(sy)})",16)
    s.text(1054,672,f"花口中心  Y {lip_y:.2f}，朝向 −Y。",16)
    s.text(1054,704,f"号筒高 {top-MOUNT:.2f}；花口高 {bloom:.2f}。",16)
    s.text(1054,736,f"花口更接近圆形；俯投影最大 R{outer_r:.2f}。",16)
    margin_text = (f"桌面支撑凸包：最少内收 {support_gap:.2f}。" if support_gap>=0
                   else f"相对内收桌脚：外伸 {-support_gap:.2f}。")
    s.text(1054,770,margin_text,16,BODY if support_gap>=0 else "#993c2d",weight=700)
    s.text(1054,800,"整机重心及抗倾倒仍须实测。",15,MUTED)
    s.footer(tags(meshes))
    return s


def key_section(meshes):
    lid = meshes["lid"].section(1,KEY_Y)
    body = meshes["body"].section(1,KEY_Y)
    outlines = board_outline()
    lip = close(max(intersections(lid,0,KEY+10.55)), PCB+15.6)
    left = max(x for x in intersections(lid,1,lip-.7) if x < KEY)
    right = min(x for x in intersections(lid,1,lip-.7) if x > KEY)
    close(right-left,20.8)
    s = Sheet("02", "B—B　按键凹盘与全行程", "按键横剖   /   沿 +Y 看向 X–Z 平面",
              "两幅图用同一把尺、同一切面和固定的 PCB 顶面。虚线表示允许的键帽外包络，"
              "不代表键帽内壁或轴体实物。凸出量量到紧邻键孔的低唇，不量到凹盘外围。")
    released = 14.8 + 9 - 3.5
    for i,pressed in enumerate((False,True)):
        x = 30 + 696*i
        top = PCB + released - (4.3 if pressed else 0)
        stem = PCB + 14.8 - (4.3 if pressed else 0)
        gap = top-lip
        state = "按到底" if pressed else "释放"
        s.panel(x,132,684,494,f"0{i+1}  /  {state}",f"Y = {KEY_Y:.2f}  ·  轴心 X = {KEY:.2f}；向右为 +X")
        legend(s,x+20,221,(("body","底座"),("lid","凹盘")), (("键帽包络",FIT,"6 4"),))
        scale = 12.0
        center = x+363
        v = View(s,scale, center-KEY*scale,564+PCB*scale)
        clip = (x+24,246,637,345)
        s.begin_clip(clip)
        v.grid(KEY-33,28.5,KEY+25,57)
        v.mesh(body,"body")
        v.mesh(lid,"lid")
        board_edge = draw_board(v,outlines,1,KEY_Y)[0]
        s.line(v.pt(KEY,29.3),v.pt(KEY,57),MUTED,1.2,"10 3 2 3")
        v.box(KEY-9.1,top-9,KEY+9.1,top,FIT,"none","7 4")
        s.line(v.pt(KEY-1.7,stem),v.pt(KEY+1.7,stem),SPEC,2.4)
        if pressed:
            s.line(v.pt(KEY-7,top+4.3),v.pt(KEY+7,top+4.3),MUTED,1.4,"3 4")
        s.end_clip()
        # The two extensions come from the actual ledge and the cap top.
        wx = v.pt(KEY+9.1,top)
        wl = v.pt(KEY+10.55,lip)
        dx = v.pt(KEY+13.5,0)[0]
        for p in (wx,wl):
            s.line(p,(dx+3,p[1]),MUTED,1)
        s.arrow((dx,wx[1]),(dx,wl[1]),both=True,size=5)
        by = (wx[1]+wl[1])/2
        s.call((dx,by),(dx+36,by-45),x+658,f"凸出 ≥{gap:.1f}")
        s.text(center,v.pt(KEY,top)[1]-10, f"帽顶  PCB +{top-PCB:.1f}",17,FIT,"middle",700,halo=True)
        s.vdim(v.pt(KEY-9.1,top-9),v.pt(KEY-9.1,top),v.pt(KEY-6.2,0)[0],"9.0")
        engagement_x = center+28
        s.line(v.pt(KEY,stem),(engagement_x+3,v.pt(KEY,stem)[1]),SPEC,1)
        s.arrow((engagement_x,v.pt(KEY,stem)[1]),
                (engagement_x,v.pt(KEY,top-9)[1]),SPEC,both=True)
        s.text(engagement_x+5,v.pt(KEY,stem-2.2)[1],"啮合 3.5",15,SPEC,weight=650,halo=True)
        s.call(v.pt(KEY-10.55,lip),(center-176,v.pt(KEY,lip)[1]-42),x+55,"近孔低唇")
        s.vdim(v.pt(KEY-10.55,lip),v.pt(board_edge,PCB),x+97,"15.6")
        if pressed:
            xp = center-12
            s.arrow((xp,v.pt(KEY,top+4.3)[1]),(xp,v.pt(KEY,top)[1]),FIT,size=6)
            s.text(xp-9,v.pt(KEY,top+2.6)[1],"4.3",15,FIT,"end",700,halo=True)
        s.text(x+597,558,"PCB 顶",15,BOARD,"end",650,halo=True)
        v.scale_bar(x+26,602)
        s.text(x+655,606,f"世界 Z：帽顶 {top:.2f}  /  低唇 {lip:.2f}",16,MUTED,"end")
    s.card(30,644,428,"轴体与可更换的普通 1u 帽",["释放轴芯按低值 14.8；全行程按高值 4.3。","接受帽高 9–12，轴芯啮合 2–3.5。","虚线按 18.2 宽帽裙包络，不是壳体打印件。"],SPEC)
    s.card(470,644,464,"最坏组合：矮帽、深插、短轴芯",["释放：14.8 + 9.0 − 3.5 = 20.3（从 PCB 顶）。","按到底：20.3 − 4.3 = 16.0（从 PCB 顶）。","同一键帽仅下移；不把轴体与帽高直接相加。"],FIT)
    s.card(946,644,464,"量到哪一圈？",["切面净孔 20.8；邻孔平唇 Z 46.50 = PCB +15.6。","20.3 − 15.6 = 4.7；16.0 − 15.6 = 0.4。","这是近孔凸出量，不是高于外围坡肩的保证。"],LID)
    s.text(31,813,"低台向正前方敞开；水平平台厚 2.4 mm。数字检查覆盖键帽行程，进指手感须用实际键帽试按。",17,MUTED)
    s.footer(tags({k:meshes[k] for k in ("body","lid")}))
    return s


def fastener_profile(meshes, mx, y):
    # Avoid a coplanar edge on the lofted underside without moving the datum.
    sections = {k:meshes[k].section(1,y+.001) for k in ("body","lid")}
    body,lid = sections["body"],sections["lid"]
    def opening(loops, h):
        roots = intersections(loops,1,h)
        left,right = max(r for r in roots if r < mx),min(r for r in roots if r > mx)
        close((left+right)/2,mx,.006)
        return right-left
    sign = -1 if mx > 0 else 1
    seat,flange = intersections(body,0,mx+2.25*sign)[:2]
    close(seat,22.1)
    close(flange,24.5)
    floor = close(min(intersections(body,0,mx+3.65*sign)),19.5)
    # A probe just outside the insert detects the long post's actual end.
    mouth = close(min(intersections(lid,0,mx+2.8*sign)),24.9)
    for z in (floor+.2,seat-.8):
        close(opening(body,z),6.8)
    close(opening(body,seat+1),3)
    close(opening(lid,mouth+2),4.7)
    close(opening(lid,mouth+6),2.8)
    close(min(intersections(lid,0,mx+1.9*sign))-mouth,5.2)
    close(min(intersections(lid,0,mx+1.35*sign))-mouth,7)
    return sections,seat,flange,mouth


def service(meshes):
    s = Sheet("03","C—C　底装紧固与下穿 USB","维修剖面   /   方位及各自切面见图",
              "左右两个底装短螺丝的轴线均沿 +Z；正前方不设安装柱。两个 X–Z 剖面显示盖底的塑料长柱及短螺杆。"
              "右图沿电池仓左侧 USB 层间通道剖切。")
    s.panel(30,132,845,486,"01  /  L2、L3　侧边短直螺丝","两处均从底面垂直锁入；下图同一倍率，只改变剖切位置。")
    legend(s,50,222,(("body","底座"),("lid","前盖及长柱")), (("M2.5 × 8 外形包络",SPEC,"5 3"),))
    reaches = []
    for i,(mx,y) in enumerate(SCREWS):
        sections,seat,flange,mouth = fastener_profile(meshes,mx,y)
        xl = 48+408*i
        center = xl+197
        v = View(s,5.1,center-mx*5.1,561)
        x1,x2=xl+7,xl+389
        s.rect(xl,238,397,356,"#fcfdfc","#dce4e2",radius=5)
        s.text(xl+12,265,f"L{i+2}",20,weight=700)
        s.text(xl+385,265,f"(X, Y) = ({num(mx)}, {num(y)})",15,MUTED,"end")
        s.begin_clip((x1,276,x2-x1,300))
        v.grid((x1-v.x0)/v.scale,-2,(x2-v.x0)/v.scale,55)
        for part,loops in sections.items():
            v.mesh(loops,part)
        s.line(v.pt(mx,-1),v.pt(mx,36),MUTED,1.2,"2 4")
        v.box(mx-1.25,seat,mx+1.25,seat+SCREW_LENGTH,SPEC,"#fcf1de","4 2")
        v.box(mx-2.5,seat-2.5,mx+2.5,seat,SPEC,"#fcf1de","4 2")
        s.arrow(v.pt(mx,.8),v.pt(mx,seat-4),SPEC,size=8)
        s.end_clip()
        s.vdim(v.pt(mx+2.5,seat),v.pt(mx+1.25,seat+SCREW_LENGTH),center+46,"8.0",side=1)
        if i==0:
            s.vdim(v.pt(mx-2.5,seat),v.pt(mx-3.65,19.5),xl+33,"沉孔深 2.60")
            s.hdim(v.pt(mx-3.4,20),v.pt(mx+3.4,20),465,"Ø6.8")
        else:
            s.vdim(v.pt(mx-2.8,mouth),v.pt(mx-2.8,JOINT),xl+68,"19.20")
            s.call(v.pt(mx+2.8,(flange+mouth)/2),(center+62,505),xl+384,"间隙 0.40")
        s.text(xl+385,587,"+X →",13,MUTED,"end")
        reaches.append(SCREW_LENGTH-(mouth-seat))
    s.panel(887,132,523,486,"02  /  USB 由隔板下穿","Y = +15　沿 X–Z 剖开；左侧为电池仓外侧")
    legend(s,907,222,(("body","底座"),("lid","盖裙")), (("软线中心示意",SPEC,"7 4"),))
    cut = {k:meshes[k].section(1,15) for k in ("body","lid")}
    v = View(s,9.2,1355,546)
    s.begin_clip((902,252,486,299))
    v.grid(-49,0,4,32)
    for part in ("body","lid"):
        v.mesh(cut[part],part)
    cable=[(-29,31),(-29,8),(-33,5.25),(-48,5.25)]
    for a,b in zip(cable,cable[1:]):
        s.line(v.pt(*a),v.pt(*b),SPEC,2,"6 3")
    s.end_clip()
    s.call(v.pt(-29,20.7),(1160,319),1381,"隔板孔 6.5 × 12")
    s.call(v.pt(-39,5.25),(1116,471),1379,"下侧壁出口 高 6 × 宽 12",SPEC)
    v.scale_bar(908,581,5)
    s.text(1389,586,"先穿线再装 PCB；软线与插头转弯以实物试配。",15,MUTED,"end")
    s.card(30,635,421,"底部入口 → 盖内螺母",
           ["隔板底面 Ø6.8 × 深 2.6 沉孔、Ø3.0 通孔。","螺头承面 Z 22.10；局部内侧 Z 24.50。","上盖柱端 Z 24.90，留 0.40 轴向间隙。","底部无套筒，螺丝刀可沿孔轴直进。"],BODY)
    s.card(462,635,413,"M2.5 × 8　全部垂直安装",
           [f"两处从窝口起均伸入 {min(reaches):.2f}，不是螺纹长度。",
            "圆柱螺母 Ø4.5 × 5；可用螺纹最多 5.00。",
            "窝 Ø4.7 × 深 5.2，端部让位孔 Ø2.8。",
            "螺尖 Z 30.10；至孔底 Z 31.90 还余 1.80。"],SPEC)
    s.card(887,635,523,"从电池仓旁边出线",
           ["上层后壁不设 USB 缺口；尾侧低处为电池开关。",
            "薄头软数据线从隔板穿到电池仓左侧。",
            "出口在底座左下侧，不占电池盖退出通道。",
            "接电脑前，必须物理断开 J10 的外部 5 V。"],LID)
    s.text(31,812,"外裙下包 7.60；正前裙厚 1.20、单边间隙 0.30、底壳主壁 1.55。",17,MUTED)
    s.footer(tags({k:meshes[k] for k in ("body","lid")}))
    return s


def skirt_section(meshes):
    mid=(JOINT+SKIRT_BOTTOM)/2
    cross={name:meshes[name].section(1,0) for name in ("lid","body")}
    lid=intersections(cross["lid"],1,mid)
    body=intersections(cross["body"],1,mid)
    outer=close(lid[-1]-lid[0],83.4,.02)
    opening=close(lid[-2]-lid[1],81.0,.02)
    case=close(body[-1]-body[0],80.4,.02)
    lower=intersections(cross["body"],1,JOINT-7)
    close(lower[-1]-lower[0],case,.02)
    wall=close(lid[-1]-lid[-2],1.2,.02)
    gap=close(lid[-2]-body[-1],.30,.02)
    s=Sheet("04","D—D　上盖外包裙边","横剖 Y = 0　/　尺寸来自 STL",
            "蓝色上盖从外侧套住整段更细的绿色底壳。放大的右侧剖面显示实际单边间隙、承台和导入倒角。")
    s.panel(30,132,915,684,"01  /  放大右侧装配接头","左为机内；右为机外。蓝色裙边挡住实际承压面。")
    legend(s,50,222,(("body","整段底壳"),("lid","上盖及外包裙边")))
    v=View(s,44,195-36*44,714+35.5*44)
    s.begin_clip((146,245,600,491))
    v.grid(36,35.5,46,46,1)
    for name in ("body","lid"):
        v.mesh(cross[name],name)
    s.end_clip()
    s.hdim(v.pt(body[-1],mid),v.pt(lid[-2],mid),v.pt(0,45.9)[1],f"{gap:.2f} 单边")
    s.hdim(v.pt(lid[-2],mid),v.pt(lid[-1],mid),v.pt(0,35.8)[1],f"{wall:.2f} 裙边")
    s.call(v.pt((body[-2]+body[-1])/2,JOINT),(356,358),172,"真实承压接缝",BODY)
    s.vdim(v.pt(lid[-1],JOINT),v.pt(lid[-1],SKIRT_BOTTOM),727,f"{JOINT-SKIRT_BOTTOM:.2f} 下包",1)
    v.scale_bar(166,770,1)
    s.panel(960,132,450,684,"02  /  直径关系","圆弧区横剖；前方浅切边同样留间隙。")
    s.card(979,228,412,f"上盖外径 Ø{outer:.2f}",["上盖比筒身宽，下口有自然的外包沿边。"],LID)
    s.card(979,331,412,f"裙边内径 Ø{opening:.2f}",["内口下缘有导入倒角，不靠螺丝拉进。"],LID)
    s.card(979,434,412,f"底壳筒身外径 Ø{case:.2f}",[f"总直径差 {opening-case:.2f}，单边 {gap:.2f}。",
           "外裙内、外的筒身是同一个直径。"],BODY)
    s.card(979,564,412,"整段直径，不做缩颈",["裙边在外，底壳整段在内。",
           "电池仓下缘仍沿原造型圆滑内收。"],DIM)
    s.footer(tags({name:meshes[name] for name in cross}))
    return s


STACK_GROUPS = (
    ("C3 substrate and pin solder","主控板与焊点"),
    ("C3 mated USB plug","原生 USB 插头"),
    ("TF+socket","读卡器与排母"),
    ("amp board outside the plug allowance","功放板"),
    ("local amp plug and routed lead envelope","功放插座及线尾"),
    ("mic individual protruding solder/pin","麦克风焊针"),
    ("short KF350 terminal","矮型电源端子"),
    ("external module gauge","电源模块占位"),
)


def clearance_rows():
    data=json.loads((MODELS/"renders/assembly-clearance.json").read_bytes())
    board_file=MODELS.parent/"kicad/flower.kicad_pcb"
    if data["board_sha256"]!=sha256(board_file.read_bytes()).hexdigest():
        raise ValueError("Clearances do not match the saved board")
    if data["lid_sha256"]!=sha256((MODELS/"lid.stl").read_bytes()).hexdigest():
        raise ValueError("Clearances do not match the printed lid")
    return [(label,min((stack for stack in data["stacks"] if stack["name"]==name),key=lambda p:p["clearance"]))
            for name,label in STACK_GROUPS]


def stack_sections(meshes):
    s=Sheet("05","E—E　模块高度与合盖净空","实网格截面   /   各模块中心 Y",
            "紫色为设计包络，底面标在电路板元件面；净空由整个包络范围内的盖板最低表面计算。")
    outlines=board_outline()
    for i,(label,row) in enumerate(clearance_rows()):
        x,y=row["center"]
        width=row["size"][0]
        left,top=30+(i%4)*347,122+(i//4)*340
        s.panel(left,top,332,310,label,f"Y = {y:+.2f}　最低净空 {row['clearance']:.2f} mm")
        v=View(s,3.8,left+166,top+255+PCB*3.8)
        s.begin_clip((left+5,top+92,322,171))
        for part in ("body","lid"):
            v.mesh(meshes[part].section(1,y),part)
        draw_board(v,outlines,1,y)
        v.box(x-width/2,PCB,x+width/2,row["top"],FIT,"#f7f0fa")
        s.end_clip()
        s.text(left+16,top+290,f"元件顶 Z{row['top']:.2f}　盖板最低 Z{row['roof']:.2f}",14,MUTED)
    s.footer(tags({k:meshes[k] for k in ("body","lid")}))
    return s


def battery_service_section(meshes):
    body = meshes["body"]
    s = Sheet("08","H—H　电池盒尾端穿线与拨键","纵剖   /   +Y 向后",
              "底壳轮廓来自 STL；电池盒、开关和导线位置为照片估算，不是原厂公差图。")
    for left,x,title in ((30,-12.5,"01 / 双线直穿隔板"),(730,12,"02 / 尾侧伸指拨开关")):
        s.panel(left,132,680,690,title,f"X = {x:+.2f}，Y–Z 纵剖；右侧为尾部。")
        v = View(s,16,left-114,726)
        s.begin_clip((left+12,224,652,506))
        v.grid(8,0,48,33,5)
        v.mesh(body.section(0,x),"body")
        v.box(8,2.4,32.05,18.9,SPEC,"#fff4e3")
        if x<0:
            wire=[(31.9,18),(34.15,18),(34.15,24)]
            for a,b in zip(wire,wire[1:]):
                s.line(v.pt(*a),v.pt(*b),SPEC,3,"6 3")
        else:
            v.box(24.45,18.9,27.65,20,SPEC)
            s.arrow(v.pt(46,25),v.pt(27,25),SPEC)
        s.end_clip()
        if x<0:
            s.text(left+22,775,"7 × 4 mm 圆角孔；先从尾端穿双线，再固定电池盒。",16)
        else:
            s.text(left+22,775,"缺口名义宽 20 mm；从尾部伸入，拨动朝上的开关。",16)
    s.footer(tags({"body":body}))
    return s


def main():
    meshes = {name:Mesh(name,delta,HORN_YAW if name=="horn" else 0) for name,delta in (
        ("body",(0,0,0)),("lid",(0,0,RIM-PRINT_Z)),("horn",(*THROAT,MOUNT)))}
    # A previous lid export used a different print lift. Check both the
    # assembled Z origin and specific mating surfaces before publishing.
    close(min(v[2] for tri in meshes["lid"].tris for v in tri),RIM-PRINT_Z,.005)
    close(min(v[2] for tri in meshes["body"].tris for v in tri),0,.005)
    drawings = [("acoustic",acoustic(meshes)), ("key",key_section(meshes)),
                ("service",service(meshes)), ("skirt",skirt_section(meshes)),("stacks",stack_sections(meshes)),
                ("lead",lead_section(meshes)), ("speaker-tf",speaker_tf_section(meshes)),
                ("battery",battery_service_section(meshes))]
    for name,sheet in drawings:
        sheet.save(name)


if __name__ == "__main__":
    main()
