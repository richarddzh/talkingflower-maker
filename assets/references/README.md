# 设计依据与离线备份

只保存与设计相关的技术资料、商品图和规格摘要，不保存登录页面、订单截图、地址或订单号。本地目录保留原始资料；Git 发布工程图、[源地址清单](sources.csv) 和 [SHA-256 指纹](SHA256SUMS)，不镜像第三方商品图和手册。重新克隆可按清单从原站下载；厂家更新文件时指纹可能改变。卖家图不是公差图。

| 资料 | 离线副本 | 依据及限制 |
|---|---|---|
| [微雪产品页](https://www.waveshare.com/esp32-c3-zero.htm) / [Wiki](https://www.waveshare.com/wiki/ESP32-C3-Zero) | `c3-inter.jpg`、`c3-intro.jpg`、`c3-size.jpg` | [对应商品](https://item.taobao.com/item.htm?id=737673475476)：C3-Zero-M 排针版；18 × 23.5 mm 板体，2.54 mm 节距，USB 外伸量不含在板长。官方图来自产品页 `ESP32-C3-Zero-details-{inter,intro,size}.jpg` |
| [微雪原理图](https://files.waveshare.com/wiki/ESP32-C3-Zero/ESP32-C3-Zero-Sch.pdf) | `c3-schematic.pdf` | 5 V 输入、3.3 V 输出；IO18/19 接原生 USB，IO10 接板载灯，IO9 接 BOOT |
| [MAX98357A 套件](https://item.taobao.com/item.htm?id=1086259017988) | `amp-board.jpg`、`max98357ab.pdf` | 已焊接，套装图标 4 Ω、3 W、2030 喇叭；[ADI 原厂数据手册](https://www.analog.com/media/en/technical-documentation/data-sheets/max98357a-max98357b.pdf) 核实工作电压 2.5–5.5 V，不是整套模块尺寸图 |
| 同款喇叭机械图（买家提供） | `speaker-2030-drawing.png` | 惠阳辉红音圈厂 H2030Y07／2030 音箱、4 Ω 3 W，单位 mm：30±0.2、20±0.2、7±0.2。发声面按用户要求朝上；胶位按上公差而非观感或芯片手册预算 |
| [第三版 TF：淘宝 837012149788](https://item.taobao.com/item.htm?id=837012149788) | [现行安装图](tf-v3-guide.svg)；`tf-v3-seller-…` 商品原图、背面排针标注和接线规格 | 无电源 LED。朝下安装金属卡座、卡口朝后；仅内排接 3.3 V SPI，外排 5 V 悬空。 |
| [MCUNODE 电池盒](https://detail.tmall.com/item.htm?id=1043310611092) | `battery.jpg` | 确认为「4节7号 带开关带盖」，卖家标注串联 6 V，62.5 × 47 × 16.5 mm、26 AWG 线、尺寸误差约 0.5–1 mm |
| [INMP441 · 国产已焊排针 MK025336](https://detail.tmall.com/item.htm?id=585410760471) | [订单所选规格原图](https://gw.alicdn.com/bao/uploaded/i1/2207691322/O1CN01tbVKpq1LdWeIFAFGn_!!2207691322.jpg)、`mic-domestic-presoldered.jpg`、`mic-rows-user.png`、`mic-pin-assembly-user.png` | 本 SKU 卖家图标 14 mm 宽、9 mm 高、板厚 1 mm。声孔面朝上、SCK 与 SD 朝板北方：右列 SCK / WS / L/R、左列 SD / VDD / GND，与 Minibox `f2a5e5e` 实际 J3 的物理针序经平面旋转 180° 完全对应。卖家未给两排中心距公差；头部高度与插在载板后的总叠高是两个不同尺寸 |
| [Phoenix Contact 1715721](https://www.phoenixcontact.com/en-us/products/printed-circuit-board-terminal-mkds-15-2-508-1715721) | `battery-screw-1715721.pdf` | Rev C 使用 Minibox 式 MKDS 2 极 5.08 mm，螺丝夹裸软线，7 mm 预剥长度，无需压线钳。旧 `battery-terminal-1770885.pdf` 只适用于 Rev B |
| [SAMZO 28115181DM](https://datasheet.lcsc.com/datasheet/pdf/a7a2d45af633943b43064610af6dc7f4.pdf) | `samzo-switch.pdf` | 15.6 mm 线性键轴；孔位按原厂工程图及 C47121944 的 EDA 封装核对 |

按键不采用订单中的多键模块；用项目内的 `Flower:SW_SAMZO_28115181DM`。排针板、接插件和键帽实际叠高不由芯片手册保证。不同版本 BOM 的准确商品页及外观以 `kicad/assembly/procurement.md` 和图册为准。

### 第三版照片量测

在近正视的 `tf-v3-seller-guide.jpg`（720 × 572）里，内排端点中心约为 (482,167) 与 (483,349)：五格共 182 px，按 2.54 mm 节距折合 14.33 px/mm；两排中心距约 37 px，和同一比例相符。板边约 x=145…541、y=127…391，换算为 **18.4 × 27.6 mm**（沿针列 × 插卡方向），内排到远端约 23.5 mm、到近端约 4.1 mm。考虑照片透视、焊点取心和卡座边缘，设计平面包络取 **19 × 28.5 mm**，中心从内排向卡口偏 10 mm。叠高 **10.5 mm** 是样件验收上限，不是照片实测值。首次断电试装要量插到底后的间隙；如果 5 V 外排针尖距载板不足 0.5 mm，先取下模块剪短或拆掉这排针，不能强插或抬高模块。另核实实卡插拔高度和喇叭净空；卖家未给 3.3 V 内排的上拉电阻规格。
