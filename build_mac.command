#!/bin/bash
# 视频下载器 · macOS 一键打包成独立 .app
# 生成的 .app 自带 Python、yt-dlp 和 ffmpeg，不依赖 macOS 上装没装 Python。
set -euo pipefail
cd "$(dirname "$0")"

APP_NAME="视频下载器"
VENV=".build-venv"

say() { printf "\n\033[1;36m==> %s\033[0m\n" "$1"; }
die() {
  printf "\n\033[1;31m❌ %s\033[0m\n" "$1"
  echo "（按回车关闭窗口）"
  read -r _
  exit 1
}

say "视频下载器 · macOS 一键打包"
echo "机器架构：$(uname -m)  |  系统：$(sw_vers -productVersion 2>/dev/null || echo unknown)"

# 1) 找一个带 Tkinter 的 Python 3
PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
done
[ -n "$PY" ] || die "没有找到 Python 3。请先安装 https://www.python.org/downloads/macos/"
"$PY" -c "import tkinter" >/dev/null 2>&1 \
  || die "这个 Python 缺少 Tkinter。请安装 python.org 正式版，或 brew install python-tk"
echo "使用：${PY}（$("$PY" -c 'import sys; print(sys.version.split()[0])')）"

# 2) 打包用虚拟环境
say "准备打包环境"
if [ ! -x "$VENV/bin/python" ]; then
  "$PY" -m venv "$VENV"
fi
"$VENV/bin/python" -m pip install --upgrade pip wheel >/dev/null
"$VENV/bin/python" -m pip install pyinstaller pillow yt-dlp

# 3) ffmpeg：优先用系统的，没有就装静态版
say "准备 ffmpeg"
mkdir -p build_bin
FFMPEG="$(command -v ffmpeg || true)"
if [ -n "$FFMPEG" ]; then
  cp "$FFMPEG" build_bin/ffmpeg
  echo "使用系统 ffmpeg：$FFMPEG"
  FFPROBE="$(command -v ffprobe || true)"
  [ -n "$FFPROBE" ] && cp "$FFPROBE" build_bin/ffprobe || true
else
  echo "系统没有 ffmpeg，改用 imageio-ffmpeg 的静态版（只打包 ffmpeg，够用）"
  "$VENV/bin/python" -m pip install imageio-ffmpeg
  "$VENV/bin/python" - <<'PY'
import os, shutil
import imageio_ffmpeg
src = imageio_ffmpeg.get_ffmpeg_exe()
os.makedirs("build_bin", exist_ok=True)
shutil.copy2(src, "build_bin/ffmpeg")
os.chmod("build_bin/ffmpeg", 0o755)
print("已内置：", src)
PY
fi
chmod +x build_bin/ffmpeg 2>/dev/null || true

# 3.1) aria2c：随仓库携带官方 1.37.0 macOS 构建，用于多连接加速
say "准备 aria2c"
if [ -f vendor/aria2c ]; then
  cp vendor/aria2c build_bin/aria2c
  chmod +x build_bin/aria2c
  codesign --force --sign - build_bin/aria2c >/dev/null 2>&1 || true
  echo "已内置 aria2c：$PWD/vendor/aria2c"
else
  echo "⚠️  没有 vendor/aria2c，macOS 版将退回单连接下载"
fi

# 4) 图标（失败不影响打包）
say "生成图标"
"$VENV/bin/python" make_icon.py || echo "⚠️  图标生成失败，继续打包"

# 5) 打包
say "PyInstaller 打包（第一次大约 1~3 分钟）"
rm -rf build dist
"$VENV/bin/python" -m PyInstaller --noconfirm --clean video_downloader.spec

APP="dist/$APP_NAME.app"
[ -d "$APP" ] || die "打包失败：没有生成 $APP"

# 6) 去掉本机隔离属性，并做一次 ad-hoc 签名（PyInstaller 一般已签，失败可忽略）
say "收尾"
xattr -cr "$APP" 2>/dev/null || true
codesign --force --deep --sign - "$APP" >/dev/null 2>&1 \
  || codesign --force --sign - "$APP" >/dev/null 2>&1 || true

echo ""
echo "✅ 打包完成：$PWD/$APP"
echo "   大小：$(du -sh "$APP" | cut -f1)"
echo ""
echo "把这个 .app 拖到「应用程序」文件夹即可。"
echo "如果是通过聊天/网盘发给别人的 Mac，第一次打开请右键 → 打开。"
open -R "$APP" 2>/dev/null || true
