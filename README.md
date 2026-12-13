# Talking Flower · 掌上留声机

> **标准 J4 排母、喇叭避让版，未经实物试配。** 喇叭和筒座在上盖局部抬高 8.90 mm；相对上一紧凑单槽版只需换上盖，底壳、花筒沿用。后槽没有隔挡，四面直壁 1.55 mm。整盒可竖直提出换电池。

![整机 CAD 预览](models/renders/assembly.png)

**[离线原型图册](docs/design-report.html)** · **[载板脚位和网络图册](docs/pcb-report.html)** · **[整机要求与验收计划](docs/design-requirements.md)**。

> **已有 PCB＋装配订单：先核 J4。** 旧 BOM 是 5 mm 矮款 **C27985231**，新版是标准 8.5 mm **C2897369**；更新仓库不会变更工厂订单。请看[两种安装状态的测量和处置](kicad/assembly/procurement.md)。3D 打印使用与这次喇叭避让匹配的上盖，不用旧盖抵压子板。

[语音闹钟固件与编译](firmware/voice-clock/README.md) · [固件设计实现报告](docs/voice-clock/report.html) · [蓝牙配网页（直接打开）](https://richarddzh.github.io/talkingflower-maker/) · [台本与制卡](docs/voice-clock/recording-script.md)。`firmware` 只放设备工程；[网页源码](web/provision/README.md)在 `web/provision`，设计在 `docs/voice-clock`，语音清单与卡配置示例在 `assets/voice-clock`，电脑端工具在 `scripts`。设备直接校时和调用语音服务，不需要部署后台。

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
