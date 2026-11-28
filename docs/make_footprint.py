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
    voice = re.search(r"^speaker_at\s*=\s*\[([-\d.]+)\s*,\s*([-\d.]+)\];", scad, re.M)
    yaw = re.search(r"^horn_yaw\s*=\s*([-\d.]+);", scad, re.M)
    if not voice or not yaw or "voice=speaker_at;" not in scad:
        raise ValueError("Check that the horn socket is directly above the rear speaker")
    x0, y0 = map(float, voice.groups())
    angle = radians(float(yaw[1]))
    def pose(x, y):
        return x0+x*cos(angle)-y*sin(angle), y0+x*sin(angle)+y*cos(angle)
    horn = mesh("horn")
    support = hull((x,y) for tri in mesh("body") if all(abs(p[2]) < 1e-5 for p in tri)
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
    if margin <= 0:
        raise ValueError(f"Horn extends {-margin:.2f} mm outside the actual support polygon")
    def points(poly):
        return " ".join(f"{245+4.4*x:.2f},{238-4.4*y:.2f}" for x,y in poly)
    anchors = json.loads((ROOT.parent/"kicad/checks/case-interface.json").read_text(encoding="utf-8"))["anchors"]
    kx,ky=anchors["SW1"]; ux=(anchors["J6"][0]+anchors["J7"][0])/2; uy=anchors["J6"][1]-2.54
    _,mouth_y=pose(0,-46.1282)
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="930" height="465" viewBox="0 0 930 465" role="img" aria-labelledby="t d">
<title id="t">俯视：整个号筒都在支撑范围内</title><desc id="d">比较实际底座接触点凸包与号筒所有三角形的保守投影。最小内余量 {margin:.2f} mm。</desc>
<rect width="930" height="465" fill="#f3f6f1"/><g font-family="system-ui,Microsoft YaHei,sans-serif" fill="#17382e">
<text x="245" y="34" text-anchor="middle" font-size="17">后 · USB / 电池盖出口</text>
<polygon points="{points(support)}" fill="#cfe7df" stroke="#286354" stroke-width="2.5"/>
<polygon points="{points(outline)}" fill="#f5d795" fill-opacity=".85" stroke="#985c19" stroke-width="2.5"/>
<path d="M60 238H430" stroke="#286354" stroke-dasharray="5 6" fill="none"/>
<rect x="{245+4.4*(x0-15.1):.2f}" y="{238-4.4*(y0+10.1):.2f}" width="132.88" height="88.88" rx="7" fill="#f7fcff" stroke="#42718a" stroke-dasharray="5 3"/>
<circle cx="{245+4.4*x0:.2f}" cy="{238-4.4*y0:.2f}" r="14" fill="none" stroke="#42718a" stroke-width="2"/>
<rect x="{245+4.4*(kx-9.15):.2f}" y="{238-4.4*(ky+9.15):.2f}" width="80.52" height="80.52" rx="8" fill="#f5fbf4" stroke="#42718a" stroke-dasharray="5 3"/>
<circle cx="{245+4.4*ux:.2f}" cy="{238-4.4*uy:.2f}" r="35.2" fill="#f5fbf4" stroke="#42718a" stroke-dasharray="5 3"/>
<g font-size="15" text-anchor="middle" fill="#26465e"><text x="{245+4.4*x0:.2f}" y="{220-4.4*y0:.2f}">后喇叭＋直喉</text>
<text x="{245+4.4*kx:.2f}" y="{243-4.4*ky:.2f}">键帽</text><text x="{245+4.4*ux:.2f}" y="{243-4.4*uy:.2f}">麦克风</text></g>
<path d="M233 238h24m-12-12v24" stroke="#17382e" stroke-width="1.8"/>
<path d="M238 {238-4.4*mouth_y-6:.2f}h14l-7 12z" fill="#0b679a"/>
<circle cx="{245+4.4*cx:.2f}" cy="{238-4.4*cy:.2f}" r="5" fill="#932755"/>
<text x="245" y="448" text-anchor="middle" font-size="17">前 · 花口 / 按键</text>
<text x="480" y="74" font-size="28" font-weight="700">喇叭在后，花口在前</text>
<text x="480" y="132" font-size="20" fill="#286354">绿：底座 STL 的桌面接触凸包</text>
<text x="480" y="171" font-size="20" fill="#985c19">金：完整号筒投影凸包（含花瓣、弯管）</text>
<text x="480" y="220" font-size="24" font-weight="700">名义最小内余量 {margin:.2f} mm</text>
<text x="480" y="247" font-size="17" fill="#0b679a">蓝三角：花口中心，Y {mouth_y:+.2f} mm</text>
<text x="480" y="272" font-size="19">十字：底座圆心　红点：号筒材料形心</text>
<text x="480" y="308" font-size="19">均匀材料假设下，形心离圆心 {hypot(cx,cy):.2f} mm。</text>
<text x="480" y="366" font-size="17">这不是整机重心，也不是抗倾倒测试。</text>
<text x="480" y="400" font-size="17">首件装入电池、键帽和线缆后再试稳。</text></g></svg>'''
    (ROOT / "renders" / "footprint.svg").write_text(svg, encoding="utf-8")
    return margin, hypot(cx, cy)


if __name__ == "__main__":
    print("Support margin %.2f mm; uniform horn centroid offset %.2f mm" % footprint())
