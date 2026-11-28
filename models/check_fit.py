"""Verify exported millimetre geometry, including the air path and printed fits."""
from collections import Counter
from math import cos, sin, radians, pi
from pathlib import Path
import struct
from zipfile import ZipFile
from xml.etree import ElementTree as ET

root=Path(__file__).resolve().parent


def load(name):
    data=(root/f"{name}.stl").read_bytes()
    triangles=[(r[3:6],r[6:9],r[9:12]) for r in struct.iter_unpack("<12fH",data[84:])]
    assert len(triangles)==struct.unpack_from("<I",data,80)[0]
    with ZipFile(root/f"{name}.3mf") as f:
        model=ET.fromstring(f.read("3D/3dmodel.model"))
        assert model.get("unit","millimeter")=="millimeter" and not f.testzip()
        assert len(model.findall(".//{*}triangle"))==len(triangles)
    edges=Counter(tuple(sorted(edge)) for a,b,c in triangles for edge in ((a,b),(b,c),(c,a)))
    assert set(edges.values())=={2},f"{name} is not watertight"
    return triangles


def minus(a,b):
    return tuple(x-y for x,y in zip(a,b))


def cross(a,b):
    return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])


def dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def hits(mesh,p,q):
    """Finite segment/triangle crossings, merging coincident triangle edges."""
    direction=minus(q,p)
    bounds=[(min(a,b),max(a,b)) for a,b in zip(p,q)]
    out=set()
    for tri in mesh:
        if any(all(v[i]<lo for v in tri) or all(v[i]>hi for v in tri)
               for i,(lo,hi) in enumerate(bounds)): continue
        a,b,c=tri; e=minus(b,a); f=minus(c,a); h=cross(direction,f); det=dot(e,h)
        if abs(det)<1e-8: continue
        s=minus(p,a); u=dot(s,h)/det; v=dot(direction,cross(s,e))/det
        t=dot(f,cross(s,e))/det
        if u>=-1e-7 and v>=-1e-7 and u+v<=1.0000001 and 0<=t<=1:
            out.add(round(t,6))
    return sorted(out)


body,lid,horn=map(load,("body","lid","horn"))
# On the exported lid the underside of the panel is Z=3.2. The loudspeaker
# pocket is 31.6 x 21.6; a point just beyond each respective wall must hit it.
for dx,dy in [(15.65,0),(-15.65,0),(0,10.65),(0,-10.65)]:
    assert not hits(lid,(10+dx,12+dy,1),(10+dx,12+dy,14))
for dx,dy in [(15.95,0),(-15.95,0),(0,10.95),(0,-10.95)]:
    assert hits(lid,(10+dx,12+dy,1),(10+dx,12+dy,14))
# A central 12 mm clear aperture through the front, plenum and socket.
for dx,dy in [(0,0),(6,0),(-6,0),(0,6),(0,-6)]:
    assert not hits(lid,(10+dx,12+dy,0),(10+dx,12+dy,26))
# Track the curved air column (and four off-axis paths) from below the
# spigot to beyond the bell. A membrane, cap, or blocked bend fails here.
for x,radial in [(0,0),(4,0),(-4,0),(0,4),(0,-4)]:
    path=[(x,radial,-1)]
    for i in range(18):
        a=radians(68*i/17)
        path.append((x,-37*(1-cos(a))+radial*cos(a),3+37*sin(a)+radial*sin(a)))
    path.append((x,path[-1][1]-22*sin(a),path[-1][2]+22*cos(a)))
    assert not any(hits(horn,p,q) for p,q in zip(path,path[1:]))
assert abs(max(p[0] for t in horn for p in t)-44)<.02
# 8 x 5 battery feed-through, measured at the middle of the deck.
for x,y in [(-18.5,31.5),(-15.5,31.5),(-21.5,31.5),(-18.5,33.4)]:
    assert not hits(body,(x,y,18),(x,y,23))
assert hits(body,(-18.5,34.4,18),(-18.5,34.4,23))
# Lid return inside wall; sample at a tab, away from shell screw bosses.
body_r=((62.5**2+47**2)**.5)/2+3.4
def radial_ray(mesh,z):
    a=pi/30
    return [t*50 for t in hits(mesh,(0,0,z),(50*cos(a),50*sin(a),z))]
wall_inner=radial_ray(body,46.8)[-2]
tab_outer=radial_ray(lid,2.7)[-1]
assert abs(wall_inner-tab_outer-.5)<.05
print("Closed STL/3MF meshes; speaker, throat, swept duct, lid register and wire opening pass.")
