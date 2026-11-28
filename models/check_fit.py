"""Verify exported millimetre geometry, including the air path and printed fits."""
from collections import Counter
from math import cos, sin, radians, pi, sqrt, hypot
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

def clear_box(mesh,lo,hi,label):
    """Test the complete swept box against triangles, not just corner rays."""
    center=tuple((a+b)/2 for a,b in zip(lo,hi));half=tuple(b-a for a,b in zip(lo,center))
    for tri in mesh:
        if any(max(c)<l or min(c)>h for c,l,h in zip(zip(*tri),lo,hi)):continue
        pts=[minus(v,center) for v in tri]
        edges=[minus(pts[i],pts[i-1]) for i in range(3)]
        axes=[cross(edges[0],edges[1])]
        for x,y,z in edges:axes.extend(((0,z,-y),(-z,0,x),(y,-x,0)))
        for axis in axes:
            extent=sum(abs(a)*h for a,h in zip(axis,half))
            values=[dot(p,axis) for p in pts]
            if min(values)>extent+1e-8 or max(values)<-extent-1e-8: break
        else: raise AssertionError((label,tri))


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
# pocket is 31.6 x 21.6 at the upper locating walls; the lower end also
# admits the amplifier connector and intentionally has a larger opening.
for dx,dy in [(15.65,0),(-15.65,0),(0,10.65),(0,-10.65)]:
    assert not hits(lid,(10+dx,12+dy,0),(10+dx,12+dy,31.9))
for dx,dy in [(1,0),(-1,0),(0,1),(0,-1)]:
    roots=hits(lid,(10,12,29),(10+30*dx,12+30*dy,29))
    assert roots and abs(roots[0]*30-(15.8 if dx else 10.8))<.04
# A central 12 mm clear aperture through the front, plenum and socket.
for dx,dy in [(0,0),(6,0),(-6,0),(0,6),(0,-6)]:
    assert not hits(lid,(10+dx,12+dy,0),(10+dx,12+dy,50))
def check_horn(mesh):
    vertices={v for tri in mesh for v in tri}
    x,_,z=zip(*vertices)
    assert 81<max(x)-min(x)<84 and 92<max(z)-min(z)<96 and min(z)==0
    for z in (.05,2.95):
        bores=[t*12 for t in hits(mesh,(0,0,z),(12,0,z))]
        assert len(bores)==2 and abs(bores[0]-7.25)<.01 and abs(bores[1]-8.8)<.01
    assert all(min(p[2] for p in t)>=3 or max(p[0]**2+p[1]**2 for p in t)<8.801**2
               for t in mesh), "Only the spigot may enter the socket"

    # Inspect the outline in the physical mouth plane, with no aspect correction.
    # Sides of a regular six-petal flower fall between tips, so comparing its
    # bounding-box width and height is not a test of rotational symmetry.
    up_y,up_z=1/26**.5,5/26**.5
    outline=[(x,up_y*(y+42)+up_z*(z-49.2)) for x,y,z in vertices
             if abs(-up_z*(y+42)+up_y*(z-49.2))<4]
    extents=[]
    for angle in range(0,360,30):
        c,s=cos(radians(angle)),sin(radians(angle))
        extents.append(max(x*c+y*s for x,y in outline if abs(y*c-x*s)<1.5))
    tips=extents[1::2]
    assert min(tips)>45 and max(tips)-min(tips)<.15, "Petal tips must be equally long"
    for i in range(1,12,2):
        assert all(8<extents[i]-extents[j%12]<9 for j in (i-1,i+1)), "Six distinct valleys"

    # Intersect the actual inner and outer skins 5 and 10 mm along the duct
    # from the end of the spigot. Test diameters, not the generating radius.
    for y,z,b,min_bore,min_od in [(-.585,7.957,12.01,19.9,23.7),(-1.929,12.770,18.75,25,28.3)]:
        p=(0,y,z)
        for angle in range(0,180,30):
            s=sin(radians(angle))
            u=(cos(radians(angle)),s*cos(radians(b)),s*sin(radians(b)))
            rays=[hits(mesh,p,tuple(k+40*sign*d for k,d in zip(p,u))) for sign in (-1,1)]
            assert all(len(ray)==2 for ray in rays), "Each ray must cross both skins"
            bore,od=[40*(a+b) for a,b in zip(*rays)]
            assert bore>min_bore and od>min_od, "The bloom must open immediately above the spigot"

    # Independent waypoints (Y, Z, tilt, free radius), not the generating spline.
    # Follow the throat centre and six expanding air paths through and past the lip.
    stations=[(0,-1,0,6),(0,3,0,6),(-.6,8,12,8),(-1.9,12.8,19,10),
              (-5.9,21.9,28,12),(-11.1,30.5,35,12),(-17.4,38.2,44,12),
              (-25.1,44.5,58,14),(-34.4,48,80,20),(-42,49.2,79,28),(-58,52.4,79,28)]
    for petal in range(-1,6):
        a=radians(30+60*petal)
        path=[(r*cos(a),y+r*sin(a)*cos(radians(b)),z+r*sin(a)*sin(radians(b)))
              for y,z,b,free in stations for r in [free if petal>=0 else 0]]
        assert not any(hits(mesh,p,q) for p,q in zip(path,path[1:])), "Obstructed horn"

    # Shell coordinates: unrotated PCB, +5.5 mm rearward. Translate the controls
    # into the horn frame at the voice socket XY; Z remains socket-relative.
    def projected_distance2(tri,cx,cy):
        x,y,_=zip(*tri)
        cx-=10
        cy-=12
        return max(min(x)-cx,cx-max(x),0)**2+max(min(y)-cy,cy-max(y),0)**2
    assert all(projected_distance2(t,-19.5,-6.5)>14**2 for t in mesh), "Finger access"
    assert all(projected_distance2(t,-13.4,16.8)>6**2 for t in mesh), "Boot pin access"
    assert all(min(p[2] for p in t)>14 or projected_distance2(t,21.5,-8.5)>4**2
               for t in mesh), "Keep 14 mm above the mounting plane over the microphone"

check_horn(horn)
# Tangential 8 mm x radial 4 mm wire slot left of the offset carrier.
for x,y in [(-37.7,5),(-37.7,2),(-37.7,8),(-36.1,5)]:
    assert not hits(body,(x,y,18),(x,y,23))
assert hits(body,(-35.3,5,18),(-35.3,5,23))
offset=(0,5.5)
face=5.5+sqrt(34**2-4.6**2)
def board_xy(x,y,z):
    return x,y+offset[1],z
def port_xyz(x,r,z):
    return x,r,z
assert not hits(lid,board_xy(-13.4,11.3,0),board_xy(-13.4,11.3,15))
clear_box(lid,board_xy(-19.5-9,-12-9,0),board_xy(-19.5+9,-12+9,16),"full keycap stroke")
# Full-size pressed keycap must clear the actual exported lid opening on all sides.
for x in (-9,0,9):
    for y in (-9,0,9):
        assert not hits(lid,board_xy(-19.5+x,-12+y,0),board_xy(-19.5+x,-12+y,16))
# Check the gap on all four straight sides (opening 20.4, keycap 18).
for x,y in ((10.4,0),(-10.4,0),(0,10.4),(0,-10.4)):
    assert hits(lid,board_xy(-19.5+x,-12+y,1),board_xy(-19.5+x,-12+y,8))
# Lid return inside wall; sample at a tab, away from shell screw bosses.
body_r=((62.5**2+47**2)**.5)/2+3.4
def radial_ray(mesh,z):
    a=radians(43)
    return [t*50 for t in hits(mesh,(0,0,z),(50*cos(a),50*sin(a),z))]
wall_inner=radial_ray(body,46.8)[-2]
tab_outer=radial_ray(lid,2.7)[-1]
assert abs(wall_inner-tab_outer-.5)<.05
# Sweep the rectangular corners of a 13 x 7 mm straight Type-C overmould up
# to the carrier J8 lip. The higher native C3 port must NOT be accessible.
for x in (-6.5,0,6.5):
    for z in (32.55-3.5,32.55,32.55+3.5):
        assert not hits(body,port_xyz(x,55,z),port_xyz(x,face,z))
        assert not hits(lid,port_xyz(x,55,z-47.6+3.2),port_xyz(x,face,z-47.6+3.2))
clear_box(body,(-6.5,face,29.05),(6.5,55,36.05),"fully mated Type-C overmould")
assert hits(body,board_xy(-7.38,55,41.9),board_xy(-7.38,20,41.9))
# Along the flat rim next to the mouth: measure instead of assuming wall standoff.
p,q=port_xyz(0,face,32.55+5.25),port_xyz(0,face+5,32.55+5.25)
lip=hits(body,p,q)
assert len(lip)==2 and abs(lip[0]*5-.5)<.05 and abs(lip[1]*5-1.8)<.05,lip
# Test the offset disc's vertical insertion path around the closest bosses
# and rear wall; check solid wall beyond the gap to rule out empty-space proxies.
for a in (-72,2,190):
    dx=(body_r-3.85)*cos(radians(a))-offset[0]
    dy=(body_r-3.85)*sin(radians(a))-offset[1]
    dist=hypot(dx,dy)
    for z in (30,40):
        p=(offset[0]+34*dx/dist,offset[1]+34*dy/dist,z)
        q=(offset[0]+(dist+1)*dx/dist,offset[1]+(dist+1)*dy/dist,z)
        crossings=hits(body,p,q)
        assert crossings and crossings[0]*(dist+1-34)>.55
for x,y in [(-16,-24),(5.2,21.85),(4,-25)]:
    assert not hits(body,board_xy(x,y,28),board_xy(x,y,47))
    assert hits(body,board_xy(x+3,y,28),board_xy(x+3,y,47))
# Sweep the entire 47 x 62.5 x 16.5 pack/cover rearward, with allowances
# for the seller's +1 mm size tolerance, tape, and sliding clearance.
clear_box(body,(-24.5,-32.25,.8),(24.5,98,19.1),"rear battery slide")
for x,y in [(0,-1),(-1,0),(1,0)]:
    span=hits(body,(0,0,2),(50*x,50*y,2))
    assert len(span)==2 and span[1]*50<40 and (span[1]-span[0])*50>1.8
# Lid is exported +3.2 above its underside. Convert component stack heights,
# measured from the carrier top, into this print's coordinates (never from deck).
def lid_height(h):return h+30.9-47.6+3.2
def clear_stack(label,cx,cy,dx,dy,height,margin):
    clear_box(lid,(cx-dx,cy-dy,-1),(cx+dx,cy+dy,lid_height(height+margin)),label)
clear_stack("C3+native plug", -7.38,16.5,9.2,13.4,20,1.15)
clear_stack("amp+terminals+wire",13.62,13,11.25,10.75,8.7+15+10,1.4)
clear_stack("mic+socket",21.5,-8.5,5.6,5.6,8.7+7.5,1.5)
for i in range(16):
    x=-8+i
    dy=sqrt(8**2-min(abs(x),abs(x+1))**2)
    clear_stack("mic Ø16 allowance",21.5+x+.5,-8.5,.5,dy,8.7+7.5,1.5)
clear_stack("battery clamp",-22.54,18.8,5.08,4.9,13.8,1.5)
clear_stack("C1 electrolytic",28.55,3.5,3.15,3.15,11.2,1.5)
clear_stack("TF+socket",-.45,-10.85,9.25,9.25,13,1.2)
# Lowest face of the speaker behind the shoulder, not merely the plastic roof.
seat_hits=hits(lid,(-4.5,12,0),(-4.5,12,60))
assert seat_hits
speaker_back=seat_hits[0]*60-3.2+47.6-10.5
assert speaker_back-(30.9+8.7+15+10)>=1.45
# Establish the highest surface anywhere around the entire key window including
# the adjacent tall C3 hood, not just the flat side. A conservative triangle
# AABB filter includes corner facets which might straddle the surround.
cap=load("keycap")
verts={v for t in cap for v in t}
assert abs(max(v[2] for v in verts)-18)<.01 and min(v[2] for v in verts)==0
for x,y in [(0,0),(2,0),(-2,0),(0,2),(0,-2)]:
    roots=hits(cap,(x,y,19),(x,y,10))
    assert roots and abs(19-9*roots[0]-15)<.02, "Stem seat depth"
assert hits(cap,(1.1,1.1,19),(1.1,1.1,17.5)), "Socket must be keyed, not round"
key_xy=board_xy(-19.5,-12,0)[:2]
lip_z=max(max(p[2] for p in tri) for tri in lid
          if all(min(p[i] for p in tri)<=v+10.7 and max(p[i] for p in tri)>=v-10.7
                 for i,v in enumerate(key_xy)))
rim_above_pcb=lip_z-3.2+47.6-30.9
min_released=14.8+17.9-3.1
assert abs(rim_above_pcb-24.1)<.05
assert min_released-rim_above_pcb>=5.4 and min_released-4.3-rim_above_pcb>=1.1
print(f"Keycap above local cover: >= {min_released-rim_above_pcb:.1f} mm released, "
      f"{min_released-4.3-rim_above_pcb:.1f} mm bottomed.")
print("Closed meshes; component stack heights, speaker, duct, cap sweep, PCB drop-in and rear service paths pass.")
