# Talking Flower · ESP32-C3 产品固件

这里是 4 MB ESP32-C3 的 ESP-IDF 5.3.1 工程，独立于[台架诊断固件](../bringup/README.md)。`main` 是设备程序及构建时生成语音目录的脚本，`components` 是项目组件，根目录保存分区表、SDK 默认配置和 CMake 入口。

**编译（不烧录）：** 在仓库根目录的 ESP-IDF PowerShell 中执行：

```powershell
$pack = (Resolve-Path scripts\local\S_yOMisdm22\expanded).Path
Set-Location firmware\voice-clock
idf.py -B build-hotspot -D "SDKCONFIG=$PWD\build-hotspot\sdkconfig" -D "FLOWER_PACK_ROOT=$pack" build
```

`$pack` 是已解压、根下有 `VOICE` 的热点版语音包；构建会验证清单并嵌入缺卡提示音。使用独立配置，避免旧工程缓存启用蓝牙或禁用 SoftAP。同步刷新 TF 上的系统提示、语料和索引；旧单组 Wi-Fi 可沿用。产品分区表不同于诊断固件，烧录前核对实物、端口和单路供电，不擦除整片 Flash。

**网页与实板联调：** 按住 SW1 上电，松开后在设置菜单长按确认，按语音连接开放热点 `Flower` 并访问 `http://192.168.4.1/`。页面源文件在 `components/network/setup.html`，不依赖外部资源。联调专用构建可另加 `-D FLOWER_USB_MENU_KEYS=ON`，设置菜单串口 `n`、`h` 分别模拟单击和长按，产品镜像默认关闭。

**配套入口：** [HTML 设计实现报告](../../docs/voice-clock/report.html) · [第一次使用与产品设计](../../docs/voice-clock/README.md) · [公共手册](../../web/provision/README.md) · [制卡与录音](../../docs/voice-clock/recording-script.md) · [接口与可选云配置](../../docs/voice-clock/interfaces.md)。
