"""Build the offline pad and placement guide with KiCad's bundled Python."""
import base64
import csv
from hashlib import sha256
from html import escape
from pathlib import Path

import pcbnew as k

ROOT = Path(__file__).resolve().parents[1]
KICAD = ROOT / "kicad"
ROLES = {
    "J1": "微雪左排：5V 输入、3V3 输出、按键、SPI 和 I²S。",
    "J2": "微雪右排：其余 SPI 和 I²S。USB 对应的 IO19/18 在载板上悬空。",
    "J3": "功放：VIN、GAIN、SD 接 5V，喇叭接模块差分输出。",
    "J4": "3.3 V V474 读卡器，卡口朝后，右端方焊盘为 3.3 V。",
    "J6": "麦克风右列，L/R 接地。",
    "J7": "麦克风左列，3.3 V 供电。",
    "J10": "矮型端子横放、前侧进线：左端 5 V，右端地。接电脑前先物理断开。",
    "SW1": "常开机械轴，按下将 GPIO0 接地。",
}


def build():
    pcb = KICAD / "flower.kicad_pcb"
    board = k.LoadBoard(str(pcb))
    digest = sha256(pcb.read_bytes()).hexdigest()
    if digest not in (KICAD / "checks" / "mechanical.txt").read_text(encoding="utf-8"):
        raise ValueError(f"Stale fabrication exports for {digest}")
    parts = {f.GetReference(): f for f in board.GetFootprints() if not f.GetReference().startswith("H")}
    with (KICAD / "assembly" / "bom.csv").open(encoding="utf-8-sig", newline="") as src:
        bom = {ref.strip(): row for row in csv.DictReader(src) for ref in row["Designator"].split(",")}
    if parts.keys() != bom.keys() or parts.keys() != ROLES.keys():
        raise ValueError("Placement guide, footprints and BOM disagree")
    rows = []
    for ref, role in ROLES.items():
        f = parts[ref]
        if bom[ref]["Footprint"] != f.GetFPIDAsString():
            raise ValueError(f"Stale BOM footprint for {ref}")
        pins = sorted((int(p.GetNumber()),p.GetNetname() or "NC") for p in f.Pads() if p.GetNumber())
        nets = escape(" · ".join(f"{n}: {name}" for n, name in pins))
        code = escape(bom[ref]["LCSC Part #"])
        rows.append(f'<tr id="{ref}"><th>{ref}</th><td><a href="https://www.lcsc.com/product-detail/{code}.html">{code}</a></td>'
                    f'<td>{escape(role)}<br><code>{nets}</code></td></tr>')
    guide = base64.b64encode((KICAD / "renders" / "front-pin-guide.svg").read_bytes()).decode("ascii")
    html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Talking Flower · 低成本电路板焊盘与装配</title>
<style>
body{{font:16px/1.6 system-ui,sans-serif;background:#f3f5ef;color:#16352e}}main{{max-width:1000px;margin:auto;padding:1rem}}
img{{width:100%}}table{{border-collapse:collapse;background:white}}th,td{{border-bottom:1px solid #cbd9ce;padding:.55rem;text-align:left}}
footer{{overflow-wrap:anywhere}}
</style></head><body><main><h1>低成本电路板 · 焊盘与装配</h1>
<p>双层载板，零 SMT。J10 的稳压 5 V 直送主控和功放；主控 3V3 输出给 TF 与麦克风。</p>
<p><b>接电脑前，物理断开 J10。</b>载板没有 USB 接口或电源切换；软数据线只接微雪原生口。</p>
<img src="data:image/svg+xml;base64,{guide}" alt="实际板框、孔位、方脚与排母方向">
<table><thead><tr><th>位号</th><th>立创料号</th><th>用途及实板焊盘网络</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<p><a href="../kicad/README.md">供电、方向与接线</a> · <a href="../kicad/assembly/jlc-order.md">裸板和插件询价</a></p>
<footer>保存版 PCB SHA-256：<code>{digest}</code></footer></main></body></html>
"""
    (ROOT / "docs" / "pcb-report.html").write_text(html, encoding="utf-8")


if __name__ == "__main__":
    build()
