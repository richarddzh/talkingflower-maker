"""Verify exported millimetre geometry, including the air path and printed fits."""
from collections import Counter, defaultdict
import argparse
from hashlib import sha256
import json
from math import cos, sin, radians, pi, sqrt, hypot, fsum, isfinite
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
        assert any(normal), f"{name} contains zero-area faces"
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


def check_bearing_seam(name, triangles, z=24.5):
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
    if name == "body":
        def oriented(tri):
            return min(tri, tri[1:] + tri[:1], tri[2:] + tri[:2])
        assert {oriented(t) for t in triangles} == {oriented(t) for t in indexed}, \
            "body.3mf must preserve the exact oriented STL triangles"
        check_bearing_seam("body.stl", triangles)
        check_bearing_seam("body.3mf", indexed)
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
    floor,head,flange,mouth=19.5,22.1,24.5,24.9
    former_front=(-6.7,-36.6)
    assert not hits(lid,(*former_front,lz(21)),(*former_front,lz(44.05))), "old front lid post"
    assert hits(body,(*former_front,19.46),(*former_front,22.0)), "old front screw passage"
    for i,(x,y) in enumerate(((35.1,-5.1),(-35.1,-5.1)),2):
        assert y+3.4<-32.25 or abs(x)-3.4>24.5, "Tool vs glued pack / rear cover sweep"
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
            assert len(planes)==2 and abs(planes[0]-mouth-7)<.01 and planes[1]-planes[0]>=1.5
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
        for z in (mouth+1,29.3,38.2,joint_z-.5):
            out=(6*u[0],6*u[1],z)
            shell=hits(b,(0,0,z),out)
            post=[t for t in hits(l,(0,0,z),out) if shell and t<shell[0]]
            assert post and len(shell)>=2 and 6*(shell[0]-post[-1])>.32,(i,"post / flute",z)
            assert 6*(shell[-1]-shell[0])>=.97,(i,"wall beside fastener",z)
            if z==mouth+1:
                assert len(post)==2 and 6*(post[1]-post[0])>.90,(i,"insert ligament")
        # With the post not touching the deck, the closed rim must meet the
        # cover on the remaining outer strip, right beside each clamp.
        rx,ry=(39.65-d)*u[0],(39.65-d)*u[1]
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
carrier=interface()
anchors=carrier["anchors"]
rim,pcb_top,lid_print_z=47.6,30.9,22.70
joint_z=44.1
skirt_drop=7.6
skirt_wall=1.2
skirt_gap=.30
def lz(z): return z-rim+lid_print_z
def assembled_lid_z(z): return z+rim-lid_print_z
assert abs(min(p[2] for t in lid for p in t))<.01
# Counter-check shop drawing H2030Y07: 30/20/7 +/-0.2. Use worst-case
# 30.2 x 20.2 and 0.5 glue, with its sounding face toward +Z.
sx,sy=0,22
seat_z=49.7
assert sy-10.1>0, "entire speaker must be in the rear semicircle"
for dx,dy in [(15.45,0),(-15.45,0),(0,10.45),(0,-10.45)]:
    assert not hits(lid,(sx+dx,sy+dy,lz(36)),(sx+dx,sy+dy,lz(seat_z-.1))),("speaker insertion",dx,dy)
for dx,dy in [(1,0),(-1,0),(0,1),(0,-1)]:
    z=lz(seat_z-1)
    roots=hits(lid,(sx,sy,z),(sx+30*dx,sy+30*dy,z))
    assert roots and abs(roots[0]*30-(15.8 if dx else 10.8))<.04
voice_x,voice_y,mount_z=2.5,23.5,seat_z+1.95
horn_scale=.86
# The flat deck and the collar root must form an unbroken roof outside the throat.
for deg in range(0,360,5):
    a=radians(deg)
    for r in (11.75,12,12.25,12.5,12.75,13,13.25,13.5):
        x,y=voice_x+r*cos(a),voice_y+r*sin(a)
        levels=[47+12*t for t in hits(lid,(x,y,lz(47)),(x,y,lz(59)))]
        assert any(b-a>=1.2 for a,b in zip(levels[::2],levels[1::2])), \
            ("insufficient solid roof around horn collar",deg,r,levels)
for j in range(24):
    a=j*2*pi/24
    x,y=voice_x+7*horn_scale*cos(a),voice_y+7*horn_scale*sin(a)
    assert not hits(lid,(x,y,lz(seat_z-1)),(x,y,lz(mount_z+4))),("blocked vertical outlet",x,y)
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
    clear_box(mounted,(kx-10.15,ky-10.15,35),(kx+10.15,ky+10.15,57.2),"stock cap sweep / horn")
    # Check there is open space above the tray leading in from the front.
    for solid,dz in ((body,0),(lid,lz(0)),(mounted,0)):
        clear_box(solid,(kx-8,ky-28,47.+dz),(kx+8,ky-1,54.+dz),"open front approach")
    return blockers


def check_flower_profile(mesh):
    # Remove the common print scale for the shallow six-petal profile gauges.
    vertices={v for t in mesh for v in t}
    # First crossings at these undeformed bore stations also probe the bow roots.
    for z,bore in ((8,8.40),(9,8.78),(10,9.17),(11,9.57),(12,9.96),(13,10.34),(14,10.72),(15,11.08)):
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
    for z in (.05,1.50,1.60,2.95):
        for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):
            bores=[t*12 for t in hits(mesh,(0,0,z),(12*dx,12*dy,z))]
            expected=10.25 if dy==1 and z<1.55 else 8.8
            assert len(bores)==2 and abs(bores[0]-7.25)<.01 and abs(bores[1]-expected)<.01
    sides=[4*t-2 for t in hits(mesh,(-2,9.5,.75),(2,9.5,.75))]
    ends=[3*t-1 for t in hits(mesh,(0,9.5,-1),(0,9.5,2))]
    assert len(sides)==2 and max(abs(x-y) for x,y in zip(sides,(-1.3,1.3)))<.005
    assert len(ends)==2 and max(abs(x-y) for x,y in zip(ends,(0,1.55)))<.005
    def in_spigot(p):
        x,y,z=p
        return hypot(x,y)<8.801 or (abs(x)<1.301 and 8.549<y<10.251 and -.001<z<1.551)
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
            r=5.8+27*t if petal>=0 else 0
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
    clear_box(pocket, (x-key_half-.15, y+pin_r-.3, seat-.25),
              (x+key_half+.15, y+key_back+.35, top), "horn rear key / full insertion")
    r = pin_r + .18
    for i in range(192):
        a, b = r*(i/96-1), r*((i+1)/96-1)
        h = sqrt(r*r - min(abs(a), abs(b))**2)
        clear_box(pocket, (x+a, y-h, seat+.002), (x+b, y+h, top), "horn round spigot / full insertion")


cx,cy=anchors['J1'][0]+7.62,anchors['J1'][1]-10.16
assert hits(lid,(cx-6.02,cy+1.46,lz(37)),(cx-6.02,cy+1.46,lz(58))), "BOOT stays inside the closed lid"
key_xy=anchors["SW1"]
kx,ky=key_xy
assert ky+9.15<0, "entire 1u cap must be in front of the centreline"
clear_box(lid,(kx-9.15,ky-9.15,lz(35)),(kx+9.15,ky+9.15,lz(58)),"stock 1u cap stroke")
clear_box(body,(kx-9.15,ky-9.15,35),(kx+9.15,ky+9.15,58),"cap stroke / body wall")
for x,y in ((10.55,0),(-10.55,0),(0,10.55),(0,-10.55)):
    assert hits(lid,(kx+x,ky+y,lz(42)),(kx+x,ky+y,lz(51)))
    assert not hits(lid,(kx+x,ky+y,lz(46.56)),(kx+x,ky+y,lz(60))), \
        ("raised lid intersects the key-tray perimeter",kx+x,ky+y)
body_r=41.7
case_r=body_r-skirt_wall-skirt_gap
case_wall=1.55
def radial_ray(mesh,z,angle):
    a=radians(angle)
    return [t*50 for t in hits(mesh,(0,0,z),(50*cos(a),50*sin(a),z))]


def check_cover_lap():
    assert max(hypot(x,y) for tri in body for x,y,z in tri)<=case_r+.012, \
        "body exceeds the skirt fit envelope"
    min_gap=float("inf")
    for angle in range(0,360,3):
        for z in (joint_z-2.5,joint_z-.5):
            shell=radial_ray(body,z,angle)
            skirt=radial_ray(lid,lz(z),angle)
            assert len(shell)>=2 and len(skirt)>=2,("continuous lap",angle,z,shell,skirt)
            gap=skirt[-2]-shell[-1]
            assert gap>=skirt_gap-.025 and skirt[-1]-skirt[-2]>=skirt_wall-.025,(angle,z,gap,skirt)
            assert shell[-1]-shell[-2]>=.97,("sidewall",angle,z,shell)
            below=radial_ray(body,joint_z-5,angle)
            assert below and abs(shell[-1]-below[-1])<.025,("body must not use a neck",angle)
            min_gap=min(min_gap,gap)
        # A lead-in increases clearance at the entry; it does not pinch the neck.
        lead=radial_ray(lid,lz(joint_z-skirt_drop+.1),angle)
        shell=radial_ray(body,joint_z-skirt_drop+.1,angle)
        assert len(lead)>=2 and lead[-2]-shell[-1]>skirt_gap+.075,("skirt lead-in",angle)
    print(f"Cover lap: {skirt_drop:.1f} mm, minimum radial clearance {min_gap:.3f} mm.")


check_cover_lap()
(x,y),(X,Y)=carrier["power_module_xy"]
assert (X-x,Y-y)==(13,17)
plug_y=cy+11.75
cable=[(cx,plug_y+12,45.55),(cx,18,45.55),(-26,21,41),(-29,18,32),(-29,15,23),(-29,15,8),
       (-33,15,5.25),(-50,15,5.25)]
assert all(min(a[1],b[1])-1.5>max(p[1] for p in carrier["outline"])
           for a,b in zip(cable,cable[1:]) if min(a[2],b[2])-1.5<=pcb_top), "USB cable vs PCB edge"
assert all(max(a[0],b[0])+1.5<-24.15 for a,b in zip(cable,cable[1:])
           if min(a[2],b[2])-1.5<19.1), "USB cable vs battery / slide envelope"
for solid,dz in ((body,0),(lid,lz(0))):
    clear_box(solid,(x,y,29.3+dz),(X,Y,43.9+dz),"13 x 17 x 14.6 mm power module gauge")
    for a,b in zip(cable,cable[1:]):
        steps=int(hypot(*(v-u for u,v in zip(a,b)))/.3)+1
        pts=[tuple(u+(v-u)*i/steps for u,v in zip(a,b)) for i in range(steps+1)]
        for p,q in zip(pts,pts[1:]):
            clear_box(solid,tuple(min(u,v)-1.5+d for u,v,d in zip(p,q,(0,0,dz))),
                      tuple(max(u,v)+1.5+d for u,v,d in zip(p,q,(0,0,dz))),"3 mm USB cable to lower bay")
clear_box(body,(-31.5,10,19.3),(-26.5,20,22.1),"USB plug through the horizontal divider")
clear_box(body,(-44,10,2.75),(-26.1,20,7.75),"USB plug through the lower sidewall")
for x in (-8,0,8):
    for z in (35,41):
        assert len(hits(body,(x,37,z),(x,43,z)))==2, ("former rear USB notch must be closed",x,z)
clear_box(body,(-14.5,33,19),(-10.5,35.3,23.2),"battery tail feedthrough for two loose leads")
for x,y in ((-36.6,5),(-36,12.5)):
    assert hits(body,(x,y,21),(x,y,23)), ("former battery side holes must be filled",x,y)
for solid,dz in ((body,0),(lid,lz(0))):
    clear_box(solid,(4,21,19.6+dz),(20,46,28.8+dz),"rear finger access above the battery switch")
assert all(y<21 for _,y in carrier["outline"]), "finger access vs PCB"
assert 28.8<29.3, "finger access vs bottom of the power-module envelope"
for solid,dz in ((body,0),(lid,lz(0))):
    clear_box(solid,(cx-5,plug_y,43.3+dz),(cx+5,plug_y+12,47.8+dz),"10 x 12 x 4.5 mm native USB plug")
print("Mapped 3 mm cable and slim plug envelopes; actual plug and bend radius require trial fit.")
check_lid_fasteners(body,lid)
assert anchors["H2"]==[7.5,7.5]
for old_y in (21.85,12,.55):
    assert not hits(body,(5.2,old_y,22),(5.2,old_y,30)), "Old PCB nut pillar still present"
for x,y in (anchors[r] for r in ("H1","H2","H3")):
    assert not hits(body,(x,y,28),(x,y,47))
    assert hits(body,(x+3,y,28),(x+3,y,47))
    for z,radius in ((28,2.35),(23,1.4)):
        for dx,dy in ((1,0),(0,1),(-1,0),(0,-1)):
            walls=hits(body,(x,y,z),(x+4*dx,y+4*dy,z))
            assert walls and abs(4*walls[0]-radius)<.01,("H nut socket",x,y,z,dx,dy,walls)
    for dx,depth in ((1.85,5.2),(1.2,7)):
        levels=hits(body,(x+dx,y,29.3+.1),(x+dx,y,21.9))
        assert levels and abs(7.5*levels[0]-.1-depth)<.01,("H bore depth",x,y,depth)
# The rounded pack envelope has its actual worst-case length along the centre
# strip; sweep the corners with circumscribed half-mm strips.
for i in range(-120,121):
    x0=max(-24.15,i*.2-.1)
    x1=min(24.15,i*.2+.1)
    d=max(0,min(abs(x0),abs(x1))-22.15) if x0*x1>0 else 0
    front=-29.1-sqrt(4-d*d)
    clear_box(body,(x0,front+.02,.8),(x1,98,19.1),"rounded battery / rear slide")
for x,y in [(0,-1),(-1,0),(1,0)]:
    span=hits(body,(0,0,2),(50*x,50*y,2))
    expected=case_r-1.7*(1-sin(radians(90*2/13)))
    expected=min(expected,38.5) if y<0 else expected
    assert len(span)>=2 and expected-.025<=span[-1]*50<=case_r-.4 and (span[-1]-span[0])*50>=1.57
    upper=hits(body,(0,0,13.2),(50*x,50*y,13.2))
    target=38.5 if y<0 else case_r
    assert upper and abs(upper[-1]*50-target)<.03
for angle in range(0,360,3):
    if 48<=angle<=132 or 174<=angle<=200 or angle>=340: continue  # Battery exit and tool cutouts.
    # At the USB exit only the lower wall samples passing through the window are absent.
    heights=[z for z in (.6,2.,5.,8.,12.,16.,19.,25.,32.,39.,43.6)
             if not (147<=angle<=165 and 2.25<z<8.25)]
    spans=[radial_ray(body,z,angle) for z in heights]
    assert all(spans),("taper sampling",angle)
    radii=[s[-1] for s in spans]
    assert all(a<=b+.025 for a,b in zip(radii,radii[1:])),("body expands towards its foot",angle,radii)
for side in (-1,1):
    a=(side*22.3,-29.25)
    n=(a[0]/hypot(*a),a[1]/hypot(*a))
    for z in (.6,2.,5.,12.):
        hits_corner=hits(body,(*a,z),(a[0]+5*n[0],a[1]+5*n[1],z))
        assert len(hits_corner)==2 and 5*(hits_corner[-1]-hits_corner[0])>=1.28,"battery corner wall"
# Convert component stack heights,
# measured from the carrier top, into this print's coordinates (never from deck).
def lid_height(h):return lz(pcb_top+h)
stack_report=[]


def clipped_roof(mesh,x,y,X,Y):
    """Minimum height of the actual lid surface inside the entire plan envelope."""
    heights=[]
    for tri in mesh:
        if max(p[0] for p in tri)<x or min(p[0] for p in tri)>X or max(p[1] for p in tri)<y or min(p[1] for p in tri)>Y:
            continue
        polygon=list(tri)
        for axis,limit,keep in ((0,x,1),(0,X,-1),(1,y,1),(1,Y,-1)):
            clipped=[]
            for a,b in zip(polygon,polygon[1:]+polygon[:1]):
                inside=(a[axis]-limit)*keep>=0
                if inside: clipped.append(a)
                if inside!=((b[axis]-limit)*keep>=0):
                    fraction=(limit-a[axis])/(b[axis]-a[axis])
                    clipped.append(tuple(u+(v-u)*fraction for u,v in zip(a,b)))
            polygon=clipped
        heights.extend(p[2] for p in polygon)
    if not heights:
        raise ValueError(f"No lid surface over {(x,y,X,Y)}")
    return assembled_lid_z(min(heights))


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
clear_stack("C3 substrate and pin solder",cx,cy,9.1,11.85,c3_board+1,.75)
clear_stack("C3 mated USB plug",cx,plug_y+6,5,6,47.8-pcb_top,.25)
power_min,power_max=carrier["power_module_xy"]
clear_stack("external module gauge",sum((power_min[0],power_max[0]))/2,
            sum((power_min[1],power_max[1]))/2,6.5,8.5,13,0)
for i in range(37):
    a,b=cx-9.1+i*.5,min(cx+9.1,cx-8.6+i*.5)
    d=max(0,cx-8.05-b,a-cx-8.05)
    reach=10.8+sqrt(max(0,1.05**2-d*d))
    clear_box(body,(a,cy-reach,pcb_top),(b,cy+reach,pcb_top+c3_board+1.75),"C3 / full reduced body")
clear_stack("C3 native Type-C shell",cx,cy+9.25,4.6,4.1,c3_board+3.4,1.0)
for dx,name in ((-5.2,"BOOT"),(5.2,"RESET")):
    clear_stack(f"C3 {name} released",cx+dx,cy+1.3,2.1,2.6,c3_board+2.4,.9)
clear_stack("C3 ceramic antenna",cx,cy-10.65,3.6,1.05,c3_board+1.8,1.1)
ax,ay=anchors["J3"][0]-7.5,anchors["J3"][1]+7.62
clear_stack("amp board outside the plug allowance",ax,ay,10,9.25,13,.8)
clear_stack("amp pin solder above the header",ax+7.5,ay,1.25,8.8,15.5,.8)
clear_stack("local amp plug and routed lead envelope",ax-6.05,ay+.05,4.4,5.5,27,1.1)
mic_x=(anchors["J6"][0]+anchors["J7"][0])/2
mic_y=anchors["J6"][1]-2.54
assert mic_y+8<0, "entire microphone envelope must be in the front semicircle"
def cover_top(x,y):
    return max(assembled_lid_z(t*70) for t in hits(lid,(x,y,0),(x,y,70)))
for x,y in ((cx,cy),(mic_x+2.5,mic_y),(-21,9),(24,18),(0,38),(-19,22),(19,28),(0,8)):
    assert abs(cover_top(x,y)-50.7)<.025,("common lid plane outside the collar reinforcement",x,y)
assert abs(cover_top(ax-6.05,ay+.05)-61.5)<.025,"local amp plug roof"
mic_board=socket_max+2.55+1.0
for i in range(16):
    x=-8+i
    dy=sqrt(8**2-min(abs(x),abs(x+1))**2)
    clear_stack("mic Ø16 outline",mic_x+x+.5,mic_y,.5,dy,mic_board,.8)
for x,y in carrier["pads"]["J6"]+carrier["pads"]["J7"]:
    clear_stack("mic individual protruding solder/pin",x,y,.95,.95,mic_board+2.5,.9)
tx,ty=anchors["J10"]
clear_stack("short KF350 terminal",tx+1.75,ty+.05,3.95,3.45,8.8,1.5)
for x in (tx,tx+3.5):
    # Check the final 3 mm of flexible lead before the front-facing entry.
    for solid,dz in ((body,0),(lid,lz(0))):
        clear_box(solid,(x-1,ty-6.4,33.6+dz),(x+1,ty-3.4,35.6+dz),"front-facing terminal wire entry")
(tf_a,*_,tf_b)=carrier["pads"]["J4"]
tf_x,tf_y=(tf_a[0]+tf_b[0])/2,tf_a[1]+carrier["tf_center_from_row"]
tf_dx,tf_dy=(d/2 for d in carrier["tf_size"])
tf_stack=carrier["tf_stack"]
clear_stack("TF+socket",tf_x,tf_y,tf_dx,tf_dy,tf_stack,1.2)
clear_box(body,(tf_x-tf_dx,tf_y-tf_dy,pcb_top+4.7),
          (tf_x+tf_dx,tf_y+tf_dy,pcb_top+tf_stack),"TF V3 module against lower shell")
hx,hy=anchors["H2"]
# The card slot can overhang the screw in plan; its lower face must clear the head.
clear_box(body,(hx-2.5,hy-2.5,29.32),(hx+2.5,hy+2.5,pcb_top+2.5),"rear PCB screw head above the new column")
assert 2.5<4.7, "TF V3 underside above the rear screw head"
assert tf_x-6.25>cx+5, "TF rear insertion path vs native USB plug"
tf_mouth_y=tf_y+tf_dy
clear_box(body,(tf_x-6.25,tf_mouth_y,36.5),(tf_x+6.25,tf_mouth_y+15.2,39),
          "TF rear insertion and removal with lid off")
clear_box(body,(tf_x-6.25,tf_mouth_y,39),(tf_x+6.25,tf_mouth_y+15.2,52),
          "TF access from above with lid off")
# Lowest face of the speaker behind the shoulder, not merely the plastic roof.
seat_hits=hits(lid,(sx-14.4,sy,0),(sx-14.4,sy,60))
actual_seat=assembled_lid_z(seat_hits[0]*60)
speaker_back=actual_seat-7.2-.5
speaker_tf_gap=speaker_back-(pcb_top+tf_stack)
assert abs(actual_seat-seat_z)<.04 and speaker_tf_gap>=.55
print(f"TF V3 vs speaker: {speaker_tf_gap:.2f} mm vertical clearance between design gauges.")
clear_box(lid,(sx-15.1,sy-10.1,lz(speaker_back)),(sx+15.1,sy+10.1,lz(actual_seat-.01)),"max-size face-up speaker")
# Front-right lead exit to the white amp plug. Reserve the route above the module gauges.
assert pcb_top+tf_stack<43 and pcb_top+13<44.2
clear_box(lid,(12.1,9.5,lz(46)),(15.1,11.9,lz(48.6)),"speaker lead relief below glue shoulder")
clear_box(lid,(13,3,lz(44.2)),(16,11.9,lz(47.8)),"speaker lead corridor to amp plug")
amp_port_x,amp_port_y=ax-6.05,ay+.05
# The lower route overlaps the plug envelope; keep the two-lead gauge below the glue shoulder.
for mesh,dz in ((body,0),(lid,lz(0))):
    clear_box(mesh,(amp_port_x-1,amp_port_y,45.6+dz),
              (amp_port_x+1,3.5,47.7+dz),"speaker lead corridor enters amp connector envelope")
power_overlap_x=min(power_max[0],sx+15.1)-max(power_min[0],sx-15.1)
power_overlap_y=min(power_max[1],sy+10.1)-max(power_min[1],sy-10.1)
if power_overlap_x>0 and power_overlap_y>0:
    print(f"Power gauge under speaker: an inner {power_overlap_x:.2f} mm strip must stay below Z{pcb_top+tf_stack:.2f}.")
assert sy-10.1>ay+9.25 and sy-10.1>mic_y+8, "high module overlaps rear speaker"
# Check the whole cap plus a 1.15 mm band; don't probe outside the rounded key well.
clear_box(lid,(kx-10.3,ky-10.3,lid_height(15.65)),(kx+10.3,ky+10.3,lz(65)),"high lip around key")
rim_above_pcb=assembled_lid_z(max(60*t for t in hits(lid,(kx+10.55,ky,0),(kx+10.55,ky,60))))-pcb_top
min_released=14.8+9-3.5
assert abs(rim_above_pcb-15.6)<.06 and min_released-4.3-rim_above_pcb>.35
# Probe the shared chord away from the rounded shoulders. The tray reaches
# the outer edge with its full floor thickness, not a tapering sliver.
n=(0.,-1.)
t=(-n[1],n[0])
for u in (-8,-4,0,4,8):
    x,y=(36.9*n[i]+u*t[i] for i in range(2))
    levels=[60*v for v in hits(lid,(x,y,0),(x,y,60))]
    assert len(levels)==2 and abs(levels[1]-levels[0]-2.4)<.02,("tray edge thickness",u,levels)
    def chord_intersections(mesh,z):
        lo=[36*n[i]+u*t[i] for i in range(2)]
        hi=[44*n[i]+u*t[i] for i in range(2)]
        return [36+8*v for v in hits(mesh,(*lo,z),(*hi,z))]
    wall_span=chord_intersections(body,joint_z-4.2)
    tray_span=chord_intersections(lid,lz(joint_z+1))
    assert len(wall_span)==2 and abs(wall_span[1]-wall_span[0]-case_wall)<.03,("chord wall",u,wall_span)
    assert tray_span and abs(tray_span[-1]-wall_span[-1]-1.5)<.025 and abs(tray_span[-1]-40.0)<.025
print(f"Keycap above local cover: >= {min_released-rim_above_pcb:.1f} mm released, "
      f"{min_released-4.3-rim_above_pcb:.1f} mm bottomed.")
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
    (root/"renders/assembly-clearance.json").write_text(json.dumps({
        "board_sha256":carrier["board_sha256"],"lid_sha256":sha256((root/"lid.stl").read_bytes()).hexdigest(),
        "pcb_top":pcb_top,
        "speaker_tf":{"tf_top":pcb_top+tf_stack,"speaker_bottom":speaker_back,
                      "speaker_top":actual_seat-.5,"seat":actual_seat,"clearance":speaker_tf_gap,
                      "overlap":[min(tf_x+tf_dx,sx+15.1)-max(tf_x-tf_dx,sx-15.1),
                                 min(tf_y+tf_dy,sy+10.1)-max(tf_y-tf_dy,sy-10.1)]},
        "stacks":stack_report,
    },indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
