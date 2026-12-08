# Changelog

## 1.0.1 — 2026-12-08

macOS 专项更新，Windows 版仍为 1.0.0。

- macOS 包内置 aria2c 1.37.0（官方源码、AppleTLS、仅依赖系统库），默认启用 16 连接分片下载，解决 YouTube 单连接限速导致的忽快忽慢。
- 保留 `find_aria2c()` 的 Homebrew 路径探测（`/opt/homebrew/bin`、`/usr/local/bin`、`/opt/local/bin`），内置文件缺失时仍可回退系统 aria2c。
- 保留 1.0.0 安装包，便于回滚对比。
- 修复 `build_mac.command` 中 `$PY（` 被 bash 当成变量名导致 `unbound variable` 的问题。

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
