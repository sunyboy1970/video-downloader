#!/bin/bash
# 视频下载器 · macOS 双击启动（源码模式，不需要打包）
# 首次运行会自动创建虚拟环境，之后秒开。
set -u
cd "$(dirname "$0")" || exit 1

APP_NAME="视频下载器"
SUPPORT="$HOME/Library/Application Support/VideoDownloader"
VENV="$SUPPORT/venv"
LOG="$SUPPORT/launcher.log"
mkdir -p "$SUPPORT" 2>/dev/null || true

fail() {
  echo ""
  echo "❌ $1"
  echo ""
  echo "（按回车关闭窗口）"
  read -r _
  exit 1
}

# 1) 找 Python 3
PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
done
[ -n "$PY" ] || fail "没有找到 Python 3。请先安装：https://www.python.org/downloads/macos/"

# 2) Tkinter 检查（python.org 的安装包自带；Homebrew 版需要 brew install python-tk）
if ! "$PY" -c "import tkinter" >/dev/null 2>&1; then
  fail "这个 Python 缺少 Tkinter。请安装 python.org 的正式版 Python，或运行：brew install python-tk"
fi

# 3) 首次运行建虚拟环境
if [ ! -x "$VENV/bin/python" ]; then
  echo "首次运行，正在创建运行环境（约 1 分钟）…"
  "$PY" -m venv "$VENV" >>"$LOG" 2>&1 || fail "创建虚拟环境失败，详见：$LOG"
fi

# 4) 安装依赖：失败也继续（程序自带 yt-dlp，只影响封面图）
if ! "$VENV/bin/python" -c "import PIL" >/dev/null 2>&1; then
  echo "正在安装 Pillow（用于显示封面图）…"
  "$VENV/bin/python" -m pip install --quiet --upgrade pip >>"$LOG" 2>&1 || true
  "$VENV/bin/python" -m pip install --quiet "pillow>=10" >>"$LOG" 2>&1 \
    || echo "⚠️  Pillow 安装失败：封面图不显示，下载功能不受影响。"
fi

# 5) ffmpeg 提示
if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "⚠️  没找到 ffmpeg：1080P 及以上需要它合并音视频。"
  echo "    安装：brew install ffmpeg（或在程序「设置」里指定目录）"
  echo ""
fi

"$VENV/bin/python" downloader_gui.py
status=$?
if [ "$status" -ne 0 ]; then
  echo ""
  echo "程序异常退出（代码 $status）。把上面的报错发给我即可。"
  echo "（按回车关闭窗口）"
  read -r _
fi
exit "$status"
