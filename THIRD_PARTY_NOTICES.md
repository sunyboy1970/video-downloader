# 第三方组件与许可证

本项目自身代码采用 MIT License。发布包中可能包含以下第三方组件，它们各自保留原许可证。

## yt-dlp

- 项目：https://github.com/yt-dlp/yt-dlp
- 许可证：Unlicense（公共领域）
- 用途：视频解析与下载。
- 源码：https://github.com/yt-dlp/yt-dlp

`vendor/yt_dlp/` 是随项目携带的 yt-dlp 源码副本，版本号见 `vendor/yt_dlp/version.py`。

## yt-dlp-ejs

- 项目：https://github.com/yt-dlp/yt-dlp-ejs
- 许可证：Unlicense（公共领域）
- 用途：提供 YouTube JS challenge 求解脚本（1440P/4K 需要）。
- 源码：https://github.com/yt-dlp/yt-dlp-ejs

`vendor/yt_dlp_ejs/` 是随项目携带的源码副本；Windows / macOS / Linux 打包版也会将其数据文件打入应用。

## Deno

- 项目：https://github.com/denoland/deno
- 版本：v2.9.9
- 许可证：MIT License
- 用途：执行 yt-dlp-ejs 的 YouTube JS challenge，解析 1440P/4K 格式。
- 源码：https://github.com/denoland/deno
- 许可证全文：https://github.com/denoland/deno/blob/main/LICENSE.md

- Windows 打包版内置 `deno.exe`（x86_64-pc-windows-msvc）。
- macOS 发布版内置 `deno`（x86_64-apple-darwin）。
- Linux `.deb` 打包版内置 `deno`（x86_64-unknown-linux-gnu）。
- 上述可执行文件均来自 Deno 官方 GitHub Release，未做修改。

## aria2 / aria2c

- 项目：https://github.com/aria2/aria2
- 版本：1.37.0
- 许可证：GNU General Public License v2.0
- 用途：多连接下载加速（Windows 与 macOS 发布包内置；Linux `.deb` 依赖系统 `aria2` 包）。
- 源码：https://github.com/aria2/aria2/releases/tag/release-1.37.0
- 许可证全文：`vendor/aria2c-COPYING`，或 https://www.gnu.org/licenses/old-licenses/gpl-2.0.html

- `bin/aria2c.exe`：Windows 版可执行文件。
- `vendor/aria2c`：macOS x86_64 版，使用官方 1.37.0 源码、AppleTLS、精简依赖构建，仅链接 macOS 系统库（libz / Security / CoreFoundation / libc++），不依赖 Homebrew 动态库。构建参数见 `vendor/aria2c-BUILD.txt`。

若重新分发包含这些文件的安装包，请遵守 GPL-2.0，并提供对应源码获取方式。修改/重新编译后的二进制仍需以 GPL-2.0 分发。

## FFmpeg

- 项目：https://ffmpeg.org/
- 许可证：LGPL-2.1+ 或 GPL（取决于构建时启用的组件）
- 用途：合并音视频、内嵌字幕。
- 源码：https://ffmpeg.org/download.html

- Windows 1.0.2 起在 `bin/ffmpeg.exe` / `bin/ffprobe.exe` 内置 gyan.dev 的 essentials 构建（GPLv3），许可证随包放在 `bin/ffmpeg-LICENSE.txt`。
- macOS 发布包内置 FFmpeg（来自系统或 imageio-ffmpeg 静态构建）。
- Linux `.deb` 不内置 FFmpeg，依赖系统 `ffmpeg` 包。

若重新分发，请遵守对应构建的许可证，并提供源码获取方式（FFmpeg 源码：https://ffmpeg.org/download.html）。

## Pillow

- 项目：https://python-pillow.org/
- 许可证：HPND（Historical Permission Notice and Disclaimer）
- 用途：显示视频封面。

## Python

- 项目：https://www.python.org/
- 许可证：Python Software Foundation License
- 用途：运行时。

## Tcl/Tk

- 项目：https://www.tcl.tk/
- 许可证：BSD-style
- 用途：图形界面。

## PyInstaller

- 项目：https://pyinstaller.org/
- 许可证：GPL-2.0-or-later，附有允许打包专有程序的例外条款。
- 用途：生成独立可执行文件 / `.app` / Linux 目录包。

---

如果你重新分发本项目的二进制包，建议同时附上本文件，并保留各组件版权声明与许可证链接。
