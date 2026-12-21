#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 assets/PlumeIcon.png 生成应用图标：AppIcon.png，macOS 上同时生成 AppIcon.icns。"""
import os
import shutil
import subprocess
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "assets", "PlumeIcon.png")
DST_PNG = os.path.join(ROOT, "AppIcon.png")
SIZE = 1024
RESAMPLE = getattr(Image, "Resampling", Image).LANCZOS


def load_source():
    if not os.path.isfile(SRC):
        raise SystemExit(f"missing source image: {SRC}")
    img = Image.open(SRC).convert("RGBA")
    if img.size != (SIZE, SIZE):
        img = img.resize((SIZE, SIZE), RESAMPLE)
    return img


def main():
    img = load_source()
    img.save(DST_PNG)
    print(f"已生成 AppIcon.png（来源：{os.path.relpath(SRC, ROOT)}）")

    if sys.platform != "darwin" or shutil.which("iconutil") is None:
        print("非 macOS 环境：跳过 .icns（在 Mac 上打包时会自动生成）")
        return

    iconset = os.path.join(ROOT, "AppIcon.iconset")
    shutil.rmtree(iconset, ignore_errors=True)
    os.makedirs(iconset, exist_ok=True)
    for px, name in [
        (16, "16x16"), (32, "16x16@2x"), (32, "32x32"), (64, "32x32@2x"),
        (128, "128x128"), (256, "128x128@2x"), (256, "256x256"),
        (512, "256x256@2x"), (512, "512x512"), (1024, "512x512@2x"),
    ]:
        img.resize((px, px), RESAMPLE).save(os.path.join(iconset, f"icon_{name}.png"))
    subprocess.run(
        ["iconutil", "-c", "icns", iconset, "-o", os.path.join(ROOT, "AppIcon.icns")],
        check=True,
    )
    shutil.rmtree(iconset, ignore_errors=True)
    print("已生成 AppIcon.icns")


if __name__ == "__main__":
    main()
