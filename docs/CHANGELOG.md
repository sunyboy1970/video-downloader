# Changelog

## 1.0.0 — 2026-12-08

首个公开版本。

- Windows / macOS 共用一套主程序，按平台自动适配路径、字体、代理默认值和文件管理器。
- 支持 YouTube、B站及 yt-dlp 支持的其他站点。
- 粘贴链接自动解析；只下载单个视频，拦截频道/合集/播放列表。
- 简体中文字幕：优先 `zh-Hans`，回退 `zh-TW` / `zh-Hant`；支持外挂与内嵌。
- 1080P 优先 H.264；1440P/4K 按站点实际编码选择。
- 断点续传、失败重试、cookies 失效自动降级重试。
- Windows 自带 aria2c 多连接加速；macOS 检测到 aria2c 时自动使用。
- macOS 提供源码启动、一键打包 `.app` 和 `.pkg` 安装包。
- Windows exe 由 GitHub Actions 在 `windows-latest` 上自动构建并附加到 Release。
