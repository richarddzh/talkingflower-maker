# 采购与插件核对

**自己看：[图册采购页](../../docs/design-report.html#parts)**，每种料都有中文名称、用途、位号、英文订货型号和立创 C 号，可点击查看该料号的商城图片。**给板厂：[bom.csv](bom.csv) 与 [positions.csv](positions.csv)**，按位号匹配。不要把微雪主控板、读卡模块、功放、麦克风、喇叭、电池盒、键帽或紧固件加到板厂 BOM 里。图片和库存核对都不代表已经购买。

| 类别 | 按这个要求配料 |
|---|---|
| 模块排母 | HCTL PM254，同为 2.54 mm 节距、8.5 mm 高的顶入直插母座。J1/J2 各九孔、J3 七孔、J4 六孔、J6/J7 各三孔；即使总针数相同，不可用双排紧贴的母座代替间隔布置的两根。参见[排母系列图](https://datasheet.lcsc.com/datasheet/pdf/87e2b5b113f4df247d2b8d5758217346.pdf) |
| 电池端子 J10 | [Phoenix 1715721 · C5183929](https://www.lcsc.com/product-detail/C5183929.html)，与 Minibox J8 同系列。两位 5.08 mm 螺丝端子，装板高 13.8 mm。两只 Ø1.3 mm 孔，进线口朝 USB 侧、螺丝朝上；1 接红 BAT+，2 接黑 GND。[原厂规格](https://www.phoenixcontact.com/en-us/products/printed-circuit-board-terminal-mkds-15-2-508-1715721)支持裸软线，预剥 7 mm，不需管端头或压线钳 |
| 机械轴 SW1 | [SAMZO 28115181DM · C47121944](https://www.lcsc.com/product-detail/C47121944.html)，透明线性轴、十字柄、两个常开触点，键帽另备。外壳 15.6 × 15.6 mm，中心柱 Ø3.85 配 Ø4 孔，两侧柱间距 10.16 mm、柱 Ø1.65 配 Ø2 孔；两触点相对中心分别为 (+2.54,−5.08)、(−3.80,−2.54)，钻孔 Ø1.2。[原厂工程图](https://datasheet.lcsc.com/datasheet/pdf/a7a2d45af633943b43064610af6dc7f4.pdf)与[商城对应 EDA 数据](https://easyeda.com/api/products/C47121944/components?version=6.5.22)用于核对专用封装。网页列 60 gf，工程图列 40±10 gf；不要将按压力描述为原黑轴的保证值 |
| 电源与外部 USB | [电源物料及各器件的封装和作用](power-parts.md)。J8 才是最终供用户插线的 USB-C 母座；不要再装一只外接 USB 插线模块。U1 的 AP63200 是可调版本，必须配本设计的反馈和电感，不可把名字相似的固定输出型号直接替换 |
| 电解电容 C1 | Panasonic FR EEUFR1C221：220 µF / 16 V、Ø6.3 × 11.2、脚距 2.5 mm。条纹为负极，朝 GND；方焊盘 1 为正。陶瓷电容则无极性 |
| 微小贴片件 | 阻容不能仅凭外观区分。按位号和精确的 BOM 料号配；100 nF 电容也分 0603 与 0805 两种尺寸。保险丝 F1 是自恢复 PTC，不是跳线 |

### 有货与能否代焊是两件事

2026-11-28 约 11:43（UTC+8），[SW1](https://jlcpcb.com/partdetail/SAMZO-28115181DM/C47121944) 与 [U1](https://jlcpcb.com/partdetail/DiodesIncorporated-AP63200WU_7/C2071868) 的嘉立创页面均标记 `InStock`。SW1 海外库存字段 530、预售字段 502；U1 海外库存字段 4479、预售字段 4313。两字段不能相加，也不能当作国内工厂的锁定库存。下单时核实采购数量、损耗、交期和[插件焊接服务](https://jlcpcb.com/help/article/pcb-assembly-faqs)。排母、螺丝端子、轴体、电解电容等通孔件不可默认为普通贴片单包含。

电池、microSD 和淘宝子板最终由用户安装。TF 为 **V474**：只装 J4，不需要额外排母和跳线。参见[白字方向与插装图](../../assets/references/tf-v474-guide.svg)。
