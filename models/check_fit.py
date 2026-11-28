"""Verify exported millimetre geometry, including the air path and printed fits."""
from collections import Counter
import argparse
from math import cos, sin, radians, pi, sqrt, hypot
from pathlib import Path
import struct
from zipfile import ZipFile
from xml.etree import ElementTree as ET
from sync_carrier import interface

root=Path(__file__).resolve().parent
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--case-only",action="store_true",help="Validate body, lid and board while comparing horn variants")
case_only=parser.parse_args().case_only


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


def check_lid_fasteners(body,lid):
    """Measure three vertical M2.5 × 8 joints with the lid seated on the rim."""
    import json
    fields={}
    for line in (root/"carrier-interface.scad").read_text(encoding="utf-8").splitlines():
        name,_,value=line.partition("=")
        if name in ("board_outline","board_sha"):
            fields[name]=json.loads(value.rstrip(";"))
    outline=fields["board_outline"]
    assert fields["board_sha"]==carrier["board_sha256"] and outline==carrier["outline"],"Stale carrier interface"
    edges=list(zip(outline,outline[1:]+outline[:1]))
    head,flange,mouth=19.5,21.9,22.3
    for i,(x,y) in enumerate(((-6.7,-36.6),(36.35,-7.7),(-36,-7.4)),1):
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
            guide=levels(b,3.8*dx,3.8*dy)
            assert guide and abs(guide[0])<.01,(i,"driver guide must start on the bed",guide)
        # Probe both sides on the radial normal where the post and wall are closest.
        d=hypot(x,y); u=(x/d,y/d)
        for z in (mouth+1,29.3,38.2,45.1):
            out=(6*u[0],6*u[1],z)
            post=hits(l,(0,0,z),out); shell=hits(b,(0,0,z),out)
            assert post and len(shell)>=2 and 6*(shell[0]-post[-1])>.46,(i,"post / flute",z)
            assert 6*(shell[-1]-shell[0])>1.3,(i,"exterior wall",z)
            if z==mouth+1:
                assert len(post)==2 and 6*(post[1]-post[0])>1,(i,"insert ligament")
        # With the post not touching the deck, the closed rim must meet the
        # cover on the remaining outer strip, right beside each clamp.
        rx,ry=(41.85-d)*u[0],(41.85-d)*u[1]
        for mesh,sign in ((b,1),(l,-1)):
            contact=hits(mesh,(rx,ry,rim+sign),(rx,ry,rim-sign))
            assert contact and abs(contact[0]-.5)<.01,(i,"rim seat")
        # Bound the entire post section that crosses the PCB during vertical
        # installation, including edges that straddle the top of the carrier.
        post_xy={(px,py) for t in l for px,py,pz in t if pz<=pcb_top}
        for t in l:
            for a,bp in zip(t,t[1:]+t[:1]):
                if (a[2]<pcb_top)!=(bp[2]<pcb_top):
                    k=(pcb_top-a[2])/(bp[2]-a[2])
                    post_xy.add((a[0]+k*(bp[0]-a[0]),a[1]+k*(bp[1]-a[1])))
        post_r=max(hypot(*p) for p in post_xy)
        # Signed containment plus the minimum distance to every finite Edge.Cuts
        # chord also rejects a filled-in relief (whose outer edge could be far away).
        inside=False; nearest=float("inf")
        for (ax,ay),(bx,by) in edges:
            dx,dy=bx-ax,by-ay
            if (ay>y)!=(by>y) and x<ax+(y-ay)*dx/dy:inside=not inside
            if dx or dy:
                k=max(0,min(1,((x-ax)*dx+(y-ay)*dy)/(dx*dx+dy*dy)))
                nearest=min(nearest,hypot(x-ax-k*dx,y-ay-k*dy))
        assert not inside and nearest-post_r>=.55,(i,"PCB / descending post",nearest-post_r)


body,lid,horn=map(load,("body","lid","horn"))
carrier=interface()
anchors=carrier["anchors"]
rim,pcb_top,lid_print_z=47.6,30.9,25.30
def lz(z): return z-rim+lid_print_z
def assembled_lid_z(z): return z+rim-lid_print_z
assert abs(min(p[2] for t in lid for p in t))<.01
# Counter-check shop drawing H2030Y07: 30/20/7 +/-0.2. Use worst-case
# 30.2 x 20.2 and 0.5 glue, with its sounding face toward +Z.
sx,sy=0,22
seat_z=30.9+13+1.5+7.2+.5+18.9
assert sy-10.1>0, "entire speaker must be in the rear semicircle"
for dx,dy in [(15.45,0),(-15.45,0),(0,10.45),(0,-10.45)]:
    assert not hits(lid,(sx+dx,sy+dy,lz(36)),(sx+dx,sy+dy,lz(seat_z-.1)))
for dx,dy in [(1,0),(-1,0),(0,1),(0,-1)]:
    z=lz(seat_z-1)
    roots=hits(lid,(sx,sy,z),(sx+30*dx,sy+30*dy,z))
    assert roots and abs(roots[0]*30-(15.8 if dx else 10.8))<.04
voice_x,voice_y,mount_z=sx,sy,seat_z+4.5
for j in range(24):
    a=j*2*pi/24
    x,y=sx+7*cos(a),sy+7*sin(a)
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
    assert min(v[2] for v in vertices)==0 and max(v[2] for v in vertices)<91.2
    blockers=[]
    if not (abs(mx)<.01 and abs(my-22)<.01):
        blockers.append("socket must be at shell (0,+22) above the rear speaker")
    assert 66.70<max(p[1] for p in vertices)-min(p[1] for p in vertices)<66.76
    if not (abs(mz-57.6)<.01 and abs(seat_z-53.1)<.01):
        blockers.append("original low, direct chamber requires seat Z53.1 / socket Z57.6")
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
    assert all(min(p[2] for p in t)>=3 or max(p[1] for p in t)<-36
               or all(in_spigot(p) for p in t) for t in mesh), "Keyed spigot envelope"

    # True arc-length fraction, local Y/Z and tangent angle. Measure the
    # physical walls directly; no coordinate correction or inverse deformation.
    stations=[(0,0,3,0),(.025,-.0445,4.7117,2.973),(.05,-.1771,6.4189,5.897),
              (.1,-.6987,9.8025,11.599),(.15,-1.5484,13.1191,17.107),(.2,-2.7070,16.3409,22.421),
              (.3,-5.8668,22.4087,32.465),(.4,-10.0002,27.8616,41.731),(.5,-14.9265,32.6122,50.220),
              (.6,-20.4740,36.6219,57.931),(.7,-26.4881,39.8924,64.865),(.8,-32.8366,42.4564,71.021),
              (.9,-39.4113,44.3696,76.399),(.95,-42.7564,45.1042,78.797),(.975,-44.4394,45.4203,79.923),
              (1,-46.1282,45.7040,81)]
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
            lead=(1 if i%2 else -1)*1.8*t*t
            p=(0,y-lead*sb,z+lead*cb)
            a=radians(30*i); u=(cos(a),sin(a)*cb,sin(a)*sb)
            rays=[hits(layer,p,tuple(k+50*sign*d for k,d in zip(p,u))) for sign in (-1,1)]
            assert all(len(ray)>=2 for ray in rays), ("Missing wall",t,i)
            diam.append(tuple(50*(rays[0][j]+rays[1][j]) for j in (0,1)))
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
        contrast=(sum(sum(d) for d in section[1::2])-sum(sum(d) for d in section[::2]))/6
        assert t-.09<contrast/17<t+.04, ("Late petal activation",t)

    # Real front elevation (X,Z), then physical radii projected in the mouth
    # plane: a six-lobed outline is not supposed to have a square bounding box.
    _,y,z,b=stations[-1]
    sb,cb=sin(radians(b)),cos(radians(b))
    lip=[(x,yy,zz) for x,yy,zz in vertices if abs((zz-z)*cb-(yy-y)*sb)<3.6]
    xs,_,zs=zip(*lip)
    assert 82.1<max(xs)-min(xs)<82.7 and 89<max(zs)-min(zs)<90.2 and min(zs)>.8
    print(f"Physical rim {max(xs)-min(xs):.3f} x {max(zs)-min(zs):.3f} mm, "
          f"mouth centre ({mx:.3f},{my+y:.3f},{mz+z:.3f}).",flush=True)
    outline=[(x,(yy-y)*cb+(zz-z)*sb,(zz-z)*cb-(yy-y)*sb) for x,yy,zz in lip]
    for i in range(12):
        c,s=cos(radians(30*i)),sin(radians(30*i))
        section=[(x*c+q*s,h) for x,q,h in outline if abs(q*c-x*s)<.08]
        r0,lead=(44,1.8) if i%2 else (35.5,-1.8)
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
        for t,y,z,b in [(0,0,-1,0),*stations,(1,-54.03,46.96,81)]:
            r=5.8+27*t if petal>=0 else 0
            x=r*cos(a)
            path.append((x,y+r*sin(a)*cos(radians(b)),z+r*sin(a)*sin(radians(b))))
        assert not any(hits(mesh,p,q) for p,q in zip(path,path[1:])), "Obstructed horn"
    if gap<=.4:blockers.append(f"tabletop overhang {max(0,-gap):.3f} mm (margin {gap:+.3f} mm)")
    # The inclined Ø28 capsule enters from outside the case. Its centreline
    # sweeps one vertical parallelogram over ALL 9–12 mm cap heights and 4.3
    # mm of travel. Project onto its horizontal axis: distance to that plane's
    # filled parallelogram is a point–rectangle distance with inclined Z edges.
    kx,ky=anchors["SW1"]; x0,y0=kx-2.5,ky-1.5
    az,el=radians(42),radians(27)
    along=(-sin(az),-cos(az)); slope=sin(el)/cos(el)
    length=(82+y0)/cos(az); pad=sqrt(14**2-3**2)  # 6 mm diameter contact patch
    zlo,zhi=46.9+pad,56.2+pad
    def finger_clear(part,shift,label):
        # Orthogonal coordinates: u along the horizontal approach, v across.
        # In (u,z), the finger axes fill a parallelogram. For each small face
        # or subface, its 3-D AABB encloses it. Reject provably separated boxes
        # with planar SAT lower bounds; split only ambiguous triangles.
        def coords(p):
            x=p[0]+shift[0]-x0; y=p[1]+shift[1]-y0
            return (x*along[0]+y*along[1],-x*along[1]+y*along[0],p[2]+shift[2])
        def clear(tri,depth=0):
            u,v,z=zip(*tri)
            dz=[p[2]-slope*p[0] for p in tri]
            lateral=max(min(v),-max(v),0)
            du=max(0,-max(u),min(u)-length)
            zz=max(0,zlo-max(z),min(z)-(zhi+slope*length))
            normal=max(0,zlo-max(dz),min(dz)-zhi)*cos(el)
            if lateral*lateral+max(du*du+zz*zz,normal*normal)>(14+.4)**2:return
            assert depth<18, ("Common Ø28 finger sweep hits "+label,tri)
            i=max(range(3),key=lambda j:sum((a-b)**2 for a,b in zip(tri[j],tri[j-1])))
            a,b,c=tri[i],tri[i-1],tri[(i+1)%3]; mid=tuple((a[j]+b[j])/2 for j in range(3))
            clear((a,mid,c),depth+1);clear((mid,b,c),depth+1)
        mapped={p:coords(p) for tri in part for p in tri}
        # A vertex inside the rounded tip proves physical interference even
        # before accounting for its shaft, or any extra clearance allowance.
        witness=min(hypot(u,v,max(zlo-z,z-zhi,0)) for u,v,z in mapped.values())
        assert witness>=14, f"Ø28 finger contact intersects {label} by at least {14-witness:.2f} mm"
        for tri in part:clear(tuple(mapped[p] for p in tri))
    for part,shift,label in ((body,(0,0,0),"body"),(lid,(0,0,-lz(0)),"lid"),(mesh,(mx,my,mz),"horn")):
        try:
            finger_clear(part,shift,label)
        except AssertionError as error:
            blockers.append(str(error))
    if blockers:raise AssertionError("Full product release blocked: "+"; ".join(blockers))

if not case_only:check_horn(horn)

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

if not case_only:check_bell_to_lid()
# Tangential 8 mm x radial 4 mm wire slot left of the offset carrier.
for x,y in [(-37.7,5),(-37.7,2),(-37.7,8),(-36.1,5)]:
    assert not hits(body,(x,y,18),(x,y,23))
assert hits(body,(-35.3,5,18),(-35.3,5,23))
face=42.5
def port_xyz(x,r,z):
    return x,r,z
cx,cy=anchors['J1'][0]+7.62,anchors['J1'][1]-10.16
assert not hits(lid,(cx-6.02,cy+1.46,lz(37)),(cx-6.02,cy+1.46,lz(58)))
key_xy=anchors["SW1"]
kx,ky=key_xy
assert ky+9.15<0, "entire 1u cap must be in front of the centreline"
clear_box(lid,(kx-9.15,ky-9.15,lz(35)),(kx+9.15,ky+9.15,lz(58)),"stock 1u cap stroke")
for x,y in ((10.55,0),(-10.55,0),(0,10.55),(0,-10.55)):
    assert hits(lid,(kx+x,ky+y,lz(42)),(kx+x,ky+y,lz(51)))
    assert not hits(lid,(kx+x,ky+y,lz(46.56)),(kx+x,ky+y,lz(60)))
# Lid return inside wall; sample at a tab, away from shell screw bosses.
body_r=((62.5**2+47**2)**.5)/2+3.4
def radial_ray(mesh,z):
    a=radians(43)
    return [t*50 for t in hits(mesh,(0,0,z),(50*cos(a),50*sin(a),z))]
wall_inner=radial_ray(body,46.8)[-2]
tab_outer=radial_ray(lid,lz(rim-.5))[-1]
assert abs(wall_inner-tab_outer-.5)<.05
# Sweep the rectangular corners of a 13 x 7 mm straight Type-C overmould up
# to the carrier J8 lip. The higher native C3 port must NOT be accessible.
for x in (-6.5,0,6.5):
    for z in (32.55-3.5,32.55,32.55+3.5):
        assert not hits(body,port_xyz(x,55,z),port_xyz(x,face,z))
        assert not hits(lid,port_xyz(x,55,lz(z)),port_xyz(x,face+.03,lz(z)))
clear_box(body,(-6.5,face,29.05),(6.5,55,36.05),"fully mated Type-C overmould")
assert hits(lid,(cx,55,lz(41.9)),(cx,cy+10,lz(41.9))) or hits(body,(cx,55,41.9),(cx,cy+10,41.9))
# Native port is covered. At x=0 on the J8 bezel, actually measure its outer
# tangent and prove the metal mouth is flush (+/-0.05 mm), not just coplanar with PCB.
lip=hits(lid,(0,50,lz(38)),(0,35,lz(38)))
assert lip and abs(50-15*lip[0]-face)<.05
clear_box(body,(-7,38.85,29.3),(7,42.5,54),"tab insertion from above")
clear_box(lid,(-4.52,40.2,-1),(4.52,42.5,lz(34.27)),"lid lowering past installed USB shell")
check_lid_fasteners(body,lid)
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
# Sweep the entire 47 x 62.5 x 16.5 pack/cover rearward, with allowances
# for the seller's +1 mm size tolerance, tape, and sliding clearance.
clear_box(body,(-24.5,-32.25,.8),(24.5,98,19.1),"rear battery slide")
for x,y in [(0,-1),(-1,0),(1,0)]:
    span=hits(body,(0,0,2),(50*x,50*y,2))
    assert len(span)>=2 and abs(span[-1]*50-body_r)<.03 and (span[-1]-span[0])*50>1.8
# Convert component stack heights,
# measured from the carrier top, into this print's coordinates (never from deck).
def lid_height(h):return lz(pcb_top+h)
def clear_stack(label,cx,cy,dx,dy,height,margin):
    clear_box(lid,(cx-dx,cy-dy,-1),(cx+dx,cy+dy,lid_height(height+margin)),label)
clear_stack("C3+native plug",cx,cy+1.2,9.2,13.4,20,1.15)
ax,ay=anchors["J3"][0]-7.5,anchors["J3"][1]+7.62
clear_stack("amp+terminals+wire",ax,ay,10.25,10.75,8.7+15+10,1.4)
mic_x=(anchors["J6"][0]+anchors["J7"][0])/2
mic_y=anchors["J6"][1]-2.54
assert mic_y+8<0, "entire microphone envelope must be in the front semicircle"
clear_stack("mic+socket",mic_x,mic_y,5.6,5.6,8.7+7.5,1.5)
for i in range(16):
    x=-8+i
    dy=sqrt(8**2-min(abs(x),abs(x+1))**2)
    clear_stack("mic Ø16 allowance",mic_x+x+.5,mic_y,.5,dy,8.7+7.5,1.5)
clear_stack("battery clamp",anchors["J10"][0]-2.54,anchors["J10"][1]-.3,5.08,4.9,13.8,1.5)
clear_stack("C1 electrolytic",anchors["C1"][0]+1.25,anchors["C1"][1],3.15,3.15,11.2,1.5)
clear_stack("TF+socket",anchors["J4"][0]+7.75,anchors["J4"][1]+6.35,9.25,9.25,13,1.2)
# Lowest face of the speaker behind the shoulder, not merely the plastic roof.
seat_hits=hits(lid,(sx-14.4,sy,0),(sx-14.4,sy,60))
actual_seat=assembled_lid_z(seat_hits[0]*60)
speaker_back=actual_seat-7.2-.5
assert abs(actual_seat-seat_z)<.04 and speaker_back-(pcb_top+13)>=1.45
clear_box(lid,(sx-15.1,sy-10.1,lz(speaker_back)),(sx+15.1,sy+10.1,lz(actual_seat-.01)),"max-size face-up speaker")
assert sy-10.1>ay+10.5 and sy-10.1>mic_y+8, "high module overlaps rear speaker"
# Check the whole 21.6 mm key surround from the actual mesh, not a single ray.
clear_box(lid,(kx-10.8,ky-10.8,lid_height(15.65)),(kx+10.8,ky+10.8,lz(65)),"high lip around key")
rim_above_pcb=assembled_lid_z(max(60*t for t in hits(lid,(kx+10.55,ky,0),(kx+10.55,ky,60))))-pcb_top
min_released=14.8+9-3.5
assert abs(rim_above_pcb-15.6)<.06 and min_released-4.3-rim_above_pcb>.35
# A rounded fingertip contacts the cap 3 mm to the left of its centre, still
# well within its flat top. Sweep it down to the lowest bottomed height.
fx,fy=kx-3.1,ky
finger_r=14
finger_floor=pcb_top+min_released-4.3
for n in range(24):
    a=finger_r*(n/12-1);b=finger_r*((n+1)/12-1)
    for j in range(24):
        u=finger_r*(j/12-1);v=finger_r*((j+1)/12-1)
        rr=min(abs(a),abs(b))**2+min(abs(u),abs(v))**2
        if rr>=finger_r**2:continue
        low=lz(finger_floor+finger_r-sqrt(finger_r**2-rr))
        clear_box(lid,(fx+a,fy+u,low),(fx+b,fy+v,lz(89.5)),"rounded finger over lid")
height=mount_z+max(v[2] for t in horn for v in t)
assert abs(height-167.29)<.08,("installed full-depth horn height",height)
print(f"Keycap above local cover: >= {min_released-rim_above_pcb:.1f} mm released, "
      f"{min_released-4.3-rim_above_pcb:.1f} mm bottomed.")
print("Body/lid, component heights, direct speaker outlet, cap stroke, PCB installation and rear service paths pass.")
if case_only:print("Case-only run: the bell and its installed clearances have not been accepted.")
