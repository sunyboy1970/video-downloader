# 构建与发布

## 通用要求

- Python 3.10+
- 源码运行可使用仓库自带的 `vendor/yt_dlp`（没有时回退到系统 `yt-dlp`）。
- Windows 打包版由 PyInstaller 直接收集 pip 安装的 yt-dlp；打包机需要 `ffmpeg`/`ffprobe`（合并视频+音频）和 `aria2c`。

## Windows

### 源码运行

```bat
python downloader_gui.py
```

或双击 `启动下载器.bat`。

### 打包为便携目录

```bat
py -m pip install pyinstaller pillow yt-dlp
:: 把 ffmpeg.exe、ffprobe.exe 放进 bin\（本地打包时准备，不提交进 git）
py -m PyInstaller --noconfirm --clean --windowed --name Plume --icon AppIcon.ico ^
  --collect-all yt_dlp ^
  --hidden-import optparse ^
  --add-data "AppIcon.ico;." ^
  --add-binary "bin/aria2c.exe;bin" ^
  --add-binary "bin/ffmpeg.exe;bin" ^
  --add-binary "bin/ffprobe.exe;bin" ^
  --add-data "bin/cacert.pem;bin" ^
  --add-data "bin/ffmpeg-LICENSE.txt;bin" ^
  downloader_gui.py
```

输出：`dist\Plume\`。

图标由 `make_icon_windows.py` 从 `assets/PlumeIcon.png` 生成 `AppIcon.ico`；exe 图标和 Tk 窗口图标都用它。

也可以直接用 GitHub Actions 自动构建：推送 `v*` 标签（或手动运行 `Build Windows exe` workflow），Actions 会自动下载 ffmpeg、打包，并把 `plume-1.1.0-windows.zip` 附加到对应 Release。

说明：

- PyInstaller 不能跨平台，Windows exe 必须在 Windows 上构建。
- 1080p 是分离的视频流+音频流，**必须有 ffmpeg 才能合并**；打包版已内置，源码模式需自行安装或在设置里指定 `ffmpeg_dir`。
- `bin/ffmpeg.exe`、`bin/ffprobe.exe` 不提交进 git（体积大）；CI 从 gyan.dev 下载，本地打包自行放入。
- `bin/aria2c.exe` 可选；删掉也能运行，只是没有多连接加速。
- `--collect-all yt_dlp` 和 `--hidden-import optparse` 是 Windows 打包必需，避免 `No module named 'optparse'`。

## macOS

### 源码运行

```bash
python3 downloader_gui.py
```

或双击 `启动下载器.command`。

### 打包 .app

```bash
./build_mac.command
```

脚本会：

1. 创建 `.build-venv`；
2. 安装 `pyinstaller`、`pillow`；
3. 查找系统 ffmpeg，或下载 imageio-ffmpeg 的静态版到 `build_bin/`；同时把 `vendor/aria2c` 复制到 `build_bin/`；
4. 生成图标；
5. 用 `video_downloader.spec` 打包；
6. 做 ad-hoc 签名并清理隔离属性。

输出：`dist/视频下载器.app`。

### 生成 pkg

仓库不包含签名证书。制作 pkg 的参考流程：

```bash
# 1. 准备 payload 根目录
mkdir -p pkg-root/Applications
ditto "dist/视频下载器.app" "pkg-root/Applications/视频下载器.app"

# 2. 组件包（必须禁用 relocation，否则 Installer 会把 App 装到旧副本位置）
cat > component.plist <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<array>
  <dict>
    <key>BundleIsRelocatable</key><false/>
    <key>BundleIsVersionChecked</key><false/>
    <key>BundleOverwriteAction</key><string>upgrade</string>
    <key>RootRelativeBundlePath</key><string>Applications/视频下载器.app</string>
  </dict>
</array>
PLIST

pkgbuild --root pkg-root \
  --component-plist component.plist \
  --identifier com.agatha.videodownloader \
  --version 1.0.1 \
  --install-location / \
  视频下载器-component.pkg

# 3. 产品包（可配欢迎页/说明）
productbuild --distribution distribution.xml \
  --resources resources \
  --package-path . \
  video-downloader-1.0.1-macOS.pkg
```

构建后可用 `pkgutil --expand` 检查组件 `PackageInfo`，确认没有 `<relocate>` 条目。

未使用 Apple Developer ID 签名/公证的 pkg，在别的 Mac 上首次打开会被 Gatekeeper 拦截，需要右键“打开”或在“隐私与安全性”里放行。

## 发布检查清单

- [ ] `python -m py_compile downloader_gui.py`
- [ ] 源码模式能启动，能解析一个测试链接
- [ ] 源码模式 `vendor/yt_dlp/version.py` 版本符合预期；Windows 打包版 `Plume.exe --ytdlp --version` 正常
- [ ] Windows 包的 `_internal\bin` 内含 `ffmpeg.exe`、`ffprobe.exe`、`aria2c.exe`
- [ ] 不把 `config.json`、cookies、日志、`dist/`、`build/` 提交进仓库
- [ ] macOS pkg 内的 App 通过 `codesign --verify --deep --strict`
- [ ] Release 附件包含 pkg / zip / Windows exe zip
- [ ] 更新 README 中的版本号与下载链接
