"""Compare the mounted horn with the actual tabletop support polygon of the body."""
from math import cos, hypot, radians, sin
from pathlib import Path
import json
import re
import struct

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
    support = hull((x,y) for tri in mesh("body") if all(abs(p[2]) < 1e-5 for p in tri)
                   for x,y,_ in tri)
    outline = hull(pose(x,y) for tri in horn for x,y,_ in tri)
    radius=float(re.search(r"^body_r\s*=\s*([\d.]+);",scad,re.M)[1])
    cylinder_gap = radius-max(hypot(x,y) for x,y in outline)
    margin = min(((b[0]-a[0])*(y-a[1])-(b[1]-a[1])*(x-a[0]))/hypot(b[0]-a[0],b[1]-a[1])
                 for a,b in zip(support,support[1:]+support[:1]) for x,y in outline)
    volume = mx = my = 0.
    for (x,y,z),(u,v,w),(i,j,k) in horn:
        vol6 = x*(v*k-w*j) + y*(w*i-u*k) + z*(u*j-v*i)
        volume += vol6
        mx += vol6*(x+u+i)/4
        my += vol6*(y+v+j)/4
    cx, cy = pose(mx/volume, my/volume)
    if cylinder_gap < -.7 or margin < -3.2:
        raise ValueError(f"Horn exceeds the small overhang allowance: circle {cylinder_gap:+.2f}, table {margin:+.2f} mm")
    status = f"超出桌面支撑线 {-margin:.2f} mm" if margin<0 else f"最小内余量 {margin:.2f} mm"
    def points(poly):
        return " ".join(f"{245+4.4*x:.2f},{238-4.4*y:.2f}" for x,y in poly)
    anchors = json.loads((ROOT.parent/"kicad/checks/case-interface.json").read_text(encoding="utf-8"))["anchors"]
    kx,ky=anchors["SW1"]; ux=(anchors["J6"][0]+anchors["J7"][0])/2; uy=anchors["J6"][1]-2.54
    mouth_x,mouth_y=pose(0,-43.95573*float(horn_scale[1]))
    cylinder_status = f"外圆外伸 {-cylinder_gap:.2f}" if cylinder_gap<0 else f"外圆内余量 {cylinder_gap:.2f}"
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="930" height="465" viewBox="0 0 930 465" role="img" aria-labelledby="t d">
<title id="t">俯视：号筒投影与桌面支撑</title><desc id="d">比较实际底座接触点凸包与号筒所有三角形的保守投影。{status}。</desc>
<rect width="930" height="465" fill="#f3f6f1"/><g font-family="system-ui,Microsoft YaHei,sans-serif" fill="#17382e">
<text x="245" y="34" text-anchor="middle" font-size="17">后 · USB / 电池盖出口</text>
<polygon points="{points(support)}" fill="#cfe7df" stroke="#286354" stroke-width="2.5"/>
<circle cx="245" cy="238" r="{radius*4.4:.2f}" fill="none" stroke="#52635b" stroke-dasharray="4 5"/>
<polygon points="{points(outline)}" fill="#f5d795" fill-opacity=".85" stroke="#985c19" stroke-width="2.5"/>
<path d="M60 238H430" stroke="#286354" stroke-dasharray="5 6" fill="none"/>
<rect x="{245+4.4*(speaker_x-15.1):.2f}" y="{238-4.4*(speaker_y+10.1):.2f}" width="132.88" height="88.88" rx="7" fill="#f7fcff" stroke="#42718a" stroke-dasharray="5 3"/>
<circle cx="{245+4.4*x0:.2f}" cy="{238-4.4*y0:.2f}" r="14" fill="none" stroke="#42718a" stroke-width="2"/>
<rect x="{245+4.4*(kx-9.15):.2f}" y="{238-4.4*(ky+9.15):.2f}" width="80.52" height="80.52" rx="8" fill="#f5fbf4" stroke="#42718a" stroke-dasharray="5 3"/>
<circle cx="{245+4.4*ux:.2f}" cy="{238-4.4*uy:.2f}" r="35.2" fill="#f5fbf4" stroke="#42718a" stroke-dasharray="5 3"/>
<g font-size="15" text-anchor="middle" fill="#26465e"><text x="{245+4.4*speaker_x:.2f}" y="{220-4.4*speaker_y:.2f}">后喇叭＋短喉</text>
<text x="{245+4.4*kx:.2f}" y="{243-4.4*ky:.2f}">键帽</text><text x="{245+4.4*ux:.2f}" y="{243-4.4*uy:.2f}">麦克风</text></g>
<path d="M233 238h24m-12-12v24" stroke="#17382e" stroke-width="1.8"/>
<path d="M{238+4.4*mouth_x:.2f} {238-4.4*mouth_y-6:.2f}h14l-7 12z" fill="#0b679a"/>
<circle cx="{245+4.4*cx:.2f}" cy="{238-4.4*cy:.2f}" r="5" fill="#932755"/>
<text x="245" y="448" text-anchor="middle" font-size="17">前 · 花口 / 按键</text>
<text x="480" y="74" font-size="28" font-weight="700">喇叭在后，花口在前</text>
<text x="480" y="132" font-size="20" fill="#286354">绿：桌面接触凸包　虚线：Ø{2*radius:.1f} 上盖</text>
<text x="480" y="171" font-size="20" fill="#985c19">金：完整号筒投影凸包（含花瓣、弯管）</text>
<text x="480" y="220" font-size="24" font-weight="700">{status}</text>
<text x="480" y="247" font-size="17" fill="#0b679a">上盖{cylinder_status} mm；花口中心 Y {mouth_y:+.2f} mm</text>
<text x="480" y="272" font-size="19">十字：底座圆心　红点：号筒材料形心</text>
<text x="480" y="308" font-size="19">均匀材料假设下，形心离圆心 {hypot(cx,cy):.2f} mm。</text>
<text x="480" y="366" font-size="17">这不是整机重心，也不是抗倾倒测试。</text>
<text x="480" y="400" font-size="17">首件装入电池、键帽和线缆后再试稳。</text></g></svg>'''
    (ROOT / "renders" / "footprint.svg").write_text(svg, encoding="utf-8")
    return margin, hypot(cx, cy)


if __name__ == "__main__":
    print("Support margin %.2f mm; uniform horn centroid offset %.2f mm" % footprint())
