# Talking Flower · 掌上留声机

![整机 CAD 预览](models/renders/assembly.png)

**[打开离线设计图册（HTML）](docs/design-report.html)**。下载 HTML 后用浏览器打开，图片已内嵌，可点开放大；工程文件链接按仓库目录解析。

四节 AAA 驱动的掌上留声机：短颈六瓣花冠朝正前展开，花口不作椭圆压缩；下半部弧形内收成花盆，电池盖和 USB 只从正后方操作。Ø68 mm 载板不旋转，向后偏心 5.5 mm，Type‑C 母座 J8 位于板的后中线，与板边共面，距离外壳局部平唇 1.8 mm。方案 B 分开供电：ESP32 走原装板的输入和稳压器，功放、TF 和麦克风使用独立 3.3 V。电池线用一字螺丝刀固定在 J10；microSD 的 V474 模块倒插在 J4，白字朝上、金属卡槽朝下。

| 查看或制作 | 入口 |
|---|---|
| 外形、分层及走线 | [每个打印件三视图](docs/design-report.html#pieces) · [六颗螺丝在哪里](models/renders/screw-map.png) · [接线](models/renders/wiring.png) · [USB 烧录口](models/renders/usb-service.png) |
| 载板、排母和安装孔 | [PCB 正面](kicad/renders/top.png) · [反面](kicad/renders/bottom.png) · [1:1 试配 PDF](kicad/assembly/fit-1to1.pdf) |
| 修改电路 | [KiCad 10 工程](kicad/flower.kicad_pro) · [布线板](kicad/flower.kicad_pcb) · [供电和接线](kicad/README.md) |
| 嘉立创装配 | [中文名称与用途](kicad/assembly/parts-zh.csv) · [板厂 BOM](kicad/assembly/bom.csv) · [顶面 CPL](kicad/assembly/positions.csv) · [选型与库存依据](kicad/assembly/procurement.md) |
| 从正面核对脚序和高度 | [正面逐孔图](kicad/renders/front-pin-guide.svg) · [模块与键帽高度表](models/README.md) |
| 修改或打印外壳 | [OpenSCAD 源模型](models/flower.scad) · [打印和装配](models/README.md) |
| 零件照片、尺寸图、器件资料 | [本地资料索引](assets/references/README.md) |

**先试配，再打板。** 按 100% 打印孔位 PDF，量圆板直径 68 mm，再核对麦克风排距和扬声器深度。微雪的 3V3 是输出；本设计不向它反向供电，不要另接微雪原生 USB 口。渲染和数字检查不能代替实际插拔、电源切换、温升或声压测试。

仓库技能：[PCB 设计与布线](.github/skills/design-route-flower-pcb/SKILL.md) · [嘉立创交付与询价](.github/skills/order-jlc-flower/SKILL.md)，从 Minibox 的流程适配到本工程。
