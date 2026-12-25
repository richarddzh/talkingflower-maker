# 设计依据与离线备份

只保存与设计相关的技术资料、商品图和规格摘要，不保存登录页面、订单截图、地址或订单号。本地目录保留原始资料；Git 发布工程图、[源地址清单](sources.csv) 和 [SHA-256 指纹](SHA256SUMS)，不镜像第三方商品图和手册。重新克隆可按清单从原站下载；厂家更新文件时指纹可能改变。卖家图不是公差图。

| 资料 | 离线副本 | 依据及限制 |
|---|---|---|
| [微雪产品页](https://www.waveshare.com/esp32-c3-zero.htm) / [Wiki](https://www.waveshare.com/wiki/ESP32-C3-Zero) | `c3-inter.jpg`、`c3-intro.jpg`、`c3-size.jpg` | [对应商品](https://item.taobao.com/item.htm?id=737673475476)：C3-Zero-M 排针版；18 × 23.5 mm 板体，2.54 mm 节距，USB 外伸量不含在板长。官方图来自产品页 `ESP32-C3-Zero-details-{inter,intro,size}.jpg` |
| [微雪原理图](https://files.waveshare.com/wiki/ESP32-C3-Zero/ESP32-C3-Zero-Sch.pdf) | `c3-schematic.pdf` | 5 V 输入、3.3 V 输出；IO18/19 接原生 USB，IO10 接板载灯，IO9 接 BOOT |
| [MAX98357A 套件](https://item.taobao.com/item.htm?id=1086259017988) | `amp-board.jpg`、`max98357ab.pdf` | 已焊接，套装图标 4 Ω、3 W、2030 喇叭；[ADI 原厂数据手册](https://www.analog.com/media/en/technical-documentation/data-sheets/max98357a-max98357b.pdf) 核实工作电压 2.5–5.5 V，不是整套模块尺寸图 |
| 同款喇叭机械图（买家提供） | `speaker-2030-drawing.png` | 惠阳辉红音圈厂 H2030Y07／2030 音箱、4 Ω 3 W，单位 mm：30±0.2、20±0.2、7±0.2。发声面按用户要求朝上；胶位按上公差而非观感或芯片手册预算 |
| 线根位置标注图（用户提供） | `speaker-2030-lead.png` | XHXDZ-2030-4R3W 2P2.0，红圈标明 20 mm 短边中央沿长轴出线。用户反馈旧盖不能入座；图示 UL1571 30# 绞线，线根不可弯段未标尺寸。 |
| [第三版 TF：淘宝 837012149788](https://item.taobao.com/item.htm?id=837012149788) | [现行安装图](tf-v3-guide.svg)；`tf-v3-seller-…` 商品原图、背面排针标注和接线规格 | 无电源 LED。朝下安装金属卡座、卡口朝后；仅内排接 3.3 V SPI，外排 5 V 悬空。 |
| [MCUNODE 电池盒](https://detail.tmall.com/item.htm?id=1043310611092) | `battery.jpg` | 确认为「4节7号 带开关带盖」，卖家标注串联 6 V，62.5 × 47 × 16.5 mm、26 AWG 线、尺寸误差约 0.5–1 mm |
| [INMP441 · 国产已焊排针 MK025336](https://detail.tmall.com/item.htm?id=585410760471) | [订单所选规格原图](https://gw.alicdn.com/bao/uploaded/i1/2207691322/O1CN01tbVKpq1LdWeIFAFGn_!!2207691322.jpg)、`mic-domestic-presoldered.jpg`、`mic-rows-user.png`、`mic-pin-assembly-user.png` | 本 SKU 卖家图标 14 mm 宽、9 mm 高、板厚 1 mm。声孔面朝上、SCK 与 SD 朝板北方：右列 SCK / WS / L/R、左列 SD / VDD / GND，与 Minibox `f2a5e5e` 实际 J3 的物理针序经平面旋转 180° 完全对应。卖家未给两排中心距公差；头部高度与插在载板后的总叠高是两个不同尺寸 |
| [Phoenix Contact 1715721](https://www.phoenixcontact.com/en-us/products/printed-circuit-board-terminal-mkds-15-2-508-1715721) | `battery-screw-1715721.pdf` | Rev C 使用 Minibox 式 MKDS 2 极 5.08 mm，螺丝夹裸软线，7 mm 预剥长度，无需压线钳。旧 `battery-terminal-1770885.pdf` 只适用于 Rev B |
| [SAMZO 28115181DM](https://datasheet.lcsc.com/datasheet/pdf/a7a2d45af633943b43064610af6dc7f4.pdf) | `samzo-switch.pdf` | 15.6 mm 线性键轴；孔位按原厂工程图及 C47121944 的 EDA 封装核对 |

按键不采用订单中的多键模块；用项目内的 `Flower:SW_SAMZO_28115181DM`。排针板、接插件和键帽实际叠高不由芯片手册保证。不同版本 BOM 的准确商品页及外观以 `kicad/assembly/procurement.md` 和图册为准。

### 第三版照片量测

在近正视的 `tf-v3-seller-guide.jpg`（720 × 572）里，内排端点中心约为 (482,167) 与 (483,349)：五格共 182 px，按 2.54 mm 节距折合 14.33 px/mm；两排中心距约 37 px。板边约 x=145…541、y=127…391，估算 **18.4 × 27.6 mm**；平面量规取 **19 × 28.5 mm**，中心从内排向卡口偏 10 mm。

**买家实物尺寸（约数，不是厂家公差）：** 公针露出 6.5 mm，含塑肩共 9 mm，故肩约 2.5 mm；子板 PCB 1.6 mm，背面焊点突出 1–2 mm。若公针与排母之间没有顶死、肩已坐实，标准 8.5 mm 排母上方的最高焊点距载板 **13.6–14.6 mm**；若仍露一段公针，则在此数上加实际肩隙。不能把 6.5 mm 再整体叠加到已经坐实的排母上。

**厂家图和配合限制：** [旧座 C27985231 图纸](https://item.szlcsc.com/datasheet/HC-PM254-5.0H-1x6PZ/29721189.html)标注塑高 **5.0 ±0.15 mm**、底部焊脚 **3.0 ±0.2 mm**；剖面显示底部为触点和焊尾，不是让公针穿出的通孔。对于约 6.5 mm 的公针，不可能简单把整个公针长度都藏在这 5 mm 塑壳内。[标准座 C2897369 图纸](https://item.szlcsc.com/datasheet/PM254-1-06-Z-8.5/3142374.html)的塑高标注 **8.5 ±0.15 mm**、底部焊脚 **3.2 ±0.25 mm**。两张图都没有给可保证的配对公针插入深度尺寸；标在焊尾的 0.64 × 0.4 mm 也不是配合方针的允许截面。

**设计预算：** 标准件按 8.8 + 2.7 + 1.8 + 2.0 + 0.7 = **16.0 mm**（保守塑高包络、肩、板、焊点、未坐实余量）。已下单的旧 5 mm 矮款按塑高 5.3、从针尖到塑肩顶 9.3、PCB 1.8、焊点 2.0，**即使不扣掉已插入的针长，也只算到 18.4 mm**；取整到 **18.5 mm** 作为壳内避让量规。零插深只用于限定几何上界，不是可用的插合状态。断电试插时看接触稳定性、是否歪斜、载板至最高焊点实高以及未用外排 5 V 针尖是否离板 ≥0.5 mm。不要硬压或剪针。
