# 语音闹钟：卡上数据、配网与语音服务

本文是[产品固件](../../firmware/voice-clock/README.md)的接口约定。**不设项目自有网关、后台 API 或聊天页面。** 设备首次联网直接通过 SNTP 对时；长按松开后，ESP32-C3 自己依次建立 ASR WSS、Agent HTTPS、TTS HTTPS 连接。唯一网页是静态 Web Bluetooth 配置页面，配好后可关掉。全部预置音频由制卡电脑调用已授权 TTS 生成；日常报时不需要手机、电脑、无线或服务端在线。

## TF 卡：离线播放优先

沿用已在本板验证的 FAT16/32、独占建文件和 **WAV / 单声道 / 16 kHz / 有符号 PCM16 小端**。以下短文件名兼容 8.3。挂载失败不自动格式化；产品临时文件与用户已有 `RCxxxxxx.WAV` 隔离。

| 路径示例（卡根） | 数据与使用者 |
|---|---|
| `/CFG/NETA.BIN`、`NETB.BIN` | 两槽配置：版本、代数、设备绑定和加密封装；载荷为 SSID 的字节序列、安全类型、口令及首版固定时区设置。验证标签和字段长度后选择代数最高的有效槽；无明文 JSON 口令。 |
| `/VOICE/HASHES.SUM` | 生成器为每个 WAV 输出 SHA-256 和完整卡路径。彩蛋 F 文件先分配有界 RAM、读全并验证摘要，成功后整段播完；缺索引、损坏、文件太大或内存不足都只播真实时刻。 |
| `/VOICE/INDEX.JSN` | 素材包版本、采样格式、资源 ID→相对路径、样本数和 SHA-256。制卡时做完整校验；开机轻量校验索引，播放时检查 RIFF、长度、采样率与通道。不为每次唤醒扫描整卡。 |
| `/VOICE/OPEN/O01.WAV` … `O11.WAV`、`/VOICE/HOUR/H01.WAV` … `H12.WAV`、`/VOICE/TAIL/T0701.WAV` … `T2305.WAV` | 整点可省开头，不省真钟点或尾句。H 取十二小时制，文件内已重复两次；尾句按真实 24 小时选，编号以清单为准，不假定连续。 |
| `/VOICE/FIX/F10.WAV` … `F16.WAV` | 仅对应真实 10～16 点的整点；单个不可拆段替换 H，不另叠 H。先快一小时（十二进位），紧接改口并说两次真钟点；不进半点、按键或系统池。 |
| `/VOICE/SYS/PM.WAV`、`EVE.WAV`、`/VOICE/TIME/H01.WAV`…`H12.WAV`、`M00.WAV`…`M59.WAV` | 单击报到分。上午不加前缀，12～17 时用“下午”，18～23 时用“晚上”；接 12 小时钟面小时和分钟。H 只说一次。旧包的 INTRO、H00、H13～H23、S00～S59 不再用于报时；补充 EVE，其余 WAV 不必重录。 |
| `/VOICE/CHAT/TW01.WAV`、`JK01.WAV`、`QT01.WAV`、`SC01.WAV`、`CM01.WAV`、`SN01.WAV` 等 | 绕口令、笑话、名言、常识、安抚、点心。半点不报时，单击精确报时后也从此池取一条；共用防连抽记录。池空只跳过闲聊。 |
| `/VOICE/SYS/*.WAV`、`/TMP/*.WAV` | 前者用于无时间、配网、离线或云端失败等短提示；后者是独占创建的本轮语音。仅在录音提交后停采、补 WAV 头、同步并关闭。成功或已知安全的失败路径清理**本次**临时文件；异常断电不按通配符删卡。卡都不可读时用固件内短提示，不再从坏卡请求音频。 |

**制卡流程：** [UTF-8 清单](../../assets/voice-clock/recordings.csv)一行一个 WAV；制卡索引保留 `event` 与 `eligible` 供固件先筛选再随机。按[台本](recording-script.md)录音，或在授权后仅将 `spoken` 送 TTS。核对 17 个整点的真钟点与尾句、七条原子纠错，以及分钟报时的时段前缀、12 个小时、60 个分钟词和闲聊池。保留原素材，只重做变更项。预置和实录走同一播放器，采集增益只用于麦克风。

**资源边界：** 10 秒录音约 320,000 字节 PCM 加 44 字节标准头。只在 RAM 中保留小块（例如每块 3,200 字节对应 100 ms）和有限前置缓冲；较长录音直接写卡，ASR 从卡读 `data` 块，不把整个 WAV 或全段 Base64 装入内存。预置播放只读。运行态配置替换时写非活动槽、同步关闭、重新读验，再启用；FAT 不能保证突然断电永不损坏，两槽都失效必须明示重新配网。

**写卡约定：** 默认离线核对本地 ZIP，不选盘。指定移动 FAT16/32 卡后，[写卡工具](../../scripts/prepare-voice-card.py)复制语音包并回读；相同文件跳过，仅替换可识别的旧版索引，同名异物不覆盖。保留 `CFG`、录音和其它原文件，不格式化，不调用 TTS。私有云配置由[独立命令](../../scripts/prepare-cloud-config.ps1)写至指定卡的 `CFG/CLOUD.INI`，绝不随通用语音 ZIP 分发。无卡、不可挂载或素材包版本不对：播放 Flash 内置提示并停止启动，不开启配网。

## Web Bluetooth 配置 Wi-Fi

网页分片须适配最小 ATT MTU 23：每次写入不超过 20 字节（9 字节帧头，最多 11 字节载荷）。连接后先用不含密码的查询走通实际读写和系统配对，再让用户填 Wi-Fi；区分未能发送、未收齐分片、等待保存、已保存。

浏览器授权访问设备，不等于 Windows 完成系统配对。实板上强制操作系统配对两次在约 30 秒加密超时；因此改用乐鑫 C3 [protocomm Security 1](https://docs.espressif.com/projects/esp-idf/en/v5.3.1/esp32c3/api-reference/provisioning/protocomm.html) 的应用会话（无手输 PoP）。使用普通 GATT 连接，网页自动协商会话，然后才通过它发送加密的网络配置；不要求 Windows 保存系统配对，也不回退到明文。沿用服务 UUID 和两位花号；新会话和数据特征分别以 `f104`、`f105` 结尾（替代原 UUID 中的 `f100` 段），不再公布旧的明文应用帧入口 `f103`。旧网页与新板不能混用，需刷新。限附近可信环境，不声称两位编号能认证设备。

对照乐鑫的 [IDF 5.3.1 NimBLE bleprph](https://github.com/espressif/esp-idf/tree/v5.3.1/examples/bluetooth/nimble/bleprph)、[BLE SPP server](https://github.com/espressif/esp-idf/tree/v5.3.1/examples/bluetooth/bluedroid/ble/ble_spp_server)及 [Chrome Web Bluetooth 示例](https://googlechrome.github.io/samples/web-bluetooth/discover-services-and-characteristics.html)：选设备 → 连接 → 发现服务和特征 → 按实际特征属性写入。`WRITE_NR` 是可选能力，IDF 5.3.1 的 protocomm 支持普通 `WRITE`，不能盲调 `writeValueWithoutResponse`；任何一种写操作完成都不等于已保存 Wi-Fi。必须读到设备自己的事务回执。不要照抄 LED 示例的 GPIO8（本板为 TF CS），也不要打印整包或 Wi-Fi 密码。

若首条无密码查询的写入或读回时已经断链，旧特征句柄不可复用。只在这个探测阶段重新连接一次，重新发现服务和特征后再查询；配对等待有界，最终失败释放唯一连接，不能让一个页面占着设备。提交网络设置的写入不作这种自动重发。

**上机联调入口（仅测试构建）：** USB 串口只在开机设置菜单等待按键时接受 `n`（单击，下一个）和 `h`（长按，确认），进入与实物按键相同的状态转移。串口不直接写 Wi-Fi、不伪造 BLE 回执，不是深睡唤醒源。联调从真实 `Flower-XX` 的网页选择器进入，分别记录是否读到配网回执、是否保存和是否校时；没有提供测试网络时不写家庭密码。产品构建默认不接受串口按键。

**设备号码只有两位十进制数 `00`～`99`。** 广播名保留产品前缀，例如 `Flower-07`；选择蓝牙时，花花先说“我的蓝牙编号是，零，七”，网页只需点选这个名字。两个数字用 TF 卡上同一套 `D0`～`D9` 预录音逐位播放，不能把 `07` 念成“七”，也不用合成一百段号码。设备从自身蓝牙 MAC 算出稳定的两位短号；只有一百种，不是身份验证，也不保证多机不重号。遇到同号时只让目标设备进入配网。

1. 只有一张静态 **Web Bluetooth 配网页**（HTTPS，或本机 localhost）。「连接花花 → 填家里的 Wi‑Fi 名称和密码 → 完成」。浏览器按产品服务 UUID 过滤附近设备，多台设备用 `Flower-` 后的短尾号区分。用户在系统列表点选，不抄 ID、不找标签、不输配网码、不注册账号。明确提示蓝牙未开、浏览器不兼容、连接中断和 Wi-Fi 密码错误。
2. 只有主动选择蓝牙配网才开启广播。**配置没有总倒计时**：等待连接、填写、断开重连或选手动时间时均保持唤醒，不因闲置丢失原生 USB。成功保存或用户明确取消才正常结束 BLE 配网；试连路由器、残缺分片与已保存后的回执仍有各自有限等待。新连接须重新建立应用会话；只可自动重试无密码探测，不自动重发 Wi-Fi 密码。
3. 静态页直接向 `flower-net` 特征发送一笔有界的 SSID/密码，按 MTU 分片，回读这笔事务的状态。STA 拿到 IP 后才将配置写卡；密码错、拔卡、文件写失败不能覆盖上次可用配置。保存成功和 SNTP 成功分开报告。支持 2.4 GHz 个人网络或显式开放网络，不支持认证门户/企业 Wi-Fi。
4. Wi-Fi 凭据只在设备 RAM 和 TF 双槽配置间流转；驱动使用 `WIFI_STORAGE_RAM`。首次保存时，固件在本机自动生成配置文件加密密钥，不需要用户预置；网页不上传、不持久保存 SSID/密码。没有制造工装、逐机证书、额外的配网后台或手机账号要求。

## 长按语音：只为本轮联网

**播放音量：** 整机统一数字播放幅度较首版提高约 3 dB，保留峰值余量。报时、菜单、回答以及 Flash 缺卡提示同用一个输出刻度；不改麦克风采集增益、不重做 WAV，不改功放硬件增益脚。实际声压和主观响度待现场试听。

**主路径：** 真麦克风 → [共享采集补偿](../../firmware/bringup/main/mic_pcm.h) → 临时 WAV → 释放后连接 STA → ASR 最终文本 → Agent 文本 → TTS PCM → 功放。禁止麦克风直接回送扬声器；首版默认每轮无历史，可继续长按发起下一轮。关掉 Wi-Fi 不是“停止请求”而已：完成/出错都要关闭 TLS/WS、释放缓冲、停 STA、清理本轮文件，再回调度器。

协议参考固定版本 [Minibox `f2a5e5e`](https://github.com/richarddzh/minibox/tree/f2a5e5e10b0da817c925b4c6f042dd9d1a24251d/esp32_idf_s3n16r8/main)，本机同路径在 `D:\github\minibox\esp32_idf_s3n16r8\main`。下列资源名是**参考工程配置**，不是对当前账号权限、可用音色、价格或服务版本的承诺。

| 阶段 | 参考契约与移植选择 |
|---|---|
| ASR · `doubao_asr_client.c` | WSS `wss://openspeech.bytedance.com/api/v3/sauc/bigmodel_nostream`，参考资源 `volc.seedasr.sauc.duration`。用语音服务鉴权及每轮 request ID；先发格式元数据（PCM raw、16 kHz、16 bit、1 声道、zh-CN），再按协议分块发送 WAV 的 PCM 部分，恰好一个结束标记，只采纳本轮最终识别文本。转录为空就不调 Agent/TTS。 |
| Agent · `doubao_agent_client.c` | `POST https://open.feedcoopapi.com/agent_api/agent/chat/completion`，Bearer 鉴权，`bot_id`、`stream:false`、`messages` 中放用户文本；检查 HTTP 及业务状态后取 `message.content`。这是 Minibox 实际对接的 Agent 服务，**不是**假定任意方舟聊天 endpoint 均兼容。限定文本/回复长度，不让模型直接操纵闹钟配置或文件。 |
| TTS · `doubao_tts_player.c` | `POST https://openspeech.bytedance.com/api/v3/tts/unidirectional`，资源 `seed-icl-2.0`、音色 `S_yOMisdm22`；`X-Api-Key`、`X-Api-Resource-Id`、`X-Api-Connect-Id`，文本、PCM、16 kHz。按消息边界和完成状态解码，不把 HTTP 分块边界当音频边界。与离线制卡使用同一固定音色；无权限即报错。C3 把完整的回答写入本轮新 WAV，成功后关网再从卡播，避免 Wi-Fi 与功放峰值叠加。 |

三段依次运行，一次最多一个 TLS 会话；释放前一段内存再启下一段。建议每轮录音 ≤10 s、总联网预算 90 s，STA/ASR/Agent/TTS 分段各有超时并服从总截止时间；过长回答在送 TTS 前限长。校验证书链和主机名；不能因时间不可信就关闭 TLS 校验。区分 STA 不通、时间无效、401/403、配额/429、服务超时、卡写满和播放失败。已发出的有计费副作用请求不盲目自动重发；失败播本地提示，不重放上轮结果。

**只有在线对话才要 API 凭据。** 仿照 Minibox 从私有文件读参数，在自己这张卡根目录的 `CFG` 下放一个 `CLOUD.INI`，格式见[不含密钥的示例](../../assets/voice-clock/cloud.example.ini)。填四项 `asr_key`、`agent_key`、`bot_id`、`tts_key`；按服务实际授权分别填写，不自动借用 TTS key 做识别。固件只在对话时读取，不把值写进通用镜像、网页或日志。该文件是明文：只放自己的卡，不发给别人、不提交 Git；没填也能离线报时、播闲聊和配网。设备与制卡均固定 `seed-icl-2.0` / `S_yOMisdm22`，鉴权失败不换音色。SNTP 直接访问 `ntp.aliyun.com`，不使用任何语音凭据。

**直连验收：** 在有可信时间且已配置服务凭据的设备上，只有有效长按的本轮 PCM 能发往 ASR；只将 ASR 最终文本发往 Agent，只将 Agent 回答发往 TTS。三个连接串行关闭，一次松键最多一轮、没有自动付费重试；只播放成功封头、关闭的新 WAV，并在关网后从卡读取。缺凭据、超时、空转录、限流、非法或截断响应时不播放旧回复。构建检查和已生成的桌面 TTS 音频不代替设备直连的实板验收。

**C3 内存与排障：** 输入 WAV 在 TF 上封头并关闭，ASR 按块读；识别结果仅保留短文本传给 Agent。Agent 原始回复体先逐块暂存在本轮 TF 临时文件，关闭该段 TLS 后才解析文本，不让完整回复 JSON 和 TLS 同占峰值内存。TTS 的音频逐块解码到卡上新 WAV，关网后才播放。服务端拒绝时串口打印数值状态码。最近一次对话流水线失败另记 `TMP/LASTERR.TXT`（时间、阶段、错误名），深睡后也能查看，不记录语音、转录、回答、口令或密钥。不要把笼统的失败提示当成某个服务鉴权或内存不足的证据。

**可借鉴、不照搬：** Minibox `voice_chat.c` 的阶段交接、`audio_io.c` 在采集端产出共享 PCM、`wifi_time.c` 的 SNTP 等待/去初始化值得复用。它的 `chime_player.c` 在线生成报时，`wifi_provision.c` 是 SoftAP/HTTP，硬件有 PCF8563 且 S3 有 PSRAM；本板分别改为离线 TF 素材、Web Bluetooth、C3 片内 RTC、按块卡流，不照搬常在线刷新或双 I²S/双核假设。
