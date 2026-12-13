"""Compare the mounted horn with the actual tabletop support polygon of the body."""
from math import cos, hypot, radians, sin
from pathlib import Path
import json
import re
import struct
from make_sections import Mesh, rear_pocket

ROOT = Path(__file__).resolve().parents[1] / "models"


def mesh(part):
    data = (ROOT / f"{part}.stl").read_bytes()
    if len(data) != 84 + 50 * struct.unpack_from("<I", data, 80)[0]:
        raise ValueError(f"{part}: expected a complete binary STL")
    return [(v[3:6], v[6:9], v[9:12]) for v in struct.iter_unpack("<12fH", data[84:])]


def hull(points):
    xy = sorted(set(points))
    def chain(pts):
        half = []
        for p in pts:
            while len(half) >= 2:
                a, b = half[-2:]
                if (b[0]-a[0])*(p[1]-a[1]) > (b[1]-a[1])*(p[0]-a[0]):
                    break
                half.pop()
            half.append(p)
        return half[:-1]
    return chain(xy) + chain(reversed(xy))


def footprint():
    scad = (ROOT / "flower.scad").read_text(encoding="utf-8")
    def coords(name):
        pair = re.search(rf"^{name}\s*=\s*\[([-\d.]+)\s*,\s*([-\d.]+)\];", scad, re.M)
        if not pair:
            raise ValueError(f"{name} must identify the assembly coordinates")
        return tuple(map(float,pair.groups()))
    speaker_x,speaker_y=coords("speaker_at")
    x0,y0=coords("voice")
    yaw = re.search(r"^horn_yaw\s*=\s*([-\d.]+);", scad, re.M)
    horn_scale = re.search(r"^horn_scale\s*=\s*([\d.]+);", scad, re.M)
    if not yaw or not horn_scale:
        raise ValueError("Missing horn yaw or scale")
    angle = radians(float(yaw[1]))
    def pose(x, y):
        return x0+x*cos(angle)-y*sin(angle), y0+x*sin(angle)+y*cos(angle)
    horn = mesh("horn")
    body = Mesh("body",(0,0,0))
    support = hull((x,y) for tri in body.tris if all(abs(p[2]) < 1e-5 for p in tri)
                   for x,y,_ in tri)
    outline = hull(pose(x,y) for tri in horn for x,y,_ in tri)
    margin = min(((b[0]-a[0])*(y-a[1])-(b[1]-a[1])*(x-a[0]))/hypot(b[0]-a[0],b[1]-a[1])
                 for a,b in zip(support,support[1:]+support[:1]) for x,y in outline)
    volume = mx = my = 0.
    for (x,y,z),(u,v,w),(i,j,k) in horn:
        vol6 = x*(v*k-w*j) + y*(w*i-u*k) + z*(u*j-v*i)
        volume += vol6
        mx += vol6*(x+u+i)/4
        my += vol6*(y+v+j)/4
    cx, cy = pose(mx/volume, my/volume)
    if margin < -3.2:
        raise ValueError(f"Horn exceeds the tabletop overhang allowance: {margin:+.2f} mm")
    status = f"超出桌面支撑线 {-margin:.2f} mm" if margin<0 else f"最小内余量 {margin:.2f} mm"
    pocket = rear_pocket()
    lo,hi = pocket["shared_cavity"]
    pocket_loops = body.section(2,(lo[2]+hi[2])/2)
    scale,ox,oy = 3.45,245,297
    def pos(x,y):
        return f"{ox+scale*x:.2f},{oy-scale*y:.2f}"
    def points(poly):
        return " ".join(pos(x,y) for x,y in poly)
    pocket_path = "".join("M"+"L".join(pos(*xy) for xy in loop)+"Z" for loop in pocket_loops)
    lid = mesh("lid")
    lid_outline = hull((x,y) for tri in lid for x,y,_ in tri)
    body_y = [v[1] for tri in body.tris for v in tri]
    all_y = body_y + [y for _,y in lid_outline] + [y for _,y in outline]
    depth = max(all_y)-min(all_y)
    # Measured outermost Y of the previous outboard hopper, not the pack centre.
    previous_back = 67.4
    body_cm3 = sum((x*(v*k-w*j) + y*(w*i-u*k) + z*(u*j-v*i))/6000
                   for (x,y,z),(u,v,w),(i,j,k) in body.tris)
    pocket_front = min(y for loop in pocket_loops for _,y in loop)
    def rect(cx,cy,w,d,r,fill,stroke):
        return (f'<rect x="{ox+scale*(cx-w/2):.2f}" y="{oy-scale*(cy+d/2):.2f}" '
                f'width="{scale*w:.2f}" height="{scale*d:.2f}" rx="{r}" fill="{fill}" '
                f'stroke="{stroke}" stroke-dasharray="4 3"/>')
    anchors = json.loads((ROOT.parent/"kicad/checks/case-interface.json").read_text(encoding="utf-8"))["anchors"]
    kx,ky=anchors["SW1"]; ux=(anchors["J6"][0]+anchors["J7"][0])/2; uy=anchors["J6"][1]-2.54
    mouth_x,mouth_y=pose(0,-43.95573*float(horn_scale[1]))
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="930" height="465" viewBox="0 0 930 465" role="img" aria-labelledby="t d">
<title id="t">俯视：后槽、号筒与桌面支撑</title><desc id="d">绿线为底壳实际桌面接触点凸包；深绿是后槽的实体水平剖切。电池盒竖放，从图面向外提起。{status}。</desc>
<rect width="930" height="465" fill="#f3f6f1"/><g font-family="system-ui,Microsoft YaHei,sans-serif" fill="#17382e">
<text x="245" y="34" text-anchor="middle" font-size="17">后 · 竖插槽斗 / 取盒方向朝向读者</text>
<polygon points="{points(support)}" fill="#cfe7df" stroke="#286354" stroke-width="2.5"/>
<path d="{pocket_path}" fill="#35736b" stroke="#194d47" fill-rule="evenodd"/>
{rect(*pocket["center"],*pocket["pack_gauge"][:2],3,"#fff4e3","#995714")}
<text x="{ox+scale*pocket["center"][0]:.2f}" y="{oy-scale*pocket["center"][1]+5:.2f}" font-size="15" text-anchor="middle">电池盒</text>
<text x="{ox+scale*(pocket["parked_usb"][0][0]+pocket["parked_usb"][1][0])/2:.2f}" y="{oy-scale*pocket["center"][1]+5:.2f}" font-size="12" text-anchor="middle">线头示例</text>
<polygon points="{points(lid_outline)}" fill="none" stroke="#52635b" stroke-dasharray="4 5"/>
<path d="M{ox-132:.1f} {oy-scale*previous_back:.1f}h264" fill="none" stroke="#875264" stroke-dasharray="7 4"/>
<polygon points="{points(outline)}" fill="#f5d795" fill-opacity=".85" stroke="#985c19" stroke-width="2.5"/>
<path d="M65 {oy}H425" stroke="#286354" stroke-dasharray="5 6" fill="none"/>
{rect(speaker_x,speaker_y,30.2,20.2,7,"#f7fcff","#42718a")}
<circle cx="{ox+scale*x0:.2f}" cy="{oy-scale*y0:.2f}" r="{3.2*scale:.2f}" fill="none" stroke="#42718a" stroke-width="2"/>
{rect(kx,ky,18.3,18.3,6,"#f5fbf4","#42718a")}
<circle cx="{ox+scale*ux:.2f}" cy="{oy-scale*uy:.2f}" r="{8*scale:.2f}" fill="#f5fbf4" stroke="#42718a" stroke-dasharray="5 3"/>
<g font-size="14" text-anchor="middle" fill="#26465e"><text x="{ox+scale*speaker_x:.2f}" y="{oy-scale*speaker_y-9:.2f}">喇叭＋短喉</text>
<text x="{ox+scale*kx:.2f}" y="{oy-scale*ky+5:.2f}">键帽</text><text x="{ox+scale*ux:.2f}" y="{oy-scale*uy+5:.2f}">麦克风</text></g>
<path d="M{ox-12} {oy}h24m-12-12v24" stroke="#17382e" stroke-width="1.8"/>
<path d="M{ox+scale*mouth_x-7:.2f} {oy-scale*mouth_y-6:.2f}h14l-7 12z" fill="#0b679a"/>
<circle cx="{ox+scale*cx:.2f}" cy="{oy-scale*cy:.2f}" r="5" fill="#932755"/>
<text x="245" y="455" text-anchor="middle" font-size="17">前 · 花口 / 按键</text>
<text x="480" y="70" font-size="26" font-weight="700">喇叭局部抬升 · 花口投影不变</text>
<text x="480" y="116" font-size="22">整机前后深：107.40 → {depth:.2f} mm</text>
<text x="480" y="151" font-size="17" fill="#875264">紫虚线：前版后缘；现后缘前移 {previous_back-max(body_y):.2f} mm</text>
<text x="480" y="188" font-size="17" fill="#286354">绿：桌面接触凸包和槽斗截面；灰虚线：上盖投影</text>
<text x="480" y="222" font-size="17" fill="#985c19">金：完整花筒投影（含根部叶片）</text>
<text x="480" y="259" font-size="17">槽壁截面与花筒投影的前后间隔 {pocket_front-max(y for _,y in outline):.2f} mm</text>
<text x="480" y="304" font-size="17">花筒相对支撑边界：{status}</text>
<text x="480" y="337" font-size="16">红点为花筒自身形心，距主筒轴 {hypot(cx,cy):.2f} mm。</text>
<text x="480" y="386" font-size="17">这不是整机重心，也不是抗倾倒测试。</text>
<text x="480" y="415" font-size="17">首件装入电池、键帽和线缆后再试稳。</text></g></svg>'''
    (ROOT / "renders" / "footprint.svg").write_text(svg, encoding="utf-8")
    return margin, hypot(cx, cy), depth, body_cm3


if __name__ == "__main__":
    print("Support margin %.2f mm; horn centroid offset %.2f mm; depth %.2f mm; body %.2f cm3" % footprint())
