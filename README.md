# Talking Flower · 掌上留声机

> **J-terminal 数字原型，未经实物试配。** 以[整机要求](docs/design-requirements.md)及[当前进度](docs/unfinished-work.md)为准。生产文件只保留当前版，历史版本由 Git 管理。

![整机 CAD 预览](models/renders/assembly.png)

**[离线原型图册](docs/design-report.html)** · **[独立 PCB 原理与小元件图册](docs/pcb-report.html)** · **[整机要求与验收计划](docs/design-requirements.md)**。

四节 AAA 驱动的掌上留声机。底壳主筒 **Ø80.4 mm**、上盖 Ø83.4 mm，底部圆滑内收、不做缩颈。载板 **59.8 × 70.6 mm**，已封装的子板直接互连；载板只保留电源管理、USB‑C 烧录通路及接插件。底壳的合盖螺丝只有浅沉孔和通孔，不做套筒。

| 查看或制作 | 入口 |
|---|---|
| 外形、分层及走线 | [盖板外观](models/renders/lid-outer.png) · [五颗螺丝在哪里](models/renders/screw-map.png) · [接线](models/renders/wiring.png) · [USB 烧录口](models/renders/usb-service.png) |
| 载板、排母和安装孔 | [PCB 正面](kicad/renders/top.png) · [反面](kicad/renders/bottom.png) · [1:1 试配 PDF](kicad/assembly/fit-1to1.pdf) |
| 修改电路 | [KiCad 10 工程](kicad/flower.kicad_pro) · [布线板](kicad/flower.kicad_pcb) · [供电和接线](kicad/README.md) |
| 嘉立创装配 | [Rev J PCB / SMT](kicad/assembly/jlc-order.md) · [3D 打印文件与工艺](models/jlc-3d.md) · [选型与库存依据](kicad/assembly/procurement.md) |
| 从正面核对脚序和高度 | [正面逐孔图](kicad/renders/front-pin-guide.svg) · [模块与键帽高度表](models/README.md) |
| 尺寸与首件诊断 | [底部螺丝剖面](models/renders/service-section.svg) · [外包裙剖面](models/renders/skirt-section.svg) · [载板电审](kicad/checks/electrical-audit.md) |
| 修改或打印外壳 | [OpenSCAD 源模型](models/flower.scad) · [打印和装配](models/README.md) |
| 零件照片、尺寸图、器件资料 | [本地资料索引](assets/references/README.md) |

**先试配，再打板。** 按 100%（实际大小）打印孔位 PDF，先用排母 2.54 mm 针距核对缩放，再试放各模块、装板孔、喇叭和电池盒。微雪的 3V3 是输出；本设计不向它反向供电，不要另接微雪原生 USB 口。渲染和数字检查不能代替实际插拔、电源切换、温升或声压测试。

仓库技能：[PCB 设计与布线](.github/skills/design-route-flower-pcb/SKILL.md) · [嘉立创交付与询价](.github/skills/order-jlc-flower/SKILL.md)，从 Minibox 的流程适配到本工程。
