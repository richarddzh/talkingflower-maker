"""Rebuild the self-contained HTML design review using only local project assets."""
import base64
import csv
import re
import subprocess
import sys
from hashlib import sha256
from html import escape
from pathlib import Path
from make_footprint import footprint, mesh
from make_sections import MOUNT, SEAT

root = Path(__file__).resolve().parents[1]
here = root/"docs"
photos = [
    ("models/renders/assembly.png","01","成品外观","面向按键一侧的六瓣花冠，号筒与前盖可分别打印。"),
    ("models/renders/front.png","02","花冠正面","开口接近圆形、保留浅六瓣，向前微仰；按键略偏右。"),
    ("models/renders/side.png","03","侧面轮廓","电池盒不再占用圆柱舱高度。脚以上侧壁 28.1 mm，含脚、不含盖板为 47.6 mm。"),
    ("models/renders/rear.png","04","电池仓","电池盒固定背壳粘在隔板下方，原配滑盖从正后方水平退出；同侧上方是 J8。"),
    ("models/renders/exploded.png","05","装配顺序","从下到上是电池盒、基座、载板及单键、扬声器、前盖、号筒。商品模块为尺寸示意。"),
    ("models/renders/wiring.png","06","电池线只穿塑料，不穿 PCB","局部切去后壁。两线同穿隔板左侧 4 × 8 mm 长孔，沿板框左侧预留直边上来，水平进入 J10，不占用后方滑盖通道。"),
    ("models/renders/soundpath.png","07","打开的声道","深色为扬声器包络。硬边框胶粘，振膜朝 27 × 17 mm 开窗，经 Ø17 喉口通往中空花冠。剖切仅用于展示。"),
    ("kicad/renders/top.png","08","载板元件面","排母、机械轴焊位、J10 和降压电源全在这面。此图不包含用户最后插入的淘宝模块。"),
    ("kicad/renders/bottom.png","09","载板焊点面","只有铜、丝印、过孔和通孔焊点，没有元件。引脚名称和 GPIO 按焊盘对位。"),
    ("kicad/renders/front-pin-guide.svg","10","正面逐孔核对 · 不用翻板","从最终 KiCad 文件的焊盘坐标和网络生成，用于放大看脚序；不是丝印层替代图。插模块前可直接对照正面实物。"),
]
piece_views = {
    "底座":[("body-inside","开口朝上","三根矮柱固定 PCB，壳壁内侧留出上盖长柱的直落空间。"),("body-bottom","翻面看电池仓","电池盒纵向粘贴，滑动盖可以向正后方平推到底。"),("body-side","侧看桌面支撑","电池舱下裙圆滑内收，四角保留壁厚，后方不挡滑盖。")],
    "前盖":[("lid-outer","正面","只有按键下沉；喇叭与白色插座共用一个规则圆角矩形凸台。"),("lid-inner","翻面看胶位","31.6 × 21.6 mm 凹位装薄喇叭，发声面向上；仅左右两处盲孔装合盖螺母。"),("lid-edge","侧面","外裙下包 7.6 mm，经过 USB 上方仍连续，不带细长吊耳。")],
    "号筒":[("horn-mouth","正对花冠","浅六瓣开口朝听者。"),("horn-profile","侧面看弯道","细颈很短，声道由底部快速展开。"),("horn-throat","根部蝴蝶结","宽圆叶片与号筒一体打印，不侵入声道；Ø15.14 mm 小端进定位圈，只在外圈点胶。")],
}


def photo(item):
    path,num,title,caption=item
    data=base64.b64encode((root/path).read_bytes()).decode()
    return (f'<figure><button class="zoom" aria-label="放大：{title}"><img alt="{title}" '
            f'src="data:image/{"svg+xml" if path.endswith(".svg") else "png"};base64,{data}"></button><figcaption><small>{num}</small>'
            f'<strong>{title}</strong><p>{caption}</p></figcaption></figure>')


def link(path,title):
    if not (root/path).is_file():
        raise FileNotFoundError(path)
    return f'<a href="../{path}">{escape(title)}</a>'

def part_icon(ref,n):
    """Original offline identification drawings, not vendor photographs."""
    if ref.startswith("J") and n:
        w=8*n+6;x=(100-w)/2
        art=f'<rect x="{x}" y="14" width="{w}" height="22" rx="2" fill="#263337"/>'
        art+="".join(f'<rect x="{x+4+8*i}" y="17" width="5.5" height="6" fill="#cab777"/><rect x="{x+5+8*i}" y="18" width="3.5" height="4" fill="#131b1a"/><path d="M{x+7+8*i} 36v7" stroke="#969e9b" stroke-width="2"/>' for i in range(n))
    elif ref=="J10":
        art='<path d="M22 14l9-7h48l-8 7z" fill="#67aa72"/><rect x="22" y="14" width="50" height="24" rx="2" fill="#39845d"/>'
        for x in (34,58):
            art+=f'<ellipse cx="{x+3}" cy="12" rx="7" ry="3" fill="#b9c9b8"/><path d="M{x-1} 13l8-2" stroke="#555"/><rect x="{x-6}" y="22" width="12" height="10" fill="#293a31"/><path d="M{x} 38v6" stroke="#999" stroke-width="3"/>'
    elif ref=="C1":
        art='<rect x="35" y="9" width="30" height="26" fill="#343a3e"/><rect x="57" y="10" width="5" height="25" fill="#b5b8b2"/><ellipse cx="50" cy="9" rx="15" ry="5" fill="#bbc1bb"/><path d="M43 7l13 4m-1-5l-10 6M43 35v9m15-9v7" stroke="#8b8d84" stroke-width="2"/>'
    elif ref=="C18":
        art='<rect x="24" y="16" width="52" height="15" fill="#a2abad"/><rect x="28" y="10" width="44" height="24" rx="3" fill="#bb885a"/><path d="M35 10v24" stroke="#4e392e" stroke-width="4"/>'
    elif ref=="J8":
        art='<rect x="24" y="12" width="52" height="25" rx="8" fill="#9ea8ab"/><rect x="28" y="17" width="44" height="14" rx="7" fill="#303738"/><rect x="34" y="22" width="32" height="4" rx="2" fill="#a2a3a0"/>'
    elif ref.startswith("U") or ref in ("Q1","D1"):
        pins=[(31,13),(31,29),(64,21)] if ref=="Q1" else [(x,y) for x in (31,64) for y in (12,21,30)]
        art=''.join(f'<rect x="{x}" y="{y}" width="9" height="4" fill="#969fa1"/>' for x,y in pins)+'<rect x="38" y="9" width="28" height="28" rx="2" fill="#363a3c"/><circle cx="42" cy="13" r="1.7" fill="#ddd"/>'
    elif ref=="SW1":
        art='<path d="M22 20l10-11h38l9 9-7 19H28z" fill="#494c47"/><rect x="37" y="9" width="26" height="20" rx="3" fill="#252726"/><path d="M48 11h5v5h5v4h-5v5h-5v-5h-5v-4h5z" fill="#999"/><path d="M35 36v6m28-6v8" stroke="#b09a65" stroke-width="3"/>'
    elif ref.startswith("L"):
        art='<rect x="30" y="14" width="40" height="21" rx="2" fill="#9ea7a7"/><rect x="34" y="8" width="32" height="28" rx="5" fill="#4a5050"/>'
    else:
        color="#272f31" if ref.startswith("R") else "#688a5b" if ref=="F1" else "#cfa878"
        art=f'<rect x="26" y="15" width="48" height="16" rx="2" fill="#acb6b7"/><rect x="33" y="15" width="34" height="16" fill="{color}"/>'
    return f'<svg viewBox="0 0 100 48" aria-hidden="true">{art}</svg>'


def bom_table():
    file=root/"kicad/assembly/bom.csv"
    with file.open(encoding="utf-8-sig",newline="") as src:
        rows=list(csv.DictReader(src))
    result=[]
    with (here/"catalog-images.csv").open(encoding="utf-8-sig",newline="") as src:
        images={r["code"]:r["photo"] for r in csv.DictReader(src)}
    with (root/"kicad/assembly/parts-zh.csv").open(encoding="utf-8-sig",newline="") as src:
        names={r["立创料号"]:(r["中文名称"],r["在这块板上做什么"]) for r in csv.DictReader(src)}
    sockets={"J1":9,"J2":9,"J3":7,"J4":6,"J6":3,"J7":3}
    rows.sort(key=lambda r: (r["Designator"]!="J10", not r["Designator"].startswith("J")))
    for row in rows:
        code=row["LCSC Part #"].strip()
        if code and code.startswith("C") and code[1:].isdigit():
            spec=f'<a href="https://www.lcsc.com/product-detail/{code}.html">{code}</a>'
        else:
            spec="待定 · 不下单"
        ref=row["Designator"].split(",")[0]
        url=images.get(code)
        if url and (not url.startswith("https://assets.lcsc.com/") or code not in url):
            raise ValueError(f"Unverified picture for {code}")
        gallery=url or f'https://www.lcsc.com/product-image/{code}.html?whichImg=0'
        attr=f' data-photo="{escape(url)}"' if url else ''
        pic=f'<a class="partpic" href="{escape(gallery)}" target="_blank" rel="noreferrer"{attr} aria-label="{code} 商城图册">{part_icon(ref,sockets.get(ref,0))}</a>'
        name,role=names[code]
        result.append(f'<tr><td>{pic}</td><td>{escape(row["Designator"])}</td><td><strong>{escape(name)}</strong><br>{escape(role)}<br><span class="hint">{escape(row["Comment"])}</span></td><td>{spec}<br><a href="{escape(gallery)}" target="_blank" rel="noreferrer">看商城原图 ↗</a></td></tr>')
    count=len({r["LCSC Part #"] for r in rows})
    placements=sum(len(r["Designator"].split(",")) for r in rows)
    return "".join(result), f"{count} 种订料，对应 {placements} 个焊装位号"


files=[("docs/design-requirements.md","整机要求与改版验收计划"),("kicad/flower.kicad_pro","KiCad 工程"),("kicad/flower.kicad_pcb","布线板"),("kicad/renders/front-pin-guide.svg","正面逐孔核对图"),
       ("kicad/assembly/fit-1to1.pdf","1:1 孔位 PDF"),("kicad/assembly/bom.csv","立创 BOM"),
       ("kicad/assembly/positions.csv","顶面 CPL"),
       ("kicad/checks/flower.rpt","DRC 报告"),("kicad/assembly/parts-zh.csv","中文物料名称与用途"),("kicad/assembly/procurement.md","立创规格、方向与配料核对"),("kicad/README.md","接线与首次上电"),
       ("assets/references/README.md","厂商资料与规格依据"),("assets/references/tf-v474-guide.svg","TF 排母方向图"),("models/README.md","打印与装配"),
       ("models/flower.scad","OpenSCAD 源模型")]
files+= [(f"models/{name}.{ext}",f"{label} · {ext.upper()}") for name,label in
         [("body","底座"),("lid","前盖"),("horn","号筒")] for ext in ["3mf","stl"]]
files.append(("firmware/bringup/README.md","ESP-IDF 首件诊断：编译与实物测试"))
files.append(("kicad/checks/electrical-audit.md","独立 PCB 电审与首件放行条件"))
files.append(("docs/pcb-report.html","独立 PCB 原理、小元件与待机功耗"))
files.append(("kicad/assembly/jlc-order.md","嘉立创国内下单材料与方向核对"))
files.append(("models/jlc-3d.md","嘉立创 3D 打印备料与试装"))
cam="kicad/fabrication/flower-revJ-prototype.zip"
if (root/cam).exists():
    files.append((cam,"Rev J 四层 Gerber / 钻孔"))
cam_status="<p class='alert'>本页为数字原型，未经实物试配与首件验证。板厂工艺、键帽手感、抗倾倒、供电转换和声音需另验。</p>"
template=(here/"report-template.html").read_text(encoding="utf-8")
board_sha=sha256((root/"kicad/flower.kicad_pcb").read_bytes()).hexdigest()
audit=(root/"kicad/checks/electrical-audit.md").read_text(encoding="utf-8-sig")
audited=re.search(r"SHA-256\s*[:：]?\s*`([0-9a-f]{64})`",audit,re.I)
if not audited or audited[1].lower()!=board_sha:
    raise ValueError(f"Independent electrical audit does not identify current PCB {board_sha}; "
                     "do not publish a final report with the previous board's audit")
if f'board_sha="{board_sha}";' not in (root/"models/carrier-interface.scad").read_text(encoding="utf-8"):
    raise ValueError("Enclosure interface does not match the reviewed PCB")
stamps={p:f"{p} {sha256((root/'models'/f'{p}.stl').read_bytes()).hexdigest()[:10]}" for p in ("body","lid","horn")}
for view,parts in (("acoustic",("body","lid","horn")),("key",("body","lid")),("service",("body","lid")),
                   ("skirt",("body","lid"))):
    svg=(root/f"models/renders/{view}-section.svg").read_text(encoding="utf-8")
    if not all(stamps[p] in svg for p in parts):
        raise ValueError(f"{view}-section.svg does not match the final print meshes; regenerate the sections")
subprocess.run([sys.executable,str(root/"models/check_fit.py")],check=True)
bom_html,bom_summary=bom_table()
margin, horn_offset = footprint()
height=MOUNT+max(p[2] for t in mesh("horn") for p in t)
for tag,value in {"hero":photo(photos[0]),"board_sha":board_sha,"height":f"{height:.2f}","seat":f"{SEAT:.2f}","mount":f"{MOUNT:.2f}","cam_status":cam_status,"gallery":"".join(map(photo,photos[1:])),
                  "footprint":photo(("models/renders/footprint.svg","俯视","号筒投影与真实支撑边界",f"相对桌面接触凸包的带符号余量 {margin:+.2f} mm；均匀材料号筒形心偏心 {horn_offset:.2f} mm。")),
                  "sections":"".join(photo((f"models/renders/{v}-section.svg",n,title,caption))
                             for v,n,title,caption in [("acoustic","A–A","声路截面：后方喇叭与偏心短喉",f"名义胶肩 Z{SEAT:.2f}、号筒安装面 Z{MOUNT:.2f}；喉口向右后微偏仍在声窗上方。塑料与花筒轮廓来自导出网格。"),
                                 ("key","B–B","按键截面：低键沿，常规可更换帽","尺寸按已装配的普通 1u 键帽估算；图示松手及按到底的最坏组合。"),
                                 ("service","C–C","服务截面：底部沉孔与齐平的 USB 口","底壳无螺丝头套筒；浅沉孔、通孔、盖内嵌件和 USB 齐平基准分别标注。"),
                                 ("skirt","D–D","外包裙边：整段较细的底壳","裙边内径 Ø81.00，底壳整段 Ø80.40，上盖外径 Ø83.40。")]),
                  "multiview":"".join(f'<h3>{part}</h3><div class="grid">'+
                          "".join(photo((f"models/renders/{v}.png",part,t,c)) for v,t,c in views)+"</div>"
                          for part,views in piece_views.items()),
                  "fixings":photo(("models/renders/screw-map.png","定位","左：从上固定 PCB；右：从底部向上锁盖","H1–H3 的螺头留在壳内；L2、L3 从底面进入隔板浅沉孔，没有突出套筒。")),
                  "battery_view":photo(("models/renders/battery-service.png","维护","电池盖朝正后方完整退出","底座正面和两侧均不留退盖口。先松装电池盒，按实际滑动方向对准 USB，再粘固定背板。")),
                  "key_view":photo(("models/renders/key-service.png","行程","自备常规 1u 键帽：左松手、右触底","示意包络不是打印件。浅色是实际下沉盖面，图中按 10 mm 帽高、3 mm 啮合、4.3 mm 全行程显示。")),
                  "usb":photo(("models/renders/usb-service.png","USB","J8 金属口对齐真实外壁","PCB 局部伸出，金属口在壳体正后方外侧切面，不需要把插头胶壳推进隧道。")),
                  "tf":photo(("assets/references/tf-v474-guide.svg","TF","只用一条排母 J4","左图按 V474 背面白字取向，右图为装板后朝向。方形焊盘始终为 3V3。")),
                  "files":"".join(link(*p) for p in files),
                  "bom":bom_html,"bom_summary":bom_summary}.items():
    template=template.replace("{{"+tag+"}}",value)
(here/"design-report.html").write_text(template,encoding="utf-8")
