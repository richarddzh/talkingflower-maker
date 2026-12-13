"""Build the offline pad and placement guide with KiCad's bundled Python."""
import base64
from hashlib import sha256
from html import escape
from pathlib import Path
import sys

import pcbnew as k

ROOT = Path(__file__).resolve().parents[1]
KICAD = ROOT / "kicad"
sys.path.insert(0,str(KICAD))
from jlc_assembly import factory_bom
ROLES = {
    "J1": "微雪左排：5V 输入、3V3 输出、按键、SPI 和 I²S。",
    "J2": "微雪右排：读卡器 SPI、麦克风和功放。IO18/19、IO9、IO10 不走载板。",
    "J3": "功放：VIN 接 5 V；GAIN 直连 GPIO2，SD 直连 GPIO1。喇叭接模块差分输出。",
    "J4": "TF 第三版：标准 8.5 mm 排母；右端方焊盘是地，卡座朝下，开盖向后拔卡。只接 3.3 V 内排，5 V 外排悬空。",
    "J6": "麦克风右列，L/R 接地。",
    "J7": "麦克风左列，3.3 V 供电。",
    "J10": "矮型端子横放、前侧进线：左端 5 V，右端地。接电脑前先物理断开。",
    "SW1": "常开机械轴，按下将 GPIO0 接地。",
}
GPIO_ROWS = (
    ("0","J1-4","按钮输入","内部上拉，按下接地；不当作下载按钮。"),
    ("1","J1-5","直连功放 SD","非启动配置脚；固件复位后低电平关断、仅播放时拉高。功放在未插主控时须先量 SD 电压。"),
    ("2","J1-6","直连功放 GAIN","启动配置脚；乐鑫建议复位时为高，但它不决定普通启动或联合下载模式。载板未固定此电平；实物须测。固件高阻为默认 9 dB，拉低为 12 dB。"),
    ("3","J1-7","读卡器 SPI 时钟","不启用替代外设，复位阶段读卡器保持未选中。"),
    ("4、5","J1-8、J1-9","麦克风和功放共用音频时钟","放弃这两脚的外部 JTAG 复用；调试走原生 USB。"),
    ("6","J2-9","功放 DIN","是普通音频数据脚，不是板载灯。外部 JTAG 复用不启用。"),
    ("7","J2-8","麦克风 SD","由麦克风输出，主控为输入；外部 JTAG 复用不启用。"),
    ("8","J2-7","读卡器片选","原生 USB 联合下载时必须为高。使用此脚避免把功放的关断输入挂在下载配置脚；仍须确认实际读卡模块片选在复位时为高。固件只控制启动后的状态。"),
    ("9","J2-6","保留：板载 BOOT","载板不连，不改变下载按钮和复位采样。"),
    ("10","J2-5","保留：板载 RGB 灯","微雪原理图显示它接灯的 DIN；载板不连。"),
    ("18、19","J2-4、J2-3","保留：原生 USB","分别为 D−、D+；只在微雪模块内部使用，载板不连。"),
    ("20、21","J2-2、J2-1","读卡器 MISO、MOSI","芯片默认 UART0 RX/TX。应用使用原生 USB 控制台，不启用 UART0；复位 ROM 仍可能在 IO21 输出。须验证这段时间实际读卡模块的片选保持高及 SPI 时钟不误跳。"),
)


def build():
    pcb = KICAD / "flower.kicad_pcb"
    board = k.LoadBoard(str(pcb))
    digest = sha256(pcb.read_bytes()).hexdigest()
    if digest not in (KICAD / "checks" / "mechanical.txt").read_text(encoding="utf-8"):
        raise ValueError(f"Stale fabrication exports for {digest}")
    parts = {f.GetReference(): f for f in board.GetFootprints() if not f.GetReference().startswith("H")}
    bom = factory_bom(KICAD,parts)
    if parts.keys() != bom.keys() or parts.keys() != ROLES.keys():
        raise ValueError("Placement guide, footprints and BOM disagree")
    rows = []
    for ref, role in ROLES.items():
        f = parts[ref]
        pins = sorted((int(p.GetNumber()),p.GetNetname() or "NC") for p in f.Pads() if p.GetNumber())
        nets = escape(" · ".join(f"{n}: {name}" for n, name in pins))
        code = escape(bom[ref]["嘉立创元器件编号"])
        badge = '<mark><strong>核订单：标准 8.5 mm</strong></mark> ' if ref=="J4" else ""
        rows.append(f'<tr id="{ref}"><th>{ref}</th><td>{badge}<a href="https://www.lcsc.com/product-detail/{code}.html">{code}</a></td>'
                    f'<td>{escape(role)}<br><code>{nets}</code></td></tr>')
    guide = base64.b64encode((KICAD / "renders" / "front-pin-guide.svg").read_bytes()).decode("ascii")
    sides = "".join(
        f'<figure><img src="data:image/png;base64,{base64.b64encode((KICAD/"renders"/filename).read_bytes()).decode("ascii")}" '
        f'alt="{caption}"><figcaption>{caption}</figcaption></figure>'
        for filename,caption in (("top.png","正面：小写 io、功放与 TF 逐脚标注"),("bottom.png","背面：从焊点侧正读的品牌和猫标")))
    gpio_rows = "".join("<tr>"+"".join(f"<td>{escape(v)}</td>" for v in row)+"</tr>" for row in GPIO_ROWS)
    html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Talking Flower · 低成本电路板焊盘与装配</title>
<style>
body{{font:16px/1.6 system-ui,sans-serif;background:#f3f5ef;color:#16352e}}main{{max-width:1000px;margin:auto;padding:1rem}}
img{{width:100%}}table{{border-collapse:collapse;background:white}}th,td{{border-bottom:1px solid #cbd9ce;padding:.55rem;text-align:left}}
.sides{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr));gap:1rem}}figure{{margin:0}}
#order-notices{{border-left:4px solid #aa5a0e;background:#fff6e6;padding:.3rem 1rem}}mark{{background:#ffdf92;color:#33210e}}
footer{{overflow-wrap:anywhere}}
</style></head><body><main><h1>低成本电路板 · 焊盘与装配</h1>
{(ROOT/"docs/assembly-notices.html").read_text(encoding="utf-8")}
<p>J10 的 5 V 直达主控和功放；主控的 3.3 V 输出给读卡器和麦克风。接电脑前从 J10 断开外部电源。</p>
<img src="data:image/svg+xml;base64,{guide}" alt="实际板框、孔位、方脚与排母方向">
<p>板号：{escape(board.GetTitleBlock().GetRevision())}。左上 H1 向左避开走线；四个 Ø3.0 mm 安装孔不进 BOM/CPL。左下 H3 可不拧，若固定只用尼龙件。两面猫标旁均印 PangMiaoMiao TalkingFlower；正面按键为 SW1 KEY io0，J3 功放、J4 TF 信号脚均同时标信号名及小写 io 号码。</p>
<div class="sides">{sides}</div>
<table><thead><tr><th>位号</th><th>立创料号</th><th>用途及实板焊盘网络</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<h2>GPIO 逐脚核对</h2>
<p>核对了<a href="https://files.waveshare.com/wiki/ESP32-C3-Zero/ESP32-C3-Zero-Sch.pdf">微雪模块原理图</a>、
<a href="https://docs.espressif.com/projects/esptool/en/latest/esp32c3/advanced-topics/boot-mode-selection.html">乐鑫启动配置</a>和
<a href="https://github.com/richarddzh/minibox/blob/f2a5e5e10b0da817c925b4c6f042dd9d1a24251d/kicad/minibox-carrier.kicad_pcb">Minibox 实板</a>。
Minibox 的 ESP32-S3 用 GPIO42 控 GAIN、GPIO47 控 SD；此板用 ESP32-C3 的 GPIO2、GPIO1 直连。实际功放未装到主控时，先确认两个脚不超过 ESP32-C3 的输入范围。</p>
<table><thead><tr><th>GPIO</th><th>载板焊盘</th><th>分配</th><th>限制与验证</th></tr></thead><tbody>{gpio_rows}</tbody></table>
<p>板边排针除电源外只暴露上述 GPIO。两个音频模块共享时钟后，仍需 11 根独立信号；保留 9、10、18、19 后，
仅用 GPIO0–8 有 9 根，因此保留 GPIO20、21 给读卡器。改用这两脚作 UART 或让两个驱动同时运行，会与读卡器冲突。
所有引脚规则是设计核对，启动瞬态、USB 下载和读写卡仍待实板验证。</p>
<p><a href="../kicad/README.md">供电、方向与接线</a> · <a href="../kicad/assembly/jlc-order.md">裸板和插件询价</a></p>
<footer>保存版 PCB SHA-256：<code>{digest}</code></footer></main></body></html>
"""
    (ROOT / "docs" / "pcb-report.html").write_text(html, encoding="utf-8")


if __name__ == "__main__":
    build()
