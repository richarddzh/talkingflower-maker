# 花花安全配网（ESP32-C3 / IDF 5.3.1）

只在冷启动无法从 TF 连上 Wi-Fi，或调度器明确重开配网时启动 BLE。没有通用出厂密码；**未注入本机参数的通用固件不会广播或接受凭据**。不启用 SoftAP，不用 `wifi_prov_mgr` 的 Flash 凭据逻辑。网页只连接用户选择的 BLE 设备，不向 HTTP 服务发送凭据。

## 逐台准备，不操作实板

在私有、访问受限的工作站操作。每台板生成一次，不能跨板复用镜像/标签。从仓库根执行（Node 自带模块，不安装包）：

```powershell
node firmware\voice-clock\provision\check-identity.mjs
node firmware\voice-clock\provision\make-device.mjs unit-001
```

输出在被 Git 忽略的 `scripts\local\unit-001\`，不得是已存在的文件夹。`setup-label.txt` 是交付给机主的身份和随机 160 位配网码；`device.csv` 只有逐机随机 256 位 TF 密钥、16 字节盐、384 字节 SRP verifier 和公开身份，没有配网明码或 Wi-Fi 密码。`nvs` 分区的命名空间是 `flower`，字段分别为 blob `tfkey`、`salt`、`verifier` 和 string `identity`。**身份固定为 `Flower-` 加 16 位大写十六进制，共 23 ASCII 字节，NVS 长度含 NUL 为 24；BLE 的 30 字节名称缓冲区可容纳。** 逐台登记、核对标签，重复身份不得交付。不要把标签、CSV 或分区镜像提交、截图、上传、经网页提供或输出到生产日志。Windows 上还应限制该目录 ACL；Git 忽略不是访问控制。

下例只**生成**开发板用的 NVS 镜像，不写设备。在项目 IDF 环境、仓库根运行：

```powershell
python -m esp_idf_nvs_partition_gen generate scripts\local\unit-001\device.csv scripts\local\unit-001\device.bin 0x6000
```

大小以实际 `partitions.csv` 的 `nvs` 为准。此命令生成**未加密**的镜像：适用于已知风险的开发台，不是量产密钥保护方案。现有 `nvs` 还可能含 `flower_dialog` 等其他命名空间；制造时应在受控制程中合并同机各命名空间、只保留一个 CSV 标题，再生成同一镜像。不要拿仅含 `flower` 的镜像覆盖已在用的 NVS，不要为缺参数自动擦 NVS。实际注入、镜像签名、备份、分发及任何烧录/eFuse 操作需另行授权。

**保护边界：** TF 拿走不能单独还原 SSID/密码；普通开发 NVS/Flash 遇到能读芯片存储的人不能保密。量产应单独验证 Flash/NVS 加密、启动链、调试/下载口策略、私钥和标签分发；仅启用网页加密不保护芯片侧密钥。丢卡需重新配网；复制同一设备旧卡可回滚到旧的有效配置，两槽代数不是硬件防回滚。不要以 MAC、公开身份、固件常量或配网码代替 TF 密钥。

## 使用网页

将 `index.html`、`setup.mjs`、`identity.mjs`、`security2.mjs` 放到同一受信任 HTTPS 目录（`.mjs` 按 JavaScript MIME 供应），不加第三方脚本。开发机可在仓库根用现有通用 Python 仅在回环地址提供 `provision` 目录，**不要提供仓库根或私有目录**：

```powershell
.\.venv\Scripts\python.exe -m http.server 8765 --bind 127.0.0.1 --directory firmware\voice-clock\provision
```

支持 Web Bluetooth 的 Chrome / Edge 打开 `http://localhost:8765/`（不要用 `file:`）。在 3 分钟配网窗口内，填入标签身份/配网码和 2.4 GHz SSID，选个人 WPA2/WPA3 或显式开放网络；点按钮并核对所选设备。不支持企业网络、认证门户、含 NUL 的 SSID；网页按 UTF-8 字节数约束 SSID。个人网络口令为 8～63 位可打印 ASCII 或 64 位十六进制 PSK（路由器模式也必须支持）。iOS Safari 不作为交付浏览器。

浏览器验证设备证明后才发送 Wi-Fi 数据。只有 STA 已获取 IPv4 且写卡、关闭、重新解密验证全部成功，才显示“已写卡”；这**不等于已校时**，请听花花的后续提示。断链后，本标签页记住上一笔 `txid` 而不记住密码；在设备仍广播时重新输入配网码、点查询，不会再次写卡。同一笔部分上传 10 秒失效；完成后最多等待约 8 秒供最终查询，或在确认后关闭 BLE。超时/页面已关闭后，不声称有可查询的永久交易记录。

## 无线与卡格式

- 组件依赖：`main` 加入本地 `network`、`esp_wifi esp_netif esp_event esp_timer nvs_flash esp_hw_support protocomm mbedtls lwip`；本地组件自行依赖 `protocomm protobuf-c mbedtls esp_hw_support nvs_flash fatfs`。必需 `CONFIG_BT_ENABLED=y`、`CONFIG_BT_NIMBLE_ENABLED=y`（外设角色）、`CONFIG_ESP_PROTOCOMM_SUPPORT_SECURITY_VERSION_2=y`、`CONFIG_ESP_PROTOCOMM_KEEP_BLE_ON_AFTER_BLE_STOP=n`。建议 `CONFIG_BT_NIMBLE_MAX_CONNECTIONS=1`、`CONFIG_BT_NIMBLE_HOST_TASK_STACK_SIZE=6144`、`CONFIG_BT_NIMBLE_ATT_PREFERRED_MTU=512`、`CONFIG_ESP_COEX_SW_COEXIST_ENABLE=y`；不使用 Security 0/1，建议编译关闭；不要开启生产调试级密钥转储。
- 业务端只调用 `clock_net_connect()`（TF→STA，不配网）、`clock_net_provision()`（显式窗口，成功留下已连 STA）、`clock_net_sync_time()`（一次 SNTP 回调信号，最多 15 秒，立即反初始化），结束调用 `clock_net_off()`。三个函数由单一所有者串行调用，先挂好 `/tf`。NVS/默认事件循环/esp_netif 懒初始化；正常定时/按键唤醒不应调用联网入口。纯对话只连 STA；一次连续供电只在首次校时路径调用 SNTP，断网不后台保活。STA 单次关联/DHCP 等待最多 20 秒；`WIFI_STORAGE_RAM` 且关闭驱动配置 NVS。
- 服务 UUID `a3c4f100-4191-45ab-91ad-3651db2fb640`，同一基底 `f101`、`f102`、`f103` 分别为 `proto-ver`、`prov-session`、`flower-net`。公开版本必须严格是 `flower/1;sec=2;patch=1`。stock 5.3.1 Security 2 的原始记录层会重复 IV，因此不直接使用其固定 IV 的加解密函数。适配器使用 SDK 自带 NimBLE transport、`SessionData/Sec2Payload`、`esp_srp`、mbedTLS，按 [Espressif 的修订记录格式](https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-reference/provisioning/provisioning.html#security-2-aes-gcm-iv-handling) 实现 8 字节会话随机数 + 4 字节大端计数；从 1 开始，每次收/发推进。无需修改/安装 SDK。浏览器用 3072 位 SRP-6a / SHA-512、WebCrypto AES-256-GCM（16 字节 tag），拒绝无认证会话、错误服务证明、旧的 16 字节恒定 IV。页面、浏览器环境和标签本身必须可信。
- 每次 ATT write-with-response（握手可能需要 ATT long write），再 read 同一特征，一次一对，不盲重放丢回执的密文。应用层分片明文头：`op:u8, txid:u32LE`；`op=1` 追加 `total:u16LE, offset:u16LE, chunk`。重组载荷依次为 `security, ssid_len, password_len` 三个字节及两段原始字节；最多 99 字节，每次只处理一笔，整帧不超 512。`op=2` 查、`op=3` 确认。加密响应是 `state:u8, txid:u32LE`，没有 SSID 或口令。状态 0～9 依次为未见、部分、已接收、试连、已获 IP、已保存、连网失败、卡失败、无效、忙。
- 卡上仅 `/CFG/NETA.BIN`、`NETB.BIN` 两槽可启用；`/CFG/NET.NEW` 是保留的加密暂存文件。`TFN1`、大端非零代数为 AAD，随后是 12 字节随机 nonce、100 字节 AES-256-GCM 密文、16 字节标签。每次保存都在无线已启用后取真随机 nonce。解密后有网络类型、长度、固定 UTC+8、SSID 和口令；选择代数最高的认证通过且字段有效的槽。写暂存→flush/fsync/close→重新认证读回→只替换非活动槽→再次认证读回。突然断电仍不保证 FAT 元数据不受损。两个槽都无效时不猜默认凭据。

**验收边界：** 离线可构建 C3 镜像，核对工厂/网页/固件身份契约、SRP 互证、计数器双向 GCM 和 NVS 镜像编码。实际 Chrome/Android/Windows GATT 协商、C3 无线共存堆峰值、错密/换卡/断电、DHCP/SNTP、冷上电与深睡电流仍须用获准写入的备用实板验证。
