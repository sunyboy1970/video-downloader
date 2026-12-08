# Plume · YouTube / B站

一个基于 [yt-dlp](https://github.com/yt-dlp/yt-dlp) 的桌面视频下载器，支持 **Windows** 和 **macOS**。

粘贴链接自动解析，只下载当前这一个视频；自动匹配简体中文字幕，1080P 优先 H.264，支持断点续传、代理和 cookies。

> 仅用于下载你有权保存的内容。请遵守 YouTube、B站等网站的服务条款及当地法律。

> **Windows 版已更名为 Plume（v1.1.0）。** macOS 版暂时仍以“视频下载器”1.0.1 发布，后续再同步。

---

## 功能

- **粘贴即解析**：复制视频链接，粘进输入框自动开始，不用点按钮。
- **只下一个**：频道、合集、播放列表链接会被拦下，避免误拉一堆视频。
- **简体中文字幕**：优先 `zh-Hans`，回退 `zh-TW` / `zh-Hant`；可外挂 `.srt` 或内嵌。
- **1080P 优先 H.264**：兼容老电视、播放器和手机；1440P/4K 会按 YouTube 实际编码选择 VP9/AV1。
- **断点续传**：网络中断后保留 `.part`，再点一次接着下。
- **代理可配**：YouTube 可走代理，B站默认直连；两个站点可使用不同的 cookies。
- **aria2c 加速**：Windows 自带 `bin/aria2c.exe`；macOS 1.0.1 起在 `Contents/Frameworks/bin/aria2c` 内置官方 1.37.0，自动启用多连接。
- **错误行内提示**：解析/下载失败直接在界面显示中文原因，不弹模态窗。
- **完全独立**：源码模式可用 `vendor/yt_dlp`；Windows 打包版内置 pip 收集的 yt-dlp，不依赖系统环境。

## 下载

前往 **[Releases](../../releases/latest)** 下载：

| 平台 | 文件 | 说明 |
|---|---|---|
| macOS | `video-downloader-1.0.1-macOS.pkg` | 双击安装到“应用程序”（内置 aria2c 多连接，Intel 版，Apple Silicon 走 Rosetta 2） |
| macOS | `video-downloader-1.0.1-macOS.zip` | 含 pkg + 安装说明，方便转发 |
| Windows | `plume-1.1.0-windows.zip` | 免安装 exe，内置 ffmpeg + aria2c，解压后双击 `Plume.exe`（GitHub Actions 构建） |

> Windows exe 未做代码签名，首次运行可能被 SmartScreen 拦截：点“更多信息 → 仍要运行”。
>
也可以直接克隆本仓库，按下面的“源码运行”操作。

---

## Windows：源码运行

> 不想装 Python？直接下载 Release 里的 `plume-1.1.0-windows.zip`，解压双击 `Plume.exe` 即可。以下是从源码运行/二次打包的步骤。

### 1. 安装 Python

到 [python.org](https://www.python.org/downloads/windows/) 安装 **Python 3.10 或更高版本**，安装时勾选 **Add Python to PATH**。

验证：

```bat
python --version
```

### 2. 安装 ffmpeg（源码运行必需）

1080P 及以上要把视频流和音频流合并成 mp4，必须有 ffmpeg。Release 里的 Windows 包已经内置；源码运行任选一种：

```bat
winget install Gyan.FFmpeg
```

或从 [ffmpeg.org](https://ffmpeg.org/download.html) 下载 Windows 版，把 `bin` 目录加入 PATH；也可以在程序“设置”里直接指定 `ffmpeg.exe` 所在目录。

### 3. 安装 Pillow（可选，用于显示封面）

```bat
python -m pip install pillow
```

不装也能下载，只是右侧不显示视频封面。

### 4. 启动

解压后双击 **`启动下载器.bat`**。

- 启动器会自动寻找 `pythonw.exe`；
- `vendor/yt_dlp` 已随包携带，不需要 `pip install yt-dlp`；
- `bin/aria2c.exe` 存在时会自动启用加速，不存在则退回内置下载器。

### 5. 打包成 exe（可选）

Windows 上安装 PyInstaller 后执行：

```bat
py -m pip install pyinstaller pillow yt-dlp
py -m PyInstaller --noconfirm --clean --windowed --name Plume --icon AppIcon.ico ^
  --collect-all yt_dlp ^
  --hidden-import optparse ^
  --add-data "AppIcon.ico;." ^
  --add-binary "bin/aria2c.exe;bin" ^
  --add-data "bin/cacert.pem;bin" ^
  --add-binary "bin/ffmpeg.exe;bin" ^
  --add-binary "bin/ffprobe.exe;bin" ^
  downloader_gui.py
```

> 先把 `ffmpeg.exe` / `ffprobe.exe` 放进 `bin\`，或直接从 Release 下载已内置 ffmpeg 的完整包。

生成在 `dist\Plume\`。把整个目录压缩后即可分发；目标电脑不需要安装 Python。

> 注意：PyInstaller 不能跨平台打包。Windows 的 exe 必须在 Windows 上生成；macOS 的 `.app` 必须在 macOS 上生成。

---

## macOS：安装包 / 源码运行

### 方案 A：安装包（推荐给普通用户）

1. 从 [Releases](../../releases/latest) 下载 `video-downloader-1.0.1-macOS.pkg`；
2. 双击安装，默认装到 `/Applications`；
3. 首次打开若提示“无法验证开发者”：右键 App → **打开** → 再点“打开”。

当前 pkg 是 **Intel x86_64** 版本。Apple Silicon（M 系列）首次运行会提示安装 **Rosetta 2**，点“安装”即可。

> **安装后 Launchpad 找不到 App？**
> 先检查 `/Applications/视频下载器.app`。macOS Installer 有一个“重定位”机制：如果系统里已有同 bundle id 的旧副本（例如之前从源码构建目录运行过 `dist/视频下载器.app`），它会把新版本装到旧位置。删除旧副本后重新安装即可；修复版 pkg 已禁用重定位。详见 [macOS 安装说明](docs/INSTALL-macOS.txt)。

### 方案 B：源码运行

需要 macOS 11+、Python 3.10+（必须带 Tkinter）：

```bash
python3 -c "import tkinter; print('tk ok')"
```

双击 **`启动下载器.command`**。首次运行会自动创建虚拟环境并安装 Pillow，之后秒开。

如果提示缺少 Tkinter：

- 用 [python.org](https://www.python.org/downloads/macos/) 的官方安装包（自带 Tkinter）；或
- `brew install python-tk`。

ffmpeg 可选：

```bash
brew install ffmpeg
```

### 方案 C：打包成独立 .app

双击 **`build_mac.command`**，或在终端执行：

```bash
./build_mac.command
```

脚本会自动安装 PyInstaller、打包 ffmpeg，并在 `dist/` 生成 `视频下载器.app`。目标 Mac 不需要安装 Python。

> 在 Apple Silicon Mac 上执行，生成的就是 arm64 版本；在 Intel Mac 上执行，生成的是 x86_64 版本。

---

## 使用

1. 复制视频链接（YouTube、B站或 yt-dlp 支持的其他站点）；
2. 粘贴到“链接”框，程序会自动解析；
3. 选择清晰度（默认 1080P）；
4. 点“下载这个视频”。

下载完成后，底部会显示文件路径，点一下即可打开；双击右侧队列里的行也能打开文件。

### 代理

- Windows 默认 `127.0.0.1:10808`（v2rayN 常用）；
- macOS 默认 `127.0.0.1:7890`（Clash/ClashX 常用）。

在“设置 → 代理地址”里改成你实际使用的端口。B站默认直连，可在设置里勾选“B站也走代理”。

### cookies

YouTube 和 B站各有一个 cookies 字段，互不混用。使用 Netscape 格式的 `cookies.txt`：

1. Chrome 安装扩展 **Get cookies.txt LOCALLY**；
2. 打开已登录的 YouTube/B站页面，导出对应域名的 cookies；
3. 在程序“设置 → cookies 文件”中选择。

遇到 `Video unavailable` 且配置了 cookies 时，程序会自动去掉 cookies 重试一次。

### 配置文件位置

| 平台 | 位置 |
|---|---|
| Windows 源码 | 项目目录 `config.json` |
| Windows exe | `%APPDATA%\VideoDownloader\config.json`（Plume 沿用旧目录，升级 1.0.2 不丢设置） |
| macOS | `~/Library/Application Support/VideoDownloader/config.json` |

删除配置文件即可恢复默认（不会删除已下载的视频）。

---

## 项目结构

```text
video-downloader/
├─ downloader_gui.py        # 主程序（Windows / macOS 共用）
├─ 启动下载器.bat            # Windows 源码启动器
├─ 启动下载器.command        # macOS 源码启动器
├─ build_mac.command        # macOS 一键打包 .app
├─ video_downloader.spec    # macOS PyInstaller 配置
├─ AppIcon.ico              # Windows exe / 窗口图标
├─ make_icon.py             # 生成 macOS AppIcon.png / .icns
├─ make_icon_windows.py     # 从 PlumeIcon.png 生成 AppIcon.ico
├─ requirements.txt         # 运行依赖
├─ vendor/yt_dlp/           # 随包携带的 yt-dlp
├─ vendor/aria2c            # macOS 内置 aria2c 1.37.0
├─ bin/
│  ├─ aria2c.exe            # Windows 可选加速器
│  └─ cacert.pem            # aria2c 证书
├─ assets/
│  ├─ AppIcon.png           # macOS 图标源
│  └─ PlumeIcon.png         # Plume 图标源
└─ docs/
   ├─ BUILD.md
   └─ INSTALL-macOS.txt
```

---

## 开发与打包

### 依赖

```bash
python3 -m pip install -r requirements.txt
```

`requirements.txt` 只包含 `pillow` 和 `yt-dlp`；程序优先使用 `vendor/yt_dlp`，所以不装 yt-dlp 也能运行。

### 更新 yt-dlp

```bash
python3 -m pip install --upgrade --target vendor yt-dlp
```

更新后建议删除 `vendor/yt_dlp/__pycache__`，再运行一次程序确认解析正常。

### macOS 打包

```bash
./build_mac.command
```

详细说明见 [docs/BUILD.md](docs/BUILD.md)。

---

## 常见问题

**Q：提示“未找到 ffmpeg”**  
A：安装 ffmpeg，或在“设置”里指定 ffmpeg 所在目录。720P 及以下通常不需要 ffmpeg。

**Q：提示“缺少 Tkinter”**  
A：安装 python.org 的官方 Python；Homebrew 用户执行 `brew install python-tk`。

**Q：macOS 提示“无法打开，因为无法验证开发者”**  
A：右键 App → 打开；或执行 `xattr -cr /Applications/视频下载器.app`。

**Q：YouTube 提示“Sign in to confirm you're not a bot”**  
A：当前代理出口 IP 被 YouTube 标记。换一个代理节点，或在设置里导入 cookies。

**Q：B站只能下 480P/720P**  
A：未登录时 B站只给低清晰度。在设置里配置 B站 cookies（大会员账号可下 1080P+）。

**Q：支持播放列表/频道批量下载吗？**  
A：不支持。这是刻意设计，避免误拉大量视频。粘贴合集/频道链接会被拦下并提示。

**Q：Windows 上双击 bat 一闪而过？**  
A：在 cmd 里运行 `启动下载器.bat` 查看报错；通常是没装 Python，或 Python 没加入 PATH。

---

## 第三方组件

- [yt-dlp](https://github.com/yt-dlp/yt-dlp) — Unlicense
- [aria2](https://github.com/aria2/aria2) — GPL-2.0
- [FFmpeg](https://ffmpeg.org/) — LGPL/GPL（取决于构建）
- [Pillow](https://python-pillow.org/) — HPND
- [Python](https://www.python.org/) — PSF License
- [Tcl/Tk](https://www.tcl.tk/) — BSD-style

发布包中如包含上述二进制，请同时遵守对应许可证。详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

## License

本项目代码采用 [MIT License](LICENSE)。
