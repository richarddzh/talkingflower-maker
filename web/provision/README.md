# 会说话的花 · 公共手册

[GitHub Pages](https://richarddzh.github.io/talkingflower-maker/) 只发布使用和设计说明，不收集配置。直接打开 `index.html` 可离线阅读；工作流仅复制 HTML、CSS、装配图。`sync-render.ps1` 用于更新装配图。

实际配置页由 ESP32-C3 在用户选择热点模式后提供，连接 `Flower` 访问 `http://192.168.4.1/`。见[配网接口](../../docs/voice-clock/interfaces.md)。
