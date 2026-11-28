# 底板焊接物料与采购核对

[`bom.csv`](bom.csv) 用于嘉立创 PCBA 导入：**每板 24 个焊接位号、19 种订料**。按 C 号匹配，不按模糊品名替代。下表链接均为免登录的立创商城目录；C 号对应的是**一款确定的料**，不代表工厂已备料、锁库存或同意焊接。

**投单前两项检查：**

1. **L1 已换封装。** 原 Coilcraft `XAL5030-392ME` 未核实到对应立创料号。本 BOM 与重新生成的底板均使用 `Inductor_SMD:L_APV_ANR5040`，不是旧 `L_Coilcraft_XAL5030-XXX` 的直接代用。APV 是 5.0 × 5.0 × 4.0 mm 级；新 KiCad 焊盘 1.4 × 4.2 mm，中心 x=±1.85 mm。不要沿用旧版 Gerber；壳体按新器件复核净高。
2. **先落实 SW1 和 U1，再下 PCB 单。** 2026-11-28 核对时，国际商城公开页对两者均显示缺货；[嘉立创 SW1](https://jlcpcb.com/partdetail/CHERRY-MX1A11NW/C3316924)、[国内商城 U1](https://item.szlcsc.com/832852.html) 有料号记录。国内/国际商城和工厂库存不是同一仓。先在所用 PCBA 服务中确认 24 个位号、数量和损耗均能配料；缺件应询交期或走立创预订，**不要默认为不贴，也不要改买淘宝焊接件**。排母、接线端子、轴体和电解电容均为通孔器件，报价应包含插件焊接与必要的工装；见[嘉立创插件装配说明](https://jlcpcb.com/help/article/pcb-assembly-faqs)。

| 位号（单板数） | 厂牌 / 订货型号 | 立创商城 C 号 | 规格、封装及方向 |
|---|---|---|---|
| J1、J2（2） | HCTL `PM254-1-09-Z-8.5` | [C2897372](https://www.lcsc.com/product-detail/C2897372.html) | 1×9 排母，2.54 mm，直插顶入，绝缘体高 8.5 mm；两根同高接 C3 主板。 |
| J3（1） | HCTL `PM254-1-07-Z-8.5` | [C2897370](https://www.lcsc.com/product-detail/C2897370.html) | 1×7 排母，同系列、同节距与高度；接功放。 |
| J4、J5（2） | HCTL `PM254-1-06-Z-8.5` | [C2897369](https://www.lcsc.com/product-detail/C2897369.html) | 1×6 排母，同上；J4 接 TF 模块，J5 接映射跳线，**不是** J11 的公针。 |
| J6、J7（2） | HCTL `PM254-1-03-Z-8.5` | [C2897366](https://www.lcsc.com/product-detail/C2897366.html) | 1×3 排母，同上；两根同高接麦克风。 |
| J11（1） | HCTL `PZ254-1-06-Z-8.5` | [C2894929](https://www.lcsc.com/product-detail/C2894929.html) | 1×6 公排针，2.54 mm，直插，插接端长 6 mm；接 TF 分配线。 |
| JP1（1） | HCTL `PZ254-1-02-Z-8.5` | [C2894925](https://www.lcsc.com/product-detail/C2894925.html) | 1×2 公排针，2.54 mm，直插，插接端长 6 mm；此料**不含短路帽**。 |
| J10（1） | Phoenix Contact `1770885` | [C3818639](https://www.lcsc.com/product-detail/C3818639.html) | PTSM 0,5/ 2-2,5-H THR R24。2 极，6 A，水平进线、导线平行 PCB；不是常见的两脚弯端子。极间距 2.50 mm，每极两焊脚，孔排距 5.0 mm；1 接 BAT+，2 接 GND。按进线面核对装配预览。 |
| SW1（1） | CHERRY `MX1A-11NW` | [C3316924](https://www.lcsc.com/product-detail/C3316924.html) | 标准高度 MX 黑轴、线性、无 LED、无二极管，1u PCB 直焊；2 电气脚＋中心柱＋2 定位柱。仅两处焊接，其余三孔为 NPTH；不能替换为三脚轴、矮轴、热插拔轴座或单独键帽。 |
| F1（1） | Littelfuse `1812L150/16DR` | [C207070](https://www.lcsc.com/product-detail/C207070.html) | 1812 可恢复 PTC，16 V、保持电流 1.5 A（室温），无极性；不是额定 1.5 A 的一次性保险丝。 |
| Q1（1） | AOS `AO3401A` | [C15127](https://www.lcsc.com/product-detail/C15127.html) | P 沟道，−30 V，SOT-23；1=G，2=S，3=D。按该脚序核对防反接方向。 |
| U1（1） | Diodes `AP63203WU-7` | [C780769](https://www.lcsc.com/product-detail/C780769.html) | TSOT-23-6 / TSOT26；3.8–32 V 输入、固定 3.3 V / 2 A、1.1 MHz。1=FB，2=EN，3=VIN，4=GND，5=SW，6=BST；不要换成可调压型号。此处是芯片额定值，不是底板输入范围。 |
| L1（1） | APV `ANR5040T3R9M` | [C7427132](https://www.lcsc.com/product-detail/C7427132.html) | 3.9 µH ±20%，屏蔽功率电感；目录 3.7 A、饱和 4.2 A 为典型值，不是保证下限；详见[原厂系列表](https://datasheet.lcsc.com/datasheet/pdf/936d71bb3eb2dd93d16032c155ee131d.pdf)及[嘉立创料库](https://jlcpcb.com/partdetail/APV-ANR5040T3R9M/C7427132)。 |
| C1（1） | Panasonic `EEUFR1C221` | [C264061](https://www.lcsc.com/product-detail/C264061.html) | FR 低阻抗径向电解，220 µF / 16 V，Ø6.3 × 11.2 mm，脚距 2.50 mm。100 kHz / 20 °C 阻抗上限 0.130 Ω；方焊盘 1 为正，负极条纹朝 2 / GND。 |
| C2、C4（2） | YAGEO `CC0805KRX7R9BB104` | [C49678](https://www.lcsc.com/product-detail/C49678.html) | 100 nF ±10%，50 V，X7R，0805；无极性。 |
| C3（1） | Samsung `CL21A106KAYNNNE` | [C15850](https://www.lcsc.com/product-detail/C15850.html) | 10 µF ±10%，25 V，X5R，0805；此处 C3 是**底板电容位号**。 |
| C5（1） | Samsung `CL31B106KAHNNNE` | [C14860](https://www.lcsc.com/product-detail/C14860.html) | 10 µF ±10%，25 V，X7R，1206；输入电容。 |
| C6（1） | YAGEO `CC0603KRX7R9BB104` | [C14663](https://www.lcsc.com/product-detail/C14663.html) | 100 nF ±10%，50 V，X7R，0603；自举电容，不是 C2/C4 的 0805。 |
| C7、C8（2） | Samsung `CL32B226KOJNNNE` | [C55530](https://www.lcsc.com/product-detail/C55530.html) | 每颗 22 µF ±10%，16 V，X7R，1210；输出用两颗。 |
| R1（1） | UNI-ROYAL `0805W8F1002T5E` | [C17414](https://www.lcsc.com/product-detail/C17414.html) | 10 kΩ ±1%，0.125 W，0805；TF_CS 上拉。 |

**机械核对依据：**[HCTL 排母系列图](https://datasheet.lcsc.com/datasheet/pdf/87e2b5b113f4df247d2b8d5758217346.pdf)、[HCTL 排针系列图](https://datasheet.lcsc.com/datasheet/pdf/f79f76e2ae8e40840ed59cb159e3eabf.pdf)、[Phoenix 原厂安装图](https://www.phoenixcontact.com/en-sa/products/pcb-terminal-block-ptsm-05-2-25-h-thr-r24-1770885)、[CHERRY 原厂选型/孔图](https://datasheet.lcsc.com/datasheet/pdf/6fe87e26508e6bb7ff59d3f8d17fb613.pdf)、[Panasonic FR 图表](https://datasheet.lcsc.com/datasheet/pdf/7ca4126c40b86d686aef410a65aa1c91.pdf)。插座直立在板顶，买家模块对应的针排必须预装、针距和插入方向吻合；器件选型不等于验证了淘宝模块批次或 TF 引脚定义。

- **J10：**[Phoenix 原图，第 3–4 页](https://datasheet.lcsc.com/datasheet/pdf/9fd8cd1116cb8618a7869f28c5010e5a.pdf)与板上 2.5 × 5 mm 四孔矩阵（均 Ø1.2 mm）一致。端子前脸距前排脚 2.8 mm。当前顶视、USB 朝北、J10 旋转 180° 时，前脸朝 **−Y（北）**，不朝 −X（西）；若机壳要求由正西直线送入压线管，须改端子朝向或线束通道，而不是更换料号。
- **SW1：**原图第 2 页的「1-Pole / with fixation pins」与 PCB 相符：以中心 Ø4.0 孔为原点，两个 Ø1.7 定位孔在 x=±5.08 mm；两只 Ø1.5 焊孔相对中心分别为 (+2.54, −5.08)、(−3.81, −2.54) mm。未发现改孔需要。[瀚源 C49234235](https://www.lcsc.com/product-detail/C49234235.html)虽也称 MX，但其[对应实物底面](https://assets.lcsc.com/images/lcsc/900x900/20250630_HanElectricity-CPG151101D13_C49234235_back.jpg)没有两根定位柱，不作为五脚替料。

**不焊在底板，不进 BOM/CPL：**淘宝 C3 主板、TF 读卡模块、功放模块、麦克风模块为插装件；microSD、扬声器及线束、电池盒及引线、JP1 的 2.54 mm 短路帽、J11→J5 映射跳线、键帽、外壳与紧固件另备。H1–H3 只是定位安装孔，没有对应焊接物料。
