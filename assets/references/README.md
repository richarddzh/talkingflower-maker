# 设计依据与离线备份

只保存与设计相关的技术资料、商品图和以下规格摘要，不保存登录页面、订单截图、地址或订单号。本地目录保留原始资料；Git 发布工程图、[源地址清单](sources.csv) 和 [SHA-256 指纹](SHA256SUMS)，不镜像版权归属第三方的商品图和手册。重新克隆可按清单从原站下载；厂家更新文件时指纹可能改变。卖家图不是公差图。

| 资料 | 离线副本 | 依据及限制 |
|---|---|---|
| [微雪产品页](https://www.waveshare.com/esp32-c3-zero.htm) / [Wiki](https://www.waveshare.com/wiki/ESP32-C3-Zero) | `c3-inter.jpg`、`c3-intro.jpg`、`c3-size.jpg` | [对应商品](https://item.taobao.com/item.htm?id=737673475476)：C3-Zero-M 排针版；18 × 23.5 mm 板体，2.54 mm 节距，USB 外伸量不含在板长。官方图来自产品页 `ESP32-C3-Zero-details-{inter,intro,size}.jpg` |
| [微雪原理图](https://files.waveshare.com/wiki/ESP32-C3-Zero/ESP32-C3-Zero-Sch.pdf) | `c3-schematic.pdf` | 输入为 5V 的 LDO 输出接 VCC3.3，未在输出与系统轨之间画隔离；原理图本身并不授权在未供电的稳压器输出端外加电压 |
| [MAX98357A 套件](https://item.taobao.com/item.htm?id=1086259017988) | `amp-board.jpg`、`max98357ab.pdf` | 已焊接，套装图标 4 Ω、3 W、2030 喇叭；[ADI 原厂数据手册](https://www.analog.com/media/en/technical-documentation/data-sheets/max98357a-max98357b.pdf) 核实工作电压 2.5–5.5 V，不是整套模块尺寸图 |
| [YourCee TF 板](https://detail.tmall.com/item.htm?id=1004472971371) | `tf-board.jpg`、`tf-back.jpg`、`tf-sku.jpg` | 已焊接款。`tf-back.jpg` 虽以 back 命名，内容也是卡座面正投影；不能据此断定背面的脚序 |
| [MCUNODE 电池盒](https://detail.tmall.com/item.htm?id=1043310611092) | `battery.jpg` | 确认为「4节7号 带开关带盖」，卖家标注串联 6 V，62.5 × 47 × 16.5 mm、26 AWG 线、尺寸误差约 0.5–1 mm |
| [INMP441](https://detail.tmall.com/item.htm?id=585410760471) | `mic-reference.jpg` | 订单为国产已焊排针版。照片来自参考工程 `minibox/assets/inmp441_01.jpg`，**不是**已购实物的测量记录。未取得该 SKU 的机械图或原厂 PDF，排距及朝向应在制板前核对 |
| [Diodes AP63203](https://www.diodes.com/assets/Datasheets/AP63200-AP63201-AP63203-AP63205.pdf) | `ap63203.pdf` | Rev B 正面集成的固定 3.3 V 芯片，典型电路图 21 和表 2：3.9 µH、输入 10 µF、输出 2×22 µF、自举 100 nF。不要替换成 AP63205 |
| [Phoenix Contact 1770885](https://www.phoenixcontact.com/en-gb/products/printed-circuit-board-terminal-ptsm-05-2-25-h-thr-r24-1770885) | `battery-terminal-1770885.pdf` | PTSM 2 极 2.5 mm，弹簧压线，水平进线，装板高 5 mm；冷压端头规格见手册 Connection data |
| [Pololu S13V30F5 #4082](https://www.pololu.com/product/4082) | `pololu-dims.pdf`、`pololu-pinout.jpg` | **仅历史 Rev A**，Rev B 不采购、不装配 |

按键不采用订单中的多键模块；采用 KiCad 标准 `Button_Switch_Keyboard:SW_Cherry_MX_1.00u_PCB` 单轴封装。排针板、接插件和键帽实际叠高不由芯片手册保证。
