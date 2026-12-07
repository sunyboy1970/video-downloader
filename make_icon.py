#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 macOS 应用图标：AppIcon.icns（非 macOS 上只生成 AppIcon.png）。"""
import os
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw

SIZE = 1024
RESAMPLE = getattr(Image, "Resampling", Image).LANCZOS


def rounded_mask(size, radius):
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, size - 1, size - 1], radius=radius, fill=255)
    return mask


def make_base():
    top, bottom = (45, 106, 255), (122, 61, 235)
    grad = Image.new("RGB", (SIZE, SIZE))
    gd = ImageDraw.Draw(grad)
    for y in range(SIZE):
        t = y / (SIZE - 1)
        gd.line([(0, y), (SIZE, y)],
                fill=tuple(round(top[i] * (1 - t) + bottom[i] * t) for i in range(3)))

    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    img.paste(grad, (0, 0), rounded_mask(SIZE, 225))

    d = ImageDraw.Draw(img)
    white = (255, 255, 255, 246)
    cx = SIZE // 2
    # 下载箭头：竖杆 + 箭头 + 底部托盘
    d.rounded_rectangle([cx - 62, 232, cx + 62, 548], radius=44, fill=white)
    d.polygon([(cx - 156, 512), (cx + 156, 512), (cx, 704)], fill=white)
    d.rounded_rectangle([205, 762, 819, 820], radius=29, fill=white)

    # macOS Big Sur 之后的图标规范：内容四周留白（约 100/1024）
    inner = 824
    out = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    out.alpha_composite(img.resize((inner, inner), RESAMPLE), ((SIZE - inner) // 2,) * 2)
    return out


def main():
    img = make_base()
    img.save("AppIcon.png")
    print("已生成 AppIcon.png")

    if sys.platform != "darwin" or shutil.which("iconutil") is None:
        print("非 macOS 环境：跳过 .icns（在 Mac 上打包时会自动生成）")
        return

    iconset = "AppIcon.iconset"
    shutil.rmtree(iconset, ignore_errors=True)
    os.makedirs(iconset, exist_ok=True)
    for px, name in [
        (16, "16x16"), (32, "16x16@2x"), (32, "32x32"), (64, "32x32@2x"),
        (128, "128x128"), (256, "128x128@2x"), (256, "256x256"),
        (512, "256x256@2x"), (512, "512x512"), (1024, "512x512@2x"),
    ]:
        img.resize((px, px), RESAMPLE).save(os.path.join(iconset, f"icon_{name}.png"))
    subprocess.run(["iconutil", "-c", "icns", iconset, "-o", "AppIcon.icns"], check=True)
    shutil.rmtree(iconset, ignore_errors=True)
    print("已生成 AppIcon.icns")


if __name__ == "__main__":
    main()
