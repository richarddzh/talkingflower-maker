# 花花 · 蓝牙 Wi-Fi 设置

**[打开花花蓝牙配网页](https://richarddzh.github.io/talkingflower-maker/)**。连接花花 → 设置 Wi-Fi → 完成，不用账号、设备 ID、配网码或后台服务。

1. **让花花出现在蓝牙列表里。** 插好语音 TF 卡再开机。连网或校时失败后会进入语音菜单；单击循环到「蓝牙配网」，长按确认，听到配网提示后再选设备。开机不会自动打开蓝牙；无卡会播放 Flash 中的缺卡提示并停止，不能配网。
2. **听编号，选花花。** 在支持 Web Bluetooth 的桌面或安卓 Chrome / Edge 中，点击「选择我的花花」，在系统列表里选刚才听到的编号。例如设备念「零七」，就选 `Flower-07`。编号只有 `00`～`99`，保留前导零，不用抄写，也不需要在 Windows 设置里先配对。iOS Safari 不支持。
3. **填家里路由器的 Wi-Fi 名称和密码。** 支持 2.4 GHz WPA2/WPA3 个人网络；开放网络需主动勾选「无密码网络」。不支持企业账号或网页认证。网络名称按 UTF-8 计 1～32 字节；密码为 8～63 位可打印 ASCII 或 64 位十六进制 PSK。
4. **等花花确认。** 试连拿到 IP、写入 TF 卡并读回验证成功后才显示完成。校时结果另听设备提示。密码错可修改后提交；若传输断开，保持本页打开，点「查询本次结果」重连原设备查询，不会再次发送密码。新版固件等待配网没有倒计时。未提交时长按并松开实物按键，可返回模式选择。

## 在本机打开或离线部署

在仓库根执行（使用已有 Python；无须安装依赖）：

```powershell
.\.venv\Scripts\python.exe -m http.server 8765 --bind 127.0.0.1 --directory web\provision
```

用浏览器打开 `http://localhost:8765/`。手机应访问**受信任的 HTTPS** 静态站点，不要直接双击 HTML，也不要用普通局域网 HTTP。发布同目录下的 `index.html`、`garden.css`、`assembly.png`、`setup.mjs`、`flower-net.mjs`、`sec1.mjs`；`.mjs` 按 JavaScript MIME 供应。无需 CDN、字体下载、数据库或服务器端程序。

**图像来源：** 主图、页头缩略图与图标均使用仓库[现版整机 CAD 渲染](../../models/renders/assembly.png)。网页自带裁去纯色背景和空白边缘的 PNG，不重画外形，不依赖站外图片。改版并重出整机渲染后，在仓库根运行 `.\web\provision\sync-render.ps1`（Windows 自带 System.Drawing），把更新的 `web\provision\assembly.png` 随页发布。

## 通信及核对

- 选择器按产品服务 `a3c4f100-4191-45ab-91ad-3651db2fb640` 过滤，再核对 `Flower-` 加两位十进制数字。编号只用于辨认。无需 Windows 配对记录；在可信的近距离环境使用。
- `f104` 特征用于乐鑫 Security 1 会话，`f105` 传输加密的 `flower-net` 帧。每笔随机 `txid`，`op=1` 分片提交（9 字节头，至多 11 字节载荷）；`op=2` 查状态，`op=3` 确认完成。回执含状态和原事务号；不因查询失败自动重发网络设置。详见[设备接口设计](../../docs/voice-clock/interfaces.md)。
- 页面不上传、不记录、不持久化网络信息，不读写语音服务参数。没有分析脚本或远程请求；关闭页面会丢失本次查询信息。
- `node --test web\provision\flower-net.test.mjs` 可离线核对输入与协议边界。浏览器测试替身只验证页面行为；系统配对、实板 GATT、Wi-Fi、写卡与校时需另行上机验证。
