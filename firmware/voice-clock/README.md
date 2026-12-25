# Talking Flower · ESP32-C3 产品固件

这里是 4 MB ESP32-C3 的 ESP-IDF 5.3.1 工程，独立于[台架诊断固件](../bringup/README.md)。`main` 是设备程序及构建时生成语音目录的脚本，`components` 是项目组件，根目录保存分区表、SDK 默认配置和 CMake 入口。

**编译（不烧录）：** 在仓库根目录的 ESP-IDF PowerShell 中执行：

指令版使用 336 条基础包或 456 条扩展包。识别静音、听音乐和校对时间，其他有效文本走普通问答。请同步更新 TF 卡的 `RESYNC` 和 `NOMUSIC`。仅卡故障提示嵌入固件。ESP-IDF 组件管理器按锁文件获取[乐鑫 esp_audio_codec 2.6.2](https://components.espressif.com/components/espressif/esp_audio_codec/versions/2.6.2)，仅用于 TF 卡 MP3 解码。

```powershell
$pack = (Resolve-Path scripts\local\S_yOMisdm22\expanded).Path
Set-Location firmware\voice-clock
idf.py -B build-hotspot -D "SDKCONFIG=$PWD\build-hotspot\sdkconfig" -D "FLOWER_PACK_ROOT=$pack" build
```

`$pack` 是已解压、根下有 `VOICE` 的热点版语音包；构建会验证清单并嵌入缺卡提示音。使用独立配置，避免旧工程缓存启用蓝牙或禁用 SoftAP。同步刷新 TF 上的系统提示、语料和索引；旧单组 Wi-Fi 可沿用。产品分区表不同于诊断固件，烧录前核对实物、端口和单路供电，不擦除整片 Flash。

**点歌：** `music/index.json` 使用[文件名到曲目描述的映射](../../docs/voice-clock/interfaces.md)。旧构建目录需在 `menuconfig` 中启用 `CONFIG_FATFS_LFN_HEAP` 和 `CONFIG_FATFS_API_ENCODING_UTF_8`，否则 `.json` 超出 FAT 8.3 限制。新构建默认开启。只说「播放音乐」不依赖索引。

**网页与实板联调：** 按住 SW1 上电，约一秒后松开，在设置菜单长按确认，按语音连接开放热点 `Flower` 并访问 `http://192.168.4.1/`。页面源文件在 `components/network/setup.html`，不依赖外部资源。联调专用构建可另加 `-D FLOWER_USB_MENU_KEYS=ON`，设置菜单串口 `n`、`h` 分别模拟单击和长按，产品镜像默认关闭。

**封装后调试：** 从 J10 断开外部 5 V，用原生 USB 数据线接电脑。按 SW1 唤醒；若枚举困难，断电后按住 SW1 接 USB，约 4 秒后松开。独立维护入口早于验卡和联网，串口输出 `USB maintenance`；再按一次退出。确认 COM 号后用 `idf.py -B build-hotspot -p COM号 monitor`，退出监视器再用同样参数执行 `flash`。这依赖已能启动本版应用和原生 USB 自动复位，不是硬件 BOOT 键。详见[供电与维护时限](../../docs/voice-clock/power.md)。

**配套入口：** [HTML 设计实现报告](../../docs/voice-clock/report.html) · [第一次使用与产品设计](../../docs/voice-clock/README.md) · [公共手册](../../web/provision/README.md) · [制卡与录音](../../docs/voice-clock/recording-script.md) · [接口与可选云配置](../../docs/voice-clock/interfaces.md)。
