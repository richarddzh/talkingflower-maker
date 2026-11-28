"""Generate the component-side inspection drawing from the saved KiCad board (KiCad Python)."""
from html import escape
from pathlib import Path
import pcbnew as k

root=Path(__file__).resolve().parents[1]
board=k.LoadBoard(str(root/"kicad/flower.kicad_pcb"))
parts={f.GetReference():f for f in board.GetFootprints()}
svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1160" height="704" viewBox="0 0 1160 704">',
     '<title>正面排母逐孔核对图 · PCB 坐标不镜像</title><rect width="100%" height="100%" fill="#f3f5ef"/>',
     '<g font-family="system-ui,Microsoft YaHei,sans-serif" fill="#163a32">']


def text(x,y,value,size=17,anchor="start",color="#163a32"):
    svg.append(f'<text x="{x:.2f}" y="{y:.2f}" text-anchor="{anchor}" font-size="{size}" fill="{color}">{escape(value)}</text>')


def dot(x,y,n,r=6):
    svg.append(f'<g fill="#e1c383" stroke="#674e2a" stroke-width="1">')
    if n=="1":
        svg.append(f'<rect x="{x-r:.2f}" y="{y-r:.2f}" width="{2*r}" height="{2*r}"/>')
    else:
        svg.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}"/>')
    svg.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r*.42}" fill="#173832"/></g>')


def pads(ref):
    return [(p.GetNumber(),p.GetNetname(),k.ToMM(p.GetPosition().x)-100,k.ToMM(p.GetPosition().y)-100)
            for p in parts[ref].Pads() if p.GetNumber().isdigit()]


p1=["5V IN","GND","3V3 OUT (NC)","IO0 KEY","IO1 CS","IO2 (NC)","IO3 CLK","IO4 BCLK","IO5 WS"]
p2=["IO21 MOSI","IO20 MISO","IO19 USB D+","IO18 USB D−","IO10 LED","IO9 BOOT","IO8 (NC)","IO7 MIC","IO6 DIN"]
gpio={net:labels[int(n)-1].split()[0] for ref,labels in (("J1",p1),("J2",p2)) for n,net,_,_ in pads(ref)
      if net and labels[int(n)-1].startswith("IO")}
types={
    "J3":[("LRC","WS"),("BCLK","BCLK"),("DIN","AMP_DIN"),("GAIN",""),("SD",""),("GND","GND"),("VIN","3V3")],
    "J4":[("3V3","3V3"),("CS","TF_CS"),("MOSI","TF_MOSI"),("CLK","TF_CLK"),("MISO","TF_MISO"),("GND","GND")],
    "J6":[("SCK","BCLK"),("WS","WS"),("L/R","GND")],
    "J7":[("SD","MIC_SD"),("VDD","3V3"),("GND","GND")],
}
for ref,signals in types.items():
    assert dict((n,s) for n,s,_,_ in pads(ref))=={str(i):s for i,(_,s) in enumerate(signals,1)},ref


def panel(x,y,w,h,title):
    svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="white" stroke="#c1cec4"/>')
    text(x+17,y+30,title,20)


text(26,42,"从元件面俯视 · 按最终 .kicad_pcb 的物理孔位排列，不是背面镜像",26)
panel(20,62,430,490,"整板定位｜插座张口朝外，按键在左下")
def project(x,y):return 237+5.9*x,320+5.9*y
svg.append('<circle cx="237" cy="320" r="200.6" fill="#256450"/>')
for ref,offset in {"J1":(-27,-13),"J2":(5,-13),"J3":(-3,-12),"J4":(-8,24),"J6":(5,22),"J7":(-18,20),"J10":(-5,-16)}.items():
    row=sorted(pads(ref),key=lambda p:int(p[0]))
    for n,_,x,y in row:dot(*project(x,y),n,4.7)
    x,y=project(row[0][2],row[0][3]);text(x+offset[0],y+offset[1],ref,14,color="#fff")
for ref in ["H1","H2","H3","J8","SW1"]:
    p=parts[ref].GetPosition();x,y=project(k.ToMM(p.x)-100,k.ToMM(p.y)-100)
    if ref.startswith("H"):svg.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="8.85" fill="#f3f5ef"/>')
    else:text(x,y,ref,16,"middle","#fff")
text(38,533,"方形 = 排母第 1 脚。整板仅示意插接孔，不显示走线。",14)
panel(465,62,675,173,"J3　MAX98357A 功放　｜从左到右读")
for i,(n,net,x,y) in enumerate(sorted(pads("J3"),key=lambda e:e[2])):
    px=510+i*96;dot(px,135,n,8);text(px,112,"#"+n,13,"middle")
    text(px,170,types["J3"][int(n)-1][0],18,"middle")
    text(px,199,gpio.get(net,net or "NC"),15,"middle")
panel(465,248,316,300,"J4　V474 microSD")
for i,(n,net,x,y) in enumerate(sorted(pads("J4"),key=lambda e:e[3])):
    py=312+i*39;dot(502,py-5,n,7);text(525,py,"#"+n,14)
    text(567,py,types["J4"][int(n)-1][0]);text(691,py,gpio.get(net,net),15)
panel(794,248,346,300,"INMP441　国产已焊排针款")
for ref,x in [("J7",843),("J6",1004)]:
    text(x,318,ref,18)
    for i,(n,net,_,_) in enumerate(sorted(pads(ref),key=lambda e:e[3])):
        py=359+i*67;dot(x-15,py-5,n);text(x+4,py,types[ref][int(n)-1][0],18)
        text(x+4,py+20,gpio.get(net,net),14,color="#53685f")
panel(20,568,1120,113,"J1 / J2　微雪 ESP32-C3-Zero-M（USB 在北端）")
for i,(ref,labels) in enumerate([("J1 左",p1),("J2 右",p2)]):
    text(38,632+29*i,ref+"　北 → 南： "+"  /  ".join(labels),16)
svg.append('</g></svg>')
(root/"kicad/renders/front-pin-guide.svg").write_text("\n".join(svg),encoding="utf-8")
