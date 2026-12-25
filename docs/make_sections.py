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
PCB_BOTTOM, PCB = 9.8, 11.4
RIM, PRINT_Z = 28.1, 22.7  # The trimmed lid retains its print datum.
COMMON_TOP = PCB + 19.9 + 2.4
JOINT = PCB + 15.6 - 2.4
SKIRT_BOTTOM = JOINT - 7.6
SEAT, MOUNT = 39.10, 41.05
SPEAKER, THROAT, HORN_YAW = (0,22), (2.5,23.5), 0
KEY, KEY_Y = 2.2, -20
FACE = 43.7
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
        plane_axes = ((1, 2), (0, 2), (0, 1))[axis]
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
                                        for k in plane_axes))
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
        self.text(38, 35, f"TALKING FLOWER   /   ENGINEERING SECTIONS   •   {index} / 08", 15,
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
        v.box(a,PCB_BOTTOM,b,PCB,BOARD,"#daeee6","")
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
    report=json.loads((MODELS/"renders/assembly-clearance.json").read_bytes())
    fit,bridge=report["speaker_tf"],report["speaker_bridge"]
    root_x,root_y,root_z=fit["wire"][0]
    terminal = clearances["矮型电源端子"]
    tx,ty = terminal["center"]
    s = Sheet("06", "F—F　喇叭引线与电源端子避让", "尺寸以桌面 Z = 0 为基准",
              "蓝绿轮廓取自打印网格；端子、喇叭、电线为装配包络或示意，非实物测量。")
    outlines = board_outline()
    s.panel(30,132,810,700,"01 / 同一凸罩：白座 → 高位线桥 → 喇叭","沿白座中心 X 取 Y–Z 纵剖；仅示插头端引线，完整路径见右图。")
    v = View(s,12.5,330,700+(PCB-.9)*12.5)
    s.begin_clip((46,218,776,505))
    v.grid(-20,PCB-3,33,PCB+35,5)
    for part in ("body","lid"):
        v.mesh(meshes[part].section(0,x),part)
    draw_board(v,outlines,0,x)
    v.box(port_y-8.7,PCB,port_y+9.2,PCB+13,FIT,"#f7f0fa")
    v.box(port_y-3.3,PCB+13,port_y+3.3,PCB+19.2,SPEC,"#fff4e3")
    v.box(port_y-5.5,PCB+19.2,port_y+5.5,amp["top"],FIT)
    v.box(port_y-3.2,PCB+19.2,port_y+3.2,PCB+26.7,SPEC,"#fff4e3")
    v.box(11.9,SEAT-7.7,32.1,SEAT-.5,SPEC)
    wire=[(y,z) for xw,y,z in fit["wire"] if abs(xw-x)<1.5 and y<root_y-10.1]
    for a,b in zip(wire,wire[1:]):
        s.line(v.pt(*a),v.pt(*b),SPEC,v.scale*fit["wire_diameter"])
    s.line(v.pt(-16,COMMON_TOP),v.pt(11.9,COMMON_TOP),DIM,1,"5 3")
    s.end_clip()
    s.call(v.pt(11.9,SEAT),(638,290),797,"闭环胶肩；线在下方",LID)
    s.call(v.pt(*wire[0]),(535,401),797,"引线从右侧绕回插头",SPEC)
    s.call(v.pt(-9,COMMON_TOP),(143,453),58,"共同外面",DIM)
    s.text(60,744,f"PCB 顶 Z{PCB:.2f}；排母＋功放板验收上限 Z{PCB+13:.2f}。",16)
    s.text(60,771,f"白座／已插头验收顶 Z{PCB+19.2:.2f}／{PCB+26.7:.2f}；含线尾整体净空 {amp['clearance']:.2f}。",16)
    s.text(60,798,f"合盖路径长 {bridge['installed_lead_arc_length']:.2f}，不是剪线长度；留出余线，先试开盖再封胶。",16)
    s.panel(858,132,552,377,"02 / 右短边出线 · 先直出再转向",f"俯视剖切 Z{root_z:.2f}；虚线框是线根直插量规，非实测线径。")
    v = View(s,6.5,1086,442)
    s.begin_clip((879,205,508,233))
    v.mesh(meshes["lid"].section(2,root_z),"lid")
    v.box(-root_x,root_y-10.1,root_x,root_y+10.1,SPEC,"#fff4e3")
    v.box(root_x,root_y-4,root_x+10,root_y+4,FIT)
    s.text(*v.pt(0,root_y),"喇叭 · 开孔向上",17,SPEC,"middle")
    for a,b in zip(fit["wire"],fit["wire"][1:]):
        s.line(v.pt(*a[:2]),v.pt(*b[:2]),SPEC,v.scale*fit["wire_diameter"])
    s.call(v.pt(root_x,root_y),(1240,227),1364,"线根不折",FIT)
    s.call(v.pt(*fit["wire"][-1][:2]),(1130,413),906,"功放插头",SPEC)
    s.end_clip()
    s.text(877,461,f"从下方直装：宽 {bridge['root_gauge_width']} × 长 {bridge['root_gauge_length']} mm，槽口直通承肩。",16,FIT)
    s.text(877,487,f"示例走线直出 {bridge['root_straight']:.1f} mm 后转弯，最小 R{bridge['bend_radius']:.1f}，上隙 {bridge['pair_overhead_clearance']:.2f} mm。",15)
    s.panel(858,522,552,310,"03 / 键槽与 J10",f"Y = {ty:+.2f}，X–Z 横剖；电线从端子前方进入。")
    v = View(s,7,1177,744+PCB*7)
    s.begin_clip((875,588,517,170))
    v.grid(-27,PCB-3,13,PCB+25,5)
    for part in ("body","lid"):
        v.mesh(meshes[part].section(1,ty),part)
    draw_board(v,outlines,1,ty)
    half_width = terminal["size"][0]/2
    v.box(tx-half_width,PCB,tx+half_width,terminal["top"],SPEC,"#fff4e3")
    v.box(KEY-9.15,PCB+7,KEY+9.15,PCB+16,FIT)
    s.end_clip()
    s.text(877,779,f"端子顶 Z{terminal['top']:.2f}，最低盖内面 Z{terminal['roof']:.2f}，净空 {terminal['clearance']:.2f}。",16)
    s.text(877,805,f"键孔边低于共面 {COMMON_TOP-PCB-15.6:.2f}；按到底仍露出 0.40（见 B—B）。",16)
    s.footer(tags({k:meshes[k] for k in ("body","lid")}))
    return s


def speaker_tf_section(meshes):
    sx,sy = SPEAKER
    _,y,dx,dy,stack = tf_envelope()
    data=json.loads((MODELS.parent/"kicad/checks/case-interface.json").read_bytes())
    x,row=data["pads"]["J4"][2]  # Through a real pin and joint of each row.
    fit=json.loads((MODELS/"renders/assembly-clearance.json").read_bytes())["speaker_tf"]
    standard,legacy=(fit["cases"][k] for k in ("standard","legacy"))
    lid = meshes["lid"].section(0,x)
    seat = min(intersections(meshes["lid"].section(1,sy),0,sx-14.4))
    back = seat-.5-7.2
    roof_y = sy+9
    roof = max(intersections(lid,0,roof_y))  # Solid rear rim, not the open throat.
    s = Sheet("07","G—G　喇叭与 TF 叠高","沿重叠区纵剖   /   桌面 Z = 0",
              "外壳轮廓取自打印 STL；喇叭、胶层、排母和 TF 按设计包络显示。")
    s.panel(30,132,880,700,"01 / PCB · TF · 喇叭",f"X = {x:+.2f}，Y–Z 纵剖；右侧为后方。")
    v = View(s,14,232,731+(PCB-3.9)*14)
    s.begin_clip((48,218,844,530))
    v.grid(-12,PCB-4,44,PCB+35,5)
    v.mesh(meshes["body"].section(0,x),"body")
    v.mesh(lid,"lid")
    draw_board(v,board_outline(),0,x)
    v.box(y-dy,PCB,y+dy,PCB+stack,FIT)
    v.box(y-dy,PCB,y+dy,standard["top"],BODY)
    h=PCB+8.5
    v.box(row-1.27,PCB,row+1.27,h,DIM,"#b7c7c9","")
    v.box(row-3.81,h,row+1.27,h+2.5,DIM,"#cad7d8","")
    for cy in (row,row-2.54):
        v.box(cy-.32,h-6.5,cy+.32,h,SPEC,"#f0c369","")
        v.box(cy-.65,h+4.1,cy+.65,h+6.1,DIM,"#cbcccc","")
    v.box(y-13.8,h+2.5,y+13.8,h+4.1,BOARD,"#c0dfd2","")
    v.box(y+6.25-7.5,h+.7,y+6.25+7.5,h+2.5,DIM,"#c9d0d2","")
    v.box(sy-10.1,back,sy+10.1,seat-.5,SPEC,"#fff4e3")
    s.end_clip()
    s.call(v.pt(18,back),(584,412),842,f"喇叭下表面 Z{back:.2f}",SPEC)
    s.call(v.pt(2,PCB+stack),(184,365),53,"旧件最坏包络",FIT)
    s.call(v.pt(4,standard["top"]),(181,475),53,"标准件包络",BODY)
    s.call(v.pt(row-2.54,h-6.5),(143,685),61,"外排悬空",SPEC)
    s.text(51,793,"实色：8.5 排母名义装法，焊点向上、金属卡座向下。虚线：两种装法的整板验收包络。",16,MUTED)
    s.panel(928,132,482,700,"02 / 同一基准下的高度","各尺寸单位 mm，所选切面不代表整个盖面等高。")
    s.card(948,215,442,f"标准排母 8.5：量规高 {standard['stack']:.2f}",
           [f"TF 顶 Z{standard['top']:.2f}，距喇叭 {standard['speaker_clearance']:.2f}。",
            f"全板至盖内最小 {standard['roof_clearance']:.2f}；含 ≤2.0 焊点。"],BODY)
    s.card(948,325,442,f"旧排母 5.0：量规高 {legacy['stack']:.2f}",
           [f"TF 顶 Z{legacy['top']:.2f}，距喇叭 {legacy['speaker_clearance']:.2f}。",
            f"全板至盖内最小 {legacy['roof_clearance']:.2f}；不假设插入深度。"],FIT)
    s.card(948,435,442,f"喇叭底 / 顶：Z{back:.2f} / Z{seat-.5:.2f}",
           [f"STL 胶肩 Z{seat:.2f}；喇叭厚 7.20、胶层 0.50。",
            f"前后重叠 {min(y+dy,sy+10.1)-max(y-dy,sy-10.1):.2f}，这里是垂直让位。"],SPEC)
    s.card(948,545,442,f"TF 全域最低盖内面：Z{fit['roof']:.2f}",
           [f"后框 Y{roof_y:+.2f} 的外顶 Z{roof:.2f}；平盖 Z{COMMON_TOP:.2f}。",
            f"PCB 元件面基准为桌面以上 Z{PCB:.2f}。"],LID)
    s.card(948,655,442,"装得进不等于接触可靠",
           ["外排长针与载板至少实测 0.5；不能碰板、剪针或硬压。",
            "断电试插，确认夹持、焊点与卡座朝向。"],DIM)
    s.footer(tags({k:meshes[k] for k in ("body","lid")}))
    return s


PORT_HALF_Y = 5.5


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
    for stop in (sx-15.8,sx+26):
        close(min(pocket, key=lambda u: abs(u-stop)), stop)
    for y in (sy-7,sy+7):
        stops = intersections(meshes["lid"].section(1,y),1,SEAT-1)
        close(min(stops, key=lambda u: abs(u-sx-15.8)),sx+15.8)
    if any(SEAT <= p <= MOUNT+1 for p in intersections(centre["lid"],0,vy)):
        raise ValueError("Unexpected obstruction in the short plenum")
    horn = meshes["horn"]
    vertices = {v for tri in horn.tris for v in tri}
    top = max(z for x,y,z in vertices)
    outer_r = max(hypot(x,y) for x,y,z in vertices)
    support_gap = projected_support_gap(vertices,meshes["body"])
    scale=.86
    lug = [(x,y,z) for x,y,z in vertices if MOUNT-.01<=z<=MOUNT+2.01*scale]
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
    s = Sheet("01", "A—A　局部抬升扬声器与号筒座", "短声路   /   +Z 向上，+Y 向后",
              "剖面一穿过略向右后偏的喉口，仍落在扬声器发声窗内。其余两图分别剖切扬声器长边与功放白色插座。"
              "打印件均为实际网格剖面，买入器件只标规格与允许包络。")
    s.panel(30,132,546,702,"01  /  短声路与整机高度",f"X = {vx:.2f}　沿 Y–Z 剖开；虚线纵轴为底座 Y = 0")
    legend(s,50,222,(("body","底壳"),("lid","盖板"),("horn","号筒")))
    outlines = board_outline()
    v = View(s,min(3.35,498/top),316,757)
    v.grid(-50,0,70,top+1)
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
    s.call(v.pt(2,COMMON_TOP),(221,613),153,f"共面 Z {COMMON_TOP:.1f}",LID)
    s.call(v.pt(-34.8,SKIRT_BOTTOM),(150,641),73,"外裙遮缝",LID)
    s.text(329, 750, "底面 Z 0", 15, MUTED, halo=True)
    s.text(131, 796, "← 前方  −Y", 15, MUTED)
    s.text(511, 796, "+Y  后方 →", 15, MUTED, "end")
    v.scale_bar(266, 792)
    s.panel(590,132,820,359,"02  /  扬声器与抬升套座",f"Y = {sy:+.2f}　沿 X–Z 横剖；出声面朝上，四周硬框承重。")
    v = View(s,5.25,905-sx*5.25,466+PCB*5.25)
    s.begin_clip((607,200,784,275))
    v.grid(-42,PCB-2,59,PCB+49)
    for part in ("body","lid","horn"):
        v.mesh(width_cut[part],part)
    draw_board(v,outlines,1,sy)
    if abs(sy-tf_y)<=tf_dy:
        v.box(tf_x-tf_dx,PCB,tf_x+tf_dx,PCB+tf_stack,FIT,"#f7f0fa")
    v.box(sx-15.1,back,sx+15.1,SEAT-.5,SPEC,"#fff4e3")
    v.box(sx+15.1,back,sx+25.1,SEAT,FIT)
    for x in (sx-15.1,sx+13.5):
        v.box(x,SEAT-.5,x+1.6,SEAT,SPEC,SPEC,"")
    s.end_clip()
    s.text(*v.pt(sx,back+3.3),"扬声器  +Z",17,SPEC,"middle",700)
    if abs(sy-tf_y)<=tf_dy:
        s.text(*v.pt(tf_x,PCB+5.4),"TF",17,FIT,"middle",700)
    s.hdim(v.pt(sx-15.1,SEAT-.5),v.pt(sx+15.1,SEAT-.5),v.pt(0,MOUNT+6)[1],"30.2")
    s.vdim(v.pt(sx-15.1,back),v.pt(sx-15.1,SEAT-.5),802,"7.2")
    if abs(sy-tf_y)<=tf_dy:
        gap_x = v.pt(tf_x-tf_dx+.8,back)[0]
        s.arrow((gap_x,v.pt(0,back)[1]),(gap_x,v.pt(0,PCB+tf_stack)[1]),both=True,size=3)
        s.call((gap_x,v.pt(0,(back+PCB+tf_stack)/2)[1]),(799,365),612,f"净空 {real_gap:.2f}")
    s.arrow(v.pt(sx,SEAT),v.pt(sx,MOUNT),SPEC)
    s.text(1100,282,"H2030Y07　图纸",18,SPEC,weight=700,halo=True)
    s.text(1100,313,"30±0.2 × 20±0.2 × 7±0.2",17,SPEC,halo=True)
    s.text(1100,343,f"承肩   Z {SEAT:.2f}（STL {shoulder:.2f}）",17,halo=True)
    s.text(1100,372,f"安装基准   Z {MOUNT:.2f}",17,halo=True)
    s.text(1100,401,"硬框闭环密封；胶层 ≤0.50。",16,halo=True)
    s.text(1100,430,f"声腔轴向深 {MOUNT-SEAT:.2f}；不横向导声。",16,halo=True)
    s.text(1100,459,"右侧虚线：线根直插空间。",16,FIT,halo=True)
    s.panel(590,503,820,331,"03  /  联通凸罩：功放端",f"X = {amp_x:+.2f}，穿过插座而非 J3 针列；双线高位连通见 F—F。")
    v = View(s,5.15,860-amp_y*5.15,792+PCB*5.15)
    s.begin_clip((607,573,432,237))
    v.grid(amp_y-45,PCB-2,amp_y+34,PCB+44)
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
    fit=json.loads((MODELS/"renders/assembly-clearance.json").read_bytes())["key_sweep"]
    cap_half=fit["skirt_square"]/2
    lid = meshes["lid"].section(1,KEY_Y)
    body = meshes["body"].section(1,KEY_Y)
    outlines = board_outline()
    lip = close(max(intersections(lid,0,KEY+10.55)), PCB+15.6)
    left = max(x for x in intersections(lid,1,lip-.7) if x < KEY)
    right = min(x for x in intersections(lid,1,lip-.7) if x > KEY)
    close(right-left,20.8)
    s = Sheet("02", "B—B　按键凹盘与全行程", "按键横剖   /   沿 +Y 看向 X–Z 平面",
              "横剖展示最矮帽的端位；下方俯视展示最大方裙与最近接触方向。净空取整个有限行程和整个盖件。")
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
        v.grid(KEY-33,PCB-2.4,KEY+25,PCB+26)
        v.mesh(body,"body")
        v.mesh(lid,"lid")
        board_edge = draw_board(v,outlines,1,KEY_Y)[0]
        s.line(v.pt(KEY,PCB_BOTTOM),v.pt(KEY,PCB+26),MUTED,1.2,"10 3 2 3")
        v.box(KEY-cap_half,top-9,KEY+cap_half,top,FIT,"none","7 4")
        s.line(v.pt(KEY-1.7,stem),v.pt(KEY+1.7,stem),SPEC,2.4)
        if pressed:
            s.line(v.pt(KEY-7,top+4.3),v.pt(KEY+7,top+4.3),MUTED,1.4,"3 4")
        s.end_clip()
        # The two extensions come from the actual ledge and the cap top.
        wx = v.pt(KEY+cap_half,top)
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
    s.rect(30,637,462,200,"white","#d3dedd",radius=8)
    s.text(44,662,"俯视：右后角才是最紧处",18,weight=700)
    v=View(s,5.3,172-KEY*5.3,770+KEY_Y*5.3)
    s.begin_clip((42,670,438,158))
    for z,col in ((26,LID),(32.45,DIM),(35,HORN)):
        for loop in meshes["lid"].section(2,z):
            s.poly([v.pt(*p) for p in loop],"none",col,1.3)
    x,y,X,Y=fit["swept_xy"]
    v.box(x,y,X,Y,FIT,"none","4 2")
    p,q=(v.pt(*fit[k]) for k in ("closest_cap_xy","closest_lid_xy"))
    s.call(q,(288,706),469,f"整盖最近 {fit['min_lid_side_gap']:.2f}",FIT)
    s.end_clip()
    s.card(502,637,441,"完整三维扫掠，不只看横剖",[
        "方裙 18.3×18.3；XY 各向 ±0.20，Z ±0.20。",
        f"帽高 9–12，啮合 2–3.5，全行程 {fit['travel']:.1f}。",
        f"扫掠 Z{fit['swept_z'][0]:.2f}–{fit['swept_z'][1]:.2f}；全盖不碰。",
        f"凸罩单独最小侧隙 {fit['min_raised_hood_side_gap']:.2f}。"],FIT)
    s.card(953,637,457,"底边净空 ≠ 帽顶露出",[
        f"压到底最低裙边 Z{fit['swept_z'][0]:.2f}，下方无盖料。",
        f"至载板 Z{PCB:.2f} 净 {fit['bottom_to_carrier']:.2f}；轴体在帽内。",
        f"最低帽顶计入 Z 偏差后高出低唇 {fit['pressed_crown_above_lip']:.2f}。",
        "帽内筋、轴体配合、晃动回弹仍须实物试按。"],LID)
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
    close(seat,2.6)
    close(flange,5.0)
    floor = close(min(intersections(body,0,mx+3.65*sign)),0)
    # A probe just outside the insert detects the long post's actual end.
    mouth = close(min(intersections(lid,0,mx+2.8*sign)),RIM-PRINT_Z)
    for z in (floor+.2,seat-.8):
        close(opening(body,z),6.8)
    close(opening(body,seat+1),3)
    close(opening(lid,mouth+2),4.7)
    close(opening(lid,mouth+6),2.8)
    close(min(intersections(lid,0,mx+1.9*sign))-mouth,5.2)
    close(min(intersections(lid,0,mx+1.35*sign))-mouth,7)
    return sections,seat,flange,mouth


def service(meshes):
    pocket = rear_pocket()
    usb = pocket["ports"]["usb"]
    gw,gt,gl = pocket["usb_go"]  # transverse width, thickness, length of the entire overmold
    _,ua,ub,_,_,_ = pocket["under_usb"]
    s = Sheet("03","C—C　底装紧固与整头穿线","桌面 Z = 0　 /　底面装线，槽口取用",
              "左右底装短螺丝沿 +Z 锁盖。右图在 USB 通道纵剖，用整个包胶插头（而非薄排线）示意由底面入槽。")
    s.panel(30,132,845,486,"01  /  L2、L3　侧边短直螺丝","两处均从底面垂直锁入；下图同一倍率，只改变剖切位置。")
    legend(s,50,222,(("body","底壳"),("lid","盖板及长柱")), (("M2.5 × 8 外形包络",SPEC,"5 3"),))
    reaches = []
    for i,(mx,y) in enumerate(SCREWS):
        sections,seat,flange,mouth = fastener_profile(meshes,mx,y)
        xl = 48+408*i
        center = xl+197
        v = View(s,8.2,center-mx*8.2,545)
        x1,x2=xl+7,xl+389
        s.rect(xl,238,397,356,"#fcfdfc","#dce4e2",radius=5)
        s.text(xl+12,265,f"L{i+2}",20,weight=700)
        s.text(xl+385,265,f"(X, Y) = ({num(mx)}, {num(y)})",15,MUTED,"end")
        s.begin_clip((x1,276,x2-x1,300))
        v.grid((x1-v.x0)/v.scale,-2,(x2-v.x0)/v.scale,32)
        for part,loops in sections.items():
            v.mesh(loops,part)
        s.line(v.pt(mx,-1),v.pt(mx,36),MUTED,1.2,"2 4")
        v.box(mx-1.25,seat,mx+1.25,seat+SCREW_LENGTH,SPEC,"#fcf1de","4 2")
        v.box(mx-2.5,seat-2.5,mx+2.5,seat,SPEC,"#fcf1de","4 2")
        s.arrow(v.pt(mx,-3),v.pt(mx,-.2),SPEC,size=8)
        s.end_clip()
        s.vdim(v.pt(mx+2.5,seat),v.pt(mx+1.25,seat+SCREW_LENGTH),center+46,"8.0",side=1)
        if i==0:
            s.vdim(v.pt(mx-2.5,seat),v.pt(mx-3.65,0),xl+33,"沉孔深 2.60")
            s.hdim(v.pt(mx-3.4,1),v.pt(mx+3.4,1),568,"Ø6.8")
        else:
            s.vdim(v.pt(mx-2.8,mouth),v.pt(mx-2.8,JOINT),xl+68,"19.20")
            s.call(v.pt(mx+2.8,(flange+mouth)/2),(center+62,505),xl+384,"间隙 0.40")
        s.text(xl+385,587,"+X →",13,MUTED,"end")
        reaches.append(SCREW_LENGTH-(mouth-seat))
    s.panel(887,132,523,486,"02  /  包胶插头从底面装入",
            f"X = {usb['center_x']:+.1f}，Y–Z 纵剖；右侧为前移后的槽斗。")
    legend(s,907,222,(("body","实际壳壁"),), (("平送",FIT,"6 4"),("槽内转立",SPEC,"4 3")))
    cut = {k:meshes[k].section(0,usb["center_x"]) for k in ("body","lid")}
    v = View(s,8.4,873,459)
    s.begin_clip((902,241,488,301))
    v.grid(4,-9,62,26)
    for part in ("body","lid"):
        v.mesh(cut[part],part)
    _,feed_y,feed_z=pocket["usb_launch"]
    for z in (-gt/2-1, feed_z):
        v.box(feed_y-gl/2,z-gt/2,feed_y+gl/2,z+gt/2,FIT,"#f7f0fa","5 3")
    s.arrow(v.pt(feed_y,0),v.pt(feed_y,feed_z-gt/2),FIT,size=6)
    s.arrow(v.pt(feed_y+gl/2,feed_z),v.pt(pocket["usb_feed_end"][1],feed_z),FIT,size=8)
    # One intermediate pose of the verified sweep: keep the rear and lower extents fixed.
    c,st=cos(radians(45)),sin(radians(45))
    back=pocket["usb_feed_end"][1]+gl/2
    cy=back-gl/2*c-gt/2*st
    cz=feed_z-gt/2+gl/2*st+gt/2*c
    corners=[v.pt(cy+dy*c-dz*st,cz+dy*st+dz*c)
             for dy,dz in ((-gl/2,-gt/2),(gl/2,-gt/2),(gl/2,gt/2),(-gl/2,gt/2))]
    s.poly(corners,"#fff4e3",SPEC,1.6,"4 3")
    s.end_clip()
    roof_y=ub-2
    bot,top=roof_over(cut["body"],roof_y,feed_z)
    s.call(v.pt(roof_y,(top+bot)/2),(1165,297),928,f"桥顶实厚 {top-bot:.2f}",BODY)
    s.text(907,564,f"从底凹托起整头，再送入共用后槽。通行段长 {num(ub-ua)}。",15)
    v.scale_bar(908,581,5)
    s.text(1389,586,"同一线头；橙框取槽内翻转 45° 时的位置。",15,MUTED,"end")
    s.card(30,635,421,"底部入口 → 盖内螺母",
           [f"底面 Ø6.8 × 深 {seat:.2f} 沉孔、Ø3.0 通孔。",f"螺头承面 Z {seat:.2f}；局部内侧 Z {flange:.2f}。",
            f"上盖柱端 Z {mouth:.2f}，留 {mouth-flange:.2f} 轴向间隙。","底部无套筒，螺丝刀可沿孔轴直进。"],BODY)
    s.card(462,635,413,"M2.5 × 8　全部垂直安装",
           [f"两处从窝口起均伸入 {min(reaches):.2f}，不是螺纹长度。",
            "圆柱螺母 Ø4.5 × 5；可用螺纹最多 5.00。",
            "窝 Ø4.7 × 深 5.2，端部让位孔 Ø2.8。",
            f"螺尖 Z {seat+SCREW_LENGTH:.2f}；至孔底仍余 {mouth+7-seat-SCREW_LENGTH:.2f}。"],SPEC)
    s.card(887,635,523,"整头通过，不以端口金属舌片估算",
           [f"过孔量规 {num(gw)} 宽 × {num(gt)} 厚 × {num(gl)} 长，含包胶。",
            f"开盖断电，从底板孔下放；抬壳 {num(pocket['underside']['bottom_rotation_lift'])} 在壳下转平、回送。",
            "过桥后可在槽内转立、上提；不设插头专用卡位。",
            "接电脑前，必须物理断开 J10 的外部 5 V。"],LID)
    s.text(31,812,"电池线和 Type-C 分孔过壁；两孔通向同一个开放槽斗，不分隔存放空间。",17,MUTED)
    s.footer(tags({k:meshes[k] for k in ("body","lid")}))
    return s


def skirt_section(meshes):
    mid=(JOINT+SKIRT_BOTTOM)/2
    cross={name:meshes[name].section(1,0) for name in ("lid","body")}
    lid=intersections(cross["lid"],1,mid)
    body=intersections(cross["body"],1,mid)
    outer=close(lid[-1]-lid[0],87.4)
    opening=close(lid[-2]-lid[1],83.6)
    case=close(body[-1]-body[0],83.0)
    lower=intersections(cross["body"],1,JOINT-7)
    close(lower[-1]-lower[0],case,.02)
    wall=close(lid[-1]-lid[-2],1.9,.02)
    gap=close(lid[-2]-body[-1],.30,.02)
    s=Sheet("04","D—D　两侧盖裙与后部切边","侧面圆弧与后方直边   /   尺寸来自 STL",
            "左图为保留的圆弧侧壁。右图以相同的桌面基准显示后方盖裙和筒身如何随槽斗前移而截短。")
    s.panel(30,132,915,684,"01  /  放大右侧装配接头","Y = 0，沿 X–Z 横剖；左为机内，右为机外。")
    legend(s,50,222,(("body","底壳圆弧侧壁"),("lid","上盖及外包裙边")))
    v=View(s,44,195-36*44,714+(SKIRT_BOTTOM-1)*44)
    s.begin_clip((146,245,600,491))
    v.grid(36,SKIRT_BOTTOM-1,46,JOINT+2,1)
    for name in ("body","lid"):
        v.mesh(cross[name],name)
    s.end_clip()
    s.hdim(v.pt(body[-1],mid),v.pt(lid[-2],mid),v.pt(0,JOINT+1.8)[1],f"{gap:.2f} 单边")
    s.hdim(v.pt(lid[-2],mid),v.pt(lid[-1],mid),v.pt(0,SKIRT_BOTTOM-.7)[1],f"{wall:.2f} 裙边")
    s.call(v.pt((body[-2]+body[-1])/2,JOINT),(356,358),172,"真实承压接缝",BODY)
    s.vdim(v.pt(lid[-1],JOINT),v.pt(lid[-1],SKIRT_BOTTOM),727,f"{JOINT-SKIRT_BOTTOM:.2f} 下包",1)
    v.scale_bar(166,770,1)
    s.text(335,774,f"侧面圆弧：筒身 Ø{case:.1f}　裙内 Ø{opening:.1f}　裙外 Ø{outer:.1f}",17)
    s.panel(960,132,450,684,"02  /  槽斗前移，后壁削平",
            f"俯视水平剖面 Z{num(mid)}，+Y 后方朝上。")
    xy={name:meshes[name].section(2,mid) for name in ("body","lid")}
    probe_x=12  # Outside the central TF card's extraction relief.
    rear_lid=intersections(xy["lid"],0,probe_x)[-2:]
    along_y=intersections(xy["body"],0,probe_x)
    shell_y=max(y for y in along_y if y < rear_lid[0])
    hopper_y=min(y for y in along_y if y > rear_lid[1])
    pocket=rear_pocket()
    compact=pocket["compact"]
    close(body[-1]-body[-2],pocket["wall_thickness"])
    close(rear_lid[1],compact["lid_rear_y"])
    close(shell_y,compact["body_rear_chord_y"])
    close(hopper_y,compact["pocket_front_y"])
    close(rear_lid[0]-shell_y,gap)
    close(rear_lid[1]-rear_lid[0],wall)
    if not shell_y < rear_lid[0] < rear_lid[1] < min(outer/2,hopper_y):
        raise ValueError("Rear chord, descending lid and pocket are not separated")
    for x in (probe_x-.5,probe_x+.5):
        close(intersections(xy["lid"],0,x)[-1],rear_lid[1])
        close(max(y for y in intersections(xy["body"],0,x) if y<rear_lid[0]),shell_y)
    v=View(s,4.35,1185,510)
    s.begin_clip((973,208,423,235))
    for name in ("body","lid"):
        v.mesh(xy[name],name)
    for deg in range(55,125,2):
        a,b=radians(deg),radians(deg+2)
        s.line(v.pt(outer/2*cos(a),outer/2*sin(a)),v.pt(outer/2*cos(b),outer/2*sin(b)),
               MUTED,1.3,"3 2")
    s.end_clip()
    s.call(v.pt(probe_x,rear_lid[1]),(1153,387),994,"盖裙后直边",LID)
    s.call(v.pt(2,hopper_y),(1239,292),1384,"单一开放后槽",BODY)
    s.text(980,470,"灰虚线为侧面外圆延伸，仅作削平前对照。",16,MUTED)
    s.card(978,495,414,f"避开 TF 退卡缺口，取 X = {num(probe_x)}",
           [f"筒后壁外沿 Y{shell_y:+.2f}；盖裙外沿 Y{rear_lid[1]:+.2f}。",
            f"较未削外圆前收 {outer/2-rear_lid[1]:.2f}；裙内滑隙 {gap:.2f}。",
            f"前移后槽前壁 Y{hopper_y:+.2f}；至盖裙余 {hopper_y-rear_lid[1]:.2f}。"],LID)
    s.text(980,685,f"整机前后深 {compact['previous_depth']:.2f} → {compact['depth']:.2f} mm，",18,BODY,weight=700)
    s.text(980,714,f"缩短 {compact['saved_depth']:.2f} mm；未移动 PCB 或号筒。",17,BODY)
    s.text(980,749,f"槽斗自由直壁与筒壁均为 {num(pocket['wall_thickness'])} mm。",16,MUTED)
    s.footer(tags({name:meshes[name] for name in cross}))
    return s


STACK_GROUPS = (
    ("C3 RGB LED and populated surface","主控板：灯、芯片与阻容"),
    ("C3 mated USB plug","板端已插合的 USB 头"),
    ("TF+socket","读卡器与排母"),
    ("amp IC and populated surface","功放板：芯片与阻容"),
    ("local amp plug and routed lead envelope","功放插座及线尾"),
    ("mic MEMS and populated surface","麦克风：封装与焊针"),
    ("short KF350 terminal","矮型电源端子"),
    ("external module gauge","电源模块占位"),
)


def clearance_rows():
    data=json.loads((MODELS/"renders/assembly-clearance.json").read_bytes())
    board_file=MODELS.parent/"kicad/flower.kicad_pcb"
    if data["board_sha256"]!=sha256(board_file.read_bytes()).hexdigest():
        raise ValueError("Clearances do not match the saved board")
    for part in ("lid","body"):
        if data[f"{part}_sha256"]!=sha256((MODELS/f"{part}.stl").read_bytes()).hexdigest():
            raise ValueError(f"Clearances do not match the printed {part}")
    close(data["pcb_top"], PCB)
    return [(label,min((stack for stack in data["stacks"] if stack["name"]==name),key=lambda p:p["clearance"]))
            for name,label in STACK_GROUPS]


def stack_sections(meshes):
    report=json.loads((MODELS/"renders/assembly-clearance.json").read_bytes())
    heights={r["label"]:r for r in report["module_heights"]}
    def top(name): return f"{heights[name]['top']:.2f}"
    notes=(f"普通焊峰 Z{top('C3 整板焊峰')}；贴片 ≤3.0。",
           f"母座 Z{top('C3 原生 Type-C 母座')}，与插头分别验。",
           f"8.5 标准顶 Z{top('TF 标准 8.5 排母')}；图示旧件。",
           f"整板焊峰 Z{top('功放整板焊峰')}；含靠键槽板角。",
           f"座顶 Z{top('功放白色喇叭座')}／头顶 Z{top('功放已插喇叭头')}。",
           f"六针顶 Z{top('麦克风六处焊针')}；Ø16 全域另查。",
           "键槽低台单独验算，不据共面推断。",
           "模块、稳压输出线与固定胶整体限高。")
    s=Sheet("05","E—E　模块高度与合盖净空",f"共面内 Z{COMMON_TOP-2.4:.2f} ／外 Z{COMMON_TOP:.2f}　·　量规非实测",
            "紫色为设计包络，底面标在载板元件面；净空由整个包络范围内的盖板最低表面计算。")
    outlines=board_outline()
    for i,(label,row) in enumerate(clearance_rows()):
        x,y=row["center"]
        width=row["size"][0]
        if i==5:  # Whole mic is checked in circumscribing strips, show its full diameter.
            strips=[r for r in report["stacks"] if r["name"]==row["name"]]
            lo=min(r["center"][0]-r["size"][0]/2 for r in strips)
            hi=max(r["center"][0]+r["size"][0]/2 for r in strips)
            x,width=(lo+hi)/2,hi-lo
        left,top=30+(i%4)*347,122+(i//4)*340
        s.panel(left,top,332,310,label,f"Y = {y:+.2f}　最低净空 {row['clearance']:.2f} mm")
        v=View(s,3.8,left+166,top+255+PCB*3.8)
        s.begin_clip((left+5,top+92,322,171))
        for part in ("body","lid"):
            v.mesh(meshes[part].section(1,y),part)
        draw_board(v,outlines,1,y)
        v.box(x-width/2,PCB,x+width/2,row["top"],FIT,"#f7f0fa")
        s.end_clip()
        s.text(left+16,top+268,notes[i],14,FIT)
        s.text(left+16,top+290,f"元件顶 Z{row['top']:.2f}　盖板最低 Z{row['roof']:.2f}",14,MUTED)
    s.footer(tags({k:meshes[k] for k in ("body","lid")}))
    return s


def rear_pocket():
    return json.loads((MODELS/"renders/assembly-clearance.json").read_bytes())["rear_pocket"]


def clear_span(loops,x,z):
    crossings=intersections(loops,1,z)
    if sum(t<x for t in crossings)%2:
        raise ValueError(f"Expected open passage at X{x}, Z{z}")
    return max(t for t in crossings if t<x), min(t for t in crossings if t>x)


def roof_over(loops,x,z):
    roots=intersections(loops,0,x)
    if sum(t<z for t in roots)%2:
        raise ValueError(f"Expected free space below the roof at X{x}, Z{z}")
    above=[t for t in roots if t>z]
    if len(above)<2:
        raise ValueError(f"Missing overlying roof at X{x}, Z{z}")
    return above[:2]


def battery_service_section(meshes):
    p = rear_pocket()
    cx,cy = p["center"]
    lo,hi = p["shared_cavity"]
    floor_z, rim_z, lift = lo[2],hi[2],p["lift"]
    gx,gy,gz = p["pack_gauge"]
    body = meshes["body"]
    s = Sheet("08","H—H　共用后槽：空槽、取盒与藏线","桌面 Z = 0　 /　实体网格与装配量规",
              "后槽是单一连续空间，电池盒和包胶插头没有固定分区。左图仅示一种放盒与直提姿态，右上显示未放物品的实际剖面；右下显示隐蔽的底凹和保留的桥顶。")
    s.panel(30,132,684,699,"01 / 取盒示例：握住整盒向上提",
            f"X={cx:+.1f}，Y–Z 纵剖；量规 {num(gx)} × {num(gy)} × {num(gz)}，不是定位结构。")
    v=View(s,3.8,341,735)
    v.grid(-42,0,71,floor_z+lift+gz,10)
    for name in ("body","lid","horn"):
        v.mesh(meshes[name].section(0,cx),name)
    draw_board(v,board_outline(),0,cx)
    y1,y2 = cy-gy/2,cy+gy/2
    v.box(y1,floor_z,y2,floor_z+gz,SPEC,"#fff4e3","")
    v.box(y1,floor_z+lift,y2,floor_z+lift+gz,FIT,"#f7f0fa","7 4")
    s.arrow(v.pt(y2+10,floor_z+gz/2),v.pt(y2+10,floor_z+gz/2+lift),FIT,size=11)
    s.text(*v.pt(y2+12,floor_z+gz/2+lift/2),f"↑ {num(lift)}",17,FIT,weight=700,halo=True)
    s.call(v.pt(y1,floor_z+lift+gz*.7),(471,261),345,"提出后的同一盒",FIT)
    s.call(v.pt(y2,floor_z+gz*.4),(608,626),692,"松放",SPEC)
    s.text(53,774,f"盒底 Z{num(floor_z)} → Z{num(floor_z+lift)}；提出后到壳外开盒换电池。",17)
    s.text(53,802,f"号筒与提盒路径沿 Y 至少相隔 {p['compact']['horn_pack_sweep_min_y_gap']:.2f}；握住盒体，不拉线。",16,MUTED)
    s.panel(728,132,682,387,"02 / 空槽实剖：一个连续开口",
            f"Y={cy:+.1f}，X–Z 横剖。电池盒、插头和余线共用，不设隔板。")
    cut=body.section(1,cy)
    v=View(s,3.85,920,486)
    v.mesh(cut,"body")
    # Intersect above the bridge and below the finger scallop to isolate all four free walls.
    z=(JOINT+rim_z-p["grip_radius"])/2
    front_back=body.section(0,cx)
    for axis,section in enumerate((cut,front_back)):
        outer0,inner0,inner1,outer1=intersections(section,1,z)
        close(inner0,lo[axis])
        close(inner1,hi[axis])
        close(inner0-outer0,p["wall_thickness"])
        close(outer1-inner1,p["wall_thickness"])
    # Verify a single opening in every height interval, including below the former divider top.
    # At the rounded lip the opening may widen; it must never constrict.
    levels=sorted({floor_z,rim_z,*[zz for loop in cut for _,zz in loop if floor_z<zz<rim_z]})
    for a,b in zip(levels,levels[1:]):
        if b-a>.001:
            roots=intersections(cut,1,(a+b)/2)
            if len(roots)!=4 or roots[1]>lo[0]+.05 or roots[2]<hi[0]-.05:
                raise ValueError(f"Shared cavity has an internal wall or constriction at Z{(a+b)/2:.3f}")
    w,d=hi[0]-lo[0],hi[1]-lo[1]
    s.hdim(v.pt(lo[0],z-2),v.pt(hi[0],z-2),v.pt(0,z+4)[1],f"贯通净宽 {num(w)}")
    s.call(v.pt(lo[0]-p["wall_thickness"]/2,z/2),(829,425),1018,
           f"自由直壁 {num(p['wall_thickness'])}",BODY)
    s.text(1100,255,f"内净宽 {num(w)} × 前后深 {num(d)}",19,BODY,weight=700)
    s.text(1100,287,"尺寸取直壁之间，不含圆角。",15,MUTED)
    s.text(1100,320,f"四面直壁与筒壁同为 {num(p['wall_thickness'])}。",16)
    s.text(1100,351,f"槽底 Z{num(floor_z)}；直边槽缘 Z{num(rim_z)}。",16)
    gw,gt,gl=p["usb_go"]
    s.text(1100,382,"开关、接头与余线按实物摆放。",16)
    compact=p["compact"]
    saving=100*compact["saved_vs_compact_mm3"]/compact["previous_compact_body_volume_mm3"]
    s.text(1100,413,f"底壳网格体积 {compact['body_volume_mm3']/1000:.2f} cm³，",16,BODY)
    s.text(1100,437,f"较上一紧凑版少 {saving:.2f}%。",16,BODY)
    s.text(1100,473,"未称重或取得按重报价；强度未经实测。",15,MUTED)
    usb,wire=p["under_usb"],p["under_wire"]
    witness=p["underside"]
    face_y=witness["section_y"]
    if not max(usb[1],wire[1])<face_y<min(usb[2],wire[2]):
        raise ValueError("No common service section through both underside recesses")
    s.panel(728,535,682,296,"03 / 桥底藏线和减料，顶面不开槽",
            f"Y={face_y:+.2f}，X–Z 横剖。①②虚框：通行量规；橙点：装好后的线心；③：减料腔。")
    face=body.section(1,face_y)
    v=View(s,7.5,1055,754)
    s.begin_clip((738,608,660,153))
    v.mesh(face,"body")
    bore_sizes=[]
    for i,(name,field) in enumerate((("Type-C","usb"),("电池双线","battery"))):
        port=p["ports"][field]
        x=port["center_x"]
        z=p["usb_launch"][2] if field=="usb" else (port["sill"]+port["shoulder"])/2
        width,thick=(gw,gt) if field=="usb" else p["wire_go"]
        zlo,zhi=z-thick/2,z+thick/2
        # A local groove for the working flex joins the bores at mid-height.
        # Dimension the separate bores at the gauge's lower edge, not the combined opening.
        a,b=clear_span(face,x,zlo)
        close(b-a,port["width"])
        probes={zlo,zhi,z,*[zz+e for loop in face for _,zz in loop for e in (-1e-5,1e-5)
                             if zlo<zz+e<zhi]}
        gaps=[]
        for zz in probes:
            left,right=clear_span(face,x,zz)
            gaps.append(min(x-width/2-left,right-x-width/2))
        if min(gaps)<=0:
            raise ValueError(f"{field} plug gauge lacks lateral clearance in the service section")
        bot,top=roof_over(face,x,z)
        close(bot,port["crown"])
        if top <= bot or min(intersections(face,0,x))<bot-.02:
            raise ValueError(f"{field} underside is blocked or lacks a roof at Y{face_y}")
        v.box(x-width/2,z-thick/2,x+width/2,z+thick/2,FIT,"#f7f0fa","5 3")
        s.text(*v.pt(x,z-.6),str(i+1),14,FIT,"middle",700)
        bore_sizes.append((b-a,min(gaps)))
    for path in (p["usb_tail"],p["wire_path"]):
        a,b=next((a,b) for a,b in zip(path,path[1:]) if a[1]<=face_y<b[1])
        t=(face_y-a[1])/(b[1]-a[1])
        wire_x,wire_z=a[0]+t*(b[0]-a[0]),a[2]+t*(b[2]-a[2])
        clear_span(face,wire_x,wire_z)
        px,py=v.pt(wire_x,wire_z)
        s.rect(px-2.5,py-2.5,5,5,SPEC,radius=2.5)
    x=witness["flute_x"]
    depth,top=intersections(face,0,x)
    skin=close(top-depth,witness["lightening_roof"])
    web_bottom,web_top=intersections(face,0,witness["web_x"])
    close(web_bottom,0)
    close(web_top,top)
    s.text(*v.pt(x,depth*.5),"③",17,BODY,"middle",700)
    s.end_clip()
    (uw,ug),(bw,bg)=bore_sizes
    s.text(748,786,f"量规下缘处：① 孔宽 {num(uw)}；② 孔宽 {num(bw)}。全高最小横向单边余量：① {ug:.2f}；② {bg:.2f}。",15)
    s.text(748,813,f"③ 底部抽空深 {depth:.2f}，上方仍有 {skin:.2f} 实顶（X{num(x)}）；尺寸均取此切面。",15,MUTED)
    s.footer(tags(meshes))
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
