# 低成本电路板

**双层 1.6 mm，零贴片、8 个插件、41 个焊点。** [打板文件](fabrication/flower-low-cost-pcb.zip) · [1:1 孔位](assembly/fit-1to1.pdf) · [正面脚序](renders/front-pin-guide.svg) · [装配与询价](assembly/jlc-order.md)。

板框 **59.80 × 45.40 mm**、面积约 **25.9 cm²**。宽度不变；较之前的 54.55 mm 高再缩短 9.15 mm。上沿平切，无螺丝孔凸台。后固定孔 H2 移至 (5.20, −12.00)，离上沿 **4.50 mm**；[下壳](../models/body.3mf)的对应螺母柱同步移位。读卡器横放、卡口朝后；功放向右移动 0.8 mm，矮端子横放在按钮左侧，给 ESP32 原生 USB 留出后向插线空间。按键、麦克风、扬声器和另外两个固定孔不动。

右上方保留完整的 **13 × 17 mm** 电源模块空间，X=12.5…25.5、Y=−28.5…−11.5 mm（板中心为原点，Y 向下）；避让区向右敞开，没有固定孔。模块、端子线及胶层的高度按[装配说明](../models/README.md)确认。

### 供电与烧录

- J10 从前侧进线：正面看左端是外部稳压 **5 V**，右端是地。夹牢匹配线径的冷压管形端头；不接原始电池或 6 V 电池盒。载板不稳压、不限流，也不防反接或回灌。所有模块共地。
- **接电脑前把外部 5 V 从 J10 物理断开。** 微雪原生 USB 的 VBUS 与 `5V` 脚同网，两个电源不可并联。用柔软数据线直连微雪原生口，从原壳后孔引出；载板不布 USB 数据、电源切换或 USB 元件。烧录时保持功放静音；若主机口供电不足，取下功放和 TF 后单独烧录主控。

| 模块 | 实板供电焊盘 | 电压依据 |
|---|---|---|
| 微雪 ESP32-C3-Zero-M | J1-1 **5 V 输入**；J1-3 是板载稳压后的 **3.3 V 输出** | [微雪](https://docs.waveshare.com/ESP32-C3-Zero/FAQ)允许 5V 脚输入 3.7–6 V；[原理图](https://files.waveshare.com/wiki/ESP32-C3-Zero/ESP32-C3-Zero-Sch.pdf)列出板载稳压 |
| MAX98357A 功放 | J3-7 **5 V 输入**；J3-4 增益、J3-5 使能也接同一条 5 V。音频时钟和数据仍是 3.3 V 电平 | [原厂规格](https://www.analog.com/media/en/technical-documentation/data-sheets/max98357a-max98357b.pdf)供电 2.5–5.5 V；表 5 和 8 对应使能、左声道和 6 dB 增益 |
| V474 读卡器 | J4-1 **3.3 V 输入**，由 J1-3 供电 | [同款 V474 资料](../assets/references/README.md)标 3.3 V |
| INMP441 麦克风 | J7-2 **3.3 V 输入**，由 J1-3 供电 | [原厂规格](https://product.tdk.com/system/files/dam/doc/product/sw_piezo/mic/mems-mic/data_sheet/inmp441.pdf)；不接 5 V |

### 插装

| 位号 | 朝向与接线 |
|---|---|
| J1/J2 | 微雪双排连接，原生 USB 朝后；IO19/18 在载板上不连。 |
| J3 | MAX98357A 从南端方孔向北：LRC(IO5)、BCLK(IO4)、DIN(IO6)、GAIN(5V)、SD(5V)、GND、VIN(5V)。[Minibox 实板](https://github.com/richarddzh/minibox/blob/f2a5e5e10b0da817c925b4c6f042dd9d1a24251d/kicad/minibox-carrier.kicad_pcb)核对了相同排针的脚序；它用两根专用控制脚，本板固定接 5 V，不占用 ESP32-C3 的启动脚或板载灯。喇叭两个差分输出端都不可接地。 |
| J4 | V474 卡口朝后、焊点面朝上；右端方孔为 3.3 V。读卡器的 CS/SCK/MOSI/MISO 为 IO1/3/21/20。 |
| J6/J7 | 国产已焊 INMP441 看声孔/焊点面，SCK、SD 朝北。右列 SCK(IO4)、WS(IO5)、L/R→GND；左列 SD(IO7)、VDD→3V3、GND。J3 共用 BCLK/WS，DIN 接 GPIO6。 |
| SW1 | 轴心和盖板键帽匹配；按下将 GPIO0 接地。 |

正面每排丝印标出对应主控引脚号、电压和地。空间较窄处只印引脚号或电压；[逐孔图](renders/front-pin-guide.svg)同时列出信号功能、未接脚和原生 USB 的注意事项。

先锁 H1–H3，再插子板。用限流 5 V 台源核对极性；装主控后再量 TF、麦克风的 3.3 V。实测 Wi-Fi、读写卡和播放叠加时的电压、主控稳压器温升、最大音量和 USB 烧录。详见[电审](checks/electrical-audit.md)，数字检查不等于实物放行。

用 KiCad 10 自带 Python 执行 `kicad\generate.py` 重建载板，再执行 `kicad\export.py` 导出生产文件。手工改板后只执行后者。
