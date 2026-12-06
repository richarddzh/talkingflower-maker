# 低成本电路板

**TF 第三版：双层 1.6 mm，零贴片、8 个插件、41 个焊点。** [打板文件](fabrication/flower-low-cost-pcb.zip) · [1:1 孔位](assembly/fit-1to1.pdf) · [正面脚序](renders/front-pin-guide.svg) · [装配与询价](assembly/jlc-order.md)。

[正面小猫丝印](renders/top.png)位于左上角，宽约 6.5 mm；[背面小猫丝印](renders/bottom.png)保持原尺寸，为 J4 焊盘微移。两面都避开焊盘、安装孔和引脚标注。[原图](../assets/branding/cat-logo-original.png)单独原样保存。

板框 **59.80 × 40.25 mm**、面积约 **23.8 cm²**；整条后边为 **53.80 mm 长的直线**，两端接 R3 圆角。J4 前移给后方插卡留行程；H2 移至 (7.50, −7.50)，离后沿 **3.85 mm**，[下壳](../models/body.3mf)对应螺母柱同步移位。其他固定孔及元件位置不变。

上沿外的右后方保留完整 **13 × 17 mm** 电源模块空间，X=12.5…25.5、Y=−28.5…−11.5 mm（板中心为原点，Y 向下）；整块空间在板外，不再用局部缺口。模块、端子线和胶层的高度按[装配说明](../models/README.md)确认。

### 供电与烧录

- J10 从前侧进线：正面看左端接外部 **5 V**，右端接地。夹牢匹配线径的冷压端头，所有模块共地。
- **接电脑前从 J10 断开外部 5 V。** 微雪原生 USB 的 VBUS 与 `5V` 脚同网。软数据线连微雪原生口，穿底壳隔板从电池仓左侧下孔引出。

| 模块 | 实板供电焊盘 | 电压依据 |
|---|---|---|
| 微雪 ESP32-C3-Zero-M | J1-1 **5 V 输入**；J1-3 **3.3 V 输出** | [微雪规格](https://docs.waveshare.com/ESP32-C3-Zero/FAQ) · [原理图](https://files.waveshare.com/wiki/ESP32-C3-Zero/ESP32-C3-Zero-Sch.pdf) |
| MAX98357A 功放 | J3-7 **5 V 输入**；J3-4、J3-5 是主控直连的控制脚 | [原厂规格](https://www.analog.com/media/en/technical-documentation/data-sheets/max98357a-max98357b.pdf)供电 2.5–5.5 V |
| TF 第三版读卡器 | J4-2 **3.3 V 输入**，由 J1-3 供电 | [卖家接线表及比例估算](../assets/references/README.md)；外排 5 V 不接 |
| INMP441 麦克风 | J7-2 **3.3 V 输入**，由 J1-3 供电 | [原厂规格](https://product.tdk.com/system/files/dam/doc/product/sw_piezo/mic/mems-mic/data_sheet/inmp441.pdf)；不接 5 V |

### 插装

| 位号 | 朝向与接线 |
|---|---|
| J1/J2 | 微雪双排连接，原生 USB 朝后；IO19/18 在载板上不连。 |
| J3 | MAX98357A 从南端方孔向北：LRC(IO5)、BCLK(IO4)、DIN(IO6)、GAIN(IO2)、SD(IO1)、GND、VIN(5V)。按 [Minibox 实板](https://github.com/richarddzh/minibox/blob/f2a5e5e10b0da817c925b4c6f042dd9d1a24251d/kicad/minibox-carrier.kicad_pcb)的做法，GAIN 和 SD 各用一根 GPIO。喇叭两个差分输出端都不可接地。 |
| J4 | 金属卡座朝下、卡口朝后；**右端方孔是 GND**。按 1→6（右至左）：GND、3.3 V、CS/IO8、CLK/IO3、MOSI/IO21、MISO/IO20。只插 3.3 V 内排；5 V 外排不插、不接触载板。[方向图](../assets/references/tf-v3-guide.svg) |
| J6/J7 | 国产已焊 INMP441 看声孔/焊点面，SCK、SD 朝北。右列 SCK(IO4)、WS(IO5)、L/R→GND；左列 SD(IO7)、VDD→3V3、GND。J3 共用 BCLK/WS，DIN 接 GPIO6。 |
| SW1 | 轴心和盖板键帽匹配；按下将 GPIO0 接地。 |

正面每排丝印标出对应主控引脚号、电压和地。空间较窄处只印引脚号或电压；[逐孔图](renders/front-pin-guide.svg)同时列出信号功能、未接脚和原生 USB 的注意事项。

先锁 H1–H3，再插子板。接功放前须核对实际子板 SD、GAIN 电平，不能把 5 V 加到 GPIO。参见[电气核对](checks/electrical-audit.md)和[GPIO 逐脚报告](../docs/pcb-report.html)。

用 KiCad 10 自带 Python 执行 `kicad\generate.py` 重建载板，再执行 `kicad\export.py` 导出生产文件。手工改板后只执行后者。
