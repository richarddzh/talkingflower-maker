"""Rebuild the self-contained HTML design review using only local project assets."""
import base64
import csv
from html import escape
from pathlib import Path

root = Path(__file__).resolve().parents[1]
here = root/"docs"
photos = [
    ("models/renders/assembly.png","01","成品外观","面向按键一侧的六瓣花冠，号筒与前盖可分别打印。"),
    ("models/renders/front.png","02","花冠正面","88 mm 最大跨度，比旧版约 63 mm 的口沿更舒展；出口向前上仰 22°。"),
    ("models/renders/side.png","03","侧面轮廓","电池盒不再占用圆柱舱高度。脚以上侧壁 28.1 mm，含脚、不含盖板为 47.6 mm。"),
    ("models/renders/rear.png","04","电池仓","电池盒的固定背板贴在隔板下方。弧形脚着地，侧边开口供电池盖退出。"),
    ("models/renders/exploded.png","05","装配顺序","从下到上是电池盒、基座、载板及单键、扬声器、前盖、号筒。商品模块为尺寸示意。"),
    ("models/renders/wiring.png","06","从电池盒到 J10","拆盖、局部切去后壁显示线束。红黑线穿 8 × 5 mm 圆角孔，在旁槽扎紧后接入端子，不焊线。"),
    ("models/renders/soundpath.png","07","打开的声道","深色为扬声器包络。硬边框胶粘，振膜朝 27 × 17 mm 开窗，经 Ø17 喉口通往中空花冠。剖切仅用于展示。"),
    ("kicad/renders/top.png","08","载板元件面","排母、机械轴焊位、J10 和降压电源全在这面。此图不包含用户最后插入的淘宝模块。"),
    ("kicad/renders/bottom.png","09","载板焊点面","只有铜、过孔和通孔焊点，没有元件。旧图上的五孔 J9 已取消。"),
]
history = [(f"docs/history/rev-a/{file}.png","A",title,"历史基线，不用于本版下单。")
           for file,title in [("assembly","整机"),("exploded","拆解"),("rear","底面"),
                              ("pcb-top","PCB 正面"),("pcb-bottom","PCB 反面（旧 J9）")]]


def photo(item):
    path,num,title,caption=item
    data=base64.b64encode((root/path).read_bytes()).decode()
    return (f'<figure><button class="zoom" aria-label="放大：{title}"><img alt="{title}" '
            f'src="data:image/png;base64,{data}"></button><figcaption><small>{num}</small>'
            f'<strong>{title}</strong><p>{caption}</p></figcaption></figure>')


def link(path,title):
    if not (root/path).is_file():
        raise FileNotFoundError(path)
    return f'<a href="../{path}">{escape(title)}</a>'


def bom_table():
    file=root/"kicad/assembly/bom.csv"
    with file.open(encoding="utf-8-sig",newline="") as src:
        rows=list(csv.DictReader(src))
    result=[]
    for row in rows:
        code=row["LCSC Part #"].strip()
        if code and code.startswith("C") and code[1:].isdigit():
            spec=f'<a href="https://www.lcsc.com/product-detail/{code}.html">{code}</a>'
        else:
            spec="待定 · 不下单"
        result.append(f'<tr><td>{escape(row["Designator"])}</td><td>{escape(row["Comment"])}</td><td>{spec}</td></tr>')
    return "".join(result)


files=[("kicad/flower.kicad_pro","KiCad 工程"),("kicad/flower.kicad_pcb","布线板"),
       ("kicad/assembly/fit-1to1.pdf","1:1 孔位 PDF"),("kicad/assembly/bom.csv","立创 BOM"),
       ("kicad/assembly/positions.csv","顶面 CPL"),("kicad/fabrication/flower-revB-prototype.zip","四层 Gerber / 钻孔"),
       ("kicad/checks/flower.rpt","DRC 报告"),("kicad/assembly/procurement.md","立创规格、方向与配料核对"),("kicad/README.md","接线与首次上电"),
       ("assets/references/README.md","厂商资料与规格依据"),("models/README.md","打印与装配"),
       ("models/flower.scad","OpenSCAD 源模型")]
files+= [(f"models/{name}.{ext}",f"{label} · {ext.upper()}") for name,label in
         [("body","底座"),("lid","前盖"),("horn","号筒")] for ext in ["3mf","stl"]]
template=(here/"report-template.html").read_text(encoding="utf-8")
for tag,value in {"hero":photo(photos[0]),"gallery":"".join(map(photo,photos[1:])),
                  "history":"".join(map(photo,history)),"files":"".join(link(*p) for p in files),
                  "bom":bom_table()}.items():
    template=template.replace("{{"+tag+"}}",value)
(here/"design-report.html").write_text(template,encoding="utf-8")
