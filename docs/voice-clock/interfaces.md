# 语音闹钟：卡上数据、配网与语音服务

本文是[产品固件](../../firmware/voice-clock/README.md)的接口约定。**不设项目自有网关、后台 API 或聊天页面。** 设备首次联网直接通过 SNTP 对时；长按松开后，ESP32-C3 自己依次建立 ASR WSS、Agent HTTPS、TTS HTTPS 连接。配置网页仅由设备本机提供。日常报时不需要手机、电脑、无线或服务端在线。

## TF 卡：离线播放优先

沿用已在本板验证的 FAT16/32、独占建文件和 **WAV / 单声道 / 16 kHz / 有符号 PCM16 小端**。以下短文件名兼容 8.3。挂载失败不自动格式化；产品临时文件与用户已有 `RCxxxxxx.WAV` 隔离。

| 路径示例（卡根） | 数据与使用者 |
|---|---|
| `/music/SONG01.WAV` | 用户歌曲，独立于语音包。仅此目录放宽到 PCM16 单/双声道 8～48 kHz，双声道混为单声道。固件按 FAT 短名读取，不递归。 |
| `/CFG/NETA.BIN`、`NETB.BIN` | 两槽配置：版本、代数、设备绑定和加密封装；载荷为多组 SSID、安全类型、口令和整点作息，兼读旧单组。验证标签和字段长度后选择代数最高的有效槽；无明文 JSON 口令。 |
| `/VOICE/HASHES.SUM` | 生成器为每个 WAV 输出 SHA-256 和完整卡路径。彩蛋 F 文件先分配有界 RAM、读全并验证摘要，成功后整段播完；缺索引、损坏、文件太大或内存不足都只播真实时刻。 |
| `/VOICE/INDEX.JSN` | 素材包版本、采样格式、资源 ID→相对路径、样本数和 SHA-256。制卡时做完整校验；开机轻量校验索引，播放时检查 RIFF、长度、采样率与通道。不为每次唤醒扫描整卡。 |
| `/VOICE/OPEN/O01.WAV` … `O11.WAV`、`/VOICE/HOUR/H01.WAV` … `H12.WAV`、`/VOICE/TAIL/T0701.WAV` … `T2305.WAV` | 整点可省开头，不省真钟点；无对应尾句时只报小时。H 取十二小时制，文件内已重复两次；尾句按真实 24 小时选，编号以清单为准，不假定连续。 |
| `/VOICE/FIX/F10.WAV` … `F16.WAV` | 仅对应真实 10～16 点的整点；单个不可拆段替换 H，不另叠 H。先快一小时（十二进位），紧接改口并说两次真钟点；不进半点、按键或系统池。 |
| `/VOICE/SYS/PM.WAV`、`EVE.WAV`、`/VOICE/TIME/H01.WAV`…`H12.WAV`、`M00.WAV`…`M59.WAV` | 单击报到分。上午不加前缀，12 时用“中午”，13～17 时用“下午”，18～23 时用“晚上”；接 12 小时钟面小时和分钟。H 只说一次。旧包的 INTRO、H00、H13～H23、S00～S59 不再用于报时；升级时同步新版系统提示。 |
| `/VOICE/CHAT/TW01.WAV`、`JK01.WAV`、`QT01.WAV`、`SC01.WAV`、`CM01.WAV`、`SN01.WAV` 等 | 绕口令、笑话、名言、常识、安抚、点心。半点不报时，单击轮到闲聊时也从此池取一条；共用防连抽记录。池空只跳过闲聊。 |
| `/VOICE/SYS/*.WAV`、`/TMP/*.WAV` | 前者用于无时间、配网、离线或云端失败等短提示；后者是独占创建的本轮语音。仅在录音提交后停采、补 WAV 头、同步并关闭。成功或已知安全的失败路径清理**本次**临时文件；异常断电不按通配符删卡。卡都不可读时用固件内短提示，不再从坏卡请求音频。 |

**制卡流程：** [UTF-8 清单](../../assets/voice-clock/recordings.csv)一行一个 WAV；制卡索引保留 `event` 与 `eligible` 供固件先筛选再随机。按[台本](recording-script.md)录音，或在授权后仅将 `spoken` 送 TTS。核对 17 个整点的真钟点与尾句、七条原子纠错，以及分钟报时的时段前缀、12 个小时、60 个分钟词和闲聊池。保留原素材，只重做变更项。预置和实录走同一播放器，采集增益只用于麦克风。

**新版语音包**：连同[扩展清单](../../assets/voice-clock/chat-extra.csv)、系统提示、摘要和索引一起刷新。不要把旧版配网语音与热点固件混用。写卡保留 CFG 和用户录音。

## 本机热点配置 Wi-Fi

在菜单确认后连接开放热点 `Flower`，保持连接，即使系统提示无互联网。浏览器访问 `http://192.168.4.1/`，填 1～5 组 2.4 GHz 网络和两个不同的整点。仅在可信环境设置：开放热点和 HTTP 不提供传输加密。网页不回显已存密码，不传给 GitHub Pages。保存成功并不等于连网成功；关热点后逐组尝试，再由设备校时。长按取消，或按住 SW1 上电进入菜单重设。手动模式本次不再开无线。

<a id="radio"></a>
## 电台接口与 Minibox 参考

参考本机 `D:\github\minibox` 版本 `f2a5e5e` 的 `esp32_idf_s3n16r8/`，以下记录本次采用及舍弃的做法，不依赖该工程参与构建：

- `README.md`、`main/radio_stream.c`：先有可信时间和 STA，使用证书包校验 HTTPS，GET `https://lhttp.qtfm.cn/live/{id}/64k.mp3`，`Accept: audio/mpeg`、`Icy-MetaData: 0`，检查 200/206，不把 ICY 元数据送解码器。动感 101 的 274 路电脑端已收到 HTTP 200 `audio/mpeg`，不等于 C3 实播。保留欠压保护、功放增益高阻和半幅数字输出，录放互斥。
- `main/radio_stations.c`：沿用前六台的顺序与流 ID：0 动感101（274，默认）、1 Love Radio（273）、2 经典947（267）、3 交通广播（266）、4 新闻广播（270）、5 中国之声（15318317）。设备热点页下拉选择，`/settings` GET/POST 在网络列表末尾追加一字节索引；旧提交不带此字节时保留原值。拒绝越界，不接收任意 URL。新写 `TFN3` 在 TFN2 明文尾加一字节，信封 540 字节；旧 TFN1/TFN2 读为台 0，保留原双槽、认证和写后验证，未提交不迁移。
- `main/radio_player.c`、`main/idf_component.yml`：参考 Espressif `esp_audio_codec` 2.6.2 的 MP3 流式解码、按 consumed 推进、检查 PCM16 单/双声道、按实际采样率驱动 MAX98357A。原 S3 使用 24 KiB 任务栈、2 KiB 输入、8 KiB 输出、16 KiB 预填、频谱与屏幕。C3 不依赖 PSRAM、第二核、频谱或屏幕；ASR 释放后才启动直播，单帧最多 1152×2 个 PCM16 样本，按小块送 I²S。直播不与 WAV 预读同时分配；取消先静音再等网络任务释放资源。失败只提示一次。持续 Wi-Fi 与功放并用的供电、内存和实时性须实板确认。

### 直播连接和读流时限

参考 [ai_passport](https://github.com/richarddzh/zharduino/tree/03399ad/ai_passport) 的 C3 配置与 `main/radio_service.c`：系统证书包、16 KiB TLS 接收、4 KiB 发送、关闭 STA 省电、`esp_http_client` keep-alive、2 KiB 读取、4608 字节单帧 PCM。设置 1.5 秒读超时，容忍连续五次 EAGAIN，拒绝 ICY 插入。实板 4 秒建连两轮均未收到正文，恢复 12 秒建连预算；首帧轮询总预算 25 秒，播放后 12 秒无 PCM 退出。阻塞调用清理不计入轮询预算。按键取消优先，不切换台号、不降级明文。

另查 [C3 + MAX98357A](https://github.com/wprudencio/esp32c3-radio-max98357a/blob/main/main.c) 的 MP3 输入累积方案：未消费的尾部保留到下一块，最多 4 KiB，不套用其 64 KiB PCM 环；[Shoopity C3](https://github.com/Shoopity/ESP32-C3_Internet_Radio/blob/main/src/main.cpp) 使用 ESP8266Audio、16 KiB 缓冲和重连，本项目不引入 Arduino。下述非阻塞路径是已撤下的台架尝试，不是正式配置。

实板收到 1442 字节后长时间无后续数据，按 ai_passport 双向关闭 A-MPDU 后另一次只收到 4096 字节，未证明改善，不改变全局 STA 设置。按 64 kbps 使用 24 KiB 压缩环、16 KiB 首播预填（约 2 秒），恢复时 6 KiB。预填前从首个正文块起 6 秒仍未攒够则放弃该连接，在预算内清空队列、等 3 秒再试同台另一域名。预填后不拼接连接。TF 只能缓解有余量的突发流量，当前不增加持续写卡和读写争用。

首选蜻蜓公开播放器的 `lhttp-hw.qtfm.cn`，备用为 Minibox 的 `lhttp.qtfm.cn`，台号、路径和证书验证不变，不固定 IP。两域名本机解析到同一节点，不能当作独立线路。验收须通过语音指令启动、持续解码和现场听音、按键停止且不报错；正式版不得开机自动播放或限制总帧数。

### 历史实验（不作为现行配置）

Minibox `app_main.c` → `radio_player.c` 使用 `esp_audio_simple_dec_process` 软件解码，PSRAM 存输入输出，16 KiB 预填是解码后的 PCM；`wifi_time.c` 关闭 STA 省电。`hardware_test_main.c` → `radio_stream.c` 才是循环重试的台架入口。S3 的性能数据不能当成 C3 的解码预算；本机用 Minibox 请求头从原地址取得 96,256 字节，FFmpeg 解出 12.02 秒非静音 PCM。C3 另用仓库中的台架 MP3 隔离验证解码，不把样本当作收到直播。

14:37:52，`94bbf7a` 实板证书通过后仍在阻塞建连中超时（12,905 ms，0 帧）。现行方案复用 ASR 的异步 IPv4 解析与非阻塞 ESP-TLS，保留 SNI、主机名和证书校验。每次建连最多 10 秒，首帧总预算 25 秒不延长。HTTP 200/206 的正文由 `http_parser` 去分块，聚合为 1 KiB 入队；WANT_READ/WRITE 让出 CPU。直播时关闭 STA 省电，8 KiB 队列预填 6 块，耗尽后重新预填。播放后 12 秒无新 PCM 退出。台架可临时在校时后直接拉流以隔离 ASR，正式版不得自动播放。

以下为旧版排障记录，不再作为当前时限：

12:03:02 第二轮实板已进入 HTTP 正文读取，返回 `-0x7007`（`ESP_ERR_HTTP_EAGAIN`），不是 EOF。以下修订取代前版的读超时：保留 HTTPS 12 秒建连，响应头等待最多 8 秒；进入直播后按 1 秒轮询，暂时无数据继续读同一连接，不重发 GET、不清空队列。直播期间关闭 STA 调制解调器省电，退出仍停网。8 KiB 队列先预填 6 块；队列耗尽先缓冲再恢复，不反复启停功放。启动到首帧上限 25 秒，播放后连续 12 秒没有新 PCM 或收到真正 EOF、协议错误才退出报错。串口分别记录首包、预填、解码帧、暂缺数据和退出累计字节数，按键取消优先，不播失败提示。

实板 11:52:18 在证书校验后报 `ESP_ERR_HTTP_CONNECT`，未收到 HTTP 状态；不能据此判定解码失败。建连预算由 4 秒放宽到 12 秒，仅用于建立 HTTPS，不降低主机名和证书校验。成功后切回 4 秒读超时；从启动到首帧总预算 20 秒，正常播放连续 5 秒无 PCM 则结束。用户按键先停功放，网络任务结束后再释放资源；不因取消继续请求响应头或提示失败。验收区分 HTTPS 耗时、HTTP 状态、首帧 PCM 和现场听感，不以电脑能收流替代设备播放。

## 长按语音：只为本轮联网

**Agent 大响应：** 天气、算术实板均已收到最终转录，随后 `Agent: ESP_ERR_INVALID_SIZE`。电脑天气样本 HTTP 200、18,185 字节，回答仅 104 字节，另带 `references`、`search_results`；算术样本仅 366 字节，不能假定两次实板长度相同。原 16 KiB 上限改为 TF 暂存最多 256 KiB，关闭 TLS 后分块读回，跳过顶层检索资料数组，仅将精简后的 JSON（最多 16 KiB）交给原业务校验。保留状态、错误、回答角色与结束原因检查，禁止截断后假装成功。串口区分 HTTP 长度、卡上字节和解析结果，不记录内容。上机验收两类问题均能进入 TTS。

实板第二轮：证书验证通过，随后 `ASR receive: ESP_ERR_INVALID_RESPONSE`。电脑用系统合成短句跑通同配置 ASR → Agent → TTS，收到 `11 93 10 00`、序号 **+36** 的最终结果。[服务协议](https://docs.volcengine.com/docs/6561/1354869)也有 `0011`、序号 +3 的例子。以 flags 位 1 判断末帧、位 0 判断是否带四字节序号，不用序号正负判定结束；仍需已发完音频且长度和载荷合法。接收失败区分连接关闭、WebSocket 帧、识别协议头、压缩、JSON 和文本字段；只记数值或固定标签，不打印原始载荷。

**ASR 排障验收：** 实板已观察到取到 IP 后 `ASR: ESP_FAIL`，不能据此判定密钥、堆或 Agent 故障。串口及 `TMP/LASTERR.TXT` 的 `stage` 要区分 DNS、TLS 建连、WebSocket 升级、元数据、TF 读音频、发送音频和接收结果；连接失败另在串口记录可用的 TLS 数值错误。不得记录请求头、密钥、音频或对话文本，不增加 API 调用，不改动本地播报和证书验证。下一轮以实板日志确认具体阶段。

**播放音量：** 整机统一数字播放幅度较首版提高约 3 dB，保留峰值余量。报时、菜单、回答以及 Flash 缺卡提示同用一个输出刻度；不改麦克风采集增益、不重做 WAV，不改功放硬件增益脚。实际声压和主观响度待现场试听。

**主路径：** 真麦克风 → [共享采集补偿](../../firmware/bringup/main/mic_pcm.h) → 临时 WAV → 释放后连接 STA → ASR 最终文本 → Agent 文本 → TTS PCM → 功放。禁止麦克风直接回送扬声器；首版默认每轮无历史，可继续长按发起下一轮。关掉 Wi-Fi 不是“停止请求”而已：完成/出错都要关闭 TLS/WS、释放缓冲、停 STA、清理本轮文件，再回调度器。

协议参考固定版本 [Minibox `f2a5e5e`](https://github.com/richarddzh/minibox/tree/f2a5e5e10b0da817c925b4c6f042dd9d1a24251d/esp32_idf_s3n16r8/main)，本机同路径在 `D:\github\minibox\esp32_idf_s3n16r8\main`。下列资源名是**参考工程配置**，不是对当前账号权限、可用音色、价格或服务版本的承诺。

| 阶段 | 参考契约与移植选择 |
|---|---|
| ASR · `doubao_asr_client.c` | WSS `wss://openspeech.bytedance.com/api/v3/sauc/bigmodel_nostream`，参考资源 `volc.seedasr.sauc.duration`。用语音服务鉴权及每轮 request ID；先发格式元数据（PCM raw、16 kHz、16 bit、1 声道、zh-CN），再按协议分块发送 WAV 的 PCM 部分，恰好一个结束标记，只采纳本轮最终识别文本。转录为空就不调 Agent/TTS。 |
| Agent · `doubao_agent_client.c` | `POST https://open.feedcoopapi.com/agent_api/agent/chat/completion`，Bearer 鉴权，`bot_id`、`stream:false`、`messages` 中放用户文本；检查 HTTP 及业务状态后取 `message.content`。这是 Minibox 实际对接的 Agent 服务，**不是**假定任意方舟聊天 endpoint 均兼容。限定文本/回复长度，不让模型直接操纵闹钟配置或文件。 |
| TTS · `doubao_tts_player.c` | `POST https://openspeech.bytedance.com/api/v3/tts/unidirectional`，资源 `seed-icl-2.0`、音色 `S_yOMisdm22`；`X-Api-Key`、`X-Api-Resource-Id`、`X-Api-Connect-Id`，文本、PCM、16 kHz。按消息边界和完成状态解码，不把 HTTP 分块边界当音频边界。与离线制卡使用同一固定音色；无权限即报错。C3 把完整的回答写入本轮新 WAV，成功后关网再从卡播，避免 Wi-Fi 与功放峰值叠加。 |

三段依次运行，一次最多一个 TLS 会话；释放前一段内存再启下一段。每轮录音 ≤30 s，STA 每组最多等待 20 s 获取地址，连接后 ASR/Agent/TTS 共用 150 s 截止时间。ASR 按 200 ms 音频分包，发包间隔目标 100 ms，要求 `result_type: full`，长句只取最终全量文本，不重复拼接中间结果。转录限 2048 字节；回答超过 300 字时优先按句末截取。一次 TTS 分块落卡，PCM 上限 3,840,000 字节。校验证书链和主机名；不能因时间不可信就关闭 TLS 校验。已发出的有计费副作用请求不盲目自动重发；失败播本地提示，不重放上轮结果。

**只有在线对话才要 API 凭据。** 仿照 Minibox 从私有文件读参数，在自己这张卡根目录的 `CFG` 下放一个 `CLOUD.INI`，格式见[不含密钥的示例](../../assets/voice-clock/cloud.example.ini)。填四项 `asr_key`、`agent_key`、`bot_id`、`tts_key`；按服务实际授权分别填写，不自动借用 TTS key 做识别。固件只在对话时读取，不把值写进通用镜像、网页或日志。该文件是明文：只放自己的卡，不发给别人、不提交 Git；没填也能离线报时、播闲聊和配网。设备与制卡均固定 `seed-icl-2.0` / `S_yOMisdm22`，鉴权失败不换音色。SNTP 直接访问 `ntp.aliyun.com`，不使用任何语音凭据。

**直连验收：** 在有可信时间且已配置服务凭据的设备上，只有有效长按的本轮 PCM 能发往 ASR；只将 ASR 最终文本发往 Agent，只将 Agent 回答发往 TTS。三个连接串行关闭，一次松键最多一轮、没有自动付费重试；只播放成功封头、关闭的新 WAV，并在关网后从卡读取。缺凭据、超时、空转录、限流、非法或截断响应时不播放旧回复。构建检查和已生成的桌面 TTS 音频不代替设备直连的实板验收。

**C3 内存与排障：** 输入 WAV 在 TF 上封头并关闭，ASR 按块读；识别文本写入 TF 再读给 Agent，回答文本同样经 TF 交给 TTS；阶段切换释放上一段缓冲，正常结束或失败清理本轮临时文件，断电可能留有私密内容。Agent 原始回复体先逐块暂存在本轮 TF 临时文件，关闭该段 TLS 后才解析文本，不让完整回复 JSON 和 TLS 同占峰值内存。TTS 的音频逐块解码到卡上新 WAV，关网后才播放。服务端拒绝时串口打印数值状态码。最近一次对话流水线失败另记 `TMP/LASTERR.TXT`（时间、阶段、错误名），深睡后也能查看，不记录语音、转录、回答、口令或密钥。不要把笼统的失败提示当成某个服务鉴权或内存不足的证据。

**可借鉴、不照搬：** Minibox `voice_chat.c` 的阶段交接、`audio_io.c` 在采集端产出共享 PCM、`wifi_time.c` 的 SNTP 等待/去初始化值得复用。它的 `chime_player.c` 在线生成报时，`wifi_provision.c` 是 SoftAP/HTTP，硬件有 PCF8563 且 S3 有 PSRAM；本板分别改为离线 TF 素材、本机热点、C3 片内 RTC、按块卡流，不照搬常在线刷新或双 I²S/双核假设。
