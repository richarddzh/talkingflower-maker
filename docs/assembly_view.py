"""Pack the print meshes and nominal hardware in case coordinates for the offline viewer."""
import base64
import gzip
from hashlib import sha256
import json
from math import cos, sin, pi, hypot
from pathlib import Path
import struct

from make_sections import Mesh, MODELS, PCB, PCB_BOTTOM, PRINT_Z, RIM, HORN_YAW, amp_port_position, tf_envelope


def prism(low, high):
    for a,b,c,d in zip(low,low[1:]+low[:1],high,high[1:]+high[:1]):
        yield a,b,d
        yield a,d,c
    for i in range(1,len(low)-1):
        yield low[0],low[i+1],low[i]
        yield high[0],high[i],high[i+1]


def block(x,y,z,w,d,h,r=0, taper=0):
    def ring(offset,height):
        for i,(sx,sy) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1))):
            for j in range(7 if r else 1):
                a=(i+j/6)*pi/2
                yield (x+sx*(w/2-r-offset)+r*cos(a),y+sy*(d/2-r-offset)+r*sin(a),height)
    return prism(list(ring(0,z)),list(ring(taper,z+h)))


def cable(path,width,thickness,dx=0):
    """Ribbon sections follow the checked path with the wide side along local X."""
    def unit(v):
        length=hypot(*v)
        return tuple(x/length for x in v)
    for i,(x,y,z) in enumerate(path):
        a,b=path[max(0,i-1)],path[min(len(path)-1,i+1)]
        tx,ty,tz=unit([q-p for p,q in zip(a,b)])
        ny,nz=unit([-tz,ty]) if ty or tz else (0,1)
        ux,uy,uz=ty*nz-tz*ny,-tx*nz,tx*ny
        ring=[]
        for j in range(12):
            angle=j*pi/6
            u,v=width*cos(angle)/2,thickness*sin(angle)/2
            ring.append((x+dx+u*ux,y+u*uy+v*ny,z+u*uz+v*nz))
        if i:
            for j in range(len(ring)):
                yield last[j-1],last[j],ring[j]
                yield last[j-1],ring[j],ring[j-1]
        last=ring


def assembly_view(fit,board):
    if fit["board_sha256"]!=board["board_sha256"]:
        raise ValueError("Assembly data does not match carrier")
    parts=[]
    data=bytearray()
    def part(key,label,detail):
        parts.append(dict(key=key,label=label,detail=detail,runs=[]))
    def add(color,triangles):
        start=len(data)//12
        for tri in triangles:
            for vertex in tri:
                data.extend(struct.pack("<3f",*vertex))
        parts[-1]["runs"].append([color,start,len(data)//12-start])

    speaker=fit["speaker_tf"]
    rear=fit["rear_pocket"]
    for key,label,color,shift in [
        ("body","底壳与后槽","238570",(0,0,0)),
        ("lid","上盖","ffe1a6",(0,0,RIM-PRINT_Z)),
        ("horn","六瓣花筒","ff9c35",speaker["horn_mount"])]:
        if sha256((MODELS/f"{key}.stl").read_bytes()).hexdigest()!=fit[key+"_sha256"]:
            raise ValueError(f"Stale {key} mesh in assembly report")
        part(key,label,"打印实体 · 最终 STL，装配位置")
        add(color,Mesh(key,shift,HORN_YAW if key=="horn" else 0).tris)

    pads=board["pads"]
    anchors=board["anchors"]
    dark,metal,gold="28333d","b8c9d0","f1b850"
    part("pcb","载板 PCB","KiCad 板框 · 元件面贴图，板顶 Z11.40")
    outline=board["outline"][::-1]
    add("257652",prism([(x,y,PCB_BOTTOM) for x,y in outline],[(x,y,PCB) for x,y in outline]))
    part("headers","排母与插针","标准 8.5 mm 排母 · J4 仅内排插接")
    base=PCB+8.5+2.5
    for ref,row in pads.items():
        (x,y),(X,Y)=row[0],row[-1]
        w,d=abs(x-X)+2.54,abs(y-Y)+2.54
        add(dark,block((x+X)/2,(y+Y)/2,PCB,w,d,8.5))
        add("41434a",block((x+X)/2,(y+Y)/2,PCB+8.5,w,d,2.5))
        if ref=="J4":
            add(dark,block((x+X)/2,y-2.54,PCB+8.5,w,d,2.5))
        for px,py in row:
            for dy in ([0,-2.54] if ref=="J4" else [0]):
                add(gold,block(px,py+dy,base-9,.64,.64,11.6))
                add(metal,block(px,py+dy,base+1.6,1.45,1.45,.85,.35,.3))

    part("c3","ESP32-C3","主控模块示意 · 原生 USB 朝后")
    x,y=anchors["J1"]
    x+=7.62
    y-=10.16
    top=base+1.6
    add("186088",block(x,y,base,18,23.5,1.6,1))
    add(metal,block(x,y+9.25,top,9,8,3.4,.65))
    for dx in (-5.2,5.2):
        add("eeeadb",block(x+dx,y+1.3,top,4,5,2.4,.6))
    add("ad5540",block(x,y-10.65,top,7,1.9,1.8,.2))
    part("usb","Type-C 与排线","插头及 R4 排线路径示意")
    add(metal,block(x,y+17.75,23.8,10,12,4.5,1))
    add("cc8033",cable(rear["usb_tail"],6,1.3))
    a,b=rear["parked_usb"]
    add(metal,block((a[0]+b[0])/2,(a[1]+b[1])/2,a[2],*[v-u for u,v in zip(a,b)],1))

    part("tf","TF 读卡模块","标称插接示意 · 金属卡座朝下，卡口朝后")
    x,y,_,_,_=tf_envelope()
    add("3468bd",block(x,y,base,18.4,27.6,1.6,.6))
    add(metal,block(x,y+6.25,base-1.8,13,15,.3,.4))
    for dx in (-6,6):
        add(metal,block(x+dx,y+6.25,base-1.5,1,15,1.5,.2))
    part("card","TF 卡","假设卡尾超出模块板边 4 mm，实际伸出量待测")
    add("e65f46",block(x,y+13.8+4-7.5,base-1.45,11,15,1,.45))
    part("amp","MAX98357A","功放板、白座和已插线头示意")
    x,y=amp_port_position()
    add("235e85",block(x+6.05,y-.05,base,20,18.5,1.6,1))
    add("f8f4df",block(x,y,top,5.5,6.6,6.2,.55))
    add("d1c8ad",block(x,y,top+6.2,5.2,6.4,7.5,.5))
    part("mic","INMP441","麦克风模块示意 · 声孔朝上")
    x,y=[(a+b)/2 for a,b in zip(pads["J6"][1],pads["J7"][1])]
    add("324e62",block(x,y,base,14,14,1.6,6.99))
    add(dark,block(x,y,top,1.3,1.3,.05,.64))
    part("switch","按键与键帽","1u 键帽示意 · 松手位置")
    x,y=anchors["SW1"]
    add(dark,block(x,y,PCB,15.6,15.6,11.5,1))
    add("70af86",block(x,y,PCB+15.1-3,18.3,18.3,10,1.5,2.65))
    part("speaker","喇叭","H2030Y07 标称外形 · 发声面朝上")
    x,y=speaker["center"]
    face=speaker["seat"]-.5
    add(dark,block(x,y,face-7,30,20,7,2.6))
    add("66717b",block(x,y,face,24,15,.05,6))
    part("battery","电池盒","标称外形 · 整盒沿上方取出")
    x,y=rear["center"]
    w,d,h=rear["pack_nominal"]
    z=rear["shared_cavity"][0][2]
    add("424853",block(x,y,z,w,d,h,2))
    add("888e91",block(x+6,y+d/2-.2,z+h-7,7,1.1,3,.3))
    part("power","电源与 J10","稳压模块为占位量规，不是实物外形")
    (x,y),(X,Y)=board["power_module_xy"]
    add("7288b5",block((x+X)/2,(y+Y)/2,PCB_BOTTOM,X-x,Y-y,24.4-PCB_BOTTOM,.6))
    x,y=anchors["J10"]
    add("38ac6b",block(x+1.75,y,PCB,7,6.9,8.8,.3))
    for dx in (0,3.5):
        add(metal,block(x+dx,y,PCB+8.8,2.5,2.5,.1,1.24))
    part("leads","电源线与喇叭线","按装配检查路径绘制，实际弯折待试装")
    for i,color in enumerate(("e64632","252735")):
        add(color,cable(rear["wire_path"],1.3,1.3,1.6*i-.8))
        add(color,cable(rear["j10_leads"][i],1.4,1.4))
        add(color,cable([(x,y,z+1.1*i-.55) for x,y,z in speaker["wire"]],1.1,1.1))

    html=Path(__file__).with_name("assembly-view.html").read_text(encoding="utf-8")
    scene=dict(parts=parts,holes=[anchors[f"H{i}"] for i in range(1,5)],
               vertices=base64.b64encode(gzip.compress(data,compresslevel=5,mtime=0)).decode())
    return html.replace("{{scene}}",json.dumps(scene,ensure_ascii=False))
