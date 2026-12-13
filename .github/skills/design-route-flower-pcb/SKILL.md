---
name: design-route-flower-pcb
description: 设计、布线或审查 Talking Flower 圆形模块载板；核对实物插接方向、USB 与电源、外壳间隙以及 KiCad 制造输出。
argument-hint: "说明要检查的接口、布局或需要同步的制造文件。"
---

# Talking Flower PCB 设计与布线

基于 Minibox `design-route-minibox-pcb` 的工作方法，使用本仓库的实际接口和工具；不要运行 Minibox 的工程脚本。

1. **先定基线。** 读 [载板接线](../../../kicad/README.md)、[外壳](../../../models/README.md) 和实际 `kicad/flower.kicad_pcb`。检查工作区和已有手工改动，核实坐标、层叠、已布网络和封装库。只导出时用 `export.py`，不要重建板子以免覆盖手工布线。
2. **实物优先。** 用对应 SKU 照片、实物插装面和实际编号焊盘确定方向。核对微雪的 5 V 输入与 3.3 V 输出、功放的 5 V、TF 和麦克风的 3.3 V、I²S 两条数据的方向、麦克风选槽。差分喇叭任一端都不是地。正面丝印标主控引脚号和电压；参照 [TF 第三版方向图](../../../assets/references/tf-v3-guide.svg)。
3. **布局看装配而不只看焊盘。** 核查真实封装、小板、天线禁区、键帽全行程、麦克风孔、USB 隔板走线、电池盖退出、螺丝刀空间和螺母柱。载板仅顶面装件，通孔背面焊点仍必须考虑。壳坐标 +Y 向后，板图 +Y 向下。
4. **优先布关键网。** 5 V 接微雪和功放；微雪的 3.3 V 输出接读卡器和麦克风。核查供电走线、回流、孔和铜到板边；I²S 参考连续地铜。外接 5 V 与微雪原生 USB 不同时接。
5. **数字闭环。** 在 Windows 仓库根目录，若确实要更新生成式布局，使用 KiCad 10 自带的 Python 运行 `kicad\generate.py`；源文件导入会直接建板。然后用同一解释器运行 `kicad\export.py`，核对最终 DRC、未连焊盘、封装、BOM/CPL 位号及极性。此工程为 PCB-only；不得声称做过原理图 ERC 或原理图一致性检查。外壳变更用 `python models\export.py` 和 `python models\check_fit.py` 验证实际 STL/3MF，再刷新核对图和 HTML。不要把 CAD 验证说成插拔、无线性能、热插拔或温升实测。
6. **交付同一版。** 从最终布局生成纯打板包（两层铜、板框、镀通和非镀通钻孔）、孔位 PDF、顶/底图与装配坐标。在图册中只引用本版文件，资料留可追溯网址。下单准备另用 [嘉立创交付技能](../order-jlc-flower/SKILL.md)。
7. **先核插合，再算净高。** 按[整机设计要求](../../../docs/design-requirements.md)选用已确认的规格；按[模块叠高与验收口径](../../../models/README.md#模块叠高与验收口径)登记插合状态、板上最高点和下方净空。用最终网格核对设计中每项验收条件。偏离既定选型时按根目录 `AGENTS.md` 事前确认，不在技能说明中另定一套尺寸。
