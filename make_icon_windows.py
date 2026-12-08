# -*- coding: utf-8 -*-
"""Build the Windows multi-size AppIcon.ico from assets/PlumeIcon.png."""
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "assets" / "PlumeIcon.png"
DST = ROOT / "AppIcon.ico"
SIZES = [(16, 16), (20, 20), (24, 24), (32, 32), (40, 40), (48, 48),
         (60, 60), (64, 64), (72, 72), (80, 80), (96, 96), (128, 128), (256, 256)]


def main():
    if not SRC.is_file():
        raise SystemExit(f"missing source image: {SRC}")
    image = Image.open(SRC).convert("RGBA")
    image.save(DST, format="ICO", sizes=SIZES)
    print(f"wrote {DST} ({DST.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
