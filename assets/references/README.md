# 设计依据与离线备份

只保存与设计相关的技术资料、商品图和规格摘要，不保存登录页面、订单截图、地址或订单号。本地目录保留原始资料；Git 发布工程图、[源地址清单](sources.csv) 和 [SHA-256 指纹](SHA256SUMS)，不镜像第三方商品图和手册。重新克隆可按清单从原站下载；厂家更新文件时指纹可能改变。卖家图不是公差图。

| 资料 | 离线副本 | 依据及限制 |
|---|---|---|
| [微雪产品页](https://www.waveshare.com/esp32-c3-zero.htm) / [Wiki](https://www.waveshare.com/wiki/ESP32-C3-Zero) | `c3-inter.jpg`、`c3-intro.jpg`、`c3-size.jpg` | [对应商品](https://item.taobao.com/item.htm?id=737673475476)：C3-Zero-M 排针版；18 × 23.5 mm 板体，2.54 mm 节距，USB 外伸量不含在板长。官方图来自产品页 `ESP32-C3-Zero-details-{inter,intro,size}.jpg` |
| [微雪原理图](https://files.waveshare.com/wiki/ESP32-C3-Zero/ESP32-C3-Zero-Sch.pdf) | `c3-schematic.pdf` | 5 V 输入、3.3 V 输出；IO18/19 接原生 USB，IO10 接板载灯，IO9 接 BOOT |
| [MAX98357A 套件](https://item.taobao.com/item.htm?id=1086259017988) | `amp-board.jpg`、`max98357ab.pdf` | 已焊接，套装图标 4 Ω、3 W、2030 喇叭；[ADI 原厂数据手册](https://www.analog.com/media/en/technical-documentation/data-sheets/max98357a-max98357b.pdf) 核实工作电压 2.5–5.5 V，不是整套模块尺寸图 |
| 同款喇叭机械图（买家提供） | `speaker-2030-drawing.png` | 惠阳辉红音圈厂 H2030Y07／2030 音箱、4 Ω 3 W，单位 mm：30±0.2、20±0.2、7±0.2。发声面按用户要求朝上；胶位按上公差而非观感或芯片手册预算 |
| [YourCee TF 板 V474](https://detail.tmall.com/item.htm?id=1004472971371) | [店铺相册背面原图](tf-v474-store-pinout.jpg)、[详情正反面原图](tf-v474-store-both.jpg)、[规格表](tf-v474-store-specs.jpg)、[尺寸图](tf-v474-store-size.jpg)、[可放大的矢量方向图](tf-v474-guide.svg) | 直接从已登录商品页提取未缩放原图，而非截屏放大。蓝色背面白字朝上、卡口在左、六针在右：从上至下 3V3/CS/MOSI/CLK/MISO/GND。方焊盘为 3V3；供电及 SPI 电平均为 3.3 V。详情表写 18.5 × 17.5 mm，照片尺寸标注作近似值；实际以到货为准。用户提供的正反面截图另存 `tf-v474-front.png` 和 `tf-v474-pinout.png`，不冒充店铺原图 |
| [MCUNODE 电池盒](https://detail.tmall.com/item.htm?id=1043310611092) | `battery.jpg` | 确认为「4节7号 带开关带盖」，卖家标注串联 6 V，62.5 × 47 × 16.5 mm、26 AWG 线、尺寸误差约 0.5–1 mm |
| [INMP441 · 国产已焊排针 MK025336](https://detail.tmall.com/item.htm?id=585410760471) | [订单所选规格原图](https://gw.alicdn.com/bao/uploaded/i1/2207691322/O1CN01tbVKpq1LdWeIFAFGn_!!2207691322.jpg)、`mic-domestic-presoldered.jpg`、`mic-rows-user.png`、`mic-pin-assembly-user.png` | 本 SKU 卖家图标 14 mm 宽、9 mm 高、板厚 1 mm。声孔面朝上、SCK 与 SD 朝板北方：右列 SCK / WS / L/R、左列 SD / VDD / GND，与 Minibox `f2a5e5e` 实际 J3 的物理针序经平面旋转 180° 完全对应。卖家未给两排中心距公差；头部高度与插在载板后的总叠高是两个不同尺寸 |
| [Phoenix Contact 1715721](https://www.phoenixcontact.com/en-us/products/printed-circuit-board-terminal-mkds-15-2-508-1715721) | `battery-screw-1715721.pdf` | Rev C 使用 Minibox 式 MKDS 2 极 5.08 mm，螺丝夹裸软线，7 mm 预剥长度，无需压线钳。旧 `battery-terminal-1770885.pdf` 只适用于 Rev B |
| [SAMZO 28115181DM](https://datasheet.lcsc.com/datasheet/pdf/a7a2d45af633943b43064610af6dc7f4.pdf) | `samzo-switch.pdf` | 15.6 mm 线性键轴；孔位按原厂工程图及 C47121944 的 EDA 封装核对 |

按键不采用订单中的多键模块；用项目内的 `Flower:SW_SAMZO_28115181DM`。排针板、接插件和键帽实际叠高不由芯片手册保证。不同版本 BOM 的准确商品页及外观以 `kicad/assembly/procurement.md` 和图册为准。
