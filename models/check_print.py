"""Inspect final binary STL surfaces for self-intersections and thin opposing walls."""
from collections import defaultdict
from math import floor, hypot
from pathlib import Path
import struct


def sub(a,b):
    return a[0]-b[0],a[1]-b[1],a[2]-b[2]


def dot(a,b):
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]


def cross(a,b):
    return a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]


def edges(t):
    return ((t[0],t[1]),(t[1],t[2]),(t[2],t[0]))


def intersects(a,b):
    # Shared edges cannot cross unless the triangles lie on the same plane.
    def normal(t):
        return cross(sub(t[1],t[0]),sub(t[2],t[0]))
    na=normal(a)
    distances=[dot(na,sub(p,a[0])) for p in b]
    if not any(distances):
        # Convex coplanar triangles must have disjoint interiors. Also catch
        # a T junction or overlapping edge not expressed by shared vertices.
        for t,s in ((a,b),(b,a)):
            n=normal(t)
            for p,q in edges(t):
                axis=cross(n,sub(q,p))
                d=[dot(axis,sub(r,p)) for r in s]
                if max(d)<0:
                    return False
                if max(d)==0:
                    u=sub(q,p)
                    extent=dot(u,u)
                    line=[r for r,v in zip(s,d) if v==0]
                    coords=[dot(sub(r,p),u) for r in line]
                    if max(coords)<0 or min(coords)>extent:
                        return False
                    if max(coords)==0:
                        return p not in line
                    if min(coords)==extent:
                        return q not in line
                    return set(line)!={p,q}
        return True
    if all(d>0 for d in distances) or all(d<0 for d in distances):
        return False
    if sum(p in a for p in b)>=2:
        return False
    for t,s,n in ((a,b,na),(b,a,normal(b))):
        for p,q in edges(s):
            if p in t or q in t:
                continue
            if dot(n,sub(p,t[0]))*dot(n,sub(q,t[0]))>0:
                continue
            u=sub(q,p)
            side=[dot(u,cross(sub(x,p),sub(y,p))) for x,y in edges(t)]
            if any(side) and (min(side)>=0 or max(side)<=0):
                return True
    return False


def cells(points):
    x,y,z=[range(floor(min(q)/2),floor(max(q)/2)+1) for q in zip(*points)]
    return ((i,j,k) for i in x for j in y for k in z)


def inspect(path):
    triangles=[(r[3:6],r[6:9],r[9:12]) for r in struct.iter_unpack("<12fH",path.read_bytes()[84:])]
    # Binary STL coordinates are exact dyadic fractions. One common denominator
    # lets all intersection signs use integer arithmetic, including coplanar faces.
    points={p for t in triangles for p in t}
    scale=max(x.as_integer_ratio()[1] for p in points for x in p)
    exact={p:tuple(int(x*scale) for x in p) for p in points}
    integer=[tuple(exact[p] for p in t) for t in triangles]
    boxes=[tuple((min(q),max(q)) for q in zip(*t)) for t in triangles]
    bins=defaultdict(list)
    planes=[]
    for i,t in enumerate(triangles):
        keys=list(cells(t))
        for j in {j for key in keys for j in bins[key]}:
            if any(h<x or y<l for (l,h),(x,y) in zip(boxes[i],boxes[j])):
                continue
            assert not intersects(integer[i],integer[j]),(path.name,"self-contact",t,triangles[j])
        for key in keys:
            bins[key].append(i)
        a,b,c=t
        u,v=sub(b,a),sub(c,a)
        n=cross(u,v)
        size=hypot(*n)
        assert size>=2e-8,(path.name,"tiny face",t)
        planes.append((a,u,v,tuple(x/size for x in n)))
    # Sample the centroid and three near-corner points. Exclude tangential
    # neighbours on rolled edges; this is not a continuous thickness proof.
    probes=((1/3,1/3),(.05,.05),(.9,.05),(.05,.9))
    for a,u,v,n in planes:
        for r,s in probes:
            p=tuple(x+r*y+s*z for x,y,z in zip(a,u,v))
            end=tuple(x-1.6*y for x,y in zip(p,n))
            for key in cells((p,end)):
                for j in bins[key]:
                    b,h,g,m=planes[j]
                    cosine=dot(n,m)
                    if cosine>-.86:
                        continue
                    q=sub(p,b)
                    distance=dot(q,m)/cosine
                    if not 0<distance<1.6-1e-5:
                        continue
                    w=cross(n,g)
                    det=dot(h,w)
                    f=dot(q,w)/det
                    if 0<=f<=1 and 0<=dot(n,cross(q,h))/det<=1-f:
                        raise ValueError((path.name,"thin wall",p,distance))
    print(f"{path.name}: {len(triangles)} faces, no self-intersections; {len(probes)*len(triangles)} wall probes passed.")


if __name__=="__main__":
    for part in ("body","lid","horn"):
        inspect(Path(__file__).with_name(part+".stl"))
