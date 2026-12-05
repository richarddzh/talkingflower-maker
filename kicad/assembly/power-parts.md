# 供电和端头

唯一电源接插件是 J10，[WJ500V-5.08-2P（C8465）](https://www.lcsc.com/product-detail/C8465.html)，左侧进线、上方拧紧，沿用实体的两只 Ø1.50 mm 镀通孔。脚 1 为外部稳压 5 V，脚 2 为 GND。端子厂图标称剥线长 7 mm；软线配合线径和夹口选冷压管形端头，先实物确认金属管可插到底、塑领不挡、紧固后轻拉不脱。不要上锡后再压，也不要直接接电池正极。

低成本载板既不管理电源，也不隔离 USB。**断开 J10 才能接电脑。** [微雪原理图](../../assets/references/c3-schematic.pdf)为原生 USB VBUS 与 `5V` 同网的依据。[MAX98357A 原厂资料](https://www.analog.com/media/en/technical-documentation/data-sheets/max98357a-max98357b.pdf)给出的供电范围为 2.5–5.5 V；不得把 5 V 送入 V474 TF 或 INMP441。电源模块的选型、固定及源侧保护不在载板内。
