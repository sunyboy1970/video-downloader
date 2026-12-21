# Changelog

## 1.2.0 — 2026-12-22

三平台统一发布：Windows、macOS（Intel）、Linux（amd64）。

- **YouTube 1440P/4K 高清修复**：更新 yt-dlp 至 2026.12.12 并内置 `yt-dlp-ejs` 0.9.0，显式启用本机可用的 Deno/Node 等 JS 运行时；下载后校验实际分辨率，禁止静默降级到低清晰度。
- **三平台内置 Deno**：Windows、macOS、Linux 发布包均打包对应架构的 Deno v2.9.9 单文件可执行程序，开箱即可解析 YouTube JS challenge。
- **Linux 正式版**：新增 PyInstaller 配置与 `build_linux_deb.sh`，产出 `plume_1.2.0_amd64.deb`，安装到 `/opt/plume`，提供 `plume` 命令、桌面菜单项与图标；系统依赖 `ffmpeg`、`aria2`、`xdg-utils`。`open_path()` / `reveal_path()` 在 Linux 改用 `xdg-open`，并在启动时探测 Linux 中文字体回退。
- **macOS 同步为 Plume 1.2.0**：`Plume.app` 保留旧 bundle id `com.agatha.videodownloader` 与配置目录 `VideoDownloader`；发布包改为 `plume-1.2.0-macos-x64.zip`，仅提供 Intel x86_64（Apple Silicon 走 Rosetta 2）。
- **统一图标**：`make_icon.py` 改为从 `assets/PlumeIcon.png` 生成图标，Linux 使用同一图标资源。
- **统一发布流水线**：新增 `.github/workflows/release.yml`，推送 `v*` 标签时同时构建三平台并附加到同一个 GitHub Release；`build-windows.yml` 改为仅 CI/手动构建，不再监听标签或创建 Release。
- 配置目录继续沿用 `VideoDownloader`，从 1.1.0 / 1.0.x 升级不丢设置。

## 1.1.0 — 2026-12-08

Windows 版品牌更新（macOS 包暂时保持 1.0.1，未重新打包）。

- 应用更名为 **Plume**，窗口标题同步；Windows 发布包改为 `plume-1.1.0-windows.zip`，主程序为 `Plume.exe`。
- 新图标：暖纸底、墨绿羽片、金色羽轴与珊瑚色笔尖；提供多尺寸 `AppIcon.ico`，exe 与窗口图标统一。
- 新增 `make_icon_windows.py`，可从 `assets/PlumeIcon.png` 重新生成 `.ico`。
- 配置目录继续使用 `%APPDATA%\VideoDownloader`，从 1.0.2 升级不丢设置。
- macOS 打包文件与发布物本次未改动。

## 1.0.2 — 2026-12-08

Windows 专项修复（主程序同步改进）。

- 修复 aria2c 的 `--ca-certificate` 路径含空格时被 shlex 拆成两段、导致 `aria2c exited with code 1` 的问题（安装目录如 `D:\InvoVault for windows`）。
- 修复同名 mp4 被播放器/资源管理器占用时 aria2c 报 `exited with code 16`：自动换用带视频 ID 的唯一文件名重试，仍失败则退回内置下载器。
- Windows 包内置 ffmpeg/ffprobe，1080p 下载后自动合并成单文件 mp4，不再要求用户另装 ffmpeg。
- 修复“进程退出 0 但没生成成品”仍显示完成、甚至把分离的 `.m4a` 音轨当结果的问题；现在只认合并后的 mp4/mkv/webm。
- 完整下载日志写入 `%APPDATA%\VideoDownloader\last-download.log`，错误提示直接给出日志路径。
- Windows 冻结版不再把 `vendor/yt_dlp` 插入 `sys.path`，改用 PyInstaller 收集的 pip yt-dlp，避免 `ModuleNotFoundError: optparse`。
- CI：安装 yt-dlp、`--collect-all yt_dlp`、下载并打包 ffmpeg、构建后冒烟测试；推送 main 也会产出 artifact。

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
