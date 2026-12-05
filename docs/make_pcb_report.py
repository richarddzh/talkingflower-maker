"""Build the offline PCB walkthrough using KiCad's bundled Python."""

import base64
import csv
from hashlib import sha256
from html import escape
from pathlib import Path

import pcbnew as k


ROOT = Path(__file__).resolve().parents[1]
KICAD = ROOT / "kicad"
BOARD = KICAD / "flower.kicad_pcb"

GROUPS = (
    ("battery", "A · 电池输入", (
        ("J10", "接四节 AAA 的红、黑线。红线接 1/BAT+，黑线接 2/GND；从左侧进线。"),
        ("F1", "1.5 A 保持电流的自恢复保险丝。过流升温后阻值增大，用来限制作故障时的持续电流，不是精密的 1.5 A 限流器。"),
        ("Q1", "P 沟道 MOSFET 做反接保护。正确极性时导通，压降通常小于串联普通二极管；不是电源选择开关。"),
        ("U3", "固定 5 V 同步降压，将 BAT_SAFE 变成 BAT_5；输入不足时只能进入低压差状态，不能升压。"),
        ("C10", "10 µF 输入电容，在 U3 附近提供开关电流，缩小电池支路的热回路。"),
        ("C11", "100 nF 自举电容，跨接 BST_U3 和 SW_U3，为高侧开关的驱动提供浮动电源；不是对地旁路。"),
        ("L2", "4.7 µH 降压储能电感，把 SW_U3 的开关脉冲送到 BAT_5 的滤波端。"),
        ("C12", "第一只 22 µF BAT_5 输出滤波电容，与 L2 抑制开关纹波。"),
        ("C13", "第二只 22 µF BAT_5 输出滤波电容，与 C12 并联、共同缓冲负载变化。"),
    )),
    ("mux", "B · USB 优先切换", (
        ("U2", "TPS2116 选择 HOST 或 BAT_5 作为 SYS。USB 有效时优先，从未选择的输入隔离回流；不给 AAA 充电。"),
        ("R4", "30 kΩ，HOST 到 PR1 的分压上臂。与 R5 决定 USB 优先切换门槛。"),
        ("R5", "10 kΩ，PR1 到地的分压下臂。标称门槛约 4.0 V，不是 USB 电流限制。"),
        ("C14", "1 µF，HOST 对地输入旁路，供 U2 的 USB 输入本地去耦。"),
        ("C15", "1 µF，BAT_5 对地输入旁路，是 U2 电池输入附近的去耦；不是 U3 的主输出电容。"),
        ("C16", "10 µF，SYS 对地的陶瓷电容，给电源选择后的输出做就地旁路。"),
        ("C18", "100 µF，SYS 上的钽电容，用于短时缓冲负载和切换。色带标正极接 SYS；它不能保证切源不重启。"),
    )),
    ("rail", "C · 外设 3.3 V", (
        ("U1", "AP63200 把 SYS 降成独立外设 3V3，供功放、TF 和麦克风。它与微雪板载 LDO 的 3.3 V 输出不并联。"),
        ("C5", "10 µF 输入旁路，紧靠 U1，提供降压开关循环所需脉冲电流。"),
        ("C6", "100 nF 自举电容，跨接 BST_U1 和 SW_U1，给 U1 高侧栅极驱动供电。"),
        ("L1", "6.8 µH 电感，储能并配合 C7/C8 把 SW_U1 的开关波形滤为直流。"),
        ("C7", "第一只 22 µF 外设 3V3 主输出电容，抑制纹波。"),
        ("C8", "第二只 22 µF 输出电容，与 C7 并联；反馈取样接在输出端，不从 SW 节点取样。"),
        ("R2", "196 kΩ，3V3 到 FB 的反馈上臂。与 R3 共同设定约 3.33 V。"),
        ("R3", "62 kΩ，FB 到地的反馈下臂。不能只替换 U1 而忽略这两个阻值。"),
        ("C9", "100 pF 前馈电容，和 R2 并联，用于调整反馈的高频响应，不负责存储供电能量。"),
    )),
    ("usb", "D · USB 数据与保护", (
        ("J8", "唯一对外的 USB-C。HOST 是输入电源，D+/D− 是 USB 2.0 数据；两组插向共用一对数据线。"),
        ("R6", "CC1 上的独立 5.1 kΩ Rd，向另一端声明本板是受电设备。"),
        ("R7", "CC2 上的独立 5.1 kΩ Rd，使反向插入也可识别。两只 Rd 不协商 PD，也不保证主机可给 1.5 A。"),
        ("D1", "USBLC6-2SC6，为靠近插口的数据线提供静电放电泄放路径；不是 USB 数据开关。"),
        ("U4", "双路双向模拟开关。USB 被选中时接通两根数据线；电池模式断开，避免主控 D+ 上拉向未供电的主机馈电。"),
        ("R8", "10 kΩ，把 U2 的状态信号 USB_SEL 上拉到 SYS，由该信号控制 U4。"),
        ("C17", "100 nF，U4 电源脚旁路，给数据开关本地去耦；不串接在 D+/D− 上。"),
    )),
    ("io", "E · 主控、声音、TF 与按键", (
        ("J1", "微雪主控左排。1 脚给模块 5V 输入送 SYS；3 脚的模块 3V3 输出在载板上不接。还有按键、SPI 和共用 I²S 时钟。"),
        ("J2", "微雪主控右排。3/4 脚接模块 USB D+/D−，也引出 SPI、麦克风数据及功放数据。"),
        ("J3", "MAX98357A 功放插座，接外设 3V3 与 I²S。扬声器接功放桥接输出，两根都不能接地。"),
        ("J4", "V474 TF 卡模块插座，方焊盘 1 为 3V3，另外接 SPI 和地；不用转接排母或跳线。"),
        ("J6", "麦克风的 BCLK/WS 时钟与 L/R 选择脚；L/R 接地，让模块用左声道。"),
        ("J7", "麦克风外设 3V3、电源地和 MIC_SD 输出；数据送回主控，不经过功放。"),
        ("SW1", "机械按键。按下把 KEY（GPIO0）接地；松开依赖固件启用内部上拉和去抖。"),
    )),
)


def placement_map(board, footprints):
    """Draw the top view from the same footprint and board outline data as CAM."""
    def coord(p):
        return (400 + 8 * (k.ToMM(p.x) - 100), 430 + 8 * (k.ToMM(p.y) - 100))

    def bounds(boxes):
        return (coord(k.VECTOR2I(min(b.GetLeft() for b in boxes), min(b.GetTop() for b in boxes))),
                coord(k.VECTOR2I(max(b.GetRight() for b in boxes), max(b.GetBottom() for b in boxes))))

    def rect(b, cls, radius=2):
        (x, y), (right, bottom) = b
        return (f'<rect class="{cls}" x="{x:.2f}" y="{y:.2f}" width="{right-x:.2f}" '
                f'height="{bottom-y:.2f}" rx="{radius}"/>')

    outline = k.SHAPE_POLY_SET()
    if not board.GetBoardPolygonOutlines(outline, False) or outline.OutlineCount() != 1:
        raise ValueError("Placement map requires one valid PCB outline")
    chain = outline.COutline(0)
    points = " ".join("%.2f,%.2f" % coord(chain.CPoint(i)) for i in range(chain.PointCount()))
    parts = []
    centers = {}
    for ref, footprint in sorted(footprints.items()):
        shapes = [s for s in footprint.GraphicalItems()
                  if isinstance(s, k.PCB_SHAPE) and s.GetLayer() == k.F_Fab]
        if not shapes:
            raise ValueError(f"{ref} lacks a body outline")
        box = bounds([s.GetBoundingBox() for s in shapes])
        (left, top), (right, bottom) = box
        centers[ref] = ((left + right) / 2, (top + bottom) / 2)
        pads = []
        for pad in footprint.Pads():
            if pad.GetAttribute() == k.PAD_ATTRIB_NPTH:
                continue
            pads.append(rect(bounds([pad.GetBoundingBox()]), "pad"))
        parts.append(f'<g class="part" id="part-{ref}" data-center="{centers[ref][0]:.2f} {centers[ref][1]:.2f}">'
                     f'{rect(box, "body")}{"".join(pads)}</g>')

    # Balanced columns keep the identifiers readable; each line lands on the
    # CAD body center. The selected footprint and line have their own highlight.
    by_x = sorted(centers, key=centers.__getitem__)
    half = len(by_x) // 2
    guides, labels = [], []
    for left, refs in ((True, by_x[:half]), (False, by_x[half:])):
        x = 25 if left else 703
        edge = x + 72 if left else x
        elbow = 118 if left else 682
        order = sorted(refs, key=lambda ref: centers[ref][1])
        for index, ref in enumerate(order):
            y = 81 + index * 29
            cx, cy = centers[ref]
            guides.append(f'<path class="leader" id="leader-{ref}" '
                          f'd="M{edge},{y}H{elbow}L{cx:.2f},{cy:.2f}"/>')
            labels.append(f'<a href="#{ref}" class="map-label" data-position="{ref}" '
                          f'aria-label="定位 {ref}"><rect x="{x}" y="{y-11}" width="72" height="22" rx="4"/>'
                          f'<text x="{x+36}" y="{y+5}">{ref}</text></a>')
    return (f'<svg class="placement" viewBox="0 0 800 720" xmlns="http://www.w3.org/2000/svg" '
            f'aria-label="PCB 元件面定位图，后方 USB 在上"><title>按实板坐标绘制的元件定位</title>'
            f'<g id="placement-board"><polygon class="board" points="{points}"/>{"".join(parts)}</g>'
            f'{"".join(guides)}{"".join(labels)}</svg>')


def build():
    board = k.LoadBoard(str(BOARD))
    digest = sha256(BOARD.read_bytes()).hexdigest()
    revision = board.GetTitleBlock().GetRevision()
    if digest not in (KICAD / "checks" / "electrical-audit.md").read_text(encoding="utf-8"):
        raise ValueError(f"No electrical review for {revision} ({digest})")
    footprints = {f.GetReference(): f for f in board.GetFootprints() if not f.GetReference().startswith("H")}
    with (KICAD / "assembly" / "bom.csv").open(encoding="utf-8-sig", newline="") as src:
        bom = {ref.strip(): row for row in csv.DictReader(src) for ref in row["Designator"].split(",")}
    refs = [ref for _, _, entries in GROUPS for ref, _ in entries]
    if len(set(refs)) != len(refs) or set(refs) != footprints.keys() or set(refs) != bom.keys():
        raise ValueError("Component explanations must cover each fitted designator exactly once")

    sections = []
    for section, title, entries in GROUPS:
        rows = []
        for ref, role in entries:
            row = bom[ref]
            f = footprints[ref]
            if row["Footprint"] != f.GetFPIDAsString():
                raise ValueError(f"Stale BOM footprint for {ref}")
            pads = {p.GetNumber(): p.GetNetname() or "NC" for p in f.Pads() if p.GetNumber()}
            pin_text = " · ".join(f"{n}: {net}" for n, net in sorted(pads.items(), key=lambda p: (len(p[0]), p[0])))
            code = row["LCSC Part #"]
            rows.append(f'<tr id="{ref}"><th scope="row">{ref}<br>'
                        f'<a href="#component-map" class="locate" data-locate="{ref}">板上定位</a></th>'
                        f'<td><a href="https://www.lcsc.com/product-detail/{escape(code)}.html">{escape(code)}</a>'
                        f'<br><span class="mpn">{escape(row["Comment"])}</span></td><td><span class="role">{escape(role)}</span>'
                        f'<details><summary>实板焊盘网络</summary><code>{escape(pin_text)}</code></details></td></tr>')
        sections.append(f'<section id="{section}"><h2>{title}</h2><table><thead><tr>'
                        '<th>位号</th><th>物料</th><th>它的作用</th></tr></thead><tbody>'
                        + "".join(rows) + "</tbody></table></section>")

    render = base64.b64encode((KICAD / "renders" / "top.png").read_bytes()).decode("ascii")
    board_map = placement_map(board, footprints)
    options = "".join(f'<optgroup label="{title}">'
                      + "".join(f'<option value="{ref}"{" selected" if ref == "J6" else ""}>'
                                f'{ref} · {escape(bom[ref]["Comment"])}</option>' for ref, _ in entries)
                      + "</optgroup>" for _, title, entries in GROUPS)
    html = f"""<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Talking Flower · PCB 原理与小元件</title>
<style>
body{{font:16px/1.65 system-ui,sans-serif;background:#f3f5f0;color:#163129;margin:0}}
main{{max-width:1100px;margin:auto;padding:1.6rem}} a{{color:#165e4c}} h1,h2{{line-height:1.25}}
figure{{margin:1rem 0}} img{{width:min(100%,520px);border-radius:8px}}
.intro{{display:flex;gap:1.5rem;flex-wrap:wrap}} .intro div{{flex:1;min-width:16rem}}
code{{overflow-wrap:anywhere}} aside{{padding:.9rem 1rem;background:#fff2cd;border-radius:8px}}
table{{width:100%;margin-bottom:1.4rem;border-collapse:collapse;background:white}}
th,td{{padding:.55rem .65rem;text-align:left;vertical-align:top;border-bottom:1px solid #d5ded5}}
thead th{{background:#dce9df}} summary{{color:#3f6054;cursor:pointer}}
.trace{{background:#e5eee7;padding:.7rem 1rem;border-radius:8px}}
.map-frame{{overflow-x:auto;background:#edf2ed;border:1px solid #c6d6c9;border-radius:8px}}
.locator{{display:grid;grid-template-columns:minmax(0,2fr) minmax(17rem,1fr);gap:1rem;align-items:start}}
.inspect{{position:sticky;top:.7rem;background:white;border:1px solid #c6d6c9;border-radius:8px;padding:.8rem;margin:0}}
.inspect label{{display:block;font-weight:650}}
.inspect select{{max-width:100%;font:inherit;margin:.3rem 0}}
.inspect svg{{width:100%;height:auto;display:block;background:#edf2ed;border-radius:6px;margin:.45rem 0}}
.inspect h3,.inspect p{{margin:.45rem 0}}
@media(max-width:980px){{.locator{{grid-template-columns:1fr}}.inspect{{position:static;grid-row:1}}}}
.placement{{display:block;width:100%;min-width:610px;max-width:900px;margin:auto}}
.board{{fill:#255d50;stroke:#174239;stroke-width:1.5}}
.part .body{{fill:#a3b8a8;stroke:#163b34;stroke-width:1.2}}
.part .pad{{fill:#f1ce7b}}
.placement .leader{{fill:none;stroke:#152f2c;stroke-width:1;opacity:.43;pointer-events:none}}
.placement .leader.active{{stroke:#eb791e;stroke-width:3;opacity:1}}
.part.active .body{{fill:#ffb74d;stroke:#fff1b6;stroke-width:3}}
.placement .map-label rect{{fill:#fff;stroke:#839c8a}}
.placement .map-label text{{fill:#153c34;font-size:15px;text-anchor:middle;font-weight:650}}
.placement .map-label.active rect,.placement .map-label:hover rect,.placement .map-label:focus rect{{fill:#ffe4a3;stroke:#b45215;stroke-width:2}}
.locate{{font-size:.84rem;white-space:nowrap}} tr:target{{background:#fff1cb}}
</style></head>
<body><main>
<header><p><strong>{escape(revision)}</strong> · 独立电路说明 · {len(refs)} 个焊装位号</p>
<h1>Talking Flower：PCB 原理与小元件</h1>
<p>这不是装配图册或原理图文件。信号路径是便于阅读的功能图；各器件的焊盘网络来自保存的 KiCad 实板。</p>
<nav><a href="#component-map">板上怎么找</a> · <a href="#module-boundary">子板与减料</a> · <a href="#battery-life">待机与续航</a> · <a href="#bench">首件怎么量</a></nav></header>
<section id="component-map"><h2>板上怎么找：{len(refs)} 个位号逐一定位</h2>
<p>从元件面俯看，USB 向上。引线终点是 KiCad 封装本体中心，浅金色小块是焊盘。
点击图上位号或从选择框切换，旁边立即显示局部图、作用和焊盘。定位图不依赖 PCB 丝印；
封装轮廓用外接框表示，不是贴装渲染图。</p>
<aside><strong>对照旧照片：</strong> H 版 J6 和 J7 之间那个未印号的小件是 C4；I 版已去掉。
旧标记 <code>J1 C3 J2</code> 指插接的 ESP32-C3 开发板，不是两排之间有一个元件。
I 版改印 <code>J1 ESP32 J2</code>；<a href="#component-map" data-locate="J1">J1</a> 和
<a href="#component-map" data-locate="J2">J2</a> 是两排独立排母。</aside>
<div class="locator">
<div class="map-frame">{board_map}</div>
<div class="inspect">
<label for="part-select">按功能或位号选元件</label><select id="part-select">{options}</select>
<svg viewBox="570 535 100 74" id="part-zoom" role="img" aria-label="J6 局部放大">
<use href="#placement-board"/></svg>
<div id="selection" aria-live="polite"><h3 id="selected-ref">J6</h3>
<p id="selected-part"></p><p id="selected-role">麦克风的时钟与声道选择。</p></div>
<details><summary>实板焊盘网络</summary><code id="selected-pins"></code></details>
</div></div>
<details><summary>看原始 PCB 渲染，与定位图方向相同</summary>
<figure><img alt="{escape(revision)} 载板正面，J8 在上" src="data:image/png;base64,{render}">
<figcaption>这张图保留实际丝印；小元件未印或被覆盖时看上面的定位图。</figcaption></figure></details></section>
<div class="intro"><div><h2>先弄清三条电源网</h2>
<p class="trace">电池 → <a href="#J10">J10</a> → <a href="#F1">F1</a> → <a href="#Q1">Q1</a>
→ <a href="#U3">U3</a> → <b>BAT_5</b> → <a href="#U2">U2</a><br>
USB 的 <b>HOST</b> → <a href="#U2">U2</a>（有效时优先）<br>
U2 输出 <b>SYS</b> → <a href="#J1">J1</a> 上的主控电源输入；也 → <a href="#U1">U1</a>
→ <b>外设 3V3</b>（功放、TF、麦克风）。</p>
<p class="trace">USB D+/D− → <a href="#D1">D1</a> 保护 → <a href="#U4">U4</a> 接通或隔离
→ 主控原生 USB；录音、播放走 I²S，TF 走 SPI。</p>
<aside><strong>只从 J8 接 USB。</strong> 微雪原生口的 VBUS 与模块 5V 输入相连，电池供电时也可能带电。
USB 有效时不并联电池，不给 AAA 充电。不要把模块 3V3 输出与外设 3V3 相连。</aside></div></div>
<details id="parts-table"><summary>展开 {len(refs)} 个位号的完整清单（备查和打印）</summary>
{"".join(sections)}</details>
<section id="module-boundary"><h2>先核对子板，再决定哪些可以省</h2>
<p>MAX98357A、INMP441、微雪 ESP32-C3-Zero-M 都是已装配的子板。
子板上的 C1/C2 等编号与这块载板的 C1/C2 无关。下表区分<strong>完整电路</strong>、<strong>同款商品照片</strong>和
<strong>裸芯片参考资料</strong>，不把这三种证据混用。</p>
<table><thead><tr><th>所购子板</th><th>确认了什么</th><th>对载板减料的影响</th></tr></thead><tbody>
<tr><th scope="row">微雪 ESP32-C3-Zero-M</th>
<td>有<a href="https://docs.waveshare.com/ESP32-C3-Zero/Resources-And-Documents">原厂硬件资料</a>与
<a href="../assets/references/c3-schematic.pdf">完整原理图</a>。USB VBUS 与 5V 输入同网；
板载 LDO 的 VIN、VOUT 都各有 10 µF 电容（C66、C67），3.3 V 上另有 C9（10 µF）、C10（100 nF）等去耦。</td>
<td>不给 MCU 的 3.3 V 再并一路稳压或旁路；载板 U1 为另外三块子板供电。C16/C18 接共用 SYS，
与 MCU 板上 LDO 输出电容不在同一网络。</td></tr>
<tr><th scope="row">淘宝 MAX98357A 白插座功放板</th>
<td><a href="https://item.taobao.com/item.htm?id=1086259017988">同款商品</a>的
<a href="../assets/references/amp-board.jpg">存档正面</a>可见多颗电容、L1/L2 和 R1，并非裸芯片。
公开访问转登录；照片不能证明每件的数值、具体网络或 SD/GAIN 偏置，未找到这款完整电路。</td>
<td>I 版直接给子板供电，去掉 H 版额外的高频旁路 C2 与 220 µF 储能 C1。
首件量功放 VIN 在最大拟用音量、低电池电压下的瞬态，不能把子板的小电容当成 220 µF 的等效替代。</td></tr>
<tr><th scope="row">国产 MK025336 INMP441 麦克风板</th>
<td><a href="https://detail.tmall.com/item.htm?id=585410760471">同款商品</a>转登录。
<a href="../assets/references/mic-domestic-presoldered.jpg">商品存档</a>可确认封装、针脚和声孔，
不能确认元件面全部线路；裸芯片手册只是参考，不是该子板的 BOM。</td>
<td>I 版不再加载板 C4。用同款已焊子板，测功放同时工作或 USB 供电时的录音底噪。</td></tr>
<tr><th scope="row">V474 TF 读卡子板</th>
<td><a href="../assets/references/tf-v474-store-both.jpg">存档图</a>可见贴片阻容，不能确认所有数值与网络。</td>
<td>I 版去掉载板 C3 和 R1，直接接入。固件在应用内让片选空闲为高；首件查冷启动、复位期间的片选和读写瞬态。</td></tr>
</tbody></table>
<aside><strong>最简原则：</strong> 已去掉 H 版 C1–C4 和 R1。保留的是两路电源管理、烧录接口及必要的滤波、
自举和反馈；这不是对未测子板的电气兼容性承诺。</aside>
</section>
<section id="battery-life"><h2>深度休眠能省多少？</h2>
<p><strong>当前原型尚无整机休眠实测。</strong>
ESP32 深睡不会切断 U1：它的 EN 连到 SYS，TF、麦克风和功放仍有供电。
功放 J3-5 没接 GPIO，不能假设停 I²S 后实际模块就进入硬件关断；首测固件也不是定时播放／深睡成品固件。</p>
<p>例如四节 AAA 串联后，在这台机器的负载和截止电压下<strong>可用容量若为 800 mAh</strong>，
每小时唤醒与读卡 2 秒（电池端 100 mA）、播放 10 秒（电池端 300 mA），余下 3588 秒深睡。
启动及播放每天共约用 21.3 mAh，余下按电池端深睡电流计算。以下只是假设，不是电池寿命承诺。
四节串联不把 mAh 乘四；<a href="https://data.energizer.com/pdfs/e92.pdf">Energizer E92 曲线</a>
也说明负载与截止电压会改变可用容量，本板带载截止与电池厂曲线的条件不同。</p>
<table><thead><tr><th>整机电池待机电流</th><th>平均总电流（约）</th><th>条件续航（约）</th></tr></thead><tbody>
<tr><td>0.1 mA（低功耗改版目标）</td><td>0.99 mA</td><td>34 天</td></tr>
<tr><td>0.5 mA</td><td>1.39 mA</td><td>24 天</td></tr>
<tr><td>1 mA</td><td>1.89 mA</td><td>18 天</td></tr>
<tr><td>3 mA</td><td>3.88 mA</td><td>9 天</td></tr>
<tr><td>5 mA</td><td>5.87 mA</td><td>6 天</td></tr>
</tbody></table>
<p><strong>最有价值的是切外设电、处理 R8，不是删一排电容。</strong>
按 <a href="https://www.ti.com/lit/ds/symlink/tps2116.pdf">TI 数据手册</a>，电池状态下 ST 拉低，
10 kΩ 的 R8 从 SYS 取约 0.38–0.50 mA（按 SYS 3.8–5.0 V），
这是 SYS 侧电流，不可直接当成实测电池电流。反馈 R2/R3 在外设 3.3 V 上约取 13 µA；
R4/R5 在 USB 有电时从 HOST 分压。
陶瓷电容充完电不持续作负载；电解和钽电容有漏电，但不应为省电直接删除滤波、自举、反馈、保护或储能元件。</p>
<p>C18 缓冲 SYS；C7/C8 与 C12/C13 仍是各自降压级的输出电容，不是多焊了一份。
部件数减少不等于已量得续航改善；还要测电池端和子板实际电流。</p>
<p><strong>固件周期：</strong> 定时唤醒后尽快挂卡、播放；结束前停止 I²S、结束读写并卸载卡，TF_CS 回高；
不初始化无用的 Wi‑Fi、蓝牙和指示灯。按
<a href="https://docs.espressif.com/projects/esp-idf/en/stable/esp32c3/api-reference/system/sleep_modes.html">ESP-IDF 深睡文档</a>
设置 RTC 定时唤醒，休眠时间从 3600 秒减去本周期运行时间。深睡唤醒重新启动应用，不恢复原 RAM 执行；
USB 调试模式仍应保持可访问。<a href="../assets/references/max98357ab.pdf">ADI 原厂资料</a>区分功放停时钟待机
（典型约 340 µA）与 SD_MODE 关断（典型约 0.6 µA）；
<a href="https://www.digikey.com/htmldatasheets/production/1431884/0/0/1/inmp441-datasheet.html">INMP441 数据手册</a>
列出停 SCK、仍使能时约 0.8 mA。两者都是芯片条件，不是子板或电池端实测。
该周期是下一步固件方案，尚未烧录或验证。</p>
<p>启用固件深睡后，先量 J10 处<strong>带全部模块</strong>的稳定休眠电流和一次完整唤醒的用电量；
需要定位耗电时，断电后分别取下功放、TF、麦克风做对照。不预先加器件。
只有实测续航不达标时，才按耗电来源评估是否改电源管理；R8 同时决定 U4 的状态，不能直接拆除。</p></section>
<section id="bench"><h2>首件怎么量</h2>
<ol><li>不插模块，分别限流上电验证电池单供与 USB 单供。量 HOST、BAT_5、SYS 和外设 3V3。</li>
<li>带电池慢降 USB 电压：U2 门槛极限约 3.63–4.39 V，低端可能比 U1 的 3.8 V 最低输入还低，
故不能保证切换无复位。上电浪涌、纹波和温升均要实测。</li>
<li>核对 J8 两种方向下载，再分别查 TF 低速读写、按键、喇叭和麦克风。不要用真实 PC 当首次短路测试电源。</li></ol></section>
<footer><p>板文件 SHA-256：<code>{digest}</code></p>
<p><a href="design-report.html">整机图册</a> · <a href="../kicad/README.md">接线与规格</a> ·
<a href="../kicad/checks/electrical-audit.md">独立电审</a> ·
<a href="../assets/references/ap63203.pdf">U1/U3 数据手册</a> ·
<a href="https://www.ti.com/lit/ds/symlink/tps2116.pdf">U2 数据手册</a></p></footer>
</main><script>
const label = document.getElementById('selected-ref');
const part = document.getElementById('selected-part');
const role = document.getElementById('selected-role');
const pins = document.getElementById('selected-pins');
const menu = document.getElementById('part-select');
const zoom = document.getElementById('part-zoom');
function select(ref) {{
  for (const id of ['part-' + label.textContent, 'leader-' + label.textContent]) {{
    document.getElementById(id).classList.remove('active');
  }}
  document.querySelectorAll('.map-label.active').forEach(el => el.classList.remove('active'));
  const footprint = document.getElementById('part-' + ref);
  footprint.classList.add('active');
  document.getElementById('leader-' + ref).classList.add('active');
  document.querySelector('[data-position="' + ref + '"]').classList.add('active');
  label.textContent = ref;
  const row = document.getElementById(ref);
  part.textContent = row.cells[1].querySelector('.mpn').textContent;
  role.textContent = row.querySelector('.role').textContent;
  pins.textContent = row.querySelector('code').textContent;
  menu.value = ref;
  const [x,y] = footprint.dataset.center.split(' ').map(Number);
  const box = footprint.querySelector('.body');
  const width = Math.max(100, Number(box.getAttribute('width')) + 36,
                         (Number(box.getAttribute('height')) + 36) * 1.35);
  const height = width / 1.35;
  zoom.setAttribute('viewBox', [x - width/2, y - height/2, width, height].join(' '));
  zoom.setAttribute('aria-label', ref + ' 局部放大');
}}
for (const el of document.querySelectorAll('[data-position]')) {{
  el.addEventListener('click', event => {{ event.preventDefault(); select(el.dataset.position); }});
}}
for (const el of document.querySelectorAll('[data-locate]')) {{
  el.addEventListener('click', () => select(el.dataset.locate));
}}
for (const el of document.querySelectorAll('a[href^="#"]:not([data-position]):not([data-locate])')) {{
  const ref = el.getAttribute('href').slice(1);
  if (!document.getElementById('part-' + ref)) continue;
  el.href = '#component-map';
  el.addEventListener('click', () => select(ref));
}}
menu.addEventListener('change', () => select(menu.value));
select('J6');
</script></body></html>
"""
    (ROOT / "docs" / "pcb-report.html").write_text(html, encoding="utf-8")


if __name__ == "__main__":
    build()
