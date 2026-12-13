# 低成本电路板

**TF 第三版：双层 1.6 mm，零贴片、8 个插件、41 个焊点。** [打板文件](fabrication/flower-low-cost-pcb.zip) · [1:1 孔位](assembly/fit-1to1.pdf) · [正面脚序](renders/front-pin-guide.svg) · [装配与询价](assembly/jlc-order.md)。

[正面小猫丝印](renders/top.png)位于上方偏右，标称宽 **10.8 mm**；[背面小猫丝印](renders/bottom.png)保留原尺寸 **17 mm**。两面均印 `PangMiaoMiao TalkingFlower`，从各自一侧正读；[猫标原图](../assets/branding/cat-logo-original.png)未改。所有 GPIO 丝印统一小写 `io`；按键旁为 `SW1 KEY io0`。

板框 **59.80 × 40.25 mm**、面积约 **23.8 cm²**；后边直线 **53.80 mm**、两端 R3。元件位置、焊盘网络和排针顺序不变。四角为 Ø3.0 mm 非镀孔，与[四柱下壳](../models/body.3mf)配套，不兼容旧三柱下壳。

| 正面方位 | 位号 | 板坐标 X, Y（中心为原点，向下为 +Y，mm） | 孔心至最近板边 |
|---|---|---|---|
| 左上 | H1 | −25.00, −7.25 | 4.10 mm |
| 右上 | H2 | +21.50, −7.40 | 3.95 mm |
| 左下 | H3 | −23.50, +25.15 | 3.58 mm |
| 右下 | H4 | +23.50, +25.15 | 3.58 mm |

上沿外的右后方保留完整 **13 × 17 mm** 电源模块空间，X=12.5…25.5、Y=−28.5…−11.5 mm（板中心为原点，Y 向下）；整块空间在板外，不再用局部缺口。模块、端子线和胶层的高度按[装配说明](../models/README.md)确认。

### 供电与烧录

- J10 从前侧进线：正面看左端接外部 **5 V**，右端接地。夹牢匹配线径的冷压端头，所有模块共地。
- **接电脑前从 J10 断开外部 5 V。** 微雪原生 USB 的 VBUS 与 `5V` 脚同网。Type‑C 软排线从电子舱经底壳的隐藏线道进入后侧开放槽，排线头和余线与电池盒同槽收纳，不在连接区外露。

| 模块 | 实板供电焊盘 | 电压依据 |
|---|---|---|
| 微雪 ESP32-C3-Zero-M | J1-1 **5 V 输入**；J1-3 **3.3 V 输出** | [微雪规格](https://docs.waveshare.com/ESP32-C3-Zero/FAQ) · [原理图](https://files.waveshare.com/wiki/ESP32-C3-Zero/ESP32-C3-Zero-Sch.pdf) |
| MAX98357A 功放 | J3-7 **5 V 输入**；J3-4、J3-5 是主控直连的控制脚 | [原厂规格](https://www.analog.com/media/en/technical-documentation/data-sheets/max98357a-max98357b.pdf)供电 2.5–5.5 V |
| TF 第三版读卡器 | J4-2 **3.3 V 输入**，由 J1-3 供电 | [卖家接线表及比例估算](../assets/references/README.md)；外排 5 V 不接 |
| INMP441 麦克风 | J7-2 **3.3 V 输入**，由 J1-3 供电 | [原厂规格](https://product.tdk.com/system/files/dam/doc/product/sw_piezo/mic/mems-mic/data_sheet/inmp441.pdf)；不接 5 V |

### 插装

> **J4 已改用 HCTL 标准塑高 8.5 mm 的 C2897369。已下单的旧 5 mm C27985231 不是同一种料。** 六针节距与封装位置相同，但不能从 PCB 预览推出插深。标准装配预算 16.0 mm；配套外壳为旧矮座的部分插入另预留至 18.5 mm。请用[实物量测口径](../assets/references/README.md#第三版照片量测)核对，勿硬插或剪针。

| 位号 | 朝向与接线 |
|---|---|
| J1/J2 | 微雪双排连接，原生 USB 朝后；IO19/18 在载板上不连。 |
| J3 | MAX98357A 从南端方孔向北：`LRC io5`、`BCLK io4`、`DIN io6`、`GAIN io2`、`SD io1`、`GND`、`VIN 5V`。按 [Minibox 实板](https://github.com/richarddzh/minibox/blob/f2a5e5e10b0da817c925b4c6f042dd9d1a24251d/kicad/minibox-carrier.kicad_pcb)的做法，GAIN 和 SD 各用一根 GPIO。喇叭两个差分输出端都不可接地。 |
| J4 | 金属卡座朝下、卡口朝后；**右端方孔是 GND**。按 1→6（右至左）：`GND`、`3V3`、`CS io8`、`CLK io3`、`MOSI io21`、`MISO io20`。只插 3.3 V 内排；5 V 外排不插、不接触载板。[方向图](../assets/references/tf-v3-guide.svg) |
| J6/J7 | 国产已焊 INMP441 看声孔/焊点面，SCK、SD 朝北。右列 SCK(IO4)、WS(IO5)、L/R→GND；左列 SD(IO7)、VDD→3V3、GND。J3 共用 BCLK/WS，DIN 接 GPIO6。 |
| SW1 | 轴心和盖板键帽匹配；按下将 GPIO0 接地。 |

正面每排丝印标出对应主控引脚号、电压和地。空间较窄处只印引脚号或电压；[逐孔图](renders/front-pin-guide.svg)同时列出信号功能、未接脚和原生 USB 的注意事项。

先锁 H1、H2、H4，再插子板。**左下 H3 可不拧，柱顶仍支撑 PCB。** 若补装，只用尼龙螺丝和尼龙螺母，不加金属垫片，以保持天线净空。接功放前核对实际子板 SD、GAIN 电平，不能把 5 V 加到 GPIO。参见[电气核对](checks/electrical-audit.md)和[GPIO 逐脚报告](../docs/pcb-report.html)。

用 KiCad 10 自带 Python 执行 `kicad\generate.py` 重建载板，再执行 `kicad\export.py` 导出生产文件。手工改板后只执行后者。
