"""Rebuild the self-contained HTML design review using only local project assets."""
import base64
import csv
import subprocess
import sys
from hashlib import sha256
from html import escape
import json
from pathlib import Path
from make_footprint import footprint, mesh
from make_sections import MOUNT, SEAT, clearance_rows

root = Path(__file__).resolve().parents[1]
here = root/"docs"
photos = [
    ("models/renders/assembly.png","01","成品外观","面向按键一侧的六瓣花冠，号筒与前盖可分别打印。"),
    ("models/renders/front.png","02","花冠正面","开口接近圆形、保留浅六瓣，向前微仰；按键略偏右。"),
    ("models/renders/side.png","03","侧面轮廓","电池盒不再占用圆柱舱高度。脚以上侧壁 28.1 mm，含脚、不含盖板为 47.6 mm。"),
    ("models/renders/rear.png","04","电池仓","电池盒滑盖从正后方退出；USB 软线从电池仓左侧下孔引出。"),
    ("models/renders/exploded.png","05","装配顺序","从下到上是电池盒、基座、载板及单键、扬声器、前盖、号筒。商品模块为尺寸示意。"),
    ("models/renders/wiring.png","06","矮端子从前进线","左正右地。电池先接外部稳压模块，不得直接接 J10。"),
    ("models/renders/soundpath.png","07","打开的声道","深色为扬声器包络。硬边框胶粘，振膜朝 27 × 17 mm 开窗，经 Ø17 喉口通往中空花冠。剖切仅用于展示。"),
    ("kicad/renders/top.png","08","载板元件面","左上角印有小猫线稿，不遮挡引脚标注。后边直切，两端圆角。"),
    ("kicad/renders/bottom.png","09","载板焊点面","背面空白区印有白色小猫线稿，不占焊盘或安装孔。"),
    ("kicad/renders/front-pin-guide.svg","10","正面逐孔核对 · 不用翻板","从最终 KiCad 文件的焊盘坐标和网络生成，用于放大看脚序；不是丝印层替代图。插模块前可直接对照正面实物。"),
]
piece_views = {
    "底座":[("body-inside","开口朝上","三根矮柱固定 PCB，壳壁内侧留出上盖长柱的直落空间。"),("body-bottom","翻面看电池仓","电池盒纵向粘贴，滑动盖可以向正后方平推到底。"),("body-side","侧看桌面支撑","电池舱下裙圆滑内收，四角保留壁厚，后方不挡滑盖。")],
    "前盖":[("lid-outer","正面","喇叭沉在台面下，只保留号筒座和局部功放插头凸台。"),("lid-inner","下沉喇叭与浅胶槽","喇叭发声面朝上，31.6 × 21.6 mm 胶槽深 1.6 mm；功放插头在独立局部空间内布置。"),("lid-edge","侧面","外裙下包 7.6 mm，经过 USB 上方仍连续，不带细长吊耳。")],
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
    elif ref=="SW1":
        art='<path d="M22 20l10-11h38l9 9-7 19H28z" fill="#494c47"/><rect x="37" y="9" width="26" height="20" rx="3" fill="#252726"/><path d="M48 11h5v5h5v4h-5v5h-5v-5h-5v-4h5z" fill="#999"/><path d="M35 36v6m28-6v8" stroke="#b09a65" stroke-width="3"/>'
    else:
        raise ValueError(f"No artwork for {ref}")
    return f'<svg viewBox="0 0 100 48" aria-hidden="true">{art}</svg>'


def bom_table():
    file=root/"kicad/assembly/bom.csv"
    with file.open(encoding="utf-8-sig",newline="") as src:
        rows=list(csv.DictReader(src))
    result=[]
    with (here/"catalog-images.csv").open(encoding="utf-8-sig",newline="") as src:
        images={r["code"]:r["photo"] for r in csv.DictReader(src)}
    with (root/"kicad/assembly/parts-zh.csv").open(encoding="utf-8-sig",newline="") as src:
        names={r["LCSC Part #"]:(r["中文名称"],r["用途"]) for r in csv.DictReader(src)}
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
       ("assets/references/README.md","厂商资料与规格依据"),("assets/references/tf-v3-guide.svg","TF 第三版插装图"),("models/README.md","打印与装配"),
       ("models/flower.scad","OpenSCAD 源模型")]
files+= [(f"models/{name}.{ext}",f"{label} · {ext.upper()}") for name,label in
         [("body","底座"),("lid","前盖"),("horn","号筒")] for ext in ["3mf","stl"]]
files.append(("firmware/bringup/README.md","ESP-IDF 首件诊断：编译与实物测试"))
files.append(("kicad/checks/electrical-audit.md","PCB 电路核对与首件检查"))
files.append(("docs/pcb-report.html","PCB 焊盘网络与位置"))
files.append(("kicad/assembly/jlc-order.md","嘉立创国内下单材料与方向核对"))
files.append(("models/jlc-3d.md","嘉立创 3D 打印备料与试装"))
cam="kicad/fabrication/flower-low-cost-pcb.zip"
if (root/cam).exists():
    files.append((cam,"低成本电路板打板文件"))
cam_status="<p class='alert'>双层裸板，只有八件直插件，无需普通贴片或钢网。费用以板厂正式报价为准。</p>"
template=(here/"report-template.html").read_text(encoding="utf-8")
board_sha=sha256((root/"kicad/flower.kicad_pcb").read_bytes()).hexdigest()
if board_sha not in (root/"kicad/checks/mechanical.txt").read_text(encoding="utf-8"):
    raise ValueError(f"Fabrication export does not identify current PCB {board_sha}")
if f'board_sha="{board_sha}";' not in (root/"models/carrier-interface.scad").read_text(encoding="utf-8"):
    raise ValueError("Enclosure interface does not match the reviewed PCB")
stamps={p:f"{p} {sha256((root/'models'/f'{p}.stl').read_bytes()).hexdigest()[:10]}" for p in ("body","lid","horn")}
for view,parts in (("acoustic",("body","lid","horn")),("key",("body","lid")),("service",("body","lid")),
                   ("skirt",("body","lid")),("stacks",("body","lid")),("lead",("body","lid")),
                   ("speaker-tf",("body","lid")),("battery",("body",))):
    svg=(root/f"models/renders/{view}-section.svg").read_text(encoding="utf-8")
    if not all(stamps[p] in svg for p in parts):
        raise ValueError(f"{view}-section.svg does not match the final print meshes; regenerate the sections")
subprocess.run([sys.executable,str(root/"models/check_fit.py")],check=True)
bom_html,bom_summary=bom_table()
margin, horn_offset = footprint()
height=MOUNT+max(p[2] for t in mesh("horn") for p in t)
clearances=dict(clearance_rows())
speaker_tf=json.loads((root/"models/renders/assembly-clearance.json").read_bytes())["speaker_tf"]
amp=clearances["功放插座及线尾"]
terminal=clearances["矮型电源端子"]
stack_rows="".join(
    f"<tr><th>{label}</th><td>{r['center'][0]:+.2f}, {r['center'][1]:+.2f}</td>"
    f"<td>{r['size'][0]:.2f} × {r['size'][1]:.2f}</td><td>{r['top']-30.9:.2f}</td>"
    f"<td>{r['roof']-30.9:.2f}</td><td>{r['clearance']:.2f}</td></tr>" for label,r in clearances.items())
for tag,value in {"hero":photo(photos[0]),"board_sha":board_sha,"height":f"{height:.2f}","seat":f"{SEAT:.2f}","mount":f"{MOUNT:.2f}","cam_status":cam_status,"gallery":"".join(map(photo,photos[1:])),
                  "footprint":photo(("models/renders/footprint.svg","俯视","号筒投影与真实支撑边界",f"相对桌面接触凸包的带符号余量 {margin:+.2f} mm；均匀材料号筒形心偏心 {horn_offset:.2f} mm。")),
                  "sections":"".join(photo((f"models/renders/{v}-section.svg",n,title,caption))
                             for v,n,title,caption in [("acoustic","A–A","声路截面：后方喇叭与偏心短喉",f"名义胶肩 Z{SEAT:.2f}、号筒安装面 Z{MOUNT:.2f}；喉口向右后微偏仍在声窗上方。塑料与花筒轮廓来自导出网格。"),
                                 ("key","B–B","按键截面：低键沿，常规可更换帽","尺寸按已装配的普通 1u 键帽估算；图示松手及按到底的最坏组合。"),
                                 ("service","C–C","服务截面：底部沉孔与 USB 隔板孔","USB 软线穿水平隔板，从电池仓左侧引出，不走尾侧开关口。"),
                                 ("skirt","D–D","外包裙边：整段较细的底壳","裙边内径 Ø81.00，底壳整段 Ø80.40，上盖外径 Ø83.40。"),
                                 ("stacks","E–E","模块高度与合盖净空","按实际盖板网格剖切，并检查整个模块包络而非只量中心。"),
                                 ("lead","F–F","功放引线与按键旁端子","纵剖绘出功放白座到喇叭前右侧的走线，另附电源端子与按键凹盘横剖。"),
                                 ("speaker-tf","G–G","纵剖：TF 与喇叭共用平面占位","剖切位置取在俯视重叠区内，标出 PCB、TF、喇叭和局部盖顶。"),
                                 ("battery","H–H","纵剖：电池盒穿线与开关","穿线孔与开关缺口是两个位置，均可从电池盒尾侧接近。")]),
                  "speaker_fit":f"PCB 底 / 顶 Z29.30 / Z30.90，PCB＋排母＋TF 量规顶 Z{speaker_tf['tf_top']:.2f}，喇叭底 / 顶 Z{speaker_tf['speaker_bottom']:.2f} / Z{speaker_tf['speaker_top']:.2f}，胶肩实网格 Z{speaker_tf['seat']:.2f}。俯视重叠 {speaker_tf['overlap'][0]:.2f} × {speaker_tf['overlap'][1]:.2f} mm，重叠处最不利叠高仍留 {speaker_tf['clearance']:.2f} mm；平盖顶 Z50.70，喇叭上方局部盖顶见 G—G。",
                  "amp_fit":f"功放含排母板顶量规 Z43.90，白色端子本体预览顶 Z47.20；盖内最低 Z{amp['roof']:.2f}，距端子估算顶 {amp['roof']-47.2:.2f} mm。插头及线尾合并量规最高 Z{amp['top']:.2f}，最低净空 {amp['clearance']:.2f} mm。",
                  "terminal_fit":f"电源端子量规顶 Z{terminal['top']:.2f}，占位上方最低盖内面 Z{terminal['roof']:.2f}，净空 {terminal['clearance']:.2f} mm。",
                  "stack_rows":stack_rows,
                  "multiview":"".join(f'<h3>{part}</h3><div class="grid">'+
                          "".join(photo((f"models/renders/{v}.png",part,t,c)) for v,t,c in views)+"</div>"
                          for part,views in piece_views.items()),
                  "fixings":photo(("models/renders/screw-map.png","定位","左：从上固定 PCB；右：从底部向上锁盖","H1–H3 的螺头留在壳内；L2、L3 从底面进入隔板浅沉孔，没有突出套筒。")),
                  "battery_view":photo(("models/renders/battery-service.png","维护","尾端穿电池线，尾侧拨开关","红黑线就近穿隔板，滑盖仍朝正后方退出。开关、出线位置为照片估算，固定前试拨、试穿。")),
                  "key_view":photo(("models/renders/key-service.png","行程","自备常规 1u 键帽：左松手、右触底","示意包络不是打印件。浅色是实际下沉盖面，图中按 10 mm 帽高、3 mm 啮合、4.3 mm 全行程显示。")),
                  "usb":photo(("models/renders/usb-service.png","USB","软线穿隔板，从电池仓左侧出线","薄头软数据线直插微雪；先断开 J10。实际插头与弯曲半径需试配。")),
                  "tf":photo(("assets/references/tf-v3-guide.svg","TF","开盖后从后方水平插拔","右端方形焊盘为地，其旁为 3.3 V；金属卡座朝下，5 V 外排悬空。")),
                  "files":"".join(link(*p) for p in files),
                  "bom":bom_html,"bom_summary":bom_summary}.items():
    template=template.replace("{{"+tag+"}}",value)
(here/"design-report.html").write_text(template,encoding="utf-8")
