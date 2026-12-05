---
name: bringup-flower-firmware
description: 构建和烧录 Talking Flower 的 ESP32-C3 固件，使用 USB 串口实测扬声器、读卡、按键或麦克风。
---

# Talking Flower 固件首测

先按保存的 PCB 核对接线和供电。如果用户要求烧录且已接入设备，先读取芯片和端口确认目标；不要把未知设备当本项目烧录。接原生 USB 时先断开 J10 的外部 5 V。

本机 ESP-IDF PowerShell 启动命令：

```powershell
C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe -ExecutionPolicy Bypass -NoExit -File C:\Espressif\Initialize-Idf.ps1 -IdfId esp-idf-ab7213b7273352b64422b1f400ff27a0
```

在同一 PowerShell 进程中自动构建时，可以用加载脚本替代 `-NoExit`：

```powershell
. 'C:\Espressif\Initialize-Idf.ps1' -IdfId esp-idf-ab7213b7273352b64422b1f400ff27a0
Set-Location firmware\bringup
idf.py -B build-c3 build
```

其他机器用各自安装的 ESP-IDF PowerShell。不要在 ESP-IDF 的虚拟环境中安装音频转换或其他项目辅助工具；用 `scripts\init-venv.ps1` 初始化仓库的 `.venv`。临时脚本、私有样本和输出放 `scripts\local\`，都不进 Git。

按[首测说明](../../../firmware/bringup/README.md)选择已连接的模块和指令。读卡先只读；写入用新建临时文件，不格式化或覆盖现有文件。串口解码成功与现场听见声音分开记录。
