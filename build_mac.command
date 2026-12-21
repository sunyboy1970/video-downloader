#!/bin/bash
# Plume · macOS 一键打包成独立 .app
# 生成的 .app 自带 Python、yt-dlp、ffmpeg、aria2c 和 Deno，不依赖 macOS 上装没装 Python。
set -euo pipefail
cd "$(dirname "$0")"

APP_NAME="Plume"
APP_VERSION="1.2.0"
DENO_VERSION="v2.9.9"
VENV=".build-venv"

say() { printf "\n\033[1;36m==> %s\033[0m\n" "$1"; }
die() {
  printf "\n\033[1;31m❌ %s \033[0m\n" "$1"
  echo "（按回车关闭窗口）"
  read -r _
  exit 1
}

say "Plume ${APP_VERSION} · macOS 一键打包"
echo "机器架构：$(uname -m)  |  系统：$(sw_vers -productVersion 2>/dev/null || echo unknown)"

# 1) 找一个带 Tkinter 的 Python 3（优先 python.org 官方框架版，自带 Tk）
PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  for c in \
    /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 \
    /Library/Frameworks/Python.framework/Versions/3.12/bin/python3 \
    /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 \
    /Library/Frameworks/Python.framework/Versions/3.10/bin/python3 \
    python3.13 python3.12 python3.11 python3.10 python3; do
    if command -v "$c" >/dev/null 2>&1 || [ -x "$c" ]; then PY="$c"; break; fi
  done
fi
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
"$VENV/bin/python" -m pip install pyinstaller pillow "yt-dlp[default]>=2026.12.12"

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

# 3.2) Deno：YouTube 1440P/4K 的 JS challenge 需要它，必须内置
say "准备 Deno ${DENO_VERSION}"
ARCH="$(uname -m)"
case "$ARCH" in
  x86_64)  DENO_ASSET="deno-x86_64-apple-darwin.zip" ;;
  arm64)   DENO_ASSET="deno-aarch64-apple-darwin.zip" ;;
  *) die "不支持的 macOS 架构：$ARCH" ;;
esac
if [ ! -x build_bin/deno ]; then
  DENO_URL="https://dl.deno.land/release/${DENO_VERSION}/${DENO_ASSET}"
  echo "下载：$DENO_URL"
  curl -fL --retry 3 --retry-delay 2 -o build_bin/deno.zip "$DENO_URL" \
    || die "Deno 下载失败"
  unzip -o -q build_bin/deno.zip -d build_bin
  rm -f build_bin/deno.zip
fi
chmod +x build_bin/deno
codesign --force --sign - build_bin/deno >/dev/null 2>&1 || true
./build_bin/deno --version | head -1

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
