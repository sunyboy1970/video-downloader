# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：生成 视频下载器.app（macOS，onedir + .app 包）。"""
import os

from PyInstaller.utils.hooks import collect_submodules

# yt-dlp 是懒加载 extractor，必须把这些子模块都收进去
hiddenimports = collect_submodules("yt_dlp")

# build_mac.command 会把 ffmpeg 放进 build_bin/
binaries = []
for _name in ("ffmpeg", "ffprobe", "aria2c"):
    _p = os.path.join("build_bin", _name)
    if os.path.isfile(_p):
        binaries.append((_p, "bin"))

icon_file = "AppIcon.icns" if os.path.isfile("AppIcon.icns") else None

a = Analysis(
    ["downloader_gui.py"],
    pathex=[],
    binaries=binaries,
    datas=[],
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
    name="视频下载器",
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
    icon=icon_file,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="视频下载器",
)

app = BUNDLE(
    coll,
    name="视频下载器.app",
    icon=icon_file,
    bundle_identifier="com.agatha.videodownloader",
    info_plist={
        "CFBundleName": "视频下载器",
        "CFBundleDisplayName": "视频下载器",
        "CFBundleShortVersionString": "1.0.2",
        "CFBundleVersion": "1.0.2",
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "11.0",
        "LSApplicationCategoryType": "public.app-category.utilities",
        "NSHumanReadableCopyright": "基于 yt-dlp 的视频下载器",
    },
)
