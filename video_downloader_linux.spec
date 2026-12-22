# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：生成 Linux onedir 版 Plume（供 .deb 使用）。"""
import os

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

# yt-dlp 是懒加载 extractor，必须把这些子模块都收进去
hiddenimports = collect_submodules("yt_dlp")
# YouTube 的 JS challenge（1440P/4K 需要）由 yt-dlp-ejs 提供，它的 .js 是数据文件
hiddenimports += collect_submodules("yt_dlp_ejs")
hiddenimports += ["optparse"]
# Pillow 的 Tk 绑定：PyInstaller 的 hook-PIL 会排除 tkinter 相关模块，
# 冻结后创建 ImageTk.PhotoImage 会报 No module named 'PIL._tkinter_finder'，
# 导致 Linux/macOS 预览缩略图始终空白。
hiddenimports += ["PIL._tkinter_finder", "PIL.ImageTk", "PIL._imagingtk"]
datas = collect_data_files("yt_dlp_ejs")
datas += [("assets/PlumeIcon.png", "assets")]

# build_linux_deb.sh 会把 Deno 下载到 build_bin/deno，必须内置
binaries = []
_deno = os.path.join("build_bin", "deno")
if not os.path.isfile(_deno):
    raise SystemExit("missing build_bin/deno: 请先运行 build_linux_deb.sh 下载 Deno")
binaries.append((_deno, "bin"))

a = Analysis(
    ["downloader_gui.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # 这些用不到，排掉能显著减小体积
    excludes=["numpy", "pandas", "matplotlib", "scipy", "pytest", "setuptools"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Plume",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="Plume",
)
