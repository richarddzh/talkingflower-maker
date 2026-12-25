# Talking Flower · 掌上留声机

> **PLA 圆肩三件套，未经实物试配。** 机身前后深 96.10 mm，按 1.6 mm 最小壁厚设计。底壳、上盖和花筒配套打印，内部模块与紧固件位置不变。后槽无隔挡，电池盒竖直放入和取出。见[打印说明](models/jlc-3d.md)。

![整机 CAD 预览](models/renders/assembly.png)

**[离线原型图册](docs/design-report.html)** · **[载板脚位和网络图册](docs/pcb-report.html)** · **[整机要求与验收计划](docs/design-requirements.md)**。

> **已有 PCB＋装配订单：先核 J4。** 旧 BOM 是 5 mm 矮款 **C27985231**，新版是标准 8.5 mm **C2897369**；更新仓库不会变更工厂订单。请看[两种安装状态的测量和处置](kicad/assembly/procurement.md)。3D 打印使用与这次喇叭避让匹配的上盖，不用旧盖抵压子板。

[语音闹钟固件与编译](firmware/voice-clock/README.md) · [固件设计实现报告](docs/voice-clock/report.html) · [使用与设计手册](https://richarddzh.github.io/talkingflower-maker/) · [台本与制卡](docs/voice-clock/recording-script.md)。连接设备的开放热点 `Flower` 后，在浏览器打开 `http://192.168.4.1/` 配置网络和作息。GitHub Pages 只提供[说明文档](web/provision/README.md)，不接收密码。无网时也可按键手动设时。

**59.80 × 40.25 mm** 双层载板有四孔四柱，H1 左移，H3 只承托也可以；如锁 H3，只用全尼龙紧固件。两面保留猫标，均印 `PangMiaoMiao TalkingFlower`。焊件是六条排母、机械按键和 **5 V** 接线端子；板外右后方保留 **13 × 17 mm** 稳压模块空间。

| 查看或制作 | 入口 |
|---|---|
| 后槽日常使用 | [就位与整盒直提](models/renders/battery-service.png) · [开放槽与隐藏线道剖面](models/renders/battery-section.svg) · [Type-C 穿线空间](models/renders/usb-service.png) |
| 外形、分层及走线 | [盖板外观](models/renders/lid-outer.png) · [四处承托与两颗锁盖螺丝](models/renders/screw-map.png) · [接线](models/renders/wiring.png) |
| 载板、排母和安装孔 | [PCB 正面](kicad/renders/top.png) · [反面](kicad/renders/bottom.png) · [1:1 试配 PDF](kicad/assembly/fit-1to1.pdf) |
| 修改电路 | [KiCad 10 工程](kicad/flower.kicad_pro) · [布线板](kicad/flower.kicad_pcb) · [供电和接线](kicad/README.md) |
| 嘉立创打样 | [裸板与插件焊接](kicad/assembly/jlc-order.md) · [花筒打印](models/jlc-3d.md) · [插件选型](kicad/assembly/procurement.md) |
| 从正面核对脚序和高度 | [正面逐孔图](kicad/renders/front-pin-guide.svg) · [模块与键帽高度表](models/README.md) |
| 尺寸与首件诊断 | [底部螺丝剖面](models/renders/service-section.svg) · [外包裙剖面](models/renders/skirt-section.svg) · [载板电审](kicad/checks/electrical-audit.md) |
| 修改或打印外壳 | [OpenSCAD 源模型](models/flower.scad) · [打印和装配](models/README.md) |
| 零件照片、尺寸图、器件资料 | [本地资料索引](assets/references/README.md) |

电池双线和微雪原生 Type-C 软排线经底面内凹的线道进入后槽，连接段不在壳外绕行。线头和余线在槽内自由排布，不塞在电池盒底下。**烧录前从 J10 断开外部 5 V，再取出排线接电脑。** 原生 USB VBUS 与微雪 5V 脚同网，不允许双源并供。

仓库技能：[PCB 设计与布线](.github/skills/design-route-flower-pcb/SKILL.md) · [嘉立创交付与询价](.github/skills/order-jlc-flower/SKILL.md)，从 Minibox 的流程适配到本工程。
