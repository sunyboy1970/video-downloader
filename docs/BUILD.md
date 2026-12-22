# 构建与发布

## 通用要求

- Python 3.11+（带 Tkinter；yt-dlp 2026.12.12 要求 Python 3.11+）
- 源码运行可使用仓库自带的 `vendor/yt_dlp` 与 `vendor/yt_dlp_ejs`。
- 打包版由 PyInstaller 收集 pip 安装的 `yt-dlp[default]`（包含 `yt-dlp-ejs`）；三平台发布包都必须内置 Deno。
- 当前版本：`1.2.2`；Deno 版本：`v2.9.9`。

## GitHub Actions 发布（推荐）

统一流水线位于 `.github/workflows/release.yml`，触发方式：

- 推送 `v*` 标签（如 `v1.2.2`）；
- 或在 Actions 页面手动运行 `Release Plume (Windows / macOS / Linux)`，输入已存在的 tag。

流水线包含四个 job：

1. `build-windows`（`windows-latest`）：下载 gyan.dev ffmpeg 与 Deno Windows 版，PyInstaller 打包，冒烟测试 `Plume.exe --ytdlp --version` 与内置 Deno，产出 `plume-1.2.2-windows.zip`。
2. `build-macos`（`macos-15-intel`）：安装 python.org 带 Tk 的 Python 3.12，运行 `build_mac.command`，冒烟测试 `--ytdlp --version` 与内置 Deno/ffmpeg，用 `ditto` 打包 `plume-1.2.2-macos-x64.zip`。
3. `build-linux`（`ubuntu-22.04`）：通过 deadsnakes PPA 安装带 Tk 的 Python 3.12 与 `libpython3.12`（yt-dlp 2026.12.12 要求 Python 3.11+，PyInstaller 需要共享库），运行 `build_linux_deb.sh`，解包检查 `.deb` 并冒烟测试 `--ytdlp --version` 与内置 Deno，产出 `plume_1.2.2_amd64.deb`。
4. `release`：下载三平台 artifact，生成 `SHA256SUMS.txt`，用 `softprops/action-gh-release` 附加到同一个 Release。

`.github/workflows/build-windows.yml` 仅用于 CI / 手动验证 Windows 构建，不再监听标签，也不创建 Release。

## Windows

### 源码运行

```bat
python downloader_gui.py
```

或双击 `启动下载器.bat`。

### 打包为便携目录

```bat
py -m pip install pyinstaller pillow "yt-dlp[default]"
:: 把 ffmpeg.exe、ffprobe.exe、deno.exe 放进 bin\（本地打包时准备，不提交进 git）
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

输出：`dist\Plume\`。

图标由 `make_icon_windows.py` 从 `assets/PlumeIcon.png` 生成 `AppIcon.ico`；exe 图标和 Tk 窗口图标都用它。

说明：

- PyInstaller 不能跨平台，Windows exe 必须在 Windows 上构建。
- 1080p 是分离的视频流+音频流，**必须有 ffmpeg 才能合并**；打包版已内置，源码模式需自行安装或在设置里指定 `ffmpeg_dir`。
- `bin/ffmpeg.exe`、`bin/ffprobe.exe`、`bin/deno.exe` 不提交进 git（体积大）；CI 自动下载，本地打包自行放入。
- `bin/aria2c.exe` 可选；删掉也能运行，只是退回单连接。
- YouTube 1440P/4K 依赖 `--collect-all yt_dlp_ejs` 与 `bin/deno.exe`，缺一个都可能拿不到高清格式。

## macOS

### 一键打包 .app

```bash
./build_mac.command
```

脚本会：

1. 优先查找 python.org 框架版 Python，创建 `.build-venv`；
2. 安装 `pyinstaller`、`pillow`、`yt-dlp[default]`；
3. 查找系统 ffmpeg，或下载 imageio-ffmpeg 的静态版到 `build_bin/`；同时把 `vendor/aria2c` 复制到 `build_bin/`；
4. 按当前架构下载 Deno（x86_64 对应 `deno-x86_64-apple-darwin.zip`，arm64 对应 `deno-aarch64-apple-darwin.zip`）到 `build_bin/deno`；
5. 用 `make_icon.py` 从 `assets/PlumeIcon.png` 生成 `AppIcon.png` / `AppIcon.icns`；
6. 用 `video_downloader.spec` 打包 `dist/Plume.app`；
7. 做 ad-hoc 签名并清理隔离属性。

输出：`dist/Plume.app`（bundle id 保持 `com.agatha.videodownloader`，配置目录 `~/Library/Application Support/VideoDownloader`）。

### 发布压缩包

```bash
ditto -c -k --keepParent "dist/Plume.app" "dist/plume-1.2.2-macos-x64.zip"
```

说明：

- 当前官方发布只提供 Intel x86_64（`macos-15-intel` 构建），Apple Silicon 走 Rosetta 2。
- 旧版 `.pkg` 流程已不再用于 1.2.2 发布；仓库不包含签名证书，如需 pkg 请自行用 `pkgbuild` / `productbuild` 制作并禁用 bundle relocation。
- `vendor/aria2c` 是 macOS x86_64 二进制。

## Linux

### 源码运行

```bash
sudo apt install python3 python3-tk ffmpeg aria2 xdg-utils
python3 -m pip install -r requirements.txt
python3 downloader_gui.py
```

### 打包 .deb（amd64）

```bash
./build_linux_deb.sh
```

脚本会：

1. 找到带 Tkinter 的 Python 3（也可用 `PYTHON=/path/to/python3` 指定），创建 `.build-linux-venv`；
2. 安装 `pyinstaller`、`pillow`、`yt-dlp[default]`；
3. 下载 Deno Linux x86_64（`deno-x86_64-unknown-linux-gnu.zip`）到 `build_bin/deno` 并校验可执行；
4. 用 `video_downloader_linux.spec` 打包 `dist/Plume/`；
5. 组装 `pkgroot/`：
   - `/opt/plume/`：PyInstaller onedir 内容（含内置 Deno、`assets/PlumeIcon.png`）；
   - `/usr/bin/plume`：指向 `/opt/plume/Plume` 的符号链接；
   - `/usr/share/applications/plume.desktop`：桌面菜单项；
   - `/usr/share/icons/hicolor/512x512/apps/plume.png`：Plume 图标；
   - `/usr/share/doc/plume/`：LICENSE、CHANGELOG、THIRD_PARTY_NOTICES。
6. 用 `dpkg-deb --root-owner-group --build` 生成 `dist/plume_1.2.2_amd64.deb`。

依赖声明：`ffmpeg`、`aria2`、`xdg-utils` 及常见 X11/Tk 运行库（`libx11-6`、`libxext6`、`libxft2`、`libxrender1`、`libxss1`、`libxi6`、`libfontconfig1`、`libfreetype6`）。Linux 包不内置 ffmpeg/aria2c，使用系统包。

### 本地验证

```bash
dpkg-deb -I dist/plume_1.2.2_amd64.deb
rm -rf /tmp/plume-deb && mkdir -p /tmp/plume-deb
dpkg-deb -x dist/plume_1.2.2_amd64.deb /tmp/plume-deb
/tmp/plume-deb/opt/plume/Plume --ytdlp --version
find /tmp/plume-deb/opt/plume -type f -name deno -exec {} --version \;
```

## 发布检查清单

- [ ] `python3 -m py_compile downloader_gui.py`
- [ ] `git diff --check` 无空白错误
- [ ] 源码模式能启动，能解析一个测试链接
- [ ] `vendor/yt_dlp/version.py` 版本符合预期；`vendor/yt_dlp_ejs` 存在且被打包
- [ ] Windows 包 `_internal\bin` 内含 `ffmpeg.exe`、`ffprobe.exe`、`aria2c.exe`、`deno.exe`
- [ ] Windows `Plume.exe --ytdlp --version` 正常
- [ ] macOS `Plume.app/Contents/MacOS/Plume --ytdlp --version` 正常，包内含 `deno` 与 `ffmpeg`
- [ ] Linux `Plume --ytdlp --version` 正常，包内含 `deno`，`.deb` 可解包且依赖声明正确
- [ ] 不把 `config.json`、cookies、日志、`dist/`、`build/`、`pkgroot/`、`.build-*venv/` 提交进仓库
- [ ] Release 附件包含：
  - `plume-1.2.2-windows.zip`
  - `plume-1.2.2-macos-x64.zip`
  - `plume_1.2.2_amd64.deb`
  - `SHA256SUMS.txt`
- [ ] 更新 README / CHANGELOG 中的版本号与下载链接
- [ ] 配置目录 / bundle id 保持 `VideoDownloader` / `com.agatha.videodownloader`
