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
from assembly_view import assembly_view
from make_sections import COMMON_TOP, MOUNT, PCB, PCB_BOTTOM, RIM, SEAT, clearance_rows, num

root = Path(__file__).resolve().parents[1]
here = root/"docs"
photos = [
    ("models/renders/assembly.png","01","成品外观","面向按键一侧的六瓣花冠，花筒、盖板与带槽斗的底壳分别打印。"),
    ("models/renders/front.png","02","花冠正面","开口接近圆形、保留浅六瓣，向前微仰；按键略偏右。"),
    ("models/renders/side.png","03","侧面轮廓","电子舱自桌面起布置，盖板基准比旧版低 19.5 mm。较高的后槽容纳竖立的电池盒。"),
    ("models/renders/rear.png","04","无隔挡的共享后槽","电池盒与线头同槽松放；并无专用线格。两线路径经底面凹槽进入，不在壳外绕行。"),
    ("models/renders/exploded.png","05","三个打印件","底壳与后槽是一件，另两件是盖板和花筒；电池盒可独立向上取出。商品模块是尺寸示意。"),
    ("models/renders/wiring.png","06","矮端子从前进线","左正右地。电池先接外部稳压模块，不得直接接 J10。"),
    ("models/renders/soundpath.png","07","抬高后的喇叭与连续声道","喇叭与局部筒座一起上移 8.90 mm，保留其余盖面和按键高度。硬框支承在胶肩上，振膜朝声窗，开口通往中空花冠。剖切仅用于展示。"),
    ("kicad/renders/top.png","08","四孔载板元件面","保留 10.8 mm 猫标，另印 PangMiaoMiao TalkingFlower；按键标 SW1 KEY io0，J3/J4 信号脚标信号名及小写 io 号。"),
    ("kicad/renders/bottom.png","09","载板焊点面","背面保留原尺寸 17 mm 小猫线稿，另印 PangMiaoMiao TalkingFlower，均避开焊盘和固定孔。"),
    ("kicad/renders/front-pin-guide.svg","10","正面逐孔核对 · 不用翻板","从最终 KiCad 文件的焊盘坐标和网络生成，用于放大看脚序；不是丝印层替代图。插模块前可直接对照正面实物。"),
]
piece_views = {
    "底壳":[("body-inside","一体的薄壁单槽底壳","四柱托板，H3 可不锁；后槽无分格，供盒体与线头自由排布。"),("body-bottom","翻面看走线与减料","从底面装线，保留顶皮、承重筋和桌面支撑，电池槽不用另做一个盖。"),("body-side","侧看连接处","主筒后弧收成圆角短边，为槽斗向前让位；电源线和软排线不跨外侧。")],
    "盖板":[("lid-outer","共面外侧","四个普通模块上方同高，无 TF 小罩；只有喇叭和功放插头共用的隆起。"),("lid-inner","接线腔与胶肩","喇叭出线到功放插头同腔贯通；振膜侧声窗与喇叭硬框密封带不穿线。"),("lid-edge","侧面","保留键沿操作高度，外裙下包 7.6 mm。")],
    "号筒":[("horn-mouth","正对花冠","浅六瓣开口朝听者。"),("horn-profile","侧面看弯道","细颈很短，声道由底部快速展开。"),("horn-throat","根部蝴蝶结","宽圆叶片与号筒一体打印，不侵入声道；Ø15.14 mm 小端进定位圈，只在外圈点胶。")],
}


def photo(item):
    path,num,title,caption=item
    data=base64.b64encode((root/path).read_bytes()).decode()
    texture=' id="pcb-top"' if path=="kicad/renders/top.png" else ''
    return (f'<figure><button class="zoom" aria-label="放大：{title}"><img{texture} alt="{title}" '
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
    rows.sort(key=lambda r: (r["位号"]!="J10", not r["位号"].startswith("J")))
    for row in rows:
        code=row["嘉立创元器件编号"].strip()
        if code and code.startswith("C") and code[1:].isdigit():
            spec=f'<a href="https://www.lcsc.com/product-detail/{code}.html">{code}</a>'
        else:
            spec="待定 · 不下单"
        ref=row["位号"].split(",")[0].strip()
        url=images.get(code)
        if url and (not url.startswith("https://assets.lcsc.com/") or code not in url):
            raise ValueError(f"Unverified picture for {code}")
        gallery=url or f'https://www.lcsc.com/product-image/{code}.html?whichImg=0'
        attr=f' data-photo="{escape(url)}"' if url else ''
        pic=f'<a class="partpic" href="{escape(gallery)}" target="_blank" rel="noreferrer"{attr} aria-label="{code} 商城图册">{part_icon(ref,sockets.get(ref,0))}</a>'
        name,role=names[code]
        badge='<mark><strong>核订单：标准 8.5 mm</strong></mark><br>' if ref=="J4" else ""
        result.append(f'<tr><td>{pic}</td><td>{escape(row["位号"])}</td><td>{badge}<strong>{escape(name)}</strong><br>{escape(role)}<br><span class="hint">{escape(row["型号"])} · {escape(row["封装"])}</span></td><td>{spec}<br><a href="{escape(gallery)}" target="_blank" rel="noreferrer">看商城原图 ↗</a></td></tr>')
    count=len({r["嘉立创元器件编号"] for r in rows})
    placements=sum(len(r["位号"].split(",")) for r in rows)
    return "".join(result), f"{count} 种订料，对应 {placements} 个焊装位号"


files=[("docs/design-requirements.md","整机要求与改版验收计划"),("kicad/flower.kicad_pro","KiCad 工程"),("kicad/flower.kicad_pcb","布线板"),("kicad/renders/front-pin-guide.svg","正面逐孔核对图"),
       ("kicad/assembly/fit-1to1.pdf","1:1 孔位 PDF"),("kicad/assembly/bom.csv","立创 BOM"),
       ("kicad/assembly/positions.csv","顶面 CPL"),
       ("kicad/checks/flower.rpt","DRC 报告"),("kicad/assembly/parts-zh.csv","中文物料名称与用途"),("kicad/assembly/procurement.md","立创规格、方向与配料核对"),("kicad/README.md","接线与首次上电"),
       ("assets/references/README.md","厂商资料与规格依据"),("assets/references/tf-v3-guide.svg","TF 第三版插装图"),("models/README.md","打印与装配"),
       ("models/flower.scad","OpenSCAD 源模型")]
files+= [(f"models/{name}.{ext}",f"{label} · {ext.upper()}") for name,label in
         [("body","带后槽的底壳"),("lid","盖板"),("horn","花筒")] for ext in ["3mf","stl"]]
files.append(("firmware/bringup/README.md","ESP-IDF 首件诊断：编译与实物测试"))
files.append(("kicad/checks/electrical-audit.md","PCB 电路核对与首件检查"))
files.append(("docs/pcb-report.html","PCB 焊盘网络与位置"))
files.append(("docs/module-heights.md","模块高度与上盖逐项验收表"))
files.append(("kicad/assembly/jlc-order.md","嘉立创国内下单材料与方向核对"))
files.append(("kicad/assembly/flower-jlc-assembly.zip","四角版插件 BOM、工厂 CPL 与版本校验"))
files.append(("models/jlc-3d.md","嘉立创 3D 打印备料与试装"))
files.append(("models/print-bom.csv","本版三个打印件：用量、外包与 STL 校验"))
files.append(("docs/voice-clock/report.html","语音闹钟固件设计与实现"))
files.extend([("models/renders/battery-section.svg","后槽、双穿线孔和整盒提取尺寸"),
              ("models/pocket.scad","后槽尺寸、圆角及两路走线"),
              ("models/renders/assembly-clearance.json","整机装配量规与净空数据"),
              ("docs/unfinished-work.md","首件待验证项目")])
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
with (root/"models/print-bom.csv").open("w",encoding="utf-8-sig",newline="") as out:
    writer=csv.writer(out)
    writer.writerow(["打印件","每台数量","STL","3MF","X mm","Y mm","Z mm","实体 cm³","STL SHA-256"])
    for p,label in [("body","带电池后槽底壳"),("lid","共面上盖"),("horn","花筒")]:
        triangles=mesh(p)
        spans=[max(v[i] for t in triangles for v in t)-min(v[i] for t in triangles for v in t) for i in range(3)]
        volume=sum(a[0]*(b[1]*c[2]-b[2]*c[1])+a[1]*(b[2]*c[0]-b[0]*c[2])+a[2]*(b[0]*c[1]-b[1]*c[0])
                   for a,b,c in triangles)
        writer.writerow([label,1,p+".stl",p+".3mf",*(f"{v:.2f}" for v in spans),f"{abs(volume)/6000:.2f}",
                         sha256((root/"models"/(p+".stl")).read_bytes()).hexdigest()])
for view,parts in (("acoustic",("body","lid","horn")),("key",("body","lid")),("service",("body","lid")),
                   ("skirt",("body","lid")),("stacks",("body","lid")),("lead",("body","lid")),
                   ("speaker-tf",("body","lid")),("battery",("body","lid","horn"))):
    svg=(root/f"models/renders/{view}-section.svg").read_text(encoding="utf-8")
    if not all(stamps[p] in svg for p in parts):
        raise ValueError(f"{view}-section.svg does not match the final print meshes; regenerate the sections")
subprocess.run([sys.executable,str(root/"models/check_fit.py")],check=True)
bom_html,bom_summary=bom_table()
margin, horn_offset, depth, body_cm3 = footprint()
height=MOUNT+max(p[2] for t in mesh("horn") for p in t)
clearances=dict(clearance_rows())
fit=json.loads((root/"models/renders/assembly-clearance.json").read_bytes())
speaker_tf=fit["speaker_tf"]
board_interface=json.loads((root/"kicad/checks/case-interface.json").read_bytes())
standard_tf_top=PCB+board_interface["tf_stack_standard"]
if abs(speaker_tf["tf_top"]-PCB-board_interface["tf_stack"])>.01:
    raise ValueError("Speaker clearance was not measured with the released TF envelope")
overlap=speaker_tf["overlap"]
if min(overlap)>0:
    speaker_relation=(f"俯视重叠 {overlap[0]:.2f} × {overlap[1]:.2f} mm；在重叠区，"
                      f"标准装配上限到喇叭至少 {speaker_tf['speaker_bottom']-standard_tf_top:.2f} mm，"
                      f"按旧矮座部分插入的更高包络仍留 {speaker_tf['clearance']:.2f} mm。")
else:
    speaker_relation="喇叭与 TF 的最大装配包络在俯视方向错开；两者的 Z 高度差并非垂直干涉。"
pocket=fit["rear_pocket"]
lo,hi=pocket["shared_cavity"]
gx,gy,gz=pocket["pack_gauge"]
compact = pocket["compact"]
if abs(depth-compact["depth"])>.01 or abs(body_cm3-compact["body_volume_mm3"]/1000)>.01:
    raise ValueError("Fit report does not match the assembled envelope or body volume")
def sizes(values):
    return " × ".join(num(x) for x in values)

amp=clearances["功放插座及线尾"]
terminal=clearances["矮型电源端子"]
stack_rows="".join(
    f"<tr><th>{label}</th><td>{r['center'][0]:+.2f}, {r['center'][1]:+.2f}</td>"
    f"<td>{r['size'][0]:.2f} × {r['size'][1]:.2f}</td><td>{r['top']-PCB:.2f}</td>"
    f"<td>{r['roof']-PCB:.2f}</td><td>{r['clearance']:.2f}</td></tr>" for label,r in clearances.items())
features=fit["module_heights"]
md=["# 模块高度与上盖验收表", "",
    "输入约束见[整机设计要求](design-requirements.md)及[模块叠高的计算口径](../models/README.md#模块叠高与验收口径)。"
    "本表记录计算与最终 STL 核验，不是实物测高；所有数值单位为 mm。","",
    f"桌面 Z0，载板元件面 Z{PCB:.2f}。占高从载板元件面量起，绝对顶 Z＝载板元件面 Z＋占高；"
    "净空＝该组件整个验收占位内的最低盖内面 Z－绝对顶 Z。共面指可见外表面，按键低台下方或音频隆起内的实际内面按网格另算。","",
    "| 模块 / 部位 | 组成或依据 | 载板以上占高 | 绝对顶 Z | 最低盖内 Z | 最小净空 |",
    "|---|---|---:|---:|---:|---:|"]
for r in features:
    if abs(r["top"]-PCB-r["height"])>.01 or abs(r["roof"]-r["top"]-r["clearance"])>.01 or r["clearance"]<0:
        raise ValueError(f"Inconsistent height or interference: {r['label']}")
    md.append("| {} | {} | {:.2f} | {:.2f} | {:.2f} | {:.2f} |".format(
        r["label"].replace("|","／"),r["basis"].replace("|","／"),r["height"],r["top"],r["roof"],r["clearance"]))
md.extend(["", "## 从设计反查成品", "",
    f"- 普通模块外平面 Z{COMMON_TOP:.2f}，无 TF 专属小罩；[上盖外侧](../models/renders/lid-outer.png)。",
    f"- 标准 TF 与喇叭净空 {speaker_tf['cases']['standard']['speaker_clearance']:.2f}；旧矮座包络与喇叭净空 {speaker_tf['cases']['legacy']['speaker_clearance']:.2f}；[重叠区剖面](../models/renders/speaker-tf-section.svg)。",
    "- 喇叭和功放插头上方为连续隆起；[双线贯通剖面](../models/renders/lead-section.svg)与[实际验收数据](../models/renders/assembly-clearance.json)对应。"
    "实物须复核线尾、连接器配合和胶封，网格不能证明气密或电接触。",
    "", f"核验上盖 STL SHA-256：`{fit['lid_sha256']}`。"])
(here/"module-heights.md").write_text("\n".join(md)+"\n",encoding="utf-8")
for tag,value in {"hero":photo(photos[0]),"board_sha":board_sha,"height":f"{height:.2f}","depth":f"{depth:.2f}","saved_depth":f"{107.4-depth:.2f}","body_cm3":f"{body_cm3:.2f}","seat":f"{SEAT:.2f}","mount":f"{MOUNT:.2f}","rim":f"{RIM:.2f}","pcb_bottom":f"{PCB_BOTTOM:.2f}","pcb":f"{PCB:.2f}","cam_status":cam_status,"gallery":"".join(map(photo,photos[1:])),
                  "assembly_notices":(here/"assembly-notices.html").read_text(encoding="utf-8"),
                  "body_sha":fit["body_sha256"],"lid_sha":fit["lid_sha256"],"wall":num(pocket["wall_thickness"]),
                  "horn_sha":fit["horn_sha256"],"case_width":f"{pocket['compact']['width']:.2f}",
                  "key_gap":f"{fit['key_sweep']['min_lid_side_gap']:.2f}",
                  "key_above":f"{fit['key_sweep']['pressed_crown_above_lip']:.2f}",
                  "saved_cm3":f"{56.340344-body_cm3:.2f}","saved_pct":f"{100*(1-body_cm3/56.340344):.1f}",
                  "footprint":photo(("models/renders/footprint.svg","俯视","号筒投影与真实支撑边界",f"相对桌面接触凸包的带符号余量 {margin:+.2f} mm；均匀材料号筒形心偏心 {horn_offset:.2f} mm。")),
                  "sections":"".join(photo((f"models/renders/{v}-section.svg",n,title,caption))
                             for v,n,title,caption in [("acoustic","A–A","声路截面：后方喇叭与偏心短喉",f"名义胶肩 Z{SEAT:.2f}、号筒安装面 Z{MOUNT:.2f}；喉口向右后微偏仍在声窗上方。塑料与花筒轮廓来自导出网格。"),
                                 ("key","B–B","按键截面：低键沿，常规可更换帽","尺寸按已装配的普通 1u 键帽估算；图示松手及按到底的最坏组合。"),
                                 ("service","C–C","锁盖沉孔与 Type-C 底部隐线","剖开底壳看整只插头的通路、线上方的连续表皮和下方桌面。"),
                                 ("skirt","D–D","盖裙与截短后缘","盖裙的侧面横剖不等于完整圆筒；后缘单独让位给槽斗。"),
                                 ("stacks","E–E","模块高度与合盖净空","按实际盖板网格剖切，并检查整个模块包络而非只量中心。"),
                                 ("lead","F–F","喇叭短边线根与功放插头","右上俯剖显示喇叭短边中央的敞口槽和双线回弯；另附功放端纵剖与电源端子横剖。"),
                                 ("speaker-tf","G–G","TF 最高焊点与新版喇叭座","对比标准 8.5 mm 排母、旧矮座不完全插入的最大包络，以及喇叭背部与局部盖面。"),
                                 ("battery","H–H","共享后槽：就位、提出、收线和双孔","左侧按相同比例画出整盒的两个位置；右侧实切隐藏走线和减重腔。槽内没有电池与插头之间的隔挡。")]),
                  "pocket_fit":f"电池盒标称 {sizes(pocket['pack_nominal'])} mm（宽 × 厚 × 高）；以 {sizes(pocket['pack_gauge'])} mm 较大量规核算。整个共享槽的直壁净宽 × 深为 {sizes((hi[0]-lo[0],hi[1]-lo[1]))} mm，不把圆角当作直角可用空间。槽底 Z{num(lo[2])}，槽缘 Z{num(hi[2])}，量规顶比槽缘低 {num(hi[2]-lo[2]-gz)} mm。",
                  "pocket_use":f"按图中示例布线，从指槽握住盒体，向上提 {num(pocket['lift'])} mm，再到壳外开盒、拨开关或换电池。电池线在共享槽内的收纳路径长 {pocket['lead_length_in_lane']:.1f} mm，整盒提出后需 {pocket['lead_length_lifted']:.1f} mm；未含电子舱段。插头与活动线长须用实物确认。",
                  "clearance_proof":f"花型口与内收槽斗沿前后方向至少相隔 {pocket['compact']['horn_pocket_min_y_gap']:.3f} mm，整盒上提扫掠与花型口至少相隔 {pocket['compact']['horn_pack_sweep_min_y_gap']:.3f} mm。保留 TF 卡完整后拔行程后的最小余量为 {pocket['compact']['tf_service_min_y_gap']:.2f} mm。",
                  "cable_gauges":f"收纳端直式 Type-C 整头量规（宽 × 厚 × 长）{sizes(pocket['usb_go'])} mm；电源线束量规 {sizes(pocket['wire_go'])} mm。断电开盖，抬壳至少 {num(pocket['underside']['bottom_rotation_lift'])} mm 从底部转平回送；这与板端薄插头的插合高度不同。不能据此保证任意直角头或长尾套都能通过。",
                  "speaker_fit":f"以载板顶面 Z{PCB:.2f} 为基准，标准 J4 量规最高焊点 Z{standard_tf_top:.2f}；兼容旧座的更高量规顶 Z{speaker_tf['tf_top']:.2f}。喇叭底 / 顶 Z{speaker_tf['speaker_bottom']:.2f} / Z{speaker_tf['speaker_top']:.2f}，胶肩实网格 Z{speaker_tf['seat']:.2f}。{speaker_relation} 平盖顶 Z{COMMON_TOP:.2f}。",
                  "amp_fit":f"功放板体、焊点和板上贴片按各自包络核高（见下表），不是把白座顶当作整块功放板的上表面。插头及线尾合并量规最高 Z{amp['top']:.2f}，接线区盖内最低 Z{amp['roof']:.2f}，净空 {amp['clearance']:.2f} mm。",
                  "common_top":f"{COMMON_TOP:.2f}",
                  "feature_rows":"".join(f"<tr><th>{escape(r['label'])}</th><td>{escape(r['basis'])}</td>"
                      f"<td>{r['height']:.2f}</td><td>{r['top']:.2f}</td><td>{r['roof']:.2f}</td>"
                      f"<td>{r['clearance']:.2f}</td></tr>" for r in fit["module_heights"]),
                  "terminal_fit":f"电源端子量规顶 Z{terminal['top']:.2f}，占位上方最低盖内面 Z{terminal['roof']:.2f}，净空 {terminal['clearance']:.2f} mm。",
                  "stack_rows":stack_rows,
                  "multiview":"".join(f'<h3>{part}</h3><div class="grid">'+
                          "".join(photo((f"models/renders/{v}.png",part,t,c)) for v,t,c in views)+"</div>"
                          for part,views in piece_views.items()),
                  "fixings":photo(("models/renders/screw-map.png","定位","四柱托板，两颗螺丝从底部向上锁盖","H1、H2、H4 锁紧，H3 可只承托，需要锁紧时全尼龙。L2、L3 由底面沉孔进入。")),
                  "battery_view":photo(("models/renders/battery-service.png","维护","就位与整盒直提","盒体和线束在同一个无隔挡槽内；位置可调，余线需避开提取路径，不靠导线提盒。")),
                  "key_view":photo(("models/renders/key-service.png","行程","自备常规 1u 键帽：左松手、右触底","示意包络不是打印件。浅色是实际下沉盖面，图中按 10 mm 帽高、3 mm 啮合、4.3 mm 全行程显示。")),
                  "usb":photo(("models/renders/usb-service.png","USB","Type-C 软排线穿内壁，收于槽内","电池双线走相邻的独立小孔；接电脑前先从 J10 断开外部 5 V。实际插头与弯曲半径需试配。")),
                  "tf":photo(("assets/references/tf-v3-guide.svg","TF","开盖后从后方水平插拔","右端方形焊盘为地，其旁为 3.3 V；金属卡座朝下，5 V 外排悬空。")),
                  "files":"".join(link(*p) for p in files),
                  "bom":bom_html,"bom_summary":bom_summary}.items():
    template=template.replace("{{"+tag+"}}",value)
if (here/"assembly-view.html").is_file():
    view=assembly_view(fit,board_interface)
else:
    print("Missing assembly-view.html; using the exported lid and lead section for the assembly view.")
    view=('<section id="assembly3d"><h2>上盖内侧与喇叭装入方向</h2><div class="twocol">'+
          photo(("models/renders/lid-inner.png","上盖内侧","线根和喇叭一起直装",
                 "短边出线对准宽槽，不要把线折到框底。原圆肩版只需重印上盖。"))+
          photo(("models/renders/lead-section.svg","F–F","右上图为线根俯剖",
                 "从下方装入，确认四周硬框贴平、双线不受力后再封胶。"))+'</div></section>')
    template=template.replace('href="#assembly3d">3D 透视','href="#assembly3d">上盖装配')
template=template.replace("{{assembly_view}}",view)
(here/"design-report.html").write_text(template,encoding="utf-8")
