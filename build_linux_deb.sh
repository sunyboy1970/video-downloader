#!/bin/bash
# Plume · Linux 一键打包 .deb（amd64）
# 生成 /opt/plume（PyInstaller onedir，内置 Deno），系统依赖 ffmpeg / aria2 / xdg-utils。
set -euo pipefail
cd "$(dirname "$0")"

APP_VERSION="1.2.0"
DENO_VERSION="v2.9.9"
ARCH="amd64"
VENV=".build-linux-venv"
PKG="plume"
OUT="dist/plume_${APP_VERSION}_${ARCH}.deb"

say() { printf "\n\033[1;36m==> %s\033[0m\n" "$1"; }
die() { printf "\n\033[1;31m❌ %s\033[0m\n" "$1"; exit 1; }

say "Plume ${APP_VERSION} · Linux .deb 打包"
echo "机器架构：$(uname -m)  |  系统：$(uname -sr)"

command -v dpkg-deb >/dev/null 2>&1 || die "缺少 dpkg-deb（Debian/Ubuntu: sudo apt install dpkg-dev）"
command -v curl >/dev/null 2>&1 || die "缺少 curl（sudo apt install curl）"

# 1) 找一个带 Tkinter 的 Python 3
PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  for c in python3.13 python3.12 python3.11 python3.10 python3; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c "import tkinter" >/dev/null 2>&1; then
      PY="$c"; break
    fi
  done
fi
[ -n "$PY" ] || die "没有找到带 Tkinter 的 Python 3（Ubuntu: sudo apt install python3 python3-tk python3-venv）"
"$PY" -c "import tkinter" >/dev/null 2>&1 || die "$PY 缺少 Tkinter（Ubuntu: sudo apt install python3-tk）"
echo "使用：${PY}（$("$PY" -c 'import sys; print(sys.version.split()[0])')）"

# 2) 打包用虚拟环境
say "准备打包环境"
if [ ! -x "$VENV/bin/python" ]; then
  "$PY" -m venv "$VENV"
fi
"$VENV/bin/python" -m pip install --upgrade pip wheel >/dev/null
"$VENV/bin/python" -m pip install pyinstaller pillow "yt-dlp[default]>=2026.12.12"

# 3) Deno（x86_64 单文件，YouTube 1440P/4K 的 JS challenge 需要它，必须内置）
say "准备 Deno ${DENO_VERSION}"
mkdir -p build_bin
if [ ! -x build_bin/deno ]; then
  DENO_URL="https://dl.deno.land/release/${DENO_VERSION}/deno-x86_64-unknown-linux-gnu.zip"
  echo "下载：$DENO_URL"
  curl -fL --retry 3 --retry-delay 2 -o build_bin/deno.zip "$DENO_URL" \
    || die "Deno 下载失败"
  "$VENV/bin/python" - <<'PY'
import os, zipfile
with zipfile.ZipFile("build_bin/deno.zip") as z:
    z.extractall("build_bin")
os.chmod("build_bin/deno", 0o755)
PY
  rm -f build_bin/deno.zip
fi
chmod +x build_bin/deno
./build_bin/deno --version | head -1

# 4) 图标（由 make_icon.py 从 assets/PlumeIcon.png 生成）
say "生成图标"
"$VENV/bin/python" make_icon.py || true

# 5) PyInstaller 打包（onedir）
say "PyInstaller 打包（第一次大约 1~3 分钟）"
rm -rf build dist
"$VENV/bin/python" -m PyInstaller --noconfirm --clean video_downloader_linux.spec
[ -x dist/Plume/Plume ] || die "打包失败：没有生成 dist/Plume/Plume"

# 6) 组装 .deb 目录树
say "组装 .deb"
rm -rf pkgroot
install -d pkgroot/DEBIAN \
  pkgroot/opt/plume \
  pkgroot/usr/bin \
  pkgroot/usr/share/applications \
  pkgroot/usr/share/icons/hicolor/512x512/apps \
  pkgroot/usr/share/doc/plume

cp -a dist/Plume/. pkgroot/opt/plume/
ln -s ../opt/plume/Plume pkgroot/usr/bin/plume

"$VENV/bin/python" - <<'PY'
from PIL import Image
img = Image.open("assets/PlumeIcon.png").convert("RGBA")
img.resize((512, 512), getattr(Image, "Resampling", Image).LANCZOS).save(
    "pkgroot/usr/share/icons/hicolor/512x512/apps/plume.png")
PY

cat > pkgroot/usr/share/applications/plume.desktop <<'EOF'
[Desktop Entry]
Type=Application
Name=Plume
Comment=Plume - YouTube / Bilibili 视频下载器
Exec=/opt/plume/Plume %U
Icon=plume
Terminal=false
Categories=AudioVideo;Video;Network;
StartupWMClass=Plume
EOF

cp THIRD_PARTY_NOTICES.md pkgroot/usr/share/doc/plume/THIRD_PARTY_NOTICES.md
cp LICENSE pkgroot/usr/share/doc/plume/LICENSE
cp docs/CHANGELOG.md pkgroot/usr/share/doc/plume/CHANGELOG.md
chmod 644 pkgroot/usr/share/doc/plume/*

INSTALLED_KB="$(du -sk pkgroot/opt/plume | cut -f1)"
cat > pkgroot/DEBIAN/control <<EOF
Package: ${PKG}
Version: ${APP_VERSION}
Section: video
Priority: optional
Architecture: ${ARCH}
Depends: ffmpeg, aria2, xdg-utils, libc6, libx11-6, libxext6, libxft2, libxrender1, libxss1, libxi6, libfontconfig1, libfreetype6
Installed-Size: ${INSTALLED_KB}
Maintainer: Plume <noreply@users.noreply.github.com>
Description: Plume - YouTube / Bilibili 视频下载器
 基于 yt-dlp 的桌面视频下载器：粘贴链接自动解析，只下载当前视频，
 自动匹配简体中文字幕，1080P 优先 H.264，支持 1440P/4K、断点续传、
 代理与 cookies。内置 Deno 以解析 YouTube JS challenge。
EOF

cat > pkgroot/DEBIAN/postinst <<'EOF'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -q -t /usr/share/icons/hicolor || true
fi
exit 0
EOF
cp pkgroot/DEBIAN/postinst pkgroot/DEBIAN/postrm
chmod 755 pkgroot/DEBIAN/postinst pkgroot/DEBIAN/postrm

# 7) 打包
say "生成 ${OUT}"
dpkg-deb --root-owner-group --build pkgroot "$OUT" >/dev/null
rm -rf pkgroot
ls -lh "$OUT"
echo "✅ 打包完成：$PWD/$OUT"
