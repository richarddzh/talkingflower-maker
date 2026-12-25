"""Verify exported millimetre geometry, including the air path and printed fits."""
from collections import Counter, defaultdict
import argparse
from hashlib import sha256
import json
from math import acos, atan2, ceil, cos, sin, tan, radians, pi, sqrt, hypot, fsum, isfinite, floor, dist
from pathlib import Path
import struct
from zipfile import ZipFile
from xml.etree import ElementTree as ET
from sync_carrier import interface

root=Path(__file__).resolve().parent
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--case-only",action="store_true",help="Validate body, lid and board while comparing horn variants")
parser.add_argument("--report",action="store_true",help="Save measured clearance envelopes for the HTML guide")
args=parser.parse_args()
case_only=args.case_only


def check_topology(name, triangles):
    def connected(graph):
        todo = [next(iter(graph))]
        seen = set(todo)
        while todo:
            more = set(graph[todo.pop()]) - seen
            seen.update(more)
            todo.extend(more)
        return len(seen) == len(graph)

    faces, edges = set(), Counter()
    links = defaultdict(lambda: defaultdict(set))
    volume = []
    for a, b, c in triangles:
        face = tuple(sorted((a, b, c)))
        assert face not in faces, f"{name} contains duplicate faces"
        faces.add(face)
        normal = cross(minus(b, a), minus(c, a))
        assert hypot(*normal)>=2e-8, (name,"degenerate or tiny triangle",face)
        volume.append(dot(a, normal) / 6)
        for u, v, w in ((a, b, c), (b, c, a), (c, a, b)):
            edges[u, v] += 1
            links[u][v].add(w)
            links[u][w].add(v)
    assert all(n == edges[b, a] == 1 for (a, b), n in edges.items()), \
        f"{name} has bad edges or inconsistent winding"
    assert all(all(len(q) == 2 for q in ring.values()) and connected(ring) for ring in links.values()), \
        f"{name} has nonmanifold vertices"
    assert connected(links), f"{name} contains disconnected shells"
    assert fsum(volume) > 0, f"{name} does not enclose positive volume"


def check_bearing_seam(name, triangles, z=5):
    """Reject wall edges/vertices that cut across a nonincident bearing face."""
    flats, walls = [], []
    for tri in triangles:
        on_plane = [p for p in tri if p[2] == z]
        if len(on_plane) == 3:
            flats.append(tri)
        elif on_plane and all(p[2] >= z for p in tri):
            walls.append((on_plane[0], on_plane[-1]))

    def side(p, a, b):
        return (b[0]-a[0])*(p[1]-a[1]) - (b[1]-a[1])*(p[0]-a[0])

    for flat in flats:
        bounds = [(min(q), max(q)) for q in list(zip(*flat))[:2]]
        sign = 1 if side(flat[2], flat[0], flat[1]) > 0 else -1
        sides = [(a, b, 1e-8*hypot(b[0]-a[0], b[1]-a[1]))
                 for a, b in zip(flat, flat[1:] + flat[:1])]
        for p, q in walls:
            if p in flat or q in flat or any(max(p[j], q[j]) < l or min(p[j], q[j]) > h
                                            for j, (l, h) in enumerate(bounds)):
                continue
            lo, hi = 0., 1.
            for a, b, tol in sides:
                d, e = sign*side(p, a, b)-tol, sign*side(q, a, b)-tol
                if max(d, e) < 0:
                    break
                if d < 0:
                    lo = max(lo, -d/(e-d))
                if e < 0:
                    hi = min(hi, d/(d-e))
            else:
                assert lo > hi, (name, "bearing seam self-contact", flat, p, q)


def load(name):
    data=(root/f"{name}.stl").read_bytes()
    triangles=[(r[3:6],r[6:9],r[9:12]) for r in struct.iter_unpack("<12fH",data[84:])]
    assert len(triangles)==struct.unpack_from("<I",data,80)[0]
    with ZipFile(root/f"{name}.3mf") as f:
        model=ET.fromstring(f.read("3D/3dmodel.model"))
        assert model.get("unit","millimeter")=="millimeter" and not f.testzip()
        [obj] = model.findall("./{*}resources/{*}object")
        [item] = model.findall("./{*}build/{*}item")
        assert item.get("objectid") == obj.get("id") and item.get("transform") is None
        [mesh] = obj.findall("./{*}mesh")
        points = [tuple(float(v.get(a)) for a in "xyz") for v in mesh.findall("./{*}vertices/{*}vertex")]
        faces = [tuple(int(t.get(a)) for a in ("v1", "v2", "v3"))
                 for t in mesh.findall("./{*}triangles/{*}triangle")]
        assert len(faces) == len(triangles) and len({i for face in faces for i in face}) == len(points)
        assert all(0 <= i < len(points) for face in faces for i in face)
        assert len(set(points)) == len(points) and all(isfinite(x) for v in points for x in v)
    assert all(isfinite(x) for t in triangles for v in t for x in v)
    indexed = [tuple(points[i] for i in face) for face in faces]
    check_topology(f"{name}.stl", triangles)
    check_topology(f"{name}.3mf", indexed)
    def oriented(tri):
        return min(tri, tri[1:] + tri[:1], tri[2:] + tri[:2])
    assert {oriented(t) for t in triangles} == {oriented(t) for t in indexed}, \
        f"{name}.3mf must preserve the exact oriented STL triangles"
    if name == "body":
        check_bearing_seam("body.stl", triangles)
        check_bearing_seam("body.3mf", indexed)
    return triangles


def minus(a,b):
    return tuple(x-y for x,y in zip(a,b))


def cross(a,b):
    return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])


def dot(a,b):
    return sum(x*y for x,y in zip(a,b))

spatial={}
def candidates(mesh,lo,hi):
    bins=spatial.get(id(mesh))
    if bins is None: return mesh
    xs=range(floor(lo[0]/4),floor(hi[0]/4)+1)
    ys=range(floor(lo[1]/4),floor(hi[1]/4)+1)
    if len(xs)*len(ys)>80: return mesh
    return (mesh[i] for i in set().union(*(bins.get((x,y),()) for x in xs for y in ys)))

def clear_box(mesh,lo,hi,label):
    """Test the complete swept box against triangles, not just corner rays."""
    center=tuple((a+b)/2 for a,b in zip(lo,hi));half=tuple(b-a for a,b in zip(lo,center))
    for tri in candidates(mesh,lo,hi):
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
    for tri in candidates(mesh,[b[0] for b in bounds],[b[1] for b in bounds]):
        if any(all(v[i]<lo for v in tri) or all(v[i]>hi for v in tri)
               for i,(lo,hi) in enumerate(bounds)): continue
        a,b,c=tri; e=minus(b,a); f=minus(c,a); h=cross(direction,f); det=dot(e,h)
        if abs(det)<1e-8: continue
        s=minus(p,a); u=dot(s,h)/det; v=dot(direction,cross(s,e))/det
        t=dot(f,cross(s,e))/det
        if u>=-1e-7 and v>=-1e-7 and u+v<=1.0000001 and 0<=t<=1:
            out.add(round(t,6))
    return sorted(out)


def clear_board_insertion(body,outline):
    """Cover the vertical sweep of the real KiCad board with bounding strips."""
    low,high=min(y for x,y in outline),max(y for x,y in outline)
    n=ceil((high-low)/.5)
    for i in range(n):
        a,b=(low+(high-low)*j/n for j in (i,i+1))
        xs=[x for x,y in outline if a<=y<=b]
        for (x,y),(X,Y) in zip(outline,outline[1:]+outline[:1]):
            for cut in (a,b):
                if min(y,Y)<cut<max(y,Y):
                    xs.append(x+(X-x)*(cut-y)/(Y-y))
        clear_box(body,(min(xs)-.15,a-.15,9.81),(max(xs)+.15,b+.15,135),
                  "bare carrier vertical placement with 0.15 mm edge allowance")


def check_lid_fasteners(body,lid):
    """Measure the two side M2.5 × 8 joints and ensure the former front joint is absent."""
    import json
    fields={}
    for line in (root/"carrier-interface.scad").read_text(encoding="utf-8").splitlines():
        name,_,value=line.partition("=")
        if name in ("board_outline","board_sha"):
            fields[name]=json.loads(value.rstrip(";"))
    outline=fields["board_outline"]
    assert fields["board_sha"]==carrier["board_sha256"] and outline==carrier["outline"],"Stale carrier interface"
    floor,head,flange,mouth=0,2.6,5,5.4
    former_front=(-6.7,-29.5)
    assert not hits(lid,(*former_front,lz(1.5)),(*former_front,lz(24.55))), "old front lid post"
    assert hits(body,(*former_front,-.04),(*former_front,2.5)), "old front screw passage"
    for i,(x,y) in enumerate(((35.1,-5.1),(-35.1,-5.1)),2):
        def local_mesh(mesh,dz):
            return [[(vx-x,vy-y,vz+dz) for vx,vy,vz in tri] for tri in mesh
                    if all(min(p[j] for p in tri)<q+7 and max(p[j] for p in tri)>q-7
                           for j,q in enumerate((x,y)))]
        b,l=local_mesh(body,0),local_mesh(lid,rim-lid_print_z)
        def swept_cylinder(mesh,r,lo,hi,label):
            # Narrow circumscribing strips test the entire sweep, not just rays.
            for n in range(32):
                a=r*(n/16-1); d=r*((n+1)/16-1)
                h=sqrt(max(0,r*r-min(abs(a),abs(d))**2))
                clear_box(mesh,(a,-h,lo),(d,h,hi),f"L{i} {label}")
        swept_cylinder(b,3,-2,head-.02,"straight Ø6 driver and pan head")
        swept_cylinder(b,1.35,head+.02,mouth,"M2.5 shank")
        swept_cylinder(l,1.25,head,head+8.02,"entire short screw")
        def levels(mesh,px,py):
            return [60*t-1 for t in hits(mesh,(px,py,-1),(px,py,59))]
        for a in range(0,360,45):
            dx,dy=cos(radians(a)),sin(radians(a))
            planes=levels(b,2.25*dx,2.25*dy)
            assert len(planes)==2 and abs(planes[0]-head)<.01 and abs(planes[1]-flange)<.01,(i,"flange",planes)
            shoulder=levels(l,3.15*dx,3.15*dy)
            assert shoulder and .38<shoulder[0]-planes[1]<.42,(i,"post must not hold rim off",shoulder)
            # The physical nut is Ø4.5 × 5 in a slightly larger glue pocket.
            assert min(5,head+8-shoulder[0])>4.99,(i,"5 mm insert reach")
            planes=levels(l,1.9*dx,1.9*dy)
            assert len(planes)==2 and abs(planes[0]-mouth-5.2)<.01,(i,"insert depth",planes)
            planes=levels(l,1.35*dx,1.35*dy)
            assert len(planes)==2 and abs(planes[0]-mouth-7)<.01 and planes[1]-planes[0]>=1.6
            assert abs(planes[0]-(head+8)-1.8)<.01,(i,"tip reserve",planes)
            for mesh,z,r in ((b,head-.8,3.4),(b,head+1,1.5),(l,mouth+2,2.35),(l,mouth+6,1.4)):
                side=hits(mesh,(0,0,z),(6*dx,6*dy,z))
                assert side and abs(6*side[0]-r)<.01,(i,"bore radius",z,side)
            # On the inner side the divider must be flat; the outer rays can
            # meet the existing curved case wall below the divider.
            if x*dx<-.9*abs(x):
                land=levels(b,3.65*dx,3.65*dy)
                assert land and abs(land[0]-floor)<.01,(i,"no head sleeve below divider",land)
        # Probe both sides on the radial normal where the post and wall are closest.
        d=hypot(x,y); u=(x/d,y/d)
        for z in (mouth+1,9.8,18.7,joint_z-.5):
            out=(7*u[0],7*u[1],z)
            shell=hits(b,(0,0,z),out)
            post=[t for t in hits(l,(0,0,z),out) if shell and t<shell[0]]
            assert post and len(shell)>=2 and 7*(shell[0]-post[-1])>.32,(i,"post / flute",z)
            assert 7*(shell[-1]-shell[0])>=1.6,(i,"wall beside fastener",z)
            if z==mouth+1:
                assert len(post)==2 and 7*(post[1]-post[0])>=1.6,(i,"insert ligament")
        # With the post not touching the deck, the closed rim must meet the
        # cover on the remaining outer strip, right beside each clamp.
        rx,ry=(40.65-d)*u[0],(40.65-d)*u[1]
        for mesh,sign in ((b,1),(l,-1)):
            contact=hits(mesh,(rx,ry,joint_z+sign),(rx,ry,joint_z-sign))
            assert contact and abs(contact[0]-.5)<.01,(i,"rim seat")
        # Bound the entire post section that crosses the PCB during vertical
        # installation, including edges that straddle the top of the carrier.
        post_xy={(px,py) for t in l for px,py,pz in t if pz<=pcb_top}
        for t in l:
            for a,bp in zip(t,t[1:]+t[:1]):
                if (a[2]<pcb_top)!=(bp[2]<pcb_top):
                    k=(pcb_top-a[2])/(bp[2]-a[2])
                    post_xy.add((a[0]+k*(bp[0]-a[0]),a[1]+k*(bp[1]-a[1])))
        # The lower post (including its nut foot) passes the board during insertion.
        sign=1 if x>0 else -1
        edge=max(sign*px for px,py in outline)
        nearest=min(sign*(x+px)-edge for px,py in post_xy)
        assert nearest>=.55,(i,"PCB / descending post",nearest)


body,lid,horn=map(load,("body","lid","horn"))
for mesh in (body,lid,horn):
    bins=defaultdict(list)
    for i,tri in enumerate(mesh):
        x,y,_=zip(*tri)
        for u in range(floor(min(x)/4),floor(max(x)/4)+1):
            for v in range(floor(min(y)/4),floor(max(y)/4)+1):
                bins[u,v].append(i)
    spatial[id(mesh)]=bins
carrier=interface()
anchors=carrier["anchors"]
params={}
for source in ("pocket.scad","speaker-interface.scad"):
    for line in (root/source).read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.startswith("//"):
            field,value=line.split("=",1)
            params[field]=json.loads(value.rstrip(";"))
rim,pcb_top,lid_print_z=28.1,11.4,22.70
joint_z=24.6
skirt_drop=7.6
skirt_wall=1.9
skirt_gap=.30
def lz(z): return z-rim+lid_print_z
def assembled_lid_z(z): return z+rim-lid_print_z
assert abs(min(p[2] for t in lid for p in t))<.01
# Counter-check shop drawing H2030Y07: 30/20/7 +/-0.2. Use worst-case
# 30.2 x 20.2 and 0.5 glue, with its sounding face toward +Z.
sx,sy=0,22
seat_z=39.1
assert sy-10.1>0, "entire speaker must be in the rear semicircle"
for dx,dy in [(15.45,0),(-15.45,0),(0,10.45),(0,-10.45)]:
    assert not hits(lid,(sx+dx,sy+dy,lz(16.5)),(sx+dx,sy+dy,lz(seat_z-.1))),("speaker insertion",dx,dy)
for dx,dy in [(1,0),(-1,0),(0,1),(0,-1)]:
    z=lz(seat_z-1)
    roots=hits(lid,(sx,sy,z),(sx+30*dx,sy+30*dy,z))
    reach=26 if dx==1 else 15.8 if dx else 10.8
    assert roots and abs(roots[0]*30-reach)<.04
for y in (sy-7,sy+7):
    stops=hits(lid,(sx,y,z),(sx+30,y,z))
    assert stops and abs(stops[0]*30-15.8)<.04,("missing frame locator beside lead",y)
voice_x,voice_y,mount_z=2.5,23.5,seat_z+1.95
horn_scale=.86
# The flat deck and the collar root must form an unbroken roof outside the throat.
for deg in range(0,360,5):
    a=radians(deg)
    for r in (11.75,12,12.25,12.5,12.75,13,13.25,13.5):
        x,y=voice_x+r*cos(a),voice_y+r*sin(a)
        # A tiny obliquity avoids running along the new rear chord's vertical skin.
        levels=[10+40*t for t in hits(lid,(x-.0004,y-.0007,lz(10)),(x+.0002,y+.0003,lz(50)))]
        assert any(b-max(a,27.5)>=1.6 for a,b in zip(levels[::2],levels[1::2])), \
            ("insufficient solid roof around horn collar",deg,r,levels)
for j in range(24):
    a=j*2*pi/24
    x,y=voice_x+7*horn_scale*cos(a),voice_y+7*horn_scale*sin(a)
    assert not hits(lid,(x,y,lz(seat_z-1)),(x,y,lz(mount_z+4))),("blocked vertical outlet",x,y)

# Measure the raised sleeve between the flat deck and the glue shoulder.
# The +X ray now reaches the outer wall of the cable pocket.
pod_walls=[]
for z in (34,35.5,37):
    for x,y,dx,dy in ((sx,sy,1,0),(sx,sy,-1,0),(sx,sy,0,1),(sx,sy,0,-1)):
        spans=hits(lid,(x,y,lz(z)),(x+32*dx,y+32*dy,lz(z)))
        assert len(spans)>=2,("open speaker sleeve",x,y,z,spans)
        pod_walls.append(32*(spans[1]-spans[0]))
assert min(pod_walls)>=1.78,("thin sleeve sidewall",min(pod_walls))
# Continuous seating/sealing band around the complete rounded sound window;
# the wire channel stays below this hard-frame bearing, not a bypass duct.
band=[]
for side in (-1,1):
    band += [(sx+side*14.15,sy+t*.5) for t in range(-15,16)]
    band += [(sx+t*.5,sy+side*9.15) for t in range(-25,26)]
    for end in (-1,1):
        band += [(sx+end*(12.5+1.65*cos(radians(a))),sy+side*(7.5+1.65*sin(radians(a))))
                 for a in range(0,91,5)]
for x,y in band:
    levels=[50*t for t in hits(lid,(x,y,lz(0)),(x,y,lz(50)))]
    assert len(levels)>=2 and abs(levels[0]-seat_z)<.005 and levels[1]-levels[0]>=1.6, \
        ("broken seal or thin bearing",x,y,levels)

def check_horn(mesh):
    vertices={v for tri in mesh for v in tri}
    mx,my,mz=voice_x,voice_y,mount_z  # Installed speaker port; mesh is print-local.
    def pose(x,y):
        return mx+x,my+y  # Front-facing, no yaw.
    installed={p:pose(*p[:2]) for p in vertices}
    peak=max(v[2] for v in vertices)+mz
    # A circular cylinder is convex: testing every vertex also contains the
    # interior of every triangle. This is the entire horn, not a rim bounding box.
    radius=max(hypot(*p) for p in installed.values())
    def hull(points):
        points=sorted(set(points))
        def chain(seq):
            h=[]
            for x,y in seq:
                while len(h)>1:
                    (a,b),(c,d)=h[-2:]
                    if (c-a)*(y-b)>(d-b)*(x-a):break
                    h.pop()
                h.append((x,y))
            return h[:-1]
        return chain(points)+chain(reversed(points))
    foot=hull((x,y) for tri in body if all(abs(p[2])<1e-5 for p in tri) for x,y,z in tri)
    outline=hull(installed.values())
    gap=min(((c-a)*(y-b)-(d-b)*(x-a))/hypot(c-a,d-b)
            for (a,b),(c,d) in zip(foot,foot[1:]+foot[:1]) for x,y in outline)
    xs,ys=zip(*installed.values())
    print(f"Horn: installed X[{min(xs):.3f},{max(xs):.3f}], Y[{min(ys):.3f},{max(ys):.3f}], "
          f"Z[{mz+min(v[2] for v in vertices):.3f},{peak:.3f}] mm; R{radius:.3f}; "
          f"tabletop margin {gap:+.3f}, overhang {max(0,-gap):.3f} mm.",flush=True)
    assert min(v[2] for v in vertices)==0 and 85*horn_scale<peak-mz<90*horn_scale
    blockers=[]
    if radius>43.2: blockers.append(f"horn exceeds the 0.7 mm nominal cylinder allowance (radius {radius:.3f} mm)")
    if gap< -3.2: blockers.append(f"horn extends too far past the tapered foot (margin {gap:+.3f} mm)")
    check_flower_profile(tuple(tuple(tuple(v/horn_scale for v in p) for p in t) for t in mesh))
    kx,ky=anchors["SW1"]
    # Check the swept cap and a 1 mm clearance band, not a surrogate hand.
    mounted=[tuple((x+mx,y+my,z+mz) for x,y,z in t) for t in mesh]
    clear_box(mounted,(kx-10.15,ky-10.15,15.5),(kx+10.15,ky+10.15,37.7),"stock cap sweep / horn")
    # Check there is open space above the tray leading in from the front.
    for solid,dz in ((body,0),(lid,lz(0)),(mounted,0)):
        clear_box(solid,(kx-8,ky-28,27.5+dz),(kx+8,ky-1,34.5+dz),"open front approach")
    return blockers


def check_flower_profile(mesh):
    # Remove the common print scale for the shallow six-petal profile gauges.
    vertices={v for t in mesh for v in t}
    # First crossings at these undeformed bore stations also probe the bow roots.
    for z,bore in ((8,7.95),(9,8.33),(10,8.73),(11,9.13),(12,9.53),(13,9.92),(14,10.30),(15,10.66)):
        for side in (-1,1):
            radii=[46*t for t in hits(mesh,(0,-1,z),(46*side,-1,z))]
            assert radii and abs(radii[0]-bore)<.025,("bow intrudes into the bore",side,z,radii)
            if z==13:
                assert radii[-1]>33,("missing enlarged bow leaf",side,z,radii)
    for side in (-1,1):
        crossings=[31*t for t in hits(mesh,(side*25,-1,0),(side*25,-1,31))]
        assert len(crossings)==2 and (crossings[-1]-crossings[0])*horn_scale>=15.5,("bow leaf too shallow",side,crossings)
        tip=max(abs(x) for x,y,z in vertices if x*side>0 and 6<z<28 and -8<y<5)
        assert tip*horn_scale>=32,("bow leaf too short",side,tip)
    for z in (.05,1.50,1.95,2.05,2.95):
        for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):
            bores=[t*12 for t in hits(mesh,(0,0,z),(12*dx,12*dy,z))]
            expected=10.25 if dy==1 and z<2 else 8.8
            assert len(bores)==2 and abs(bores[0]-6.8)<.01 and abs(bores[1]-expected)<.01
            assert (bores[1]-bores[0])*horn_scale>=1.6
    sides=[4*t-2 for t in hits(mesh,(-2,9.5,.75),(2,9.5,.75))]
    ends=[4*t-1 for t in hits(mesh,(0,9.5,-1),(0,9.5,3))]
    assert len(sides)==2 and max(abs(x-y) for x,y in zip(sides,(-1.3,1.3)))<.005
    assert len(ends)==2 and max(abs(x-y) for x,y in zip(ends,(0,2)))<.005
    def in_spigot(p):
        x,y,z=p
        return hypot(x,y)<8.801 or (abs(x)<1.301 and 8.249<y<10.251 and -.001<z<2.001)
    assert all(min(p[2] for p in t)>=3-1e-5 or max(p[1] for p in t)<-36
               or all(in_spigot(p) for p in t) for t in mesh), "Keyed spigot envelope"

    # True arc-length fraction, original local Y/Z and tangent angle.
    stations=[(0,0,3,0),(.025,-.04124,4.71184,2.7525),(.05,-.16396,6.41978,5.46),
              (.1,-.64727,9.80928,10.74),(.15,-1.43522,13.14125,15.84),(.2,-2.51116,16.39175,20.76),
              (.3,-5.45370,22.56921,30.06),(.4,-9.32109,28.21529,38.64),(.5,-13.95670,33.25117,46.50),
              (.6,-19.21068,37.63950,53.64),(.7,-24.94671,41.37734,60.06),(.8,-31.04596,44.48909,65.76),
              (.9,-37.40897,47.01994,70.74),(.95,-40.66365,48.08593,72.96),(.975,-42.30548,48.57273,74.0025),
              (1,-43.95573,49.03022,75)]
    sections=[]
    for t,y,z,b in stations:
        sb,cb=sin(radians(b)),cos(radians(b))
        if not t:z=2.95  # Avoid the coplanar edge at the spigot joint.
        axial={v:(v[2]-z)*cb-(v[1]-y)*sb for v in vertices}
        layer=[tri for tri in mesh if min(axial[v] for v in tri)<=1.85 and max(axial[v] for v in tri)>=-1.85]
        diam=[]
        for i in range(6):
            # The petal tips lead the valleys axially; sample each in its own
            # normal plane so the last reading goes through the rounded bead.
            lead=(-1 if i%2 else 1)*1.1*t*t
            p=(0,y-lead*sb,z+lead*cb)
            a=radians(30*i); u=(cos(a),sin(a)*cb,sin(a)*sb)
            rays=[hits(layer,p,tuple(k+50*sign*d for k,d in zip(p,u))) for sign in (-1,1)]
            assert all(len(ray)>=2 for ray in rays), ("Missing wall",t,i)
            assert min((ray[1]-ray[0])*50*horn_scale for ray in rays)>=1.6,("thin horn section",t,i)
            diam.append(tuple(50*(rays[0][j]+rays[1][j]) for j in (0,1)))
        if .05<=t<=.4:
            # Use unaffected valley axes for the outer duct profile at the leaves.
            diam[0]=(diam[0][0],(diam[2][1]+diam[4][1])/2)
        sections.append(diam)

    for i in range(6):
        for skin in (0,1):
            profile=[d[i][skin] for d in sections]
            rise=profile[-1]-profile[0]; prev_slope=None
            for j in range(1,len(profile)):
                a,t=stations[j-1][0],stations[j][0]
                growth=(profile[j]-profile[0])/rise
                slope=(profile[j]-profile[j-1])/(rise*(t-a))  # relative to mean mm/mm
                assert t-.095<growth<t+.045, ("Early shoulder or delayed opening",t,i,skin)
                assert (.12 if t<=.1 else .55)<slope<1.40, ("Plateau or abrupt flare",t,i,skin)
                assert prev_slope is None or abs(slope-prev_slope)<.6, ("Kink",t,i,skin)
                prev_slope=slope
    for (t,*_),section in zip(stations,sections):
        contrast=(sum(sum(d) for d in section[::2])-sum(sum(d) for d in section[1::2]))/6
        assert t-.15<contrast/6<t+.09, ("Late petal activation",t)

    # Real front elevation (X,Z), then physical radii projected in the mouth
    # plane: a six-lobed outline is not supposed to have a square bounding box.
    _,y,z,b=stations[-1]
    sb,cb=sin(radians(b)),cos(radians(b))
    lip=[(x,yy,zz) for x,yy,zz in vertices if abs((zz-z)*cb-(yy-y)*sb)<3.6]
    xs,_,zs=zip(*lip)
    assert 79<max(xs)-min(xs)<83 and 74<max(zs)-min(zs)<80 and min(zs)>9.7
    print(f"Physical rim {(max(xs)-min(xs))*horn_scale:.3f} x {(max(zs)-min(zs))*horn_scale:.3f} mm, "
          f"mouth centre ({voice_x:.3f},{voice_y+y*horn_scale:.3f},{mount_z+z*horn_scale:.3f}).",flush=True)
    outline=[(x,(yy-y)*cb+(zz-z)*sb,(zz-z)*cb-(yy-y)*sb) for x,yy,zz in lip]
    for i in range(12):
        c,s=cos(radians(30*i)),sin(radians(30*i))
        section=[(x*c+q*s,h) for x,q,h in outline if abs(q*c-x*s)<.08]
        r0,lead=(36.7,-1.1) if i%2 else (39.7,1.1)
        assert abs(max(r for r,h in section)-r0-1.35)<.035, ("Asymmetric or compressed mouth",i)
        # A flat or square-ended lip cannot maintain this support radius along
        # both inclined normals and the forward direction.
        bead=[(r-r0,h-lead) for r,h in section if abs(r-r0)<1.4]
        for a in map(radians,(-30,0,30)):
            assert 1.325<max(dr*sin(a)+dh*cos(a) for dr,dh in bead)<1.36, ("Rim roll",i)

    # Segments test the actual air path between sections and beyond the bead.
    for petal in range(-1,6):
        a=radians(30+60*petal)
        path=[]
        for t,y,z,b in [(0,0,-1,0),*stations,(1,-51.7,51.10,75)]:
            r=5.3+27.5*t if petal>=0 else 0
            x=r*cos(a)
            path.append((x,y+r*sin(a)*cos(radians(b)),z+r*sin(a)*sin(radians(b))))
        assert not any(hits(mesh,p,q) for p,q in zip(path,path[1:])), "Obstructed horn"


def check_bell_to_lid():
    # Lift 0.02 off the intentional seating face so that only unintended
    # intersections are reported, including the underside of the low petals.
    top=max(v[2] for t in lid for v in t)
    roof=[t for t in lid if max(v[2] for v in t)>lz(mount_z)]
    for tri in horn:
        if min(v[2] for v in tri)+lz(mount_z)+.02>top:continue
        h=tuple((voice_x+x,voice_y+y,lz(mount_z)+z+.02) for x,y,z in tri)
        bounds=[(min(q),max(q)) for q in zip(*h)]
        for t in roof:
            if any(max(q)<lo or min(q)>hi for q,(lo,hi) in zip(zip(*t),bounds)):continue
            for first,second in ((h,t),(t,h)):
                assert not any(hits((second,),a,b) for a,b in zip(first,first[1:]+first[:1])),("horn hits cover",h,t)


def check_horn_insertion():
    base = {v for tri in horn for v in tri if v[2] == 0}
    pin_r = max(hypot(x, y) for x, y, _ in base if y < 0)
    key_rim = [(x, y) for x, y, _ in base if y > pin_r + .02]
    key_half = max(abs(x) for x, _ in key_rim)
    key_back = max(y for _, y in key_rim)
    x, y, seat = voice_x, voice_y, lz(mount_z)
    top = max(v[2] for tri in lid for v in tri) + .1
    pocket = [t for t in lid if max(v[2] for v in t) > seat - .25
              and all(min(v[j] for v in t) < q + 10 and max(v[j] for v in t) > q - 10
                      for j, q in enumerate((x, y)))]
    # Check the whole vertical path through the tapered mouth, not only the seated key.
    clear_box(pocket, (x-key_half-.15, y+7.75, seat-.25),
              (x+key_half+.15, y+key_back+.35, top), "horn rear key / full insertion")
    r = pin_r + .18
    for i in range(192):
        a, b = r*(i/96-1), r*((i+1)/96-1)
        h = sqrt(r*r - min(abs(a), abs(b))**2)
        clear_box(pocket, (x+a, y-h, seat+.002), (x+b, y+h, top), "horn round spigot / full insertion")
    clear_box(pocket,(x-key_half-.15,y+pin_r-.3,seat+.002),
              (x+key_half+.15,y+7.76,top),"key root / circular socket transition")
    web=[t*4 for t in hits(lid,(x,y+5,seat-.15),(x,y+9,seat-.15))]
    assert len(web)==2 and web[1]-web[0]>=1.6,("key slot to throat",web)
    roof=[t*4 for t in hits(lid,(x+7,y,seat-3),(x+7,y,seat+1))]
    assert len(roof)==2 and roof[1]-roof[0]>=1.6,("socket floor",roof)


cx,cy=anchors['J1'][0]+7.62,anchors['J1'][1]-10.16
assert hits(lid,(cx-6.02,cy+1.46,lz(17.5)),(cx-6.02,cy+1.46,lz(38.5))), "BOOT stays inside the closed lid"
key_xy=anchors["SW1"]
kx,ky=key_xy
assert ky+9.15<0, "entire 1u cap must be in front of the centreline"
cap_size,cap_xy_tol,cap_z_tol=18.3,.20,.20
stem_min,stem_max=14.8,15.4
engage_min,engage_max=2.,3.5
cap_h_min,cap_h_max,travel=9.,12.,4.3
cap_half=cap_size/2+cap_xy_tol
bottom_z=pcb_top+stem_min-engage_max-travel-cap_z_tol
cap_max_z=pcb_top+stem_max-engage_min+cap_h_max+cap_z_tol
cap_xy=(kx-cap_half,ky-cap_half,kx+cap_half,ky+cap_half)
for mesh,dz in ((body,0),(lid,lz(0))):
    clear_box(mesh,(*cap_xy[:2],bottom_z+dz),(*cap_xy[2:],cap_max_z+dz),
              "complete tolerated 1u outer skirt, lower edge and crown / whole printed enclosure")
for x,y in ((10.55,0),(-10.55,0),(0,10.55),(0,-10.55)):
    assert hits(lid,(kx+x,ky+y,lz(22.5)),(kx+x,ky+y,lz(31.5)))
    assert not hits(lid,(kx+x,ky+y,lz(27.06)),(kx+x,ky+y,lz(40.5))), \
        ("raised lid intersects the key-tray perimeter",kx+x,ky+y)
body_r=43.7
case_r=body_r-skirt_wall-skirt_gap
case_wall=1.7
def radial_ray(mesh,z,angle):
    a=radians(angle)
    return [t*50 for t in hits(mesh,(0,0,z),(50*cos(a),50*sin(a),z))]


def check_cover_lap():
    chord=params["rear_chord"]; body_chord=chord-skirt_wall-skirt_gap
    shell_mesh=[t for t in body if max(v[1] for v in t)<=body_chord+.03]
    other=[t for t in body if max(v[1] for v in t)>body_chord+.03]
    lid_rear=max(v[1] for t in lid for v in t)
    assert abs(lid_rear-chord)<.01
    clear_box(other,(-42,body_chord+.04,joint_z-skirt_drop),(42,lid_rear+.26,150),
              "compact high pocket / complete lid descent")
    min_gap=float("inf")
    for angle in range(0,360,3):
        x_at_chord=body_chord*cos(radians(angle))/sin(radians(angle)) if 0<angle<180 else 1000
        tf_x=sum(p[0] for p in (carrier["pads"]["J4"][0],carrier["pads"]["J4"][-1]))/2
        relief=abs(x_at_chord-tf_x)<=9.52
        for z in (joint_z-2.5,joint_z-.5):
            shell=radial_ray(shell_mesh,z,angle)
            skirt=radial_ray(lid,lz(z),angle)
            if relief:
                # The removable skirt closes the TF service window between solid flanks.
                assert len(skirt)>=2 and skirt[-1]-skirt[-2]>=1.6
                assert not shell or shell[-1]<skirt[-2]-.26
                continue
            assert len(shell)>=2 and len(skirt)>=2,("continuous lap",angle,z,shell,skirt)
            gap=skirt[-2]-shell[-1]
            assert gap>=skirt_gap-.025 and skirt[-1]-skirt[-2]>=skirt_wall-.025,(angle,z,gap,skirt)
            assert shell[-1]-shell[-2]>=1.6,("sidewall",angle,z,shell)
            below=radial_ray(shell_mesh,joint_z-5,angle)
            assert below and abs(shell[-1]-below[-1])<.025,("body must not use a neck",angle)
            min_gap=min(min_gap,gap)
        # A lead-in increases clearance at the entry; it does not pinch the neck.
        lead=radial_ray(lid,lz(joint_z-skirt_drop+.1),angle)
        shell=radial_ray(shell_mesh,joint_z-skirt_drop+.1,angle)
        assert len(lead)>=2 and lead[-1]-lead[-2]>=1.6,("skirt entry thickness",angle,lead)
        if relief:
            assert lead and (not shell or lead[-2]>shell[-1]+.37)
            continue
        assert len(lead)>=2 and lead[-2]-shell[-1]>skirt_gap+.075,("skirt lead-in",angle)
    print(f"Cover lap: {skirt_drop:.1f} mm, minimum radial clearance {min_gap:.3f} mm.")


check_cover_lap()
(x,y),(X,Y)=carrier["power_module_xy"]
assert (X-x,Y-y)==(13,17)
plug_y=cy+11.75
for solid,dz in ((body,0),(lid,lz(0))):
    # The gauge starts at the same Z as the PCB seating face; allow that coplanar contact.
    clear_box(solid,(x,y,9.802+dz),(X,Y,24.4+dz),"13 x 17 x 14.6 mm power module gauge")
    clear_box(solid,(cx-5,plug_y,23.8+dz),(cx+5,plug_y+12,28.3+dz),"10 x 12 x 4.5 mm native USB plug")
check_lid_fasteners(body,lid)
clear_board_insertion(body,carrier["outline"])
assert {r for r in anchors if r.startswith("H")}=={"H1","H2","H3","H4"}
for old_x,old_y in ((-20,-6),(7.5,7.5),(14.4,-11.5)):
    assert not hits(body,(old_x+3,old_y,2.5),(old_x+3,old_y,10.5)), "Old PCB nut pillar still present"
for ref in ("H1","H2","H3","H4"):
    x,y=anchors[ref]
    assert (x<0)==(ref in ("H1","H3")) and (y>0)==(ref in ("H1","H2"))
    assert not hits(body,(x,y,8.5),(x,y,27.5))
    assert hits(body,(x+3.5,y,8.5),(x+3.5,y,27.5))
    for z,radius in ((8.5,2.35),(3.5,1.4)):
        for dx,dy in ((1,0),(0,1),(-1,0),(0,-1)):
            expected=(2.65/cos(radians(30)) if dx else 2.65) if ref=="H3" and z==8.5 else radius
            walls=hits(body,(x,y,z),(x+6*dx,y+6*dy,z))
            assert walls and abs(6*walls[0]-expected)<.01,("H nut socket",ref,z,dx,dy,walls)
            assert (walls[1] if len(walls)>1 else 1)*6-expected>=1.6,("H pillar wall",ref,z,dx,dy)
    for dx,depth in ((1.85,2.3 if ref=="H3" else 5.2),(1.2,7)):
        levels=hits(body,(x+dx,y,9.8+.1),(x+dx,y,2.4))
        assert levels and abs(7.5*levels[0]-.1-depth)<.01,("H bore depth",x,y,depth)
def check_rear_pocket():
    lo,hi=params["shared_cavity"]; cxp,cyp=params["pack_center"]
    thickness=params["case_wall"]
    assert thickness==case_wall and thickness>=1.6
    gauge=params["pack_gauge"]; w,d,h=gauge; lift=params["pack_lift"]
    assert gauge==[a+1 for a in params["pack_nominal"]]
    assert min(cxp-w/2-lo[0],hi[0]-cxp-w/2)>=1
    assert min(cyp-d/2-lo[1],hi[1]-cyp-d/2)>=1.25
    assert hi[2]-lo[2]-h>=2.49 and lo[2]+lift>=hi[2]-.001
    mounted=[tuple((voice_x+x,voice_y+y,mount_z+z) for x,y,z in t) for t in horn]
    solids=[(body,0),(lid,lz(0)),(mounted,0)]
    float_xy=.25
    pack_left=cxp-w/2-float_xy
    for mesh,dz in solids:
        clear_box(mesh,(pack_left,cyp-d/2-float_xy,lo[2]+.001+dz),
                  (cxp+w/2+float_xy,cyp+d/2+float_xy,hi[2]+h+1+dz),
                  "vertical worst-case pack insertion/removal, lid and horn fitted")
        # Two fingers can descend on opposite faces of the pack to the rounded U openings.
        for ya,yb in ((cyp-13,cyp-8.8),(cyp+8.8,cyp+14)):
            clear_box(mesh,(cxp-5,ya,58.5+dz),(cxp+5,yb,130+dz),"open top-edge finger grip")
    def levels(x,y,z0=-1,z1=75):
        return [z0+(z1-z0)*t for t in hits(body,(x,y,z0),(x,y,z1))]
    def near(measured,targets,tol=.03):
        return len(measured)==len(targets) and all(abs(a-b)<tol for a,b in zip(measured,targets))
    assert min(p[2] for t in body for p in t)==0 and abs(max(p[2] for t in body for p in t)-hi[2])<.01
    for x,y in ((0,0),(-12,23),(12,26),(0,-29),(-21,cyp),(0,cyp),(29,cyp+7)):
        zz=levels(x,y)
        assert any(near(zz,[bottom,lo[2]]) for bottom in (0,.8)),("closed floor away from service ports",x,y,zz)
    front=lo[1]-thickness; rear=hi[1]+thickness
    for z in (4,12,22,42,54):
        start=front-.3
        yy=[start+30*t for t in hits(body,(14,start,z),(14,start+30,z))]
        expected=[front,lo[1],hi[1],rear]
        assert near(yy,expected) or (z<16.5 and near(yy,expected[1:])),("rear wall has no switch opening",z,yy)
    for y in ((front+lo[1])/2,(rear+hi[1])/2):
        assert near(levels(cxp,y)[-1:],[hi[2]-params["grip_radius"]])
        assert near(levels(cxp+17,y)[-1:],[hi[2]])
    # Inspect the empty print, not illustrative contents. Continuous swept
    # strips span the full width and height, including the former divider foot.
    inner_r=2.6
    for i in range(100):
        y=lo[1]+(hi[1]-lo[1])*i/100; Y=lo[1]+(hi[1]-lo[1])*(i+1)/100
        h_corner=max(0,lo[1]+inner_r-y,Y-hi[1]+inner_r)
        inset=inner_r-sqrt(max(0,inner_r**2-h_corner**2))
        clear_box(body,(lo[0]+inset+.02,max(y,lo[1]+.02),lo[2]+.015),
                  (hi[0]-inset-.02,min(Y,hi[1]-.02),hi[2]+1),"single shared storage volume")
    # Each complete section must encounter only the two exterior walls.
    # Each entry records transverse coordinate, Z and actual wall thickness.
    walls={name:[] for name in ("left","right","front","rear")}
    for z in (21.5,35,47.5,64):
        for y in (lo[1]+4,cyp,hi[1]-4):
            start=lo[0]-3; span=hi[0]-lo[0]+6
            xs=[start+span*t for t in hits(body,(start,y,z),(start+span,y,z))]
            assert near(xs,[lo[0]-thickness,lo[0],hi[0],hi[0]+thickness],.012),("X pocket section",y,z,xs)
            for name,a,b in (("left",xs[0],xs[1]),("right",xs[2],xs[3])):
                walls[name].append([y,z,b-a])
        for x in (-28,-7,34):
            start=front-.6
            ys=[start+30*t for t in hits(body,(x,start,z),(x,start+30,z))]
            assert near(ys,[front,lo[1],hi[1],rear],.012),("Y pocket section",x,z,ys)
            for name,a,b in (("front",ys[0],ys[1]),("rear",ys[2],ys[3])):
                walls[name].append([x,z,b-a])
    # Measure cross-sections of the actual rounded stock, not just its AABB.
    c=(hi[0]-2.6,hi[1]-2.6,42)
    for angle in (18,45,72):
        a=radians(angle)
        edge=[7*t for t in hits(body,c,(c[0]+7*cos(a),c[1]+7*sin(a),42))]
        assert near(edge,[inner_r,inner_r+thickness]),("concentric plan corner",angle,edge)
    start=hi[1]-5
    edge=[start+10*t for t in hits(body,(c[0]-4,start,68.2),(c[0]-4,start+10,68.2))]
    roll=.7-sqrt(.7**2-.5**2)
    assert near(edge,[hi[1]+roll,rear-roll]),("R0.7 rolled pocket lip",edge)
    foot=[start+10*t for t in hits(body,(15,start,.2),(15,start+10,.2))]
    assert near(foot,[rear-(.8-sqrt(.8**2-.6**2))]),("R0.8 rounded foot",foot)
    edge=[front-1+5*t for t in hits(body,(14,front-1,17.29),(14,front+4,17.29))]
    cove=1.3-sqrt(1.3**2-.505**2)
    assert near(edge,[front-cove,lo[1]]),("R1.3 tangent at pocket/plinth",edge)
    control=params["usb_tail"]; wire=params["wire_path"]; bend=params["usb_bend_radius"]
    def unit(v): return tuple(k/hypot(*v) for k in v)
    cable=[control[0]]; previous=0
    for a,b,c in zip(control,control[1:],control[2:]):
        u=unit(minus(b,a)); v=unit(minus(c,b)); ang=acos(max(-1,min(1,dot(u,v))))
        tangent=bend*tan(ang/2)
        assert previous+tangent<hypot(*minus(b,a)),"USB bend radii overlap"
        previous=tangent
        if ang<1e-5:
            cable.append(b)
            continue
        n=unit(tuple(q-p*cos(ang) for p,q in zip(u,v)))
        start=[x-tangent*y for x,y in zip(b,u)]
        steps=ceil(ang/radians(5))
        for i in range(steps+1):
            phi=i*ang/steps
            cable.append([x+bend*(p*sin(phi)+q*(1-cos(phi))) for x,p,q in zip(start,u,n)])
    assert previous<hypot(*minus(control[-1],control[-2])) and bend>=4
    cable.append(control[-1])
    assert hypot(cable[0][0]-cx,cable[0][1]-(plug_y+12))<.01 and abs(cable[0][2]-26.05)<.01
    assert all(min(a[1],b[1])-.7>max(p[1] for p in carrier["outline"])
               for a,b in zip(cable,cable[1:]) if min(a[2],b[2])-.7<=pcb_top),"USB vs PCB edge"
    def sweep(mesh,dz,path,radii,label):
        for a,b in zip(path,path[1:]):
            low=[min(u,v)-r for u,v,r in zip(a,b,radii)]
            high=[max(u,v)+r for u,v,r in zip(a,b,radii)]
            local=[t for t in mesh if not any(max(c)<l or min(c)>h for c,l,h in
                   zip(zip(*t),(low[0],low[1],low[2]+dz),(high[0],high[1],high[2]+dz)))]
            steps=int(hypot(*minus(a,b))/.5)+1
            pts=[tuple(u+(v-u)*i/steps for u,v in zip(a,b)) for i in range(steps+1)]
            for p,q in zip(pts,pts[1:]):
                clear_box(local,tuple(min(u,v)-r+o for u,v,r,o in zip(p,q,radii,(0,0,dz))),
                          tuple(max(u,v)+r+o for u,v,r,o in zip(p,q,radii,(0,0,dz))),label)
    for i,path in enumerate(params["j10_leads"]):
        assert dist(path[-1],(anchors["J10"][0]+3.5*i,anchors["J10"][1]-3.45,15.1))<.001
        for mesh,dz in solids[:2]:
            sweep(mesh,dz,path,(.7,.7,.7),"J10 lead / shortened case")
    cable_bounds=[]
    for a,b in zip(cable,cable[1:]):
        t=unit(minus(b,a)); e=unit(tuple(int(k==0)-t[0]*t[k] for k in range(3))); n=cross(t,e)
        # Additional 0.18 covers five-degree arc faceting, normal rotation, and chord sag.
        cable_bounds.append([3*abs(x)+.65*abs(y)+.18 for x,y in zip(e,n)])
    for mesh,dz in solids:
        for a,b,rr in zip(cable,cable[1:],cable_bounds):
            sweep(mesh,dz,(a,b),rr,"6 × 1.3 R4 tangent USB ribbon / finished shell")
        sweep(mesh,dz,wire,(1.45,.65,.65),"two Ø1.3 battery leads + stored service loop")
        u,v=params["parked_usb"]
        clear_box(mesh,(u[0],u[1],u[2]+dz),(v[0],v[1],hi[2]+13+dz),"parked USB end and retrieval")
    assert v[0]<pack_left-2 and max(p[0]+r[0] for p,r in zip(cable,cable_bounds))<pack_left, \
        "parked connector or ribbon under descending pack"
    for a,b in zip(wire[4:-3],wire[5:-2]):
        assert max(a[0],b[0])+1.45<pack_left, "stowed service loop in the pack gauge"
    assert min(p[2] for p in wire[-3:-1])-.65>lo[2]+h, "box pigtail must cross above the pack"
    # Keep the lead outside the rising pack until the last short, attached pigtail.
    # Its S-bend can pay out without unplugging the inboard supply module.
    loop=wire[4:]
    free_length=sum(hypot(*minus(a,b)) for a,b in zip(loop,loop[1:]))
    lifted=[*wire[4:6],[params["wire_port"][0],wire[-6][1],20],*[[x,y,z+lift] for x,y,z in wire[-5:]]]
    required=sum(hypot(*minus(a,b)) for a,b in zip(lifted,lifted[1:]))
    assert free_length-required>=10,("insufficient wire reserve for lift",free_length,required)
    for mesh,dz in solids:
        sweep(mesh,dz,lifted,(1.45,.65,.65),"lead route with pack fully lifted")
    sp,wp=params["usb_port"],params["wire_port"]
    us,ws=params["under_usb"],params["under_wire"]
    width,thick,length=params["usb_go"]; half=(width/2,length/2,thick/2)
    drop=params["usb_drop"]; launch=(sp[0],25.5,6.95)
    # Lid off, unplugged. Lower the entire overmold through the internal floor
    # portal, rotate it *below* the lifted shell, and feed the rear protected sleeve.
    clear_box(body,(drop[0]-7.2,drop[1]-3.7,-32),(drop[0]+7.2,drop[1]+3.7,80),"vertical plug drop")
    assert 13-hypot(length/2,thick/2)>2 and 25-13-hypot(length/2,thick/2)>1
    clear_box(body,(sp[0]-7.15,launch[1]-10.15,-25),(sp[0]+7.15,launch[1]+10.15,10.6),
              "GO body and 0.15 mm continuous loading band, up from underside")
    back=hi[1]-1
    clear_box(body,(sp[0]-7.15,launch[1]-10.15,3.3),(sp[0]+7.15,back+.15,10.6),
              "oversized GO through inner wall into pocket; slim plug also fits")
    # Rectangular overmold, not a circular end surrogate. Let its low front
    # end borrow space in the port while pitching. The 0.2 mm inflation
    # covers BOTH translation and rotation between half-degree samples:
    # centre speed <= sqrt(2)*hypot(10,3.5) and corner speed <= hypot(10,3.5) mm/rad.
    guard=.2
    assert (sqrt(2)+1)*hypot(10,3.5)*radians(.25)<guard
    def nearby(mesh,lo,hi):
        return [t for t in mesh if not any(max(c)<a or min(c)>b for c,a,b in zip(zip(*t),lo,hi))]
    nearby_turn=nearby(body,(sp[0]-7.3,back-22,3),(sp[0]+7.3,back+.3,26))
    for i in range(181):
        a=radians(i/2); C,S=cos(a),sin(a)
        yc=back-10*C-3.5*S; zc=3.45+10*S+3.5*C
        turned=[tuple((x-sp[0],(y-yc)*C+(z-zc)*S,-(y-yc)*S+(z-zc)*C) for x,y,z in t)
                for t in nearby_turn]
        clear_box(turned,tuple(-v-guard for v in half),tuple(v+guard for v in half),"GO pitch in shared pocket")
    px=(u[0]+v[0])/2
    clear_box(body,(min(px,sp[0])-7.1,cyp-3.6,3.35),(max(px,sp[0])+7.1,back+.1,hi[2]+length+1),
              "upright GO translation, parking and retrieval")
    loom=params["wire_go"]
    clear_box(body,(wp[0]-loom[0]/2,26,7.2-loom[1]/2),(wp[0]+loom[0]/2,lo[1]+3,7.2+loom[1]/2),
              "complete power loom from electronics to shared pocket")
    for p in (sp,wp):
        for y in (lo[1]-1.2,lo[1]-.7):
            zz=levels(p[0],y)
            assert near(zz[:3],[0,p[2],p[4]]) and zz[3]-zz[2]>=1.6,("closed saddle and roof",p,y,zz)
    def spans(y):
        return [-38.3+27*t for t in hits(body,(-38.3,y,7),(-11.3,y,7))]
    web=spans(lo[1]-.7)
    assert near(web,[sp[0]-sp[1]/2,sp[0]+sp[1]/2,wp[0]-wp[1]/2,wp[0]+wp[1]/2])
    assert web[2]-web[1]>=2.0
    front_web=spans(lo[1]-.15)
    relief=.45-sqrt(.45**2-.3**2)
    assert near(front_web,[w+sign*relief for w,sign in zip(web,(-1,1,-1,1))]),"R0.45 port mouths"
    port_keys=("center_x","width","sill","shoulder","crown","crown_width")
    # A fully buried rectangular roof region is certified by an inside point
    # plus zero surface crossings anywhere in the box. Adjacent strips cover
    # the whole externally visible transition, not just its centre ray.
    def solid_box(mesh,low,high,label):
        clear_box(mesh,low,high,label)
        x,y,z=[(p+q)/2 for p,q in zip(low,high)]
        assert len(hits(mesh,(x,y,z),(x+.013,y+.017,100)))%2,("missing solid",label,low,high)
    for p in (sp,wp):
        for i in range(12):
            x=p[0]+p[1]*(i/12-.5); X=x+p[1]/12
            inner_chord=params["rear_chord"]-skirt_wall-skirt_gap-case_wall
            start=min(inner_chord,sqrt(max(0,(case_r-case_wall)**2-min(abs(x),abs(X))**2)))+.08
            solid_box(body,(x,start,p[4]+.46),(X,lo[1]-.01,16.45),"continuous mouth and passage skin")
            straight=min(inner_chord+.6,
                         sqrt(max(0,(case_r-case_wall+.6)**2-min(abs(x),abs(X))**2)))+.08
            solid_box(body,(x,straight,p[4]+.02),(X,lo[1]-.6,16.45),"full thickness outside mouth fillets")
    yy=35.2
    assert near(levels(28.4,yy),[14,16.5]),"covered weight-relief roof"
    assert near(levels(23.2,yy),[0,16.5]),"continuous load-bearing web between flutes"
    for p in (sp,wp):
        z=levels(p[0],yy)
        assert near(z[:1],[p[4]]) and z[1]>=16.49,("access from below, roof not pierced",p,z)
    def left_skin(y,z):
        return [55*t-55 for t in hits(body,(-55,y,z),(0,y,z))]
    skins=[left_skin(y,z) for y in (15.5,18,23,29,33,35.2,36) for z in (.005,.1,1.5,6,9,13.2)]
    side_skin=min(s[1]-s[0] for s in skins)
    assert side_skin>=1.6,("outer wall beside lower USB hatch",side_skin)
    zmin=[min(min(a[2],b[2])-r[2] for a,b,r in zip(cable,cable[1:],cable_bounds)),min(p[2] for p in wire)-.65]
    assert min(zmin)>6.3
    # Actual floor contact polygon and whole-mesh material volume.
    def volume(mesh):
        return fsum(dot(a,cross(b,c))/6 for a,b,c in mesh)
    contact=fsum(abs(cross(minus(b,a),minus(c,a))[2])/2 for a,b,c in body if a[2]==b[2]==c[2]==0)
    assert contact>3200
    assert 16.45-sp[4]-.46>=1.6, "USB roof at rolled mouth"
    old_depth=107.399994
    depth=max(v[1] for t in body for v in t)-min(v[1] for t in lid for v in t)
    body_volume=volume(body)
    compact_before=56340.344; tall_before=69021.479
    case_width=max(v[0] for t in lid for v in t)-min(v[0] for t in lid for v in t)
    assert depth<101.15 and case_width*depth<83.4*101.15 and body_volume<compact_before<tall_before
    horn_rear=max(p[1] for t in mounted for p in t)
    high_y=[v[1] for t in body for v in t if v[2]>=mount_z]
    for tri in body:
        for a,b in zip(tri,tri[1:]+tri[:1]):
            if (a[2]<mount_z)!=(b[2]<mount_z):
                high_y.append(a[1]+(b[1]-a[1])*(mount_z-a[2])/(b[2]-a[2]))
    high_front=min(high_y)
    assert high_front>=front-.013 and high_front-horn_rear>=5.58
    pitch_end=[sp[0],back-10,launch[2]]
    compact={"previous_depth":old_depth,"depth":depth,"saved_depth":old_depth-depth,
             "width":case_width,"pack_extra_xy_each":float_xy,
             "previous_body_volume_mm3":tall_before,"previous_compact_body_volume_mm3":compact_before,
             "saved_vs_compact_mm3":compact_before-body_volume,"saved_vs_tall_mm3":tall_before-body_volume,
             "body_volume_mm3":body_volume,"body_contact_mm2":contact,
             "horn_rear_y":horn_rear,"pocket_front_y":high_front,"horn_pocket_min_y_gap":high_front-horn_rear,
             "horn_pack_sweep_min_y_gap":cyp-d/2-horn_rear,"horn_front_finger_min_y_gap":cyp-13-horn_rear,
             "lid_rear_y":params["rear_chord"],"body_rear_chord_y":params["rear_chord"]-skirt_wall-skirt_gap,
             "pack_sweep":[[cxp-w/2,cyp-d/2,lo[2]],[cxp+w/2,cyp+d/2,lo[2]+h+lift]]}
    print(f"Compact depth {depth:.2f} mm (−{old_depth-depth:.2f}); guaranteed horn-to-pocket "
          f"Y clearance {high_front-horn_rear:.3f}. Table contact {contact:.0f} mm².")
    print(f"Integral rear pocket: +1 mm pack gauge lifts {lift} mm; 14 × 7 × 20 USB end feeds, pivots, parks and lifts; "
          f"example cable arrangement uses {free_length:.1f} mm of lead in the shared pocket.")
    print(f"Shared cavity {hi[0]-lo[0]:.1f} × {hi[1]-lo[1]:.1f} mm, four {thickness:.2f} mm walls; "
          f"body {body_volume/1000:.3f} cm³ vs {compact_before/1000:.3f} and {tall_before/1000:.3f}.")
    return {"pack_nominal":params["pack_nominal"],"pack_gauge":gauge,"center":[cxp,cyp],
            "shared_cavity":[lo,hi],"cavity":[lo,hi],"wall_thickness":thickness,
            "wall_sections_coordinate_z_thickness":walls,"inner_corner_radius":inner_r,
            "outer_corner_radius":inner_r+thickness,"lip_radius":.7,
            "grip_radius":params["grip_radius"],"lift":lift,
            "usb_tail":cable,"usb_tail_control":control,"usb_bend_radius":bend,
            "wire_path":wire,"j10_leads":params["j10_leads"],"parked_usb":params["parked_usb"],
            "lead_length_stowed":free_length,"lead_length_in_lane":free_length,"lead_length_lifted":required,
            "compact":compact,"rear_chord":params["rear_chord"],"pocket_front_wall":thickness,
            "under_usb":us,"under_wire":ws,"usb_go":params["usb_go"],"wire_go":loom,"usb_drop":drop,
            "usb_launch":list(launch),"usb_feed_end":pitch_end,
            "port_margins":{"usb_straight_x_each":(sp[1]-width)/2,"usb_below":3.45-sp[2],
                            "usb_above_outer_corner":sp[4]-(width-sp[5])/2-10.45,
                            "wire_each":(wp[1]-loom[0])/2,"turn_band":guard},
            "underside":{"section_y":yy,"closed_roof_usb":16.5-sp[4],"closed_roof_wire":16.5-wp[4],
                         "lightening_roof":2.5,"flute_crown_width":4,"web_width":2,"floor_skin":1.6,
                         "wire_saddle":lo[1]-ws[2],"usb_saddle":lo[1]-us[2],
                         "rounded_mouth_skin_certified":16.45-sp[4]-.46,
                         "side_skin_min_sample":side_skin,"route_z_min":zmin,
                         "flute_x":28.4,"web_x":23.2,"bottom_rotation_lift":25},
            "ports":{"usb":dict(zip(port_keys,sp)),"battery":dict(zip(port_keys,wp))}}

rear_pocket=check_rear_pocket()
# Convert component stack heights,
# measured from the carrier top, into this print's coordinates (never from deck).
def lid_height(h):return lz(pcb_top+h)
stack_report=[]


def clip_polygon(poly,limits):
    for axis,limit,keep in limits:
        clipped=[]
        for a,b in zip(poly,poly[1:]+poly[:1]):
            inside=(a[axis]-limit)*keep>=0
            if inside: clipped.append(a)
            if inside!=((b[axis]-limit)*keep>=0):
                f=(limit-a[axis])/(b[axis]-a[axis])
                clipped.append(tuple(u+(v-u)*f for u,v in zip(a,b)))
        poly=clipped
    return poly

def clipped_levels(mesh,x,y,X,Y):
    """Clip triangles to a rectangle, including the edges and interior of each face."""
    heights=[]
    for tri in candidates(mesh,(x,y),(X,Y)):
        if max(p[0] for p in tri)<x or min(p[0] for p in tri)>X or max(p[1] for p in tri)<y or min(p[1] for p in tri)>Y:
            continue
        polygon=clip_polygon(list(tri),((0,x,1),(0,X,-1),(1,y,1),(1,Y,-1)))
        heights.extend(p[2] for p in polygon)
    if not heights:
        raise ValueError(f"No lid surface over {(x,y,X,Y)}")
    return [assembled_lid_z(z) for z in heights]

def clipped_roof(mesh,x,y,X,Y):
    return min(clipped_levels(mesh,x,y,X,Y))


def clear_stack(label,cx,cy,dx,dy,height,margin):
    clear_box(lid,(cx-dx,cy-dy,-1),(cx+dx,cy+dy,lid_height(height+margin)),label)
    if args.report:
        roof=clipped_roof(lid,cx-dx,cy-dy,cx+dx,cy+dy)
        assert roof-(pcb_top+height)>=margin-.005,(label,roof)
        stack_report.append({"name":label,"center":[cx,cy],"size":[2*dx,2*dy],"top":pcb_top+height,
                             "roof":roof,"clearance":roof-(pcb_top+height)})
# From PCB top: socket, plastic header shoulder and module laminate.
# The photo identifies each part and XY, but does not specify Z dimensions.
socket_max=8.8  # PM254 drawing: 8.5 with one-decimal ±0.30 mm tolerance.
c3_board=socket_max+2.55+1.6
clear_stack("C3 substrate",cx,cy,9.1,11.85,c3_board,.75)
clear_stack("C3 substrate and pin solder",cx,cy,9.1,11.85,c3_board+2,.75)
clear_stack("C3 RGB LED and populated surface",cx,cy,9.1,11.85,c3_board+3,.75)
clear_stack("C3 mated USB plug",cx,plug_y+6,5,6,28.3-pcb_top,.25)
power_min,power_max=carrier["power_module_xy"]
clear_stack("external module gauge",sum((power_min[0],power_max[0]))/2,
            sum((power_min[1],power_max[1]))/2,6.5,8.5,13,0)
for i in range(37):
    a,b=cx-9.1+i*.5,min(cx+9.1,cx-8.6+i*.5)
    d=max(0,cx-8.05-b,a-cx-8.05)
    reach=10.8+sqrt(max(0,1.05**2-d*d))
    clear_box(body,(a,cy-reach,pcb_top),(b,cy+reach,pcb_top+c3_board+3.75),"C3 / full reduced body")
clear_stack("C3 native Type-C shell",cx,cy+9.25,4.6,4.1,c3_board+3.4,1.0)
for dx,name in ((-5.2,"BOOT"),(5.2,"RESET")):
    clear_stack(f"C3 {name} released",cx+dx,cy+1.3,2.1,2.6,c3_board+2.4,.9)
clear_stack("C3 ceramic antenna",cx,cy-10.65,3.6,1.05,c3_board+1.8,1.1)
ax,ay=anchors["J3"][0]-7.5,anchors["J3"][1]+7.62
clear_stack("amp board outside the plug allowance",ax,ay,10,9.25,13,.8)
clear_stack("amp ordinary solder",ax,ay,10,9.25,15,.8)
clear_stack("amp IC and populated surface",ax,ay,10,9.25,16,.8)
clear_stack("amp pin solder above the header",ax+7.5,ay,1.25,8.8,15.5,.8)
clear_stack("amp white socket",ax-6.05,ay+.05,2.75,3.3,19.2,.8)
clear_stack("amp mated head",ax-6.05,ay+.05,2.6,3.2,26.7,.8)
clear_stack("local amp plug and routed lead envelope",ax-6.05,ay+.05,4.4,5.5,27,1.1)
mic_x=(anchors["J6"][0]+anchors["J7"][0])/2
mic_y=anchors["J6"][1]-2.54
assert mic_y+8<0, "entire microphone envelope must be in the front semicircle"
def cover_top(x,y):
    return max(assembled_lid_z(t*70) for t in hits(lid,(x,y,0),(x,y,70)))
common_inner,common_outer=31.30,33.70
ordinary_fields={}
def flat_field(label,rect):
    zz=clipped_levels(lid,*rect)
    assert max(abs(z-v) for z,v in ((min(zz),common_inner),(max(zz),common_outer)))<.005 \
        and all(min(abs(z-common_inner),abs(z-common_outer))<.005 for z in zz),("nonflat roof",label,rect,min(zz),max(zz))
    ordinary_fields[label]={"xy":rect,"inner":min(zz),"outer":max(zz)}
flat_field("C3 PCB",[cx-9.1,cy-11.85,cx+9.1,cy+11.85])
flat_field("mated native USB outside speaker shell",[cx-5,plug_y,-18,plug_y+12])
flat_field("amp header outside cable return",[27.2,ay-9.25,ax+10,ay+9.25])
flat_field("mic left populated field",[mic_x-5,mic_y-4,mic_x-1.8,mic_y+4])
flat_field("mic right populated field",[mic_x+1.8,mic_y-4,mic_x+5,mic_y+4])
flat_field("deck beyond cable return",[30.9,11.5,32,17])
for x,y in ((-21,9),(31,18),(-19,22),(-16,7)):
    assert abs(cover_top(x,y)-common_outer)<.025,("common lid plane outside housing",x,y)
assert abs(cover_top(ax-6.05,ay+.05)-42)<.025,"local amp plug roof"
mic_board=socket_max+2.55+1.6
for i in range(16):
    x=-8+i
    dy=sqrt(8**2-min(abs(x),abs(x+1))**2)
    clear_stack("mic Ø16 outline",mic_x+x+.5,mic_y,.5,dy,mic_board,.8)
    clear_stack("mic ordinary solder",mic_x+x+.5,mic_y,.5,dy,mic_board+2,.8)
    clear_stack("mic MEMS and populated surface",mic_x+x+.5,mic_y,.5,dy,mic_board+3,.8)
for x,y in carrier["pads"]["J6"]+carrier["pads"]["J7"]:
    clear_stack("mic individual protruding solder/pin",x,y,.95,.95,mic_board+2.5,.9)
tx,ty=anchors["J10"]
clear_stack("short KF350 terminal",tx+1.75,ty+.05,3.95,3.45,8.8,1.5)
for x in (tx,tx+3.5):
    clear_stack("J10 wire end",x,ty-4.9,1,1.5,16.1-pcb_top,.35)
    # Check the final 3 mm of flexible lead before the front-facing entry.
    for solid,dz in ((body,0),(lid,lz(0))):
        clear_box(solid,(x-1,ty-6.4,14.1+dz),(x+1,ty-3.4,16.1+dz),"front-facing terminal wire entry")
(tf_a,*_,tf_b)=carrier["pads"]["J4"]
tf_x,tf_y=(tf_a[0]+tf_b[0])/2,tf_a[1]+carrier["tf_center_from_row"]
tf_dx,tf_dy=(d/2 for d in carrier["tf_size"])
tf_stack=carrier["tf_stack"]
standard_stack=carrier["tf_stack_standard"]
# Mechanical go/no-go envelopes, not measured connector engagement.
assert abs(standard_stack-sum((8.8,.7,2.7,1.8,2)))<.001
assert 0<=tf_stack-sum((5.3,9.3,1.8,2))<=.11
clear_stack("TF+socket",tf_x,tf_y,tf_dx,tf_dy,tf_stack,1.3)
clear_stack("TF standard",tf_x,tf_y,tf_dx,tf_dy,standard_stack,1.3)
tf_roof=clipped_roof(lid,tf_x-tf_dx,tf_y-tf_dy,tf_x+tf_dx,tf_y+tf_dy)
flat_field("TF up to connector wall",[tf_x-tf_dx,tf_y-tf_dy,8.15,6])
flat_field("TF up to speaker sleeve",[tf_x-tf_dx,6,5.45,9.05])
for x,y in ((tf_x,tf_y-10),(tf_x-8,tf_y-13.5),(tf_x+8,tf_y-13.5)):
    levels=[50*t for t in hits(lid,(x,y,lz(0)),(x,y,lz(50)))]
    assert len(levels)==2 and abs(levels[1]-levels[0]-2.4)<.01,("TF roof skin",x,y,levels)
clear_box(body,(tf_x-tf_dx,tf_y-tf_dy,pcb_top+4.7),
          (tf_x+tf_dx,tf_y+tf_dy,135),"vertical TF module insertion / extraction, lid off")
# Down-facing metal cage (not part of the top solder budget). 2.4 mm
# downward projection limit; original 5 mm socket may not permit a safe seat.
# With 6.5 mm free pins, require >=0.5 actual tip clearance for either socket.
tip_nominal,free_pin=0.5,6.5
metal_w,metal_d,metal_drop=14,16,2.4
metal_min=pcb_top+free_pin+tip_nominal+2.3-metal_drop
metal_x,metal_y=tf_x,tf_y+6.25
clear_box(body,(metal_x-metal_w/2,metal_y-metal_d/2,metal_min),
          (metal_x+metal_w/2,metal_y+metal_d/2,135),"down-facing TF cage / insertion")
assert metal_min>pcb_top+2.5 and metal_y-metal_d/2>tf_a[1]+1.27
# Fit the carrier before installing modules. Check all four installed screw heads.
for ref in ("H1","H2","H3","H4"):
    hx,hy=anchors[ref]
    for mesh,dz in ((body,0),(lid,lz(0))):
        clear_box(mesh,(hx-2.5,hy-2.5,9.82+dz),(hx+2.5,hy+2.5,pcb_top+2.5+dz),ref+" screw head")
assert 2.5<4.7, "head below even the lowest removable module underside"
assert tf_x-6.25>cx+5, "TF rear insertion path vs native USB plug"
tf_mouth_y=tf_y+tf_dy
card_z_min,card_z_max=17,26.1
assert card_z_min < metal_min and card_z_max >= pcb_top+5.3+9.3
clear_box(body,(tf_x-6.25,metal_y,card_z_min),(tf_x+6.25,tf_mouth_y+15.2,card_z_max),
          "horizontal TF card sweep, both socket heights, lid off")
clear_box(body,(tf_x-6.25,tf_mouth_y,card_z_max),(tf_x+6.25,tf_mouth_y+15.2,135),
          "TF card access from above with lid off")
tf_end=tf_mouth_y+15.2
tf_clear=[]
for z in (17.01,18.3,21.5,26,34,52):
    for x in (tf_x-6.25,tf_x,tf_x+6.25):
        crossings=[4*t for t in hits(body,(x,tf_end,z),(x,tf_end+4,z))]
        assert crossings and crossings[0]>=.40,("TF service margin",x,z,crossings)
        tf_clear.append(crossings[0])
rear_pocket["compact"].update(tf_service_end_y=tf_end,tf_service_min_y_gap=min(tf_clear))
# Lowest face of the speaker behind the shoulder, not merely the plastic roof.
seat_hits=hits(lid,(sx-14.4,sy,0),(sx-14.4,sy,60))
actual_seat=assembled_lid_z(seat_hits[0]*60)
speaker_back=actual_seat-7.2-.5
speaker_tf_gap=speaker_back-(pcb_top+tf_stack)
assert abs(actual_seat-seat_z)<.005 and speaker_tf_gap>=1
print(f"TF V3: legacy / standard speaker gaps {speaker_tf_gap:.2f} / "
      f"{speaker_back-pcb_top-standard_stack:.2f}; whole gauge to lid {tf_roof-pcb_top-tf_stack:.2f} mm.")
clear_box(lid,(sx-15.1,sy-10.1,lz(15)),(sx+15.1,sy+10.1,lz(actual_seat-.01)),
          "full insertion of max-size face-up speaker")
root_x=sx+15.1
clear_box(lid,(root_x,sy-4,lz(15)),(root_x+10,sy+4,lz(actual_seat-.01)),
          "10 x 8 straight lead root must enter with the speaker from below")
amp_port_x,amp_port_y=ax-6.05,ay+.05
# At a horizontal cut above the common skin, an outer boundary enclosing ONE
# hole proves the sleeve and connector are a single raised wall and passage.
def raised_contours(z):
    edges=defaultdict(set)
    for tri in lid:
        pts=[]
        for a,b in zip(tri,tri[1:]+tri[:1]):
            if (a[2]<lz(z))!=(b[2]<lz(z)):
                f=(lz(z)-a[2])/(b[2]-a[2])
                pts.append(tuple(round(a[j]+f*(b[j]-a[j]),8) for j in (0,1)))
        if pts and pts[0]!=pts[1]:
            a,b=pts
            edges[a].add(b); edges[b].add(a)
    assert all(len(n)==2 for n in edges.values()),"open / branched raised-section contour"
    loops=[]
    while edges:
        prev=next(iter(edges))
        loop=[prev]; here=next(iter(edges[prev]))
        while here!=loop[0]:
            loop.append(here)
            nxt,=edges[here]-{prev}
            prev,here=here,nxt
        for p in loop: del edges[p]
        loops.append(loop)
    return loops
def encloses(loop,x,y):
    return sum((a[1]>y)!=(b[1]>y) and x<a[0]+(b[0]-a[0])*(y-a[1])/(b[1]-a[1])
               for a,b in zip(loop,loop[1:]+loop[:1]))%2
section_z=common_outer+.13
loops=raised_contours(section_z)
assert len(loops)==2 and all(encloses(loop,x,y) for loop in loops
                             for x,y in ((sx,sy),(amp_port_x,amp_port_y),(14.3,7.875))), \
    "speaker and plug must be inside the SAME two nested outlines (one connected hood with one bore)"
for loop in loops:
    for x,y in loop:
        assert (-17.91<=x<=30.41 and 9.08<=y<=35.96 or hypot(x-voice_x,y-voice_y)<=12.32 or
                5.29<=x<=27 and -7.61<=y<=9.1),("raised outside localized hood",x,y)
wire=params["speaker_lead"]
wire_r=params["speaker_lead_d"]/2
assert wire[0][:2]==[root_x,sy] and speaker_back+1<wire[0][2]<actual_seat-1
assert wire[1][0]-root_x>=5 and wire[1][1:]==wire[0][1:]
assert abs(wire[-1][0]-amp_port_x)<.01 and amp_port_y+3.1<wire[-1][1]<amp_port_y+3.3
wire_pad=.35
wire_length=sum(dist(a,b) for a,b in zip(wire,wire[1:]))
terminal_span=dist(wire[0],wire[-1])
assert min(p[2] for p in wire)-2*wire_r-wire_pad>common_outer
arc_radii=[dist(a,b)*dist(b,c)*dist(a,c)/(2*hypot(*cross(minus(b,a),minus(c,a))))
           for a,b,c in zip(wire,wire[1:],wire[2:])]
assert min(arc_radii)>=5.5-.01,"tight speaker lead bend"
wire_roof_gap=[]
def box_disjoint(lo,hi,other_lo,other_hi):
    return any(b<c or d<a for a,b,c,d in zip(lo,hi,other_lo,other_hi))
for leg,(a,b) in enumerate(zip(wire,wire[1:])):
    n=ceil(max(abs(u-v) for u,v in zip(a,b))/.35)
    for i in range(n):
        ends=[[u+(v-u)*t/n for u,v in zip(a,b)] for t in (i,i+1)]
        radii=(wire_r+wire_pad,wire_r+wire_pad,2*wire_r+wire_pad)
        lo=[min(q)-r for q,r in zip(zip(*ends),radii)]
        hi=[max(q)+r for q,r in zip(zip(*ends),radii)]
        for mesh,dz in ((body,0),(lid,lz(0))):
            clear_box(mesh,(*lo[:2],lo[2]+dz),(*hi[:2],hi[2]+dz),"complete speaker lead with clearance")
        wire_roof_gap.append(clipped_roof(lid,*lo[:2],*hi[:2])-hi[2]+wire_pad)
        if leg:
            assert lo[0]>root_x or hi[1]<sy-10.1,("return crosses speaker",lo,hi)
        if not box_disjoint(lo,hi,(amp_port_x-2.6,amp_port_y-3.2,pcb_top+19.2),
                            (amp_port_x+2.6,amp_port_y+3.2,pcb_top+26.7)):
            assert min(p[1] for p in ends)>=amp_port_y+3.2-.001 and leg>=len(wire)-3 \
                and lo[2]>pcb_top+19.2 and hi[2]<pcb_top+26.7,"entry must approach the rear face"
        for label,p,q in (
            ("TF & solder",(tf_x-tf_dx,tf_y-tf_dy,pcb_top),(tf_x+tf_dx,tf_y+tf_dy,pcb_top+tf_stack)),
            ("amp populated surface",(ax-10,ay-9.25,pcb_top),(ax+10,ay+9.25,pcb_top+16)),
            ("white socket",(amp_port_x-2.75,amp_port_y-3.3,pcb_top),
                            (amp_port_x+2.75,amp_port_y+3.3,pcb_top+19.2)),
            ("regulator",(*power_min,9.8),(*power_max,24.4))):
            assert box_disjoint(lo,hi,p,q),("speaker leads hit",label,lo,hi)
# Intersect every triangle with the complete Y/Z strip, not a few transverse
# stations. The resulting inner X extrema bound a straight, usable prism even
# where the bore swings sideways. Its lower edge is the common OUTER top.
y0,y1=wire[-1][1],sy-10.1
bridge_roof=clipped_roof(lid,13.3,y0,15.2,y1)
xc=14.3; left,right=-100.,100.
for tri in lid:
    poly=clip_polygon(list(tri),((1,y0,1),(1,y1,-1),(2,lz(common_outer+.001),1),(2,lz(bridge_roof-.001),-1)))
    if not poly: continue
    xlo,xhi=min(p[0] for p in poly),max(p[0] for p in poly)
    assert not xlo<=xc<=xhi,"channel divided"
    if xhi<xc: left=max(left,xhi)
    if xlo>xc: right=min(right,xlo)
bridge_height=bridge_roof-common_outer
assert 5<=right-left<10 and 3.75<bridge_height<5,(left,right,bridge_roof)
clear_box(lid,(left+.002,y0,lz(common_outer+.001)),(right-.002,y1,lz(bridge_roof-.001)),
          "straight high open prism from the plug exit to the frame")
assert min(wire_roof_gap)>.7
bridge_skin=clipped_levels(lid,13.0,7,15.6,9.5)
neck_skin_min=min(z for z in bridge_skin if z>40)-max(z for z in bridge_skin if z<40)
assert neck_skin_min>2
# Confirm the continuous shoulder has material, not just regularly spaced hits.
band_order=sorted(set(band),key=lambda p:atan2(p[1]-sy,p[0]-sx))
for a,b in zip(band_order,band_order[1:]+band_order[:1]):
    clear_box(lid,(min(a[0],b[0])-.18,min(a[1],b[1])-.18,lz(seat_z+.01)),
              (max(a[0],b[0])+.18,max(a[1],b[1])+.18,lz(seat_z+1.50)),
              "solid continuous front-chamber seal band")
power_overlap_x=min(power_max[0],sx+15.1)-max(power_min[0],sx-15.1)
power_overlap_y=min(power_max[1],sy+10.1)-max(power_min[1],sy-10.1)
if power_overlap_x>0 and power_overlap_y>0:
    assert speaker_back-24.4>=1
    print(f"Power gauge under speaker: {power_overlap_x:.2f} mm overlaps in X; top Z24.4, gap {speaker_back-24.4:.2f}.")
assert sy-10.1>ay+9.25 and sy-10.1>mic_y+8, "high module overlaps rear speaker"
rim_above_pcb=assembled_lid_z(max(60*t for t in hits(lid,(kx+10.55,ky,0),(kx+10.55,ky,60))))-pcb_top
min_released=stem_min+cap_h_min-engage_max
assert abs(rim_above_pcb-15.6)<.06 and min_released-4.3-rim_above_pcb>.35
# Probe the shared chord away from the rounded shoulders. The tray reaches
# the outer edge with its full floor thickness, not a tapering sliver.
n=(0.,-1.)
t=(-n[1],n[0])
for u in (-8,-4,0,4,8):
    x,y=(31.5*n[i]+u*t[i] for i in range(2))
    levels=[60*v for v in hits(lid,(x,y,0),(x,y,60))]
    assert len(levels)==2 and abs(levels[1]-levels[0]-2.4)<.02,("tray edge thickness",u,levels)
    def chord_intersections(mesh,z):
        lo=[30*n[i]+u*t[i] for i in range(2)]
        hi=[38*n[i]+u*t[i] for i in range(2)]
        return [30+8*v for v in hits(mesh,(*lo,z),(*hi,z))]
    wall_span=chord_intersections(body,joint_z-4.2)
    tray_span=chord_intersections(lid,lz(joint_z+1))
    assert len(wall_span)==2 and abs(wall_span[1]-wall_span[0]-case_wall)<.03,("chord wall",u,wall_span)
    assert tray_span and abs(tray_span[-1]-wall_span[-1]-skirt_wall-skirt_gap)<.025 and abs(tray_span[-1]-34.8)<.025
print(f"Keycap above local cover: >= {min_released-rim_above_pcb:.1f} mm released, "
      f"{min_released-4.3-rim_above_pcb:.1f} mm bottomed.")
def nearest_on_segment(p,a,b):
    d=minus(b,a); n=dot(d,d)
    t=max(0,min(1,dot(minus(p,a),d)/n)) if n else 0
    return tuple(v+t*w for v,w in zip(a,d))

rect=[(cap_xy[0],cap_xy[1]),(cap_xy[2],cap_xy[1]),(cap_xy[2],cap_xy[3]),(cap_xy[0],cap_xy[3])]
def sweep_side_gap(zmin):
    # Clip every lid triangle to the complete swept height. clear_box above
    # already rejects overlap; disjoint projected convex polygons attain
    # minimum separation at a vertex and an edge, including corner contacts.
    best=(float("inf"),None,None)
    for tri in lid:
        poly=[p[:2] for p in clip_polygon(list(tri),((2,lz(zmin),1),(2,lz(cap_max_z),-1)))]
        if not poly: continue
        xx,yy=zip(*poly)
        if max(cap_xy[0]-max(xx),min(xx)-cap_xy[2],cap_xy[1]-max(yy),min(yy)-cap_xy[3])>=best[0]: continue
        for p,a,b,reverse in [(p,a,b,False) for p in rect for a,b in zip(poly,poly[1:]+poly[:1])]+[
                              (p,a,b,True) for p in poly for a,b in zip(rect,rect[1:]+rect[:1])]:
            q=nearest_on_segment(p,a,b); d=dist(p,q)
            if d<best[0]: best=(d,q,p) if reverse else (d,p,q)
    return best
cap_gap,cap_point,lid_point=sweep_side_gap(bottom_z)
hood_gap,_,_=sweep_side_gap(common_outer+.001)
assert cap_gap>=.30 and hood_gap>3.2,(cap_gap,hood_gap)
levels_below={}
for label,mesh,shift in (("body",body,0),("lid",lid,assembled_lid_z(0))):
    low=[]
    for tri in candidates(mesh,cap_xy[:2],cap_xy[2:]):
        poly=clip_polygon(list(tri),((0,cap_xy[0],1),(0,cap_xy[2],-1),(1,cap_xy[1],1),
                                     (1,cap_xy[3],-1),(2,bottom_z-shift,-1)))
        low.extend(v[2]+shift for v in poly)
    levels_below[label]=max(low) if low else None
assert levels_below["lid"] is None and levels_below["body"]<pcb_top
# The switch housing occupies the hollow underside, not the skirt. The gauge
# accepts a cap hollow ≥16.3 square up through the switch top, excluding the
# intentional stem interface. Internal ribs need a real cap/switch trial.
switch_side=(16.3-15.6)/2-cap_xy_tol
assert switch_side>.14
def area(loop): return abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(loop,loop[1:]+loop[:1])))
def crossings_at(loop,axis,at):
    return [a[1-axis]+(b[1-axis]-a[1-axis])*(at-a[axis])/(b[axis]-a[axis])
            for a,b in zip(loop,loop[1:]+loop[:1]) if (a[axis]>at)!=(b[axis]>at)]
smooth={}
for z in (35,41.98):
    outer=max(raised_contours(z),key=area)
    stations=sorted({-4.1,17,*[y for _,y in outer if -4.1<y<17]})
    flank=[max(crossings_at(outer,1,y)) for y in stations]
    inset=30.4-max(x for x,y in outer)
    slope=(flank[-1]-flank[0])/(stations[-1]-stations[0])
    deviation=max(abs(x-flank[0]-slope*(y-stations[0])) for x,y in zip(flank,stations))
    assert deviation<.012 and .35<slope<.37,("stepped right flank",z,deviation,slope)
    rear_errors=[abs(hypot(x-16.45,y-22)-(13.95-inset)) for x,y in outer if x>16.45 and y>=18]
    assert rear_errors and max(rear_errors)<.05,("rear cable return",z,max(rear_errors))
    r=2.7+inset
    errors=[]
    for a in range(5,90,3):
        x=5.5+r*cos(radians(a)); y=6.4+r*sin(radians(a))
        yy=min(crossings_at(outer,0,x))
        errors.append(abs(hypot(x-5.5,yy-6.4)-r))
    assert max(errors)<.035,("not a single tangent inside fillet",z,max(errors))
    smooth[str(z)]={"right_straight_span_y":[stations[0],stations[-1]],
                    "right_line_deviation":deviation,"rear_arc_radial_error":max(rear_errors),
                    "inside_arc_radial_error":max(errors)}
key_cut=raised_contours(32.45)
errors=[]
for i in range(49):
    t=i/48
    x=kx+2.5+5.2*t
    near=min(v for loop in key_cut for v in crossings_at(loop,0,x) if v>ky)
    errors.append(abs(near-(ky+10.95-1.27*t*t*(3-2*t))))
assert max(errors)<.04,("step on the rear key return",max(errors))
# The two cuts share the wall opposite the amp; probe above and below the lip.
for z in (26,28,31):
    stops=[3*t for t in hits(lid,(11,-10.5,lz(z)),(11,-7.5,lz(z)))]
    assert len(stops)==2 and stops[1]-stops[0]>=1.6,("rear key corner ligament",stops)
px,py=kx,ky+10.55
ledge=[50*t for t in hits(lid,(px,py,lz(0)),(px,py,lz(50)))]
assert len(ledge)==2 and abs(ledge[1]-ledge[0]-2.4)<.005,("thin rear key ledge",ledge)
print("Body/lid, component heights, direct speaker outlet, cap stroke, PCB installation and rear service paths pass.")
if case_only:
    print("Case-only run: horn fit not checked.")
else:
    blockers=check_horn(horn)
    try:
        check_horn_insertion()
        check_bell_to_lid()
    except AssertionError as error:
        blockers.append(str(error))
    if blockers: raise AssertionError("Full product release blocked: "+"; ".join(blockers))
if args.report:
    heights=[]
    def feature(name,label,basis):
        r=min((r for r in stack_report if r["name"]==name),key=lambda r:r["clearance"])
        heights.append({"label":label,"basis":"验收预算："+basis,"height":round(r["top"]-pcb_top,3),
                        **{k:round(r[k],3) for k in ("top","roof","clearance")}})
    pcb_basis="8.80 排母＋2.55 公针肩＋1.60 模块板"
    for spec in (
        ("C3 substrate","C3 模块板面",pcb_basis),
        ("C3 substrate and pin solder","C3 整板焊峰","12.95＋2.00；全板投影"),
        ("C3 RGB LED and populated surface","C3 RGB 灯／芯片／阻容","12.95＋3.00；全板贴片上限，与焊峰取大"),
        ("C3 native Type-C shell","C3 原生 Type-C 母座","12.95＋3.40；不含插头"),
        ("C3 mated USB plug","C3 原生口已插薄头","薄头量规 10×12×4.5，底 Z23.80；顶相对载板 16.90"),
        ("C3 BOOT released","C3 BOOT 松手","12.95＋2.40"),
        ("C3 RESET released","C3 RESET 松手","12.95＋2.40"),
        ("C3 ceramic antenna","C3 陶瓷天线","12.95＋1.80"),
        ("mic Ø16 outline","麦克风模块板面",pcb_basis+"；Ø16 外包络"),
        ("mic ordinary solder","麦克风整板焊峰","12.95＋2.00；覆盖 Ø16"),
        ("mic MEMS and populated surface","麦克风 MEMS／贴片","12.95＋3.00；覆盖 Ø16"),
        ("mic individual protruding solder/pin","麦克风六处焊针","12.95＋2.50；逐针验收"),
        ("amp board outside the plug allowance","功放模块板面",pcb_basis+"＝12.95，取 13.00"),
        ("amp ordinary solder","功放整板焊峰","13.00＋2.00；含邻近键凹盘的板角"),
        ("amp IC and populated surface","功放 IC／阻容","13.00＋3.00；覆盖 20×18.5 全板"),
        ("amp pin solder above the header","功放针列露尖","13.00＋2.50；针列局部上限"),
        ("amp white socket","功放白色喇叭座","13.00＋6.20；本体 5.5×6.6"),
        ("amp mated head","功放已插喇叭头","13.00＋6.20＋7.50；头体 5.2×6.4"),
        ("local amp plug and routed lead envelope","功放插座及线尾","插头／线尾整体量规 8.8×11，顶不超载板上 27.00"),
        ("TF standard","TF 标准 8.5 排母","8.80 排母＋0.70 未坐实＋2.70 肩＋1.80 板＋2.00 焊；6.5 自由针不重复叠加"),
        ("TF+socket","TF 旧 5.0 排母","5.30＋9.30 整针连肩＋1.80 板＋2.00 焊＝18.40，取 18.50；不扣插深"),
        ("external module gauge","外接稳压模块及线／胶","13×17 占位；底 Z9.80、总厚 14.60，顶限 Z24.40"),
        ("short KF350 terminal","J10 矮型端子","载板上 8.80；另查前向进线的完整量规"),
        ("J10 wire end","J10 进线双端","端头各 2×3×2 高；范围 Z14.10–16.10"),
    ): feature(*spec)
    wire_top=max(p[2] for p in wire)+2*wire_r
    heights.append({"label":"喇叭双线外皮峰顶","basis":"短边中央直出，双线竖排，各 Ø1.10；不含检修余线",
                    "height":round(wire_top-pcb_top,3),"top":round(wire_top,3),
                    "roof":round(bridge_roof,3),"clearance":round(min(wire_roof_gap),3)})
    (root/"renders/assembly-clearance.json").write_text(json.dumps({
        "board_sha256":carrier["board_sha256"],"lid_sha256":sha256((root/"lid.stl").read_bytes()).hexdigest(),
        "body_sha256":sha256((root/"body.stl").read_bytes()).hexdigest(),
        "horn_sha256":sha256((root/"horn.stl").read_bytes()).hexdigest(),"pcb_top":pcb_top,
        "rear_pocket":rear_pocket,
        "module_heights":heights,
        "key_sweep":{"skirt_square":cap_size,"xy_allowance_each":cap_xy_tol,"z_allowance_each":cap_z_tol,
                     "height_range":[cap_h_min,cap_h_max],"released_stem_range":[stem_min,stem_max],
                     "engagement_range":[engage_min,engage_max],"travel":travel,"swept_xy":cap_xy,
                     "swept_z":[bottom_z,cap_max_z],"min_lid_side_gap":cap_gap,"closest_cap_xy":cap_point,
                     "closest_lid_xy":lid_point,"min_raised_hood_side_gap":hood_gap,
                     "highest_surfaces_below_skirt":levels_below,"bottom_to_carrier":bottom_z-pcb_top,
                     "accepted_cap_inner_square":16.3,"switch_body_square":15.6,"inner_side_gap":switch_side,
                     "pressed_crown_above_lip":min_released-travel-cap_z_tol-rim_above_pcb},
        "smooth_outlines":{"hood_sections":smooth,"key_return_z":32.45,"key_arc_y_error":max(errors)},
        "lid_profile":{"ordinary_inner":min(v["inner"] for v in ordinary_fields.values()),
                       "ordinary_outer":max(v["outer"] for v in ordinary_fields.values()),
                       "flat_fields":ordinary_fields,"raised_section_z":section_z,
                       "raised_components":len(loops)-1,"connected_bores":1,
                       "key_corner_ligament":stops[1]-stops[0],"key_ledge_thickness":ledge[1]-ledge[0]},
        "speaker_bridge":{"extent_y":[y0,y1],"clear_span_x":[left,right],
                          "min_usable_width":right-left,"min_usable_height":bridge_height,
                          "lower_datum":common_outer,"roof":bridge_roof,
                          "root_gauge_length":10,"root_gauge_width":8,"root_straight":wire[1][0]-root_x,
                          "pair_overhead_clearance":min(wire_roof_gap),
                          "pair_above_common_outer":min(p[2] for p in wire)-2*wire_r-common_outer,
                          "checked_radial_allowance":wire_pad,"bend_radius":round(min(arc_radii),2),
                          "installed_lead_arc_length":wire_length,
                          "bare_arc_max_lift_before_taut":sqrt(wire_length**2-terminal_span**2),
                          "roof_skin_at_neck":neck_skin_min,
                          "seal_band_gauge_width":.36,"seal_band_gauge_height":1.49},
        "speaker_tf":{"tf_top":pcb_top+tf_stack,"speaker_bottom":speaker_back,
                      "speaker_top":actual_seat-.5,"seat":actual_seat,"clearance":speaker_tf_gap,
                      "center":[sx,sy],"horn_mount":[voice_x,voice_y,mount_z],
                      "assembly_peak_z":mount_z+max(v[2] for t in horn for v in t),
                      "roof":tf_roof,
                      "cases":{name:{"stack":height,"top":pcb_top+height,
                                     "roof_clearance":tf_roof-pcb_top-height,
                                     "speaker_clearance":speaker_back-pcb_top-height}
                               for name,height in (("standard",standard_stack),("legacy",tf_stack))},
                      "socket_nominal":8.5,"pin_free":free_pin,"shoulder_nominal":2.5,
                      "board_nominal":1.6,"solder_max":2,"outer_pin_min_required":tip_nominal,
                      "down_facing_cage_gauge":[metal_w,metal_d,metal_drop],
                      "card_sweep_z":[card_z_min,card_z_max],
                      "min_sleeve_wall_sample":min(pod_walls),
                      "wire":wire,"wire_diameter":params["speaker_lead_d"],
                      "overlap":[min(tf_x+tf_dx,sx+15.1)-max(tf_x-tf_dx,sx-15.1),
                                 min(tf_y+tf_dy,sy+10.1)-max(tf_y-tf_dy,sy-10.1)]},
        "stacks":stack_report,
    },indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
