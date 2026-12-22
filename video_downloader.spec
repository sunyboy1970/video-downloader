# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：生成 Plume.app（macOS，onedir + .app 包）。"""
import os

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

# yt-dlp 是懒加载 extractor，必须把这些子模块都收进去
hiddenimports = collect_submodules("yt_dlp")
# YouTube 的 JS challenge（1440P/4K 需要）由 yt-dlp-ejs 提供，它的 .js 是数据文件
hiddenimports += collect_submodules("yt_dlp_ejs")
# 冻结后 ImageTk.PhotoImage 依赖该模块；PyInstaller 默认 hook 不会收进来
hiddenimports += ["PIL._tkinter_finder", "PIL.ImageTk", "PIL._imagingtk"]
datas = collect_data_files("yt_dlp_ejs")

# build_mac.command 会把 ffmpeg / ffprobe / aria2c / deno 放进 build_bin/
# Deno 用于解 YouTube JS challenge（1440P/4K 必需），缺失时构建直接失败
binaries = []
for _name in ("ffmpeg", "ffprobe", "aria2c", "deno"):
    _p = os.path.join("build_bin", _name)
    if os.path.isfile(_p):
        binaries.append((_p, "bin"))
if not os.path.isfile(os.path.join("build_bin", "deno")):
    raise SystemExit("missing build_bin/deno: 请先运行 build_mac.command 下载 Deno")

datas += [("assets/PlumeIcon.png", "assets")]

icon_file = "AppIcon.icns" if os.path.isfile("AppIcon.icns") else None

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
    icon=icon_file,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="Plume",
)

app = BUNDLE(
    coll,
    name="Plume.app",
    icon=icon_file,
    bundle_identifier="com.agatha.videodownloader",
    info_plist={
        "CFBundleName": "Plume",
        "CFBundleDisplayName": "Plume",
        "CFBundleShortVersionString": "1.2.1",
        "CFBundleVersion": "1.2.1",
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "11.0",
        "LSApplicationCategoryType": "public.app-category.utilities",
        "NSHumanReadableCopyright": "Plume · 基于 yt-dlp 的视频下载器",
    },
)
