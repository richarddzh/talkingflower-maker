# Talking Flower 首件通电诊断

这是供**首次装配**使用的独立 ESP-IDF 工程。开机发送全黑数据熄灭 GPIO10 的板载 RGB 灯，不自动播放、不写卡、不启动无线。只接扬声器和读卡器时，不需要测试按钮或录音。

**扬声器与读卡器实测：** `led off` → `wav` → `mp3` → `sdread` → `sdwrite` → `tf wav` → `tf mp3`。
前两段音频通过板上扬声器播放内嵌文件，后两段先在 TF 卡新建随机名文件、同步并逐字节回读，再从同一文件解码播放。
只删除已核对的临时文件；不格式化、不改旧文件。WAV 是单声道或双声道 16 位 PCM；MP3 是 Layer III，短样本先解码到 RAM，再开始播放（最多 60,000 个 PCM 采样值）。测试数字音量上限为满幅的四分之一。
串口 `MEDIA … OK` 表示解码并送达音频驱动，不代替现场听到声音。

默认样本是生成的短音。要用本地摘录，将两个文件命名为 `speaker.wav`、`speaker.mp3`，不提交到 Git；
可用 `scripts\make-speaker-fixtures.py` 转换，并在 ESP-IDF 构建时从仓库根目录给出 `-D FLOWER_MEDIA_DIR=上面文件所在的绝对路径`。
从仓库根目录执行 `scripts\init-venv.ps1`，再用 `.venv\Scripts\python.exe -m pip install pyserial`，
即可运行 `.venv\Scripts\python.exe scripts\speaker-tf-smoke.py --port COM4`；端口必须替换为已确认的设备端口。

## 1. 接线与首次上电

按本仓库 [KiCad 实板文件](../../kicad/flower.kicad_pcb)的焊盘网络和丝印核对如下。它证明设计连接，不代表到货模块脚序、焊接或电压已实测；断电时对照[装配图与电源检查](../../kicad/README.md)复核实物。

| 外设 | C3 脚与载板端点 |
|---|---|
| 单颗 MX 键 SW1 | IO0（J1-4）→ SW1-2，另一触点 SW1-1 接地。内部上拉，按下低；不是下载 BOOT。 |
| TF 第三版 / SDSPI | IO8 CS → J4-3；IO21 MOSI → J4-5；IO3 CLK → J4-4；IO20 MISO ← J4-6。J4-1 为地，J4-2 为 3.3 V，仅用内排；外排 5 V 悬空。应用入口和退出 SPI 测试时仍由 GPIO8 驱动高电平，复位采样期间须实测片选为高；第三版模块的上拉规格未确认。 |
| INMP441 | IO4 BCLK、IO5 WS → J6-1/2；J6-3 L/R 接地选**左槽**；IO7 ← J7-1 SD。J7-2/3 为 3V3/GND。 |
| MAX98357A / 喇叭 | IO5 WS、IO4 BCLK、IO6 DIN → J3-1/2/3；J3-4 GAIN 直连 IO2，J3-5 SD 直连 IO1。空闲和录音时 SD 为低，仅播放时为高。`gain 9` 设高阻，`gain 12` 拉低。J3-6/7 为地/5 V。**扬声器两个差分端都不可接地。** |
| 微雪原生 USB-C | USB Serial/JTAG 直连微雪模块上的口；载板 J2-3/4 不连接。IO20/21 不是本工程串口。板载灯未驱动、未测试。 |

1. **裸载板先验电。** 不装子板，用限流稳压 5 V 核实 J10 极性、J1-1/J3-7 的 5 V；3.3 V 由主控模块产生，不是载板产生。
2. 先确认实际功放子板的 [SD、GAIN 电平符合 GPIO 输入范围](../../kicad/checks/electrical-audit.md)。然后装微雪，量 J4-2 对 J4-1 及 J7-2 对地的 3.3 V，再断电插其余模块、喇叭和已备份的测试 TF 卡。
3. **物理断开 J10 外部 5 V 后**，才用数据线接主控原生 USB；模块 VBUS 与 5V 脚同网。烧录时不要播放或写卡，不拿电脑当首次上电的短路测试电源。

## 2. 准备 SDK、编译、首次下载

使用 [Espressif ESP-IDF 5.3.1](https://docs.espressif.com/projects/esp-idf/en/v5.3.1/esp32c3/get-started/index.html)。I-minimal 的 TF 片选改动通过了 RISC-V 目标编译器的语法检查；本机 Device Guard 阻止 `ranlib`，未产出新版镜像或烧录。本程序不实现定时深睡眠。无需 Arduino、额外组件或外部音频文件。在 **ESP-IDF PowerShell** 中从仓库根目录执行：

```powershell
cd firmware\bringup
idf.py --version
idf.py -B build-c3 set-target esp32c3
idf.py -B build-c3 build
```

`set-target` 用于首次配置，之后改源码只需 `build`。若已保存过自定义配置，先备份本工程的 `sdkconfig`；它和 `build-c3` 均不入库。若编译提示控制台不对，请核实 `CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG=y` 是**主**控制台而非次输出。应用和二级引导使用该配置；应用不能重写芯片固化的 ROM 启动行为。配置使用适配小镜像的默认 2 MB Flash 布局，`info` 单独报告检测到的物理容量。

**下面才会实际写 MCU Flash，替换原固件/分区布局**；如需保留旧程序先另行备份。完成电气检查且断开 J10 后，`COM5` 换为插拔微雪原生 USB 时出现的实际 COM 号（Linux 通常为 `/dev/ttyACM0`）。

```powershell
idf.py -B build-c3 -p COM5 flash monitor
```

看见 `flower>` 后用英文小写输入命令并回车，一次一条；不要整段粘贴测试步骤。端口晚打开错过横幅可输入 `info` / `help`。`Ctrl+]` 退出 IDF Monitor。

- 没有端口：检查是数据线还是充电线，确认接微雪原生口，试已知好的数据口和 Windows 原生 USB Serial/JTAG 驱动。
- 能看到端口但下载同步失败：退出占用 COM 的程序；保持原生数据线，按住微雪模块 **BOOT**，点按 **RESET** 后松开 BOOT，再运行 flash。不要为此改接 IO20/21。
- 看到重启或 brownout：先停写卡/放音，查供电。`info` 的 `BOOT id`、`uptime_ms`、`reset` 可辅助区分掉线与重启，不是电压记录。

## 3. 指令与合格证据

| 指令 | 操作和判读 |
|---|---|
| `info` | 输出预期板型、编译目标、实际芯片型号/修订、核数、Wi-Fi/BLE 能力位、复位原因、运行时间、Flash JEDEC ID 与检测容量。能力位不等于无线连通，板名也不是模块自动识别。 |
| `key` | 10 秒内松开、按下再松开，检查 `PRESS (0)` / `RELEASE (1)` 和 complete。约 30 ms 稳定去抖。只有初始高、只有单边沿或超时，都不能验收完整行程。 |
| `sdread` | 每次重新初始化 SPI2 卡协议（总线最高 4 MHz），显示卡信息，**只读扇区 0**，不解释或打印卡内容，也不要求 FAT。`ESP_OK` 只证明该次读成功。无卡/反插/缺电会失败，不应格式化来“修复”接线。 |
| `mic quiet` | 房间安静、喇叭无输出。丢弃启动的 0.32 秒，随后采样 1 秒；记录基线，分别打印左右槽样本数、范围、去直流 AC-RMS、dBFS 与削顶数。 |
| `mic voice` | 同样距离下，从按回车时起对声孔清楚说一个词，持续约 1.5 秒，不敲板。检查左槽随说话明显升高、右槽接近空闲且无削顶。仅把这 1 秒左槽留在 RAM，不写卡。`RESPONSE` 是**相对电平证据**，不是自动识别到了人声。 |
| `tone` | 主动播放 **500 Hz、0.4 秒**的短音，两槽相同，数字峰值 ≤1/64 满幅，首尾渐变。不要贴耳。听到后输入 `heard`，否则 `notheard`；`TX sent` 只证明 I²S 写完成，绝不等于喇叭响。 |
| `play` | 只有有效的 `mic quiet` + `mic voice` 比对后才允许。先停止采集，再回放那 1 秒 RAM 音频，去直流、只衰减不自动放大、峰值也 ≤1/64；确认能否听清**刚说的词**，用 `heard` / `notheard` 记录。没有麦克风到功放的实时环路。重新测量会作废旧录音。 |
| `gain 9` / `gain 12` | 空闲时切换功放增益档：9 dB 将 GPIO2 设为高阻，12 dB 由 GPIO2 开漏拉低。用相同数字音量复测短音，实物增益以模块电路和听测为准。 |
| `sdtrace` / `sdtrace legacy` | 只读，以 200 kHz 初始化并记录卡的响应。`legacy` 额外尝试标准容量卡的初始化参数，不写数据。卡在 `ACMD41` 空闲或超时时，尚未读取文件系统，格式化不能解决这一步的故障。 |
| `sdwrite`（选做） | 用已备份、可写 FAT16/32 测试卡。只创建根目录随机 `TFxxxxxx.TMP`（独占新建，撞名即拒绝）；写 512 字节随机数据，同步、关闭、重新打开，比对内容和长度，成功后只删除本次文件并卸载。不格式化、不改旧文件、不自动扫除残留。 |

**麦克风怎么排错？** C3 的唯一 I²S0 同时分配 TX/RX，用同一套主时钟；Philips 标准、双 32-bit 槽、16 kHz，BCLK 约 1.024 MHz，WS 约 16 kHz。采集时 TX 只发零，结束后关闭通道和时钟。INMP441 有符号 24-bit 数据取左槽高 16 位；IO7 加弱下拉，减少未驱动槽的漂移。

- `acquisition FAILED`：先看驱动/DMA 错误或超时。即便 DMA 送满 16000 帧也只说明芯片在运转，不说明时钟到达模块。平线、全零或几乎不变不能区分真正安静、缺电、断线和 SD 悬空。
- `SUSPECT` / `INCONCLUSIVE`：检查安静环境、声孔、J6-3 选左、J7-1→IO7、接地与电源，再比较两次。软件筛查要求说话左槽 RMS 至少是基线的 2 倍且 ≥16（16-bit 计数）；安静 RMS >1024、近满幅样本、异常直流或右槽明显活动均提示复查。这些是首件筛查阈值，不是标定声压或噪声指标。
- 仍无响应，用示波器/逻辑分析仪在 **J6/J7 模块端**查 BCLK、WS、SD 左槽数据，而不是只测 MCU 端。喇叭不响则先用 `tone` 排除录音过轻，查 J3 供电、BCLK/WS/DIN、模块 SD/GAIN 偏置和差分喇叭连接；不要把接地的示波器地夹接到任一喇叭输出。
- `sdread` 成功但 `sdwrite` 挂载失败：先查卡文件系统（本配置不处理 exFAT）、写保护/只读或故障卡；不要接受任何自动格式化提示。测试期间不可拔卡或切换电源；FAT 元数据写入时断电仍可能损坏文件系统。I/O 或校验不确定时会保留文件、报告路径；关机取原卡后人工核实，勿按文件名前缀批量删除。

## 4. 只读复测与人工验收

退出 Monitor 后，已装这版固件、已插测试卡时可以用 SDK 的 Python/pyserial 做快速复测（不烧录、不发声、不写卡；只打开指定端口）：

```powershell
python tests\usb_smoke.py --port COM5
```

脚本要求收到型号、芯片和有效 Flash 容量，再发 `sdread` 并检查扇区读取结果；端口错误、超时或无卡返回非零。无需硬件的回归可用 Python 3 和普通**主机** C 编译器运行 `python tests\run_host.py --cc gcc`（或 `--cc zig cc`）；测试合成音频的判定、同名旧文件保护、本地二进制回读与清理，不冒充实卡测试。

按[载板电源验收步骤](../../kicad/README.md)分别验外部 5 V 单供、原生 USB 单供。先断开一种，再接另一种，不做双源或热切换。用示波器检查带载 5 V 与 3.3 V 的跌落，再检查温升。

建议记录：板号/卡型、电源来源、`info`、按键双边沿、扇区读/临时文件结果、两次麦克风读数、短音与语词的**人工**听辨、实测电压/电流。第三版 TF 模块需分别在冷上电和复位后运行 `sdread`；用备份测试卡验 `sdwrite`。
