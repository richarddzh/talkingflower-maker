# 采购与插件核对

[BOM](bom.csv) · [原始装配坐标](positions.csv) · [工厂预览复核坐标](positions-jlc-review.csv) · [中文名称](parts-zh.csv)。

实际焊板件只有六条顶插排母、一个 SAMZO 十字轴和一个 [C474892 矮型接线端子](https://item.szlcsc.com/481510.html)，共 **41 个通孔焊点**。H1–H3 不装焊件。子板、扬声器、电源模块、冷压端头、线材、键帽和紧固件自备。

排母均为 2.54 mm 节距。J4 单用[虹成 C27985231](https://item.szlcsc.com/29721189.html)（1×6、塑高 5.0 mm），其余为 HCTL PM254（8.5 mm）。先试放实物，核对 J4 右端方脚接地、3.3 V 内排插到底后外排不触板，以及国产 INMP441 声孔；J10 [夹口操作](power-parts.md)，SW1 [原厂工程图](https://datasheet.lcsc.com/datasheet/pdf/a7a2d45af633943b43064610af6dc7f4.pdf)。厂代焊时，商城有货不等于国内装配已锁库存；确认插装、工艺和方向，不套普通 SMT 单。
