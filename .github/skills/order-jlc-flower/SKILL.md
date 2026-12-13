---
name: order-jlc-flower
description: 为 Talking Flower 的嘉立创国内 PCB、SMT 和插件装配准备配套 CAM、立创 BOM、CPL、询价与人工方向复核。
argument-hint: "说明仅核对资料、准备报价，还是已有明确授权的下单步骤。"
---

# 嘉立创载板与全装配交付

工厂匹配排母时除针数、节距还要按[已确认选型](../../../kicad/assembly/procurement.md)核对塑高与插合。不要接受只有节距相同的替代料。当前预览、缓存物料和已提交订单不会因本地 BOM 更新而自动换料。

遇非常规配置、换料或已下单版差异，按根目录 `AGENTS.md` 在两份报告首页、BOM 对应行和下单说明显著标注（**加粗并高亮**）：写明旧/新料号、尺寸、配合限制和订单处置，不能把“系统匹配到”当作实物验收。

从 Minibox `order-jlc-minibox` 提取可复用的流程；旧工程的物料、工厂库零角、订单号、数量和报价不适用于本板。

- **资料。** 读 [载板设计技能](../design-route-flower-pcb/SKILL.md)、[采购核对](../../../kicad/assembly/procurement.md)、[电源/USB 选型](../../../kicad/assembly/power-parts.md)。PCB 使用 `kicad/fabrication` 下当前的纯 CAM ZIP；KiCad 配套的装配表是 [bom.csv](../../../kicad/assembly/bom.csv) 和 [positions.csv](../../../kicad/assembly/positions.csv)。不是模型、整仓库或 HTML 包。先比对文件来自同一保存版 PCB，CAM 层名、单一闭合板框、单位和两类钻孔重合。
- **物料与范围。** [中文名称表](../../../kicad/assembly/parts-zh.csv)用于人读，工厂用精确 MPN、C 号、封装和位号。比较全部物理焊件的 BOM/CPL 位号集合，重复位号、漏件和按装配数量重复乘算都要排除。区分插装/焊接与用户最后插入的淘宝子板；底板排母、机械轴、螺丝端子、电解等必须询通孔服务，不能统一报成顶面 SMT。当前没有底面元件，但有底面焊点。商城商品页、海外库存、可预订、国内装配库存和已锁定数量是不同状态。
- **位置和方向。** 从编号焊盘、实际封装和厂商图确认方脚、实体中心和方向；`positions.csv` 是设计坐标，不是工厂已通过的证据。在工厂预览逐件检查六条排母、左进线端子和机械轴。若库零角或原点不同，保留设计坐标，另列工厂修正，逐孔核对并记录对应的板文件哈希。布局或工厂库改变后，旧网页读回无效。
- **国内流程。** 核对[板厂能力](https://www.jlc.com/portal/vtechnology.html)、[国内 SMT 能力](https://www.jlc-smt.com/vtechnology)和[物料目录](https://www.jlc-smt.com/lcsc/index)。进入 [PCB 下单](https://www.jlc.com/) 或 [SMT](https://www.jlc-smt.com/order)前确认授权范围；复用当前已登录页，不读取账号凭据，不能把演示订单当实际订单。KiCad 采用 Gerber 加显式 BOM/CPL，按当前模板映射列，关联正确 PCB。检查顶面预览及插件工艺、数量/损耗、工艺边是否只落在废边；禁止为了匹配模型而改变成品板框。
- **报价与提交分开。** 厂商默认数量、最小订单、整盘采购、替代件、特殊插件、运费交期和生产稿人工确认均需单列。编写技能、导出文件、查库存或准备询价都不代表允许上传、采购、发送客服消息、提交、付款或确认生产。具体交易前展示范围、数量、费用与风险，取得用户针对该动作的授权；状态不明先查已有记录，不重复提交。保存报价或读回不能提升为“已批准生产”；初版还需样机验证。
