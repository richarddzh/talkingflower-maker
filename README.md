# Talking Flower · 掌上留声机

> **开发已暂停。** 见[未完成工作与恢复顺序](docs/unfinished-work.md)。以下为 D-rear 历史预览；模型与图册尚未同步，不要据此打印整机或下单制作新版。

![整机 CAD 预览](models/renders/assembly.png)

**[离线设计图册（HTML）](docs/design-report.html)** · **[整机要求与验收计划](docs/design-requirements.md)**。图册含同版 PCB、整机实网格剖面和首件检查，主要插图离线可点开放大。

四节 AAA 驱动的掌上留声机。D-rear 的圆柱直径 **85 mm**、整机高 **167.29 mm**。薄喇叭在后半圆、发声面朝上，花筒从它正上方开向前方；按键和麦克风在前。花口高约 89.61 mm，整筒前后深度 66.73 mm，设计位置对实际桌面支撑范围的最小内余量 0.45 mm。整机重心和抗倾倒表现尚待装上电池实测。常规可换 MX 键帽配下沉盖面；J8 对齐后外壁。合盖用三颗 M2.5×8 从底部竖直向上拧入。

| 查看或制作 | 入口 |
|---|---|
| 外形、分层及走线 | [每个打印件三视图](docs/design-report.html#pieces) · [六颗螺丝在哪里](models/renders/screw-map.png) · [接线](models/renders/wiring.png) · [USB 烧录口](models/renders/usb-service.png) |
| 载板、排母和安装孔 | [PCB 正面](kicad/renders/top.png) · [反面](kicad/renders/bottom.png) · [1:1 试配 PDF](kicad/assembly/fit-1to1.pdf) |
| 修改电路 | [KiCad 10 工程](kicad/flower.kicad_pro) · [布线板](kicad/flower.kicad_pcb) · [供电和接线](kicad/README.md) |
| 嘉立创装配 | [中文名称与用途](kicad/assembly/parts-zh.csv) · [板厂 BOM](kicad/assembly/bom.csv) · [顶面 CPL](kicad/assembly/positions.csv) · [选型与库存依据](kicad/assembly/procurement.md) |
| 从正面核对脚序和高度 | [正面逐孔图](kicad/renders/front-pin-guide.svg) · [模块与键帽高度表](models/README.md) |
| 尺寸与首件诊断 | [真实剖面与降高算式](docs/design-report.html#sections) · [独立电审](kicad/checks/electrical-audit.md) · [ESP-IDF 首次上电测试](firmware/bringup/README.md) |
| 修改或打印外壳 | [OpenSCAD 源模型](models/flower.scad) · [打印和装配](models/README.md) |
| 零件照片、尺寸图、器件资料 | [本地资料索引](assets/references/README.md) |

**先试配，再打板。** 按 100%（实际大小）打印孔位 PDF，先用排母 2.54 mm 针距核对缩放，再试放各模块、装板孔、喇叭和电池盒。微雪的 3V3 是输出；本设计不向它反向供电，不要另接微雪原生 USB 口。渲染和数字检查不能代替实际插拔、电源切换、温升或声压测试。

仓库技能：[PCB 设计与布线](.github/skills/design-route-flower-pcb/SKILL.md) · [嘉立创交付与询价](.github/skills/order-jlc-flower/SKILL.md)，从 Minibox 的流程适配到本工程。
