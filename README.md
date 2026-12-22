# Plume · YouTube / B站

一个基于 [yt-dlp](https://github.com/yt-dlp/yt-dlp) 的桌面视频下载器，支持 **Windows**、**macOS** 和 **Linux**。

粘贴链接自动解析，只下载当前这一个视频；自动匹配简体中文字幕，1080P 优先 H.264，1440P/4K 通过内置 Deno + yt-dlp-ejs 解析，支持断点续传、代理和 cookies。

> 仅用于下载你有权保存的内容。请遵守 YouTube、B站等网站的服务条款及当地法律。

> **当前版本 v1.2.4**：三个平台统一为 Plume，均内置 Deno。配置目录继续沿用 `VideoDownloader`，老用户升级不丢设置。

---

## 功能

- **粘贴即解析**：复制视频链接，粘进输入框自动开始，不用点按钮。
- **只下一个**：频道、合集、播放列表链接会被拦下，避免误拉一堆视频。
- **简体中文字幕**：优先 `zh-Hans`，回退 `zh-TW` / `zh-Hant`；可外挂 `.srt` 或内嵌。
- **可用格式双击单下**：双击“可用格式”中的某一行，只下载该格式（纯视频流自动配最佳音轨，纯音频直接保存）；列表显示真实宽高与 HLS/纯音频标记，竖屏和 HLS 音频不再误标。
- **暂停 / 取消**：下载中可「暂停」保留断点，点「继续」续传；「取消」结束进程并清理本次临时文件，不再自动重试。
- **已有文件不重复下载**：同名成品清晰度满足所选设置时直接复用；低于所选清晰度则另存唯一文件名重新下载，不覆盖旧文件。
- **1080P 优先 H.264**：兼容老电视、播放器和手机；1440P/4K 会按 YouTube 实际编码选择 VP9/AV1。
- **YouTube 1440P/4K 高清修复**：内置 `yt-dlp-ejs` 与 Deno 解 JS challenge；默认高分辨率客户端失败时自动轮换客户端组合重试；下载后校验实际分辨率，禁止静默降级到低清晰度。
- **断点续传**：网络中断后保留 `.part`，再点一次接着下。
- **代理可配**：YouTube 可走代理，B站默认直连；两个站点可使用不同的 cookies。
- **下载加速**：YouTube 1080P 及以上 HLS 可用时优先原生 16 分片并发；其余直链使用 aria2c 最多 16 连接（Windows、macOS 内置，Linux 用系统 aria2 包），多连接被中断时先降为 8 连接断点续传，仍失败再回退内置下载器。
- **三平台内置 Deno**：Windows / macOS / Linux 发布包都自带对应架构的 Deno 单文件可执行程序，无需用户另装。
- **下载阶段可见**：点击下载后状态列会显示准备格式、获取 HLS 分片列表、aria2c 连接、传递 cookies 等阶段；aria2c 下载通过本机 RPC 实时刷新进度、速度和剩余时间，不会长时间停在“准备中”或到结束才跳到 100%。
- **错误行内提示**：解析/下载失败直接在界面显示中文原因，不弹模态窗。
- **Linux / macOS 预览正常**：打包版补齐 Pillow Tk 依赖，封面缩略图可正常显示；Linux 窗口/任务栏使用 Plume 图标。
- **完全独立**：源码模式优先使用 `vendor/yt_dlp`；打包版内置 pip 收集的 yt-dlp，不依赖系统 Python 或 yt-dlp。

## 下载

前往 **[Releases](../../releases/latest)** 下载：

| 平台 | 文件 | 说明 |
|---|---|---|
| Windows | `plume-1.2.4-windows.zip` | 免安装便携版，解压后双击 `Plume.exe`；内置 ffmpeg、aria2c、Deno |
| macOS（Intel） | `plume-1.2.4-macos-x64.zip` | 解压得到 `Plume.app`，拖入“应用程序”；内置 ffmpeg、aria2c、Deno；Apple Silicon 走 Rosetta 2 |
| Linux（amd64） | `plume_1.2.4_amd64.deb` | `sudo apt install ./plume_1.2.4_amd64.deb`；安装到 `/opt/plume`，系统依赖 `ffmpeg`、`aria2`、`xdg-utils`，内置 Deno |

> Windows exe 与 macOS App 未做代码签名，首次运行可能被 SmartScreen / Gatekeeper 拦截：Windows 点“更多信息 → 仍要运行”，macOS 右键 App → 打开。
>
> Release 同时附带 `SHA256SUMS.txt` 供校验。也可以直接克隆本仓库，按下面的“源码运行”操作。

---

## Windows：源码运行

> 不想装 Python？直接下载 Release 里的 `plume-1.2.4-windows.zip`，解压双击 `Plume.exe` 即可。以下是从源码运行/二次打包的步骤。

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
- `bin/aria2c.exe` 存在时会自动启用加速，不存在则退回内置下载器；
- 要下载 YouTube 1440P/4K，源码模式建议安装 Deno（`winget install DenoLand.Deno` 或把 `deno.exe` 放进 `bin\`）；发布包已内置。

### 5. 打包成 exe（可选）

Windows 上安装 PyInstaller 后执行：

```bat
py -m pip install pyinstaller pillow "yt-dlp[default]"
py -m PyInstaller --noconfirm --clean --windowed --name Plume --icon AppIcon.ico ^
  --collect-all yt_dlp ^
  --collect-all yt_dlp_ejs ^
  --hidden-import optparse ^
  --hidden-import PIL._tkinter_finder ^
  --hidden-import PIL.ImageTk ^
  --hidden-import PIL._imagingtk ^
  --add-data "AppIcon.ico;." ^
  --add-binary "bin/aria2c.exe;bin" ^
  --add-binary "bin/deno.exe;bin" ^
  --add-data "bin/cacert.pem;bin" ^
  --add-binary "bin/ffmpeg.exe;bin" ^
  --add-binary "bin/ffprobe.exe;bin" ^
  --add-data "bin/ffmpeg-LICENSE.txt;bin" ^
  downloader_gui.py
```

> 先把 `ffmpeg.exe` / `ffprobe.exe` / `deno.exe` 放进 `bin\`，或直接从 Release 下载已内置这些工具的完整包。

生成在 `dist\Plume\`。把整个目录压缩后即可分发；目标电脑不需要安装 Python。

> 注意：PyInstaller 不能跨平台打包。Windows 的 exe 必须在 Windows 上生成，macOS 的 `.app` 必须在 macOS 上生成，Linux 的 `.deb` 必须在 Linux 上生成。

---

## macOS：安装包 / 源码运行

### 方案 A：发布包（推荐给普通用户）

1. 从 [Releases](../../releases/latest) 下载 `plume-1.2.4-macos-x64.zip`；
2. 解压得到 `Plume.app`，拖到“应用程序”文件夹；
3. 首次打开若提示“无法验证开发者”：右键 App → **打开** → 再点“打开”。也可以在终端执行 `xattr -cr /Applications/Plume.app`。

当前发布包是 **Intel x86_64** 版本（`Plume.app` 内置 ffmpeg、aria2c、Deno）。Apple Silicon（M 系列）首次运行会提示安装 **Rosetta 2**，点“安装”即可。详细说明见 [docs/INSTALL-macOS.txt](docs/INSTALL-macOS.txt)。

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

脚本会自动安装 PyInstaller、准备 ffmpeg / aria2c、下载 Deno，并在 `dist/` 生成 `Plume.app`。目标 Mac 不需要安装 Python。

> 在 Apple Silicon Mac 上执行，生成的就是 arm64 版本；在 Intel Mac 上执行，生成的是 x86_64 版本。当前官方发布包只提供 Intel x86_64。

---

## Linux：.deb 安装 / 源码运行

### 方案 A：.deb 安装包（Debian / Ubuntu，amd64）

```bash
sudo apt install ./plume_1.2.4_amd64.deb
```

安装后：

- 程序位于 `/opt/plume`，命令 `plume` 可直接启动；
- 应用菜单中会出现 **Plume**；
- 自动安装依赖 `ffmpeg`、`aria2`、`xdg-utils`；
- 内置 Deno，位于程序资源目录中。

卸载：`sudo apt remove plume`。

### 方案 B：源码运行

需要 Python 3.10+（带 Tkinter）和 ffmpeg：

```bash
sudo apt install python3 python3-tk ffmpeg aria2 xdg-utils
python3 -m pip install -r requirements.txt
python3 downloader_gui.py
```

### 方案 C：本地打包 .deb

```bash
./build_linux_deb.sh
```

输出 `dist/plume_1.2.4_amd64.deb`。详细说明见 [docs/BUILD.md](docs/BUILD.md)。

---

## 使用

1. 复制视频链接（YouTube、B站或 yt-dlp 支持的其他站点）；
2. 粘贴到“链接”框，程序会自动解析；
3. 选择清晰度（默认 1080P）；
4. 点“下载这个视频”。

下载完成后，底部会显示文件路径，点一下即可打开；双击右侧队列里的行也能打开文件。

### 代理

- Windows 默认 `127.0.0.1:10808`（v2rayN 常用）；
- macOS 默认 `127.0.0.1:7890`（Clash/ClashX 常用）；
- Linux 默认 `127.0.0.1:10808`。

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
| Windows exe | `%APPDATA%\VideoDownloader\config.json`（Plume 沿用旧目录，升级不丢设置） |
| macOS | `~/Library/Application Support/VideoDownloader/config.json` |
| Linux | `~/.config/VideoDownloader/config.json` |

删除配置文件即可恢复默认（不会删除已下载的视频）。

---

## 项目结构

```text
video-downloader/
├─ downloader_gui.py           # 主程序（Windows / macOS / Linux 共用）
├─ 启动下载器.bat               # Windows 源码启动器
├─ 启动下载器.command           # macOS 源码启动器
├─ build_mac.command           # macOS 一键打包 .app
├─ build_linux_deb.sh          # Linux 一键打包 .deb
├─ video_downloader.spec       # macOS PyInstaller 配置
├─ video_downloader_linux.spec # Linux PyInstaller 配置
├─ AppIcon.ico                 # Windows exe / 窗口图标
├─ make_icon.py                # 从 PlumeIcon.png 生成 AppIcon.png / .icns
├─ make_icon_windows.py        # 从 PlumeIcon.png 生成 AppIcon.ico
├─ requirements.txt            # 运行依赖
├─ .github/workflows/
│  ├─ build-windows.yml        # Windows CI（仅构建，不发 Release）
│  └─ release.yml              # 三平台统一构建并发布 Release
├─ vendor/yt_dlp/              # 随包携带的 yt-dlp
├─ vendor/yt_dlp_ejs/          # YouTube JS challenge 脚本
├─ vendor/aria2c               # macOS 内置 aria2c 1.37.0
├─ bin/
│  ├─ aria2c.exe               # Windows 可选加速器
│  ├─ cacert.pem               # aria2c 证书
│  └─ ffmpeg-LICENSE.txt       # CI 构建时生成
├─ assets/
│  ├─ AppIcon.png              # 由 PlumeIcon.png 生成
│  └─ PlumeIcon.png            # Plume 图标源
└─ docs/
   ├─ BUILD.md
   ├─ CHANGELOG.md
   └─ INSTALL-macOS.txt
```

---

## 开发与打包

### 依赖

```bash
python3 -m pip install -r requirements.txt
```

`requirements.txt` 包含 `pillow` 和 `yt-dlp[default]`；程序优先使用 `vendor/yt_dlp`，所以不装 yt-dlp 也能运行。

### 更新 yt-dlp

```bash
python3 -m pip install --upgrade --target vendor yt-dlp
python3 -m pip install --upgrade --target vendor "yt-dlp[default]"
```

更新后建议删除 `vendor/yt_dlp/__pycache__`，再运行一次程序确认解析正常。

### 打包

- macOS：`./build_mac.command` → `dist/Plume.app`
- Linux：`./build_linux_deb.sh` → `dist/plume_1.2.4_amd64.deb`
- Windows / 三平台统一发布：由 GitHub Actions 的 `release.yml` 在推送 `v*` 标签时自动完成。

详细说明见 [docs/BUILD.md](docs/BUILD.md)。

---

## 常见问题

**Q：提示“未找到 ffmpeg”**  
A：安装 ffmpeg，或在“设置”里指定 ffmpeg 所在目录。720P 及以下通常不需要 ffmpeg。Linux 可执行 `sudo apt install ffmpeg`。

**Q：提示“缺少 Tkinter”**  
A：Windows/macOS 安装 python.org 的官方 Python；macOS Homebrew 用户执行 `brew install python-tk`；Ubuntu/Debian 执行 `sudo apt install python3-tk`。

**Q：macOS 提示“无法打开，因为无法验证开发者”**  
A：右键 App → 打开；或执行 `xattr -cr /Applications/Plume.app`。

**Q：YouTube 只有 1080P，没有 1440P/4K？**

A：确认使用 v1.2.4 发布包（内置 Deno 与 yt-dlp-ejs）。新版会自动轮换客户端组合重试并争取带 HLS 的完整格式列表；源码模式建议安装 Deno（或把 deno 放到 `build_bin/`、PATH），并确认 `vendor/yt_dlp_ejs` 存在。

**Q：YouTube 提示“Sign in to confirm you're not a bot”，但浏览器能正常看？**

A：浏览器通常带着已登录的 YouTube cookies，而工具默认是未登录会话。先在设置里导入浏览器导出的 YouTube `cookies.txt`；若仍失败，再换代理节点。代理地址直接填 `127.0.0.1:端口`（例如 Clash Verge 默认混合端口 `7897`，v2rayN 默认 `10808`），不要带 `http://` 前缀。v1.2.4 会自动轮换多个客户端组合重试，但不能绕过 YouTube 对出口 IP 的登录验证。

**Q：B站只能下 480P/720P**  
A：未登录时 B站只给低清晰度。在设置里配置 B站 cookies（大会员账号可下 1080P+）。

**Q：支持播放列表/频道批量下载吗？**  
A：不支持。这是刻意设计，避免误拉大量视频。粘贴合集/频道链接会被拦下并提示。

**Q：Windows 上双击 bat 一闪而过？**  
A：在 cmd 里运行 `启动下载器.bat` 查看报错；通常是没装 Python，或 Python 没加入 PATH。

**Q：Linux 上安装 deb 时提示缺少依赖？**

A：先执行 `sudo apt update`，再用 `sudo apt install ./plume_1.2.4_amd64.deb` 让 apt 自动补齐依赖。

---

## 第三方组件

- [yt-dlp](https://github.com/yt-dlp/yt-dlp) — Unlicense
- [yt-dlp-ejs](https://github.com/yt-dlp/yt-dlp-ejs) — Unlicense
- [Deno](https://github.com/denoland/deno) — MIT
- [aria2](https://github.com/aria2/aria2) — GPL-2.0
- [FFmpeg](https://ffmpeg.org/) — LGPL/GPL（取决于构建）
- [Pillow](https://python-pillow.org/) — HPND
- [Python](https://www.python.org/) — PSF License
- [Tcl/Tk](https://www.tcl.tk/) — BSD-style

发布包中如包含上述二进制，请同时遵守对应许可证。详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

## License

本项目代码采用 [MIT License](LICENSE)。
