# Changelog

## 1.2.4 — 2026-12-22

三平台修复：aria2c 下载进度不再“连接完就跳到 97%/100%”。

- **aria2c 实时进度**：aria2c 的控制台进度读数在输出到管道时是块缓冲的，之前界面要等缓冲区满或 aria2c 退出才一次性收到进度，看起来像从 0% 直接跳到 97%/100%。现在通过本机临时、带随机密钥的 aria2c JSON-RPC 每约 0.35 秒读取真实 `completedLength` / `downloadSpeed`，进度条、速度和剩余时间连续更新；日志中的 RPC 密钥自动脱敏。
- **不增加收尾等待**：启用 RPC 的 aria2c 下载完成后不会自行退出；任务结束/出错时由程序终止已完成的 aria2c 子进程并保留成功/失败退出码（POSIX 用 SIGTERM，Windows 用 TerminateProcess），避免 `aria2.shutdown` 约 4 秒的等待；失败时仍按原流程重试/回退。
- 保留 1.2.3 的下载阶段状态提示（准备格式、获取分片列表、aria2c 连接、传递 cookies 等）和 1.2.2 的解析/格式列表/速度修复。

## 1.2.4 — 2026-12-22

三平台体验优化：让下载准备阶段可见、更快给出反馈。

- **下载准备阶段不再只显示“准备中”**：点击下载后队列状态依次显示 `启动下载…` → `准备 313+140…`（解析选中的格式）→ `获取分片列表…` / `准备 N 个分片…`（HLS）或 `aria2c 连接中…` / `传递 cookies…`（DASH+aria2c）→ `连接分片服务器…` / `连接服务器…`，直到首个进度行出现。暂停/取消/完成状态不会被阶段提示覆盖。
- **减少准备阶段多余工作**：HLS 原生并发路径不再查找 aria2c 和生成 aria2c 参数；准备耗时主要来自 yt-dlp 加载解析结果与 cookies、aria2c 建立 16 路连接、HLS 拉取 m3u8 清单与首个分片，而不是本地有大量计算。
- 保留 1.2.2 的全部修复：YouTube 1440P/2160P 解析与客户端轮换、格式列表真实宽高与 HLS 纯音频归类、HLS 16 并发 / aria2c 16 连接与断点续传回退、进度聚合、代理地址规范化和 cookies 场景提示。

## 1.2.4 — 2026-12-22

三平台修复版：修复 YouTube 只解析到 1080P、格式列表分辨率/类型不符、下载速度远低于在线播放。

- **YouTube 重新支持 1440P / 2160P**：不再固定使用只返回 10 个低清 HLS 格式的旧客户端列表；改为默认 `tv_samsung,visionos` 优先，遇到机器人校验/残缺列表时自动轮换 `visionos`、`tv_samsung` 及 high-res 组合重试。目标为 1440P/4K 但只拿到 DASH 时，会再尝试拿到带 HLS 4K/1440P 的完整列表；选中的格式列表与实际解析结果保持一致。
- **格式列表与实际分辨率一致**：视频行显示真实宽高（如 `3840×2160`、`1080×1920`），竖屏视频不再把高度误标成 `1920p`；HLS 的 `233/234` 纯音频（`acodec` 为空）正确归入“纯音频”，不再混进视频行；storyboard 缩略图不再被误判为音频。双击纯音频 HLS 格式可直接下载并保存。
- **下载速度显著提升**：YouTube 1080P 及以上在 HLS 可用时优先走 yt-dlp 原生分片并发（`--concurrent-fragments 16`），避免全局 aria2c 把 HLS 分片拖慢；非 HLS/DASH 直链的 aria2c 连接数从 8 提高到 16（实测同一文件 3.13 → 8.68 MiB/s，代理稳定时 4K 视频前 700MiB 约 53.6 秒、平均 13.1 MiB/s）。aria2c 多连接被中断时先降到 8 连接、保留 `.part/.aria2` 断点续传，仍失败才清理临时文件回退内置下载器，不再在第一次失败时丢弃已下数据。
- **代理与机器人校验提示**：代理地址支持带或不带 `http://` 前缀（如 `127.0.0.1:7897`）；浏览器能看但下载提示“IP 不被认可”时，提示优先导入浏览器 cookies 或切换节点。
- **进度与断点/取消不回归**：HLS 音视频双流按大小加权（缺元数据的 HLS 音频给约 2% 权重），进度单调且合并前不再长时间卡在 100%；暂停保留 `.part/.ytdl` 后继续可续传，取消只清理本次产生的临时文件。
- 保留 bundle id `com.agatha.videodownloader`、配置目录 `VideoDownloader` 与所有 1.2.1 修复（缩略图、进度单调、Linux 图标、ffmpeg 路径、双击单格式、重复下载、暂停/取消、aria2c 回退）。

## 1.2.4 — 2026-12-22

三平台统一修复版：Windows、macOS（Intel）、Linux（amd64）。

- **Linux / macOS 预览缩略图不显示**：PyInstaller 打包补充 `PIL._tkinter_finder`、`PIL.ImageTk`、`PIL._imagingtk`（Windows 打包命令同步加入 hidden-import），冻结后封面可正常创建；封面拉取优先使用 `certifi` 证书并容忍截断图片。
- **下载进度条不再回退闪烁**：按视频/音频流大小加权聚合进度，HLS 分片与分离流、aria2c 进度统一换算，进度单调递增。
- **Linux 任务栏图标修正**：窗口 `WM_CLASS` 固定为 `plume/Plume`，与 `.desktop` 的 `StartupWMClass=Plume` 匹配，并使用多尺寸（≤128px）PNG 正确写入 `_NET_WM_ICON`，不再是默认齿轮图标。
- **ffmpeg 路径修复与报错精确化**：设置里填 `/usr/bin/ffmpeg` 可执行文件或 `/usr/bin` 目录都能识别，加载/保存统一规范成所在目录，`--ffmpeg-location` 始终传目录；普通错误不再误报“ffmpeg 路径有问题”。
- **「可用格式」双击单下**：格式表绑定双击事件，可只下载选中格式；纯视频流自动配最佳 AAC 音轨，纯音频直接下载；编码信息未知的直链格式也正常展示。
- **同一个视频第二次下载**：先探测同名成品清晰度，满足所选清晰度直接复用并标记完成；低于所选清晰度时另存为带视频 ID/分辨率的唯一文件名重新下载，保留旧文件且不启用会破坏续传的 `--force-overwrites`。
- **暂停 / 取消**：原「停止」改为「暂停」（保留 `.part`，继续时断点续传），新增「取消」真正结束整个进程树、清理本次产生的临时文件（不删除任务前已有文件与已完成成品），取消后不再自动重试。
- **aria2c 频繁 exit code 1**：多连接上限从 16 降为 8、禁用整文件预分配；aria2c 失败时自动清理本次临时文件及损坏/残留的 `.aria2` 控制文件，回退内置下载器重下，后续重试沿用内置下载器，并给出明确的 aria2c 错误提示。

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
