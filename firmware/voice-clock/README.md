# Talking Flower · ESP32-C3 产品固件

这里是 4 MB ESP32-C3 的 ESP-IDF 5.3.1 工程，独立于[台架诊断固件](../bringup/README.md)。`main` 是设备程序及构建时生成语音目录的脚本，`components` 是项目组件，根目录保存分区表、SDK 默认配置和 CMake 入口。

**编译（不烧录）：** 在仓库根目录的 ESP-IDF PowerShell 中执行：

```powershell
$pack = (Resolve-Path scripts\local\S_yOMisdm22).Path
Set-Location firmware\voice-clock
idf.py -B build-c3 -D "FLOWER_PACK_ROOT=$pack" build
```

`$pack` 是已解压、根下有 `VOICE` 的指定音色素材包；构建会验证清单并嵌入缺卡提示音。产品分区表不同于诊断固件，烧录前核对实物、端口和单路供电。不要擦除整片 Flash。

**网页与实板联调：** 单独构建 `idf.py -B build-bench -D FLOWER_USB_MENU_KEYS=ON build`。在设置菜单日志 `USB menu ready` 后，从原生 USB 串口发送一个 ASCII 字符 `n` 或 `h`，分别相当于单击、长按；不需换行。开机首次进入菜单默认选中蓝牙，发 `h` 即可让实板读号并开启 BLE。正常产品镜像不带此入口，模拟键也不能唤醒已经深睡的 C3。

**配套入口：** [HTML 设计实现报告](../../docs/voice-clock/report.html) · [第一次使用与产品设计](../../docs/voice-clock/README.md) · [蓝牙配网页](../../web/provision/README.md) · [制卡与录音](../../docs/voice-clock/recording-script.md) · [接口与可选云配置](../../docs/voice-clock/interfaces.md)。
