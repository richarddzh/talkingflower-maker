# Talking Flower · 掌上留声机

> **低成本电路板，未经实物试配。** 花筒沿用；新电路板配新版底壳与盖板。

![整机 CAD 预览](models/renders/assembly.png)

**[离线原型图册](docs/design-report.html)** · **[载板脚位和网络图册](docs/pcb-report.html)** · **[整机要求与验收计划](docs/design-requirements.md)**。

**59.80 × 45.40 mm** 的双层无贴片电路板，六条排母、机械按键和一个外部 **5 V** 接线端子；没有板载 USB 或电源管理。右上留 **13 × 17 mm** 电源模块区，软数据线从后孔引出。

| 查看或制作 | 入口 |
|---|---|
| 外形、分层及走线 | [盖板外观](models/renders/lid-outer.png) · [五颗螺丝在哪里](models/renders/screw-map.png) · [接线](models/renders/wiring.png) · [USB 烧录口](models/renders/usb-service.png) |
| 载板、排母和安装孔 | [PCB 正面](kicad/renders/top.png) · [反面](kicad/renders/bottom.png) · [1:1 试配 PDF](kicad/assembly/fit-1to1.pdf) |
| 修改电路 | [KiCad 10 工程](kicad/flower.kicad_pro) · [布线板](kicad/flower.kicad_pcb) · [供电和接线](kicad/README.md) |
| 嘉立创打样 | [裸板与插件焊接](kicad/assembly/jlc-order.md) · [花筒打印](models/jlc-3d.md) · [插件选型](kicad/assembly/procurement.md) |
| 从正面核对脚序和高度 | [正面逐孔图](kicad/renders/front-pin-guide.svg) · [模块与键帽高度表](models/README.md) |
| 尺寸与首件诊断 | [底部螺丝剖面](models/renders/service-section.svg) · [外包裙剖面](models/renders/skirt-section.svg) · [载板电审](kicad/checks/electrical-audit.md) |
| 修改或打印外壳 | [OpenSCAD 源模型](models/flower.scad) · [打印和装配](models/README.md) |
| 零件照片、尺寸图、器件资料 | [本地资料索引](assets/references/README.md) |

**烧录前从 J10 断开外部 5 V。** 微雪的原生 USB VBUS 与其 5V 引脚直接相连；不允许双源并供。先按实际大小打印孔位纸试配，再实际检查线头和盖下弯线空间。

仓库技能：[PCB 设计与布线](.github/skills/design-route-flower-pcb/SKILL.md) · [嘉立创交付与询价](.github/skills/order-jlc-flower/SKILL.md)，从 Minibox 的流程适配到本工程。
