# 语音闹钟：卡上数据、配网与语音服务

本文是[产品固件设计](README.md)的接口约定，不是已发布的 API 或卡镜像。本阶段不生成收费语音、不上传录音，不把账号或密钥写入仓库。

## TF 卡：离线播放优先

沿用已在本板验证的 FAT16/32、独占建文件和 **WAV / 单声道 / 16 kHz / 有符号 PCM16 小端**。以下短文件名兼容 8.3。挂载失败不自动格式化；产品临时文件与用户已有 `RCxxxxxx.WAV` 隔离。

| 路径示例（卡根） | 数据与使用者 |
|---|---|
| `/CFG/NETA.BIN`、`NETB.BIN` | 两槽配置：版本、代数、设备绑定和加密封装；载荷为 SSID 的字节序列、安全类型、口令及首版固定时区设置。验证标签和字段长度后选择代数最高的有效槽；无明文 JSON 口令。 |
| `/VOICE/INDEX.JSN` | 素材包版本、采样格式、资源 ID→相对路径、样本数和 SHA-256。制卡时做完整校验；开机轻量校验索引，播放时检查 RIFF、长度、采样率与通道。不为每次唤醒扫描整卡。 |
| `/VOICE/HOUR/H07.WAV` … `H23.WAV` | 17 段整点整句，07 和 23 的问候合并在对应文件里，离线一次播放。 |
| `/VOICE/TIME/INTRO.WAV`、`H00.WAV`…`H23.WAV`、`M00.WAV`…`M59.WAV`、`S00.WAV`…`S59.WAV` | 单击的精确时间词组：前缀、带“点”的小时、带“分”的分钟、带“秒”的秒数，覆盖夜间和零值，无需录 86,400 条整句。以同一音色和语速拼接，索引可选固定整点措辞（如“零点整”）。 |
| `/VOICE/CHAT/C0001.WAV` … | 原创、预先审核的短闲聊。半点和单击共用索引；打乱轮播，保存少量 RTC 状态，避免每次深睡重启都选同一条。池空只跳过闲聊，整点/单击报时仍能播。 |
| `/VOICE/SYS/*.WAV`、`/TMP/*.WAV` | 前者用于无时间、配网、离线或云端失败等短提示；后者是独占创建的本轮语音。仅在录音提交后停采、补 WAV 头、同步并关闭。成功或已知安全的失败路径清理**本次**临时文件；异常断电不按通配符删卡。卡都不可读时用固件内短提示，不再从坏卡请求音频。 |

**预生成流程**由制卡电脑执行，不由闹钟唤醒执行：维护可审核的中文文本清单 → 用豆包 TTS 合成 → 将返回的 PCM 封装成标准 WAV → 统一音量、裁去明显头尾空白并试听连续词组 → 生成索引并核对 17 个整点、24/60/60 个时间词组和闲聊池 → 在备用目录/备用卡上验证后启用。将文本、音色、语速和格式作为缓存键；只重合成变更项。主机可用现有工具，不用 ESP-IDF 原生 Python 安装转换依赖。预置语音包和板上录音走相同**播放器**，但采集增益仅用于真实麦克风输入，不再给预生成音频或已补偿的 WAV 乘 16。

**资源边界：** 10 秒录音约 320,000 字节 PCM 加 44 字节标准头。只在 RAM 中保留小块（例如每块 3,200 字节对应 100 ms）和有限前置缓冲；较长录音直接写卡，ASR 从卡读 `data` 块，不把整个 WAV 或全段 Base64 装入内存。预置播放只读。运行态配置替换时写非活动槽、同步关闭、重新读验，再启用；FAT 不能保证突然断电永不损坏，两槽都失效必须明示重新配网。

## Web Bluetooth 配置 Wi-Fi

1. 浏览器访问受信任的 **HTTPS 页面**（开发可用 localhost），用户手势触发 `navigator.bluetooth.requestDevice()`，按本机服务 UUID 过滤，检查设备标识再连接。不是让设备开网页热点；首版验收用支持 Web Bluetooth 的 Chrome/Edge 桌面或 Android，明确提示不支持的浏览器，不假设 iOS Safari 可用。
2. 设备只在配网窗口启动 NimBLE GATT；采用 IDF `protocomm_ble` 的 **Security 2（SRP6a + AES-GCM）** 会话，不自行设计密码学。设备用每台唯一的配网身份、盐/验证器，用户用本地交付的配网码或二维码证明持有设备；不是公开固定密码。网页端须实现/验证兼容该版 protobuf、会话握手及加密写入；`requestDevice` 成功不代表凭据已受保护。
3. 端点语义：`proto-ver` 协商版本，`prov-session` 建立认证会话，受保护的 `flower-net` 提交 `{txid, ssid, security, password}` 或查询状态。允许按协商 MTU 分片，每帧带事务 ID、长度和偏移，校验完整后才试连；上限 512 字节、一次一笔、超时丢弃。SSID 最多 32 字节而非 32 个汉字；首版支持受支持的 2.4 GHz 个人网络/显式开放网络，不支持认证门户与企业证书 Wi-Fi。响应只返回事务状态和错误类别，不回显口令。
4. `RECEIVED` → `TESTING_STA` → `IP_OK` → `SAVED`，校时另报 `TIME_OK` 或 `NTP_TIMEOUT`。STA 拿到 IP 后才将配置写卡；密码错、拔卡、文件写失败不能覆盖上次可用配置。网页超时/断链后用 `txid` 查结果，不重复写入。配网时两种无线仅在试连与回执阶段短暂重叠；最终状态送达或等待超时就停 BLE，校时结束即停 STA。
5. 网络配置以 **TF 为唯一业务凭据源**。STA 在 `esp_wifi_set_config()` 前设 `WIFI_STORAGE_RAM`；IDF 5.3.1 默认 `wifi_prov_mgr` 的部分路径会切到 `WIFI_STORAGE_FLASH`，不能直接套用它的“已配网”判据。用 protocomm 安全传输加自定义试连/存卡逻辑。文件用每设备密钥、唯一随机 nonce 和 AEAD 标签保护，密钥放设备受保护存储，不跟卡走。量产前设计密钥注入与保护（如加密 NVS/Flash），不在首件测试中擅自烧 eFuse。设备丢卡/换设备需要重新配网。网页不向第三方发送 SSID/口令、不放分析脚本或持久化口令；生产日志不记明文。

## 长按语音：只为本轮联网

**主路径：** 真麦克风 → [共享采集补偿](../bringup/main/mic_pcm.h) → 临时 WAV → 释放后连接 STA → ASR 最终文本 → Agent 文本 → TTS PCM → 功放。禁止麦克风直接回送扬声器；首版默认每轮无历史，可继续长按发起下一轮。关掉 Wi-Fi 不是“停止请求”而已：完成/出错都要关闭 TLS/WS、释放缓冲、停 STA、清理本轮文件，再回调度器。

协议参考固定版本 [Minibox `f2a5e5e`](https://github.com/richarddzh/minibox/tree/f2a5e5e10b0da817c925b4c6f042dd9d1a24251d/esp32_idf_s3n16r8/main)，本机同路径在 `D:\github\minibox\esp32_idf_s3n16r8\main`。下列资源名是**参考工程配置**，不是对当前账号权限、可用音色、价格或服务版本的承诺。

| 阶段 | 参考契约与移植选择 |
|---|---|
| ASR · `doubao_asr_client.c` | WSS `wss://openspeech.bytedance.com/api/v3/sauc/bigmodel_nostream`，参考资源 `volc.seedasr.sauc.duration`。用语音服务鉴权及每轮 request ID；先发格式元数据（PCM raw、16 kHz、16 bit、1 声道、zh-CN），再按协议分块发送 WAV 的 PCM 部分，恰好一个结束标记，只采纳本轮最终识别文本。转录为空就不调 Agent/TTS。 |
| Agent · `doubao_agent_client.c` | `POST https://open.feedcoopapi.com/agent_api/agent/chat/completion`，Bearer 鉴权，`bot_id`、`stream:false`、`messages` 中放用户文本；检查 HTTP 及业务状态后取 `message.content`。这是 Minibox 实际对接的 Agent 服务，**不是**假定任意方舟聊天 endpoint 均兼容。限定文本/回复长度，不让模型直接操纵闹钟配置或文件。 |
| TTS · `doubao_tts_player.c` | `POST https://openspeech.bytedance.com/api/v3/tts/unidirectional`，参考资源 `seed-icl-2.0`；`X-Api-Key`、`X-Api-Resource-Id`、连接 ID，指定授权音色、文本、PCM、16 kHz。按 API 的消息边界和完成状态逐块解析、解码音频，不把 HTTP 分块边界当音频边界；和离线制卡共享音色/格式参数。C3 首版可先写短临时 WAV、成功后关网再从卡播，降低 Wi-Fi 与功放峰值叠加，代价是多一次写卡和等待。 |

三段依次运行，一次最多一个 TLS 会话；释放前一段内存再启下一段。建议每轮录音 ≤10 s、总联网预算 90 s，STA/ASR/Agent/TTS 分段各有超时并服从总截止时间；过长回答在送 TTS 前限长。校验证书链和主机名；不能因时间不可信就关闭 TLS 校验。区分 STA 不通、时间无效、401/403、配额/429、服务超时、卡写满和播放失败。已发出的有计费副作用请求不盲目自动重发；失败播本地提示，不重放上轮结果。

**密钥边界：** 建议产品经自有 HTTPS 网关调用上述三项服务，三个供应商凭据留服务端，设备只持可吊销的设备凭据；制卡端使用独立、限权的 TTS 凭据。单台开发板直连验证时，使用该板专用的限权测试凭据，分开注入，不放源码、网页、日志或可拔出的 TF 明文。未授权不跑真实 API；不把 Minibox 的账号、token、bot ID 或私有音色搬过来。

**可借鉴、不照搬：** Minibox `voice_chat.c` 的阶段交接、`audio_io.c` 在采集端产出共享 PCM、`wifi_time.c` 的 SNTP 等待/去初始化值得复用。它的 `chime_player.c` 在线生成报时，`wifi_provision.c` 是 SoftAP/HTTP，硬件有 PCF8563 且 S3 有 PSRAM；本板分别改为离线 TF 素材、Web Bluetooth、C3 片内 RTC、按块卡流，不照搬常在线刷新或双 I²S/双核假设。
