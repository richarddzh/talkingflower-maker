# 嘉立创国内打样材料 · J-terminal

**仅供原型打样，未确认生产。** 冻结实板：J-terminal，`c23a3987be309adb9e21ff9ac34f82e264e45a80ddfec059de362f9aca7464c9`。国内站参数保持 **PCB 5 片，经济型，仅顶层装 2 片**。旧订单中的 Ø1.30 mm 钻孔不适用于 C8465。

| 工序 | 提交文件 | 必查项 |
|---|---|---|
| PCB | [flower-revJ-prototype.zip](../fabrication/flower-revJ-prototype.zip) | 纯 CAM，四层铜、单一闭合板框、分开的 PTH/NPTH；核对 USB 镀槽和 J10 两个 Ø1.50 mm 镀通孔 |
| SMT 选料 | [bom.csv](bom.csv) | 按 `LCSC Part #`、型号和位号匹配。28 种物料、39 个板上焊装位号；不含旧版 C1–C4 和 R1 |
| SMT 定位 | [工厂预览坐标](positions-jlc-review.csv) · [原 CAD 坐标](positions.csv) | 39 个唯一顶面位号；mm、与 CAM 共用绝对原点。工厂预览坐标上传后仍须逐件检查，不再重复应用角度修正 |
| 人工参考，**不上传为制造文件** | [正面逐孔图](../renders/front-pin-guide.svg)、[1:1 孔位 PDF](fit-1to1.pdf)、[中文物料表](parts-zh.csv)、[物料与库存说明](procurement.md) | 100% 打印试放排母、轴、J8 和螺丝端子；勿以打印结果替代板厂孔槽确认 |

**PCB 工艺建议：** 4 层、FR‑4、1.6 mm；成品板框中心线 **59.80 × 70.60 mm**。参考 Minibox：先导入 PCB 纯 CAM，再在同一 PCB 单关联 SMT、导入 BOM 和坐标、逐件核预览。询常规 1 oz 外层并确认内铜、叠层和 U4 的 **0.15 mm** 焊盘净距。J8 确认镀槽和定位 NPTH；工艺边只加在废边。USB 不承诺 90 Ω；表面处理、数量、损耗、交期按实际报价。参考[PCB 工艺](https://www.jlc.com/portal/vtechnology.html)和[国内 SMT 工艺](https://www.jlc-smt.com/vtechnology)。

**明确装配范围：** 30 个常规 SMT 位号；8 个全插件（J1、J2、J3、J4、J6、J7、J10、SW1）；另有 **J8 混合件**，信号脚回流、四只 SH 镀槽须焊牢。报价须注明插件是否代焊。H1–H3、定位孔不装件。微雪、TF 子板、功放、麦克风、喇叭、AAA 电池盒、键帽和螺丝自备，不在工厂 BOM。

| 厂预览复核 | 按真实板放置 |
|---|---|
| J1/J2 与 J3/J4/J6/J7 | 顶入排母，两条九孔排母放在左侧，不合并成一个双排座。J1/J2/J6/J7 的 1 脚在板图上端，J3/J4 的 1 脚在下端；看[逐孔图](../renders/front-pin-guide.svg)，以方孔和实脚位为准 |
| J8、J10、SW1 | J8 金属口朝正后、与舌端平齐；J10 竖排、进线孔朝板图左侧，1=BAT+；SW1 在正前稍偏右，五孔须匹配指定 SAMZO 轴 |
| C18、IC、二极管 | C18 钽电容色带标正极，接 SYS；U1/U2/U3/U4/D1/Q1 对照制造商 pin 1 和实板焊盘。厂库角度只在预览核实后修正 |

下单前单独向国内服务确认 **SW1 C47121944** 的插件、**L2 C2045677** 的可用装配库存，以及 J8 的混合焊接；仓库内的历史海外库存不等于国内现货。首件先用限流源验电池和 USB 路径、两种插向下载，随后测读卡、按键与录放音；见[电气复核](../checks/electrical-audit.md)。此页不包含购买授权或价格。

本地复核：从冻结板重导的 13 个 CAM 成员与上方 ZIP 一致（除生成时间）；板框为单一 20 段闭合轮廓。BOM、CPL、板上实体与中文物料表的位号和料号一致，不含加损或重复位号。

**工厂预览修正：** 继承 I 版已读回的 J1/J2/J3/J4/J6/J7 各顺时针 90°、C18 转 180°、SW1 (101.570, −116.190) mm / 0°。J10 按 [Minibox 的 C8465 厂库编号焊盘](https://github.com/richarddzh/minibox/blob/main/kicad/assembly/jlc-placement-review.json)用两孔中点 (76.200, −84.240) mm / 270°，1/BAT+ 在上。参数为 Rev J 工厂预览输入，**不是** Rev J 的网页读回或代焊批准。重新导入后核对经济型及只贴顶层 2 片，不能沿用旧订单确认状态。

**J8 厂库偏移：** 按[嘉立创 EDA／EasyEDA 官方库 C3020560](https://easyeda.com/api/products/C3020560/components?version=6.5.22)（[嘉立创 EDA](https://lceda.cn/)／[EasyEDA](https://easyeda.com)）的编号触点，厂库原点应为 (100.000, −63.283) mm / 180°，比原 CAD 坐标向板内偏 1.308 mm。独立触点中心差 ≤0.002 mm、四个外壳焊脚中心差 ≤0.010 mm、两个定位柱中心差 ≤0.031 mm；共用的 VBUS/GND 大焊盘覆盖各自成对触点。不改 Gerber 或 KiCad 坐标。此为库数据对位，须在国内站读回并确认预览，不把外壳轮廓或文件上传成功当生产放行。
