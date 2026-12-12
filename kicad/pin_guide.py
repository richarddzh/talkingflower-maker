"""Draw installed header positions and pin order from the saved carrier."""
from html import escape
import pcbnew as k
from mechanical import point


def write(board,parts,path):
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1160" height="740" viewBox="0 0 1160 740">',
         '<title>元件面插座与脚序｜正面后置扬声器载板</title><rect width="100%" height="100%" fill="#f3f5ef"/>',
         '<g font-family="system-ui,Microsoft YaHei,sans-serif" fill="#163a32">']
    def text(x,y,s,size=16,color="#163a32",align="start"):
        svg.append(f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size}" fill="{color}" text-anchor="{align}">{escape(s)}</text>')
    def panel(x,y,w,h,title):
        svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="white" stroke="#bfd0c3"/>')
        text(x+16,y+29,title,19)
    def proj(p): return 237+4.8*p.real,310+4.8*p.imag
    labels={
        "J1":"5V GND 3V3/OUT io0/KEY io1/AMP-SD io2/GAIN io3/CLK io4/BCLK io5/WS".split(),
        "J2":"io21/MOSI io20/MISO io19/USB io18/USB io10/LED io9/BOOT io8/CS io7/MIC io6/DIN".split(),
        "J3":"LRC/io5 BCLK/io4 DIN/io6 GAIN/io2 SD/io1 GND VIN/5V".split(),
        "J4":"GND 3V3 CS/io8 CLK/io3 MOSI/io21 MISO/io20".split(),
        "J6":"SCK/io4 WS/io5 L/R/GND".split(), "J7":"SD/io7 VDD/3V3 GND".split()}
    text(24,40,"元件面俯视｜从 PCB 正面插接，不是背面镜像",26)
    panel(20,62,436,490,"整板定位｜上沿整条直切")
    outline=k.SHAPE_POLY_SET()
    assert board.GetBoardPolygonOutlines(outline,False) and outline.OutlineCount()==1
    c=outline.COutline(0)
    pts=" ".join("%.2f,%.2f"%proj(point(c.CPoint(i))) for i in range(c.PointCount()))
    svg.append(f'<polygon fill="#256450" points="{pts}"/>')
    for ref,txt in {**{r:r for r in parts if r.startswith("H") or r in labels},"SW1":"SW1 io0","J10":"J10"}.items():
        fp=parts[ref]
        x,y=proj(point(fp.GetPosition()))
        if ref in labels:
            for p in fp.Pads():
                u,v=proj(point(p.GetPosition()))
                if p.GetNumber()=="1": svg.append(f'<rect x="{u-4:.2f}" y="{v-4:.2f}" width="8" height="8" fill="#ffd47f"/>')
                else: svg.append(f'<circle cx="{u:.2f}" cy="{v:.2f}" r="3.5" fill="#d2b778"/>')
            dx,dy={"J3":(-19,16),"J4":(-26,12),"J6":(8,-6),"J7":(-21,-7)}.get(ref,(-9,-12))
            text(x+dx,y+dy,txt,15,"white")
        elif ref.startswith("H"):
            svg.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="7.2" fill="#f3f5ef"/>')
            text(x+8,y+5,txt,12,"white")
        else: text(x,y,txt,16,"white","middle")
    text(35,525,"方形为 1 脚；板框、孔和轴心取自当前 .kicad_pcb。",14)
    panel(472,62,668,340,"读卡器从左到右，其余模块从上到下")
    for x,ref in [(492,"J4"),(654,"J3"),(830,"J7"),(992,"J6")]:
        text(x,121,ref+{"J3":"　功放","J4":"　TF","J6":"　麦右","J7":"　麦左"}[ref],18)
        pads=sorted(parts[ref].Pads(),key=lambda p:int(p.GetNumber()) if ref=="J4" else p.GetPosition().y)
        for i,p in enumerate(pads):
            n=int(p.GetNumber())
            text(x,150+i*31,f"#{n}  {labels[ref][n-1]}",15)
    panel(472,418,668,134,"装配方向")
    text(488,479,"TF 右端方脚为 GND。卡座朝下、卡口朝后，只插 3.3 V 内排。")
    text(488,515,"麦克风看焊点/声孔面；SCK 与 SD 朝板图上方。")
    panel(20,568,1120,147,"J1 / J2　微雪 ESP32-C3-Zero-M（先断开 J10 外部电源，再接原生 USB）")
    for i,ref in enumerate(("J1","J2")):
        text(38,637+38*i,f"{ref}　北 → 南 #1–9： "+"　".join(labels[ref]))
    svg.append("</g></svg>")
    path.write_text("\n".join(svg),encoding="utf-8")
