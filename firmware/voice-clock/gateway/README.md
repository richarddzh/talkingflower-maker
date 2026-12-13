# 长按对话网关

只有本轮长按松开且录音成功，设备才向自有 HTTPS 网关提交该 WAV。网关不落盘、不记录请求头、录音、文本或音频；它必须把 PCM 发给识别服务，把最终转录发给 Agent，把回答发给合成服务。部署前核对用户授权和供应商的数据政策。网关不是素材下载站或通用代理。

**音色固定为 `S_yOMisdm22`，TTS 资源固定为 `seed-icl-2.0`；部署账号须有该音色的使用权。** 无权限就失败，不回退、不重试、不使用其他音色/旧回复。

## 部署

在自己的服务器安装受支持的 Node.js 22.12+，在本目录运行 `npm ci --omit=dev --ignore-scripts`。只有 `ws` 一个锁版本的运行依赖，不需要 ESP-IDF Python。通过服务管理器的密钥配置注入变量，**不要把值放在源码、命令参数、浏览器、卡或访问日志中**：

| 变量 | 值 |
|---|---|
| `FLOWER_ASR_API_KEY` | 有权使用 `volc.seedasr.sauc.duration` 的语音 API Key |
| `FLOWER_AGENT_API_KEY`、`FLOWER_AGENT_BOT_ID` | 联网问答 Agent 的 Bearer 凭据及本产品的 bot ID。建议在控制台将回答配置为简短、自然的口语。 |
| `FLOWER_TTS_API_KEY` | 有权使用上述指定音色/资源的语音凭据，与制卡工具分开授权 |
| `FLOWER_TLS_CERT_FILE`、`FLOWER_TLS_KEY_FILE` | 网关完整 PEM 证书链与对应私钥的受限文件路径；证书 SAN 匹配设备中的域名，并由设备信任的 CA 签发。 |
| `FLOWER_DEVICE_HASHES_FILE` | 受限文本文件，每行一台获准设备的令牌 SHA-256（64 位小写十六进制）；空文件禁止全部设备。 |
| `FLOWER_BIND`、`FLOWER_PORT` | 默认 `127.0.0.1:8443`；直接供设备访问时，绑定明确的服务网卡并开放相应端口。 |

`npm start` 启动 TLS 服务。不要启用 `NODE_DEBUG`、TLS 密钥日志或代理请求体/鉴权头日志。若额外使用反代，关闭请求/响应落盘、缓存、自动上游重试和身份头日志；保留 `Content-Length`、`Authorization` 和 `audio/wav`，并允许等待本轮回复。为本服务设置供应商账单/配额上限；本进程的并发限制不代替账号预算。

## 设备注册、轮换与撤销

在受控工装为**每台**设备使用 CSPRNG 生成 32 字节随机数，编码为不带 `=` 的 base64url，得 43 字符令牌。对**这 43 个 ASCII 字符本身**做 SHA-256 后只将摘要加入服务端名册。例如在工装进程内用 Node `randomBytes(32).toString('base64url')` 和 `createHash('sha256').update(token, 'ascii').digest('hex')`，不打印令牌。

将以下两项加入这台设备的**现有工厂 NVS 配置**，由工装在出厂/维修时安全注入，不经 Wi-Fi 配网页：

| NVS 分区 / 命名空间 | NVS 字符串键 | 内容 |
|---|---|---|
| 默认 `nvs` / `flower_dialog` | `origin` | `https://<自有域名>[:端口]`，不含尾斜杠、路径、查询或用户信息 |
| 同上 | `token` | 该设备独有的 43 字符令牌 |

使用 IDF NVS Partition Generator 时，在**同一份每机工装输入**内加入 `flower_dialog,namespace,,`、`origin,data,string,<origin>`、`token,data,string,<token>`；保留配网/TF 加密所用的原命名空间。不要用只含对话字段的分区覆盖生产 NVS，不把明文 CSV、NVS 镜像或设备令牌混进共享固件发布。量产采用受保护的 NVS/Flash 与受控工装；本实现不改 eFuse。轮换时换发新随机令牌并删除旧摘要；撤销时只删除该设备摘要。**变更后重启所有网关实例才生效。** NVS 未设置时设备直接失败，不上传。

固件组件包含 `clock_dialog.c`，依赖 `esp_http_client`、`mbedtls`、`nvs_flash`、`esp_timer`、`esp_hw_support`；启用 `CONFIG_ESP_HTTP_CLIENT_ENABLE_HTTPS`、`CONFIG_MBEDTLS_CERTIFICATE_BUNDLE`、`CONFIG_MBEDTLS_HAVE_TIME` 和 **`CONFIG_MBEDTLS_HAVE_TIME_DATE=y`**。使用正确 RTC 时间，量产将日志上限设为 INFO 或更低。设备在已连接 STA、卡已挂载时调用 `clock_dialog(input, reply, sizeof(reply))`，`reply` 至少 21 字节，必须与输入分开。只接受录音器生成的 `/tf/TMP/INxxxxxx.WAV`。成功才返回已同步的新文件；调用者关网后播放并清理本轮两个文件，错误不播放部分文件。

## 线上契约与离线检查

`POST /v1/dialog`，`Authorization: Bearer <每机令牌>`、`Content-Type: audio/wav`、已知 `Content-Length`。最多 10 秒标准 44 字节头、16 kHz/PCM16/单声道 WAV；禁止重定向或自动重发。每设备一次一轮、两次受理至少间隔 5 秒；单实例最多并行 4 轮。

1. WSS `openspeech.bytedance.com/api/v3/sauc/bigmodel_nostream`：发送格式消息，再分包发送 PCM，最后一包只标记一次。只用最终结果；空转录即结束。
2. HTTPS `open.feedcoopapi.com/agent_api/agent/chat/completion`：`stream:false`，本轮一条用户消息，不带历史；只取正常结束的 assistant 正文，最多送 100 个字符给 TTS。
3. HTTPS `openspeech.bytedance.com/api/v3/tts/unidirectional`：请求指定音色、16 kHz PCM；按 JSON 消息（不依赖 HTTP 分块/换行）解析，必须收到 `20000000` 结束状态，验证 Base64 与 PCM 长度。完成后一次返回 HTTP 200、已知长度的标准 WAV，最长 30 秒。任一上游失败都不返回音频。

网关整轮预算 75 秒，ASR/Agent/TTS 最多 23/27/24 秒，设备端限制读写长度和等待时间；处理中的设备断开会取消后续阶段，但无法撤销已提交的计费请求。401 表示设备凭据无效，422 表示无最终文本，429 表示限流，504 表示超时，502 表示上游失败（包括供应商授权或音色权限问题）。没有自动兜底生成。

`npm test` 使用内存录音和替代传输验证三段串联、终帧、PCM 封装、错误和撤销；不访问供应商，不需要真密钥，不等于实板/线上验收。实测须另获授权。
