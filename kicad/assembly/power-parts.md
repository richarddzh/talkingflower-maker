# 供电和端头

唯一电源端子是 J10，[科发 KF350-3.5-2P（C474892，立创国内商城）](https://item.szlcsc.com/481510.html)。高 **8.8 mm**、针距 **3.5 mm**、两只 Ø1.00 mm 镀通孔。面对板上元件，前侧进线、上方拧紧；左边 1 脚是稳压 5 V，右边 2 脚是地。[原厂图](https://datasheet.eeworld.com.cn/new_part/KF350-3_5-2P,kefa,22603014.html)标称剥线长 4.5–5 mm；选匹配线径和夹口的短冷压管形端头。确认金属管插到底、塑领不挡，紧固后轻拉不脱。不要上锡后再压，也不要直接接电池正极。

低成本载板既不管理电源，也不隔离 USB。**断开 J10 才能接电脑。** [微雪原理图](../../assets/references/c3-schematic.pdf)为原生 USB VBUS 与 `5V` 同网的依据。[MAX98357A 原厂资料](https://www.analog.com/media/en/technical-documentation/data-sheets/max98357a-max98357b.pdf)给出的供电范围为 2.5–5.5 V；不得把 5 V 送入 TF 模块的 3.3 V 内排或 INMP441。电源模块的选型、固定及源侧保护不在载板内。
