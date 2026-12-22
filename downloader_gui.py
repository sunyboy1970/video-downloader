#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Plume —— 基于 yt-dlp 的图形界面

设计要点（按用户偏好）：
  * 粘贴 URL 自动开始解析，不点按钮
  * 只下载这一个视频，绝不展开频道/播放列表
  * 自动带简体中文字幕（zh-Hans），内嵌 + 外挂 .srt
  * 错误信息在行内黄色区域显示，不弹模态窗
  * 下载列表用 ttk.Treeview，双击行右侧预览
"""
import os
import sys
import re
import json
import queue
import shutil
import signal
import socket
import tempfile
import threading
import subprocess
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, font as tkfont
from pathlib import Path

# ---------- 平台适配（Windows / macOS / Linux） ----------
# 这份代码同时支持 Windows、macOS、Linux 源码运行，以及
# PyInstaller 打出来的 macOS .app / Linux 目录包（此时 sys.frozen 为 True）。
IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")
FROZEN = bool(getattr(sys, "frozen", False))

# 资源目录：源码运行时是脚本所在目录；打包后是 PyInstaller 的 _MEIPASS
SCRIPT_DIR = Path(__file__).resolve().parent
RES_DIR = Path(getattr(sys, "_MEIPASS", SCRIPT_DIR))


def apply_window_icon(window):
    """Windows 用 .ico；Linux 用不超过 128px 的 PNG 设置 _NET_WM_ICON；macOS 由 .app 图标决定。

    Tk 在 X11 上写 _NET_WM_ICON 时，过大的图（如 256/1024px）会静默失败、属性为空，
    桌面就把窗口显示成默认的齿轮图标。这里把源图缩到 128/64/32px 再交给 Tk。
    """
    if IS_MAC:
        return
    if IS_WIN:
        icon_path = RES_DIR / "AppIcon.ico"
        if not icon_path.is_file():
            icon_path = SCRIPT_DIR / "AppIcon.ico"
        if icon_path.is_file():
            try:
                window.iconbitmap(default=str(icon_path))
            except tk.TclError:
                pass
        return
    # Linux：Tk 支持 iconphoto，使用随包携带的 Plume PNG 图标
    for icon_path in (RES_DIR / "assets" / "PlumeIcon.png",
                      SCRIPT_DIR / "assets" / "PlumeIcon.png"):
        if not icon_path.is_file():
            continue
        try:
            base = tk.PhotoImage(file=str(icon_path))
            photos = []
            for target in (128, 64, 32):
                factor = max(1, int(round(max(base.width(), base.height()) / target)))
                try:
                    photos.append(base.subsample(factor))
                except tk.TclError:
                    pass
            photos = [p for p in photos if p.width() <= 128 and p.height() <= 128]
            if photos:
                window.iconphoto(True, *photos)
                # 同时保留源图与缩放图引用，防止被垃圾回收
                window._plume_icon_photos = [base] + photos
        except (tk.TclError, OSError):
            pass
        break


def configure_platform_fonts():
    """Linux 没有微软雅黑/苹方，启动时从系统已装字体里挑一个中文字体。"""
    global UI_FONT, MONO_FONT
    if not IS_LINUX:
        return
    try:
        available = set(tkfont.families())
    except tk.TclError:
        return
    for name in ("Noto Sans CJK SC", "Noto Sans SC", "Source Han Sans SC",
                 "WenQuanYi Micro Hei", "WenQuanYi Zen Hei",
                 "Droid Sans Fallback", "DejaVu Sans"):
        if name in available:
            UI_FONT = name
            break
    for name in ("Noto Sans Mono CJK SC", "Noto Sans Mono", "DejaVu Sans Mono",
                 "Liberation Mono", "Courier New"):
        if name in available:
            MONO_FONT = name
            break


def app_data_dir():
    """配置放用户可写目录：.app 包内部是只读的（而且改了会破坏签名）。"""
    if IS_MAC:
        base = Path.home() / "Library" / "Application Support" / "VideoDownloader"
    elif IS_WIN:
        # 老版本 Windows 把 config.json 放在程序目录，源码模式继续保持兼容
        base = SCRIPT_DIR if not FROZEN else (
            Path(os.environ.get("APPDATA", str(Path.home()))) / "VideoDownloader")
    else:
        base = Path.home() / ".config" / "VideoDownloader"
    try:
        base.mkdir(parents=True, exist_ok=True)
    except OSError:
        base = Path.home() / ".video-downloader"
        base.mkdir(parents=True, exist_ok=True)
    return base


# ---------- 让工具自带 yt_dlp（不依赖外部环境） ----------
_VENDOR = RES_DIR / "vendor"
# Windows 打包版用 PyInstaller 收集的 pip yt_dlp；若让 vendor 抢先进入 sys.path，
# 冻结环境里会缺模块（1.0.0 的 ModuleNotFoundError: optparse 就是这么来的）。
if _VENDOR.is_dir() and not (FROZEN and IS_WIN):
    sys.path.insert(0, str(_VENDOR))

# ---------- 配置 ----------
APP_VERSION = "1.2.4"
APP_TITLE = f"Plume · YouTube / B站 · v{APP_VERSION}"
HERE = SCRIPT_DIR
CONFIG_FILE = app_data_dir() / "config.json"
LOG_FILE = app_data_dir() / "last-download.log"

# 字体：macOS 用苹方，Windows 用微软雅黑，Linux 启动时在 configure_platform_fonts() 里探测
UI_FONT = "PingFang SC" if IS_MAC else ("Microsoft YaHei UI" if IS_WIN else "DejaVu Sans")
MONO_FONT = "Menlo" if IS_MAC else ("Consolas" if IS_WIN else "DejaVu Sans Mono")

DEFAULT_CONFIG = {
    # 留空 = 自动查找（.app 内置 bin/、PATH、/opt/homebrew/bin、/usr/local/bin）
    "ffmpeg_dir": "",
    "download_dir": str(Path.home() / "Downloads" / "视频"),
    # macOS 常见 Clash/ClashX 用 7890；Windows 常见 v2rayN 用 10808
    "proxy": "127.0.0.1:7890" if IS_MAC else "127.0.0.1:10808",
    "quality": "1080",
    "subs": True,
    "embed_subs": True,
    "use_proxy": True,
    "cookies_file": "",
    # B 站：国内直连更快、也更少风控；账号相关（1080P+/大会员/字幕）用独立 cookies
    "use_proxy_bilibili": False,
    "cookies_file_bili": "",
}

# ---------- 界面主题（参考 Motrix 2.x 的视觉语言） ----------
# 取色自 Motrix 的 globals.css 设计令牌：白底 + 中性灰 + 1px 细边框，
# 青色（chart-1）作为下载强调色，选中行用 #E4EBF3。
UI_BG = "#FFFFFF"
UI_SIDEBAR = "#FAFAFA"
UI_SOFT = "#F5F5F5"
UI_FG = "#0A0A0A"
UI_MUTED = "#737373"
UI_BORDER = "#E5E5E5"
UI_SELECT = "#E4EBF3"
UI_ACCENT = "#0BA8E6"
UI_ACCENT_HOVER = "#0284C7"
UI_ACCENT_SOFT = "#BAE6FD"
UI_SUCCESS = "#16A34A"
UI_DANGER = "#DC2626"

# ---------- 工具函数 ----------

def _filesystem_type(path):
    """Linux 上从 /proc/mounts 找最长挂载前缀对应的文件系统；其它平台返回空串。"""
    if not path or IS_WIN or IS_MAC:
        return ""
    try:
        target = os.path.realpath(str(path))
        best, best_fs = "", ""
        with open("/proc/mounts", "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                parts = line.split()
                if len(parts) < 3:
                    continue
                mp = parts[1].replace("\\040", " ")
                if (target == mp or target.startswith(mp.rstrip("/") + "/")) and len(mp) > len(best):
                    best, best_fs = mp, parts[2]
        return best_fs
    except OSError:
        return ""


def aria2_transfer_args(size_bytes=None, outdir=None, max_conns=None, rpc=None):
    """按 Motrix 的引擎调参思路生成 aria2c 传输参数（给 yt-dlp --downloader-args 用）。

    Motrix 会按文件大小、磁盘/文件系统决定 split、min-split-size、disk-cache、
    file-allocation；这里用“文件大小 + 挂载文件系统”做同样的调整，避免对
    小文件硬开 16 连接、在 APFS 或网络盘上做无意义的整文件预分配。
    """
    mb, gb = 1024 * 1024, 1024 ** 3
    size = size_bytes if isinstance(size_bytes, (int, float)) and size_bytes > 0 else None
    if size is None or size < 256 * mb:
        tier = "small"
    elif size < 4 * gb:
        tier = "medium"
    elif size < 20 * gb:
        tier = "large"
    else:
        tier = "huge"
    fs = _filesystem_type(outdir)
    network_fs = fs in ("nfs", "nfs4", "cifs", "smbfs", "smb3", "fuse.sshfs", "afp", "webdav")
    if network_fs:
        conns, min_split, cache = 2, 20 * mb, 16 * mb
    elif tier == "small":
        conns, min_split, cache = 16, 1 * mb, 32 * mb
    elif tier == "medium":
        conns, min_split, cache = 16, 4 * mb, 32 * mb
    elif tier == "large":
        conns, min_split, cache = 16, 10 * mb, 64 * mb
    else:
        conns, min_split, cache = 16, 20 * mb, 64 * mb
    # aria2c 的 --max-connection-per-server 上限是 16。YouTube 等站点对单连接
    # 限速明显（实测单连接约 0.5 MiB/s；8 连接约 3 MiB/s；16 连接可达 9 MiB/s），
    # 所以常规磁盘上统一用 16 连接；网络盘仍用 2 连接避免把 NAS 打满。
    conns = min(conns, 16)
    if max_conns:
        try:
            conns = max(1, min(conns, int(max_conns)))
        except (TypeError, ValueError):
            pass
    # 不预分配：falloc/prealloc 在磁盘紧张、FAT/exFAT/网络盘或异常退出后会留下
    # 长度等于全文件但内容为空壳的 .part，导致后续续传/改用内置下载器时出错。
    # aria2c 自己默认 --file-allocation=prealloc，yt-dlp 默认 none，这里显式 none。
    alloc = "none"
    args = (
        f"-x{conns} -s{conns} -k{min_split // mb}M --disk-cache={cache // mb}M "
        f"--file-allocation={alloc} --http-accept-gzip=false --remote-time=true "
        f"--connect-timeout=30 --timeout=30 --console-log-level=error "
        f"--retry-wait=2 --max-tries=10"
    )
    if rpc:
        port, secret = rpc
        args += (f" --enable-rpc=true --rpc-listen-all=false"
                 f" --rpc-listen-port={int(port)} --rpc-secret={secret}")
    return args


def aria_rpc_endpoint():
    """为 aria2c 挑一个仅本机可访问的临时 RPC 端口与随机密钥。"""
    port = None
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
    except OSError:
        port = None
    if not port:
        return None
    return port, os.urandom(8).hex()


def aria_rpc_request(method, params, port, secret, timeout=0.25):
    """调用本机 aria2c JSON-RPC；失败（服务尚未启动/已退出）返回 None。"""
    import urllib.request
    payload = json.dumps({
        "jsonrpc": "2.0", "id": "plume",
        "method": method,
        "params": [f"token:{secret}"] + list(params or []),
    }).encode("utf-8")
    req = urllib.request.Request(
        f"http://127.0.0.1:{int(port)}/jsonrpc", data=payload,
        headers={"Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception:
        return None
    return data.get("result") if isinstance(data, dict) else None


def aria_rpc_active(port, secret, timeout=0.25):
    """查询 aria2c RPC 当前活动任务的 (已完成字节, 总字节, 速度 B/s)。

    aria2c 的进度读数是块缓冲的：输出被重定向到管道时，进度行往往要等到
    缓冲满或进程退出才一起到达，界面看起来会从 0% 跳到 97% 甚至 100%。
    直接通过 aria2c 自己的 JSON-RPC 轮询 completedLength/downloadSpeed，
    三平台都能拿到真实、连续的进度，不依赖 stdout 刷新时机。
    """
    active = aria_rpc_request("aria2.tellActive", [], port, secret, timeout)
    if not isinstance(active, list) or not active:
        return None
    # 正常情况下只有一个活动文件；若有多个，优先进行中的那个。
    item = next((x for x in active if str(x.get("status") or "") == "active"), active[0])
    try:
        done = int(item.get("completedLength") or 0)
        total = int(item.get("totalLength") or 0)
        speed = int(item.get("downloadSpeed") or 0)
    except (TypeError, ValueError):
        return None
    return done, total, speed


def _win_child_pids(ppid):
    """Windows：列出父进程下名字含 aria2 的直接子进程。"""
    try:
        import ctypes
        from ctypes import wintypes
        TH32CS_SNAPPROCESS = 0x2
        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260),
            ]
        k32 = ctypes.windll.kernel32
        snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if snap in (-1, 0xFFFFFFFF):
            return []
        try:
            pe = PROCESSENTRY32W()
            pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            out = []
            ok = k32.Process32FirstW(snap, ctypes.byref(pe))
            while ok:
                if pe.th32ParentProcessID == ppid and "aria2" in str(pe.szExeFile).lower():
                    out.append(int(pe.th32ProcessID))
                ok = k32.Process32NextW(snap, ctypes.byref(pe))
            return out
        finally:
            k32.CloseHandle(snap)
    except Exception:
        return []


def stop_aria_child_process(ppid, success):
    """尽快结束已下载完成的 aria2c 子进程，保留 yt-dlp 需要的退出码语义。

    启用 RPC 的 aria2c 下载完成后会一直驻留等待指令；aria2.shutdown 还要
    等约 4 秒。直接给已完成的子进程发终止信号（Windows 用 TerminateProcess
    指定 0/1 退出码）通常约 1 秒内退出，且成功/失败退出码正确。
    """
    try:
        ppid = int(ppid)
    except (TypeError, ValueError):
        return False
    if IS_WIN:
        try:
            import ctypes
            k32 = ctypes.windll.kernel32
            ok_any = False
            for pid in _win_child_pids(ppid):
                handle = k32.OpenProcess(0x0001, False, int(pid))  # PROCESS_TERMINATE
                if not handle:
                    continue
                try:
                    if k32.TerminateProcess(handle, 0 if success else 1):
                        ok_any = True
                finally:
                    k32.CloseHandle(handle)
            return ok_any
        except Exception:
            return False
    try:
        out = subprocess.run(
            ["ps", "-A", "-o", "pid=", "-o", "ppid=", "-o", "comm="],
            capture_output=True, text=True, timeout=3,
            env=subprocess_env()).stdout
    except Exception:
        return False
    kids = []
    all_kids = []
    for line in out.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) < 2:
            continue
        try:
            pid, parent = int(parts[0]), int(parts[1])
        except ValueError:
            continue
        if parent != ppid:
            continue
        all_kids.append(pid)
        if len(parts) >= 3 and "aria2" in parts[2].lower():
            kids.append(pid)
    targets = kids or all_kids
    sent = False
    for pid in targets:
        try:
            os.kill(pid, signal.SIGTERM)
            sent = True
        except OSError:
            pass
    return sent


def aria_rpc_from_args(args):
    """从 --downloader-args 的 aria2c 参数里取回 RPC 端口和密钥。"""
    try:
        idx = args.index("--downloader-args")
        raw = str(args[idx + 1])
    except (ValueError, IndexError):
        return None
    if not raw.startswith("aria2c:"):
        return None
    mp = re.search(r"--rpc-listen-port=(\d+)", raw)
    ms = re.search(r"--rpc-secret=([^\s\"']+)", raw)
    if not mp or not ms:
        return None
    return int(mp.group(1)), ms.group(1)


def fmt_speed_bps(bps):
    try:
        bps = float(bps)
    except (TypeError, ValueError):
        return ""
    if bps <= 0:
        return ""
    if bps >= 1048576:
        return f"{bps / 1048576:.1f}MiB/s"
    if bps >= 1024:
        return f"{bps / 1024:.0f}KiB/s"
    return f"{bps:.0f}B/s"


def fmt_eta_sec(sec):
    try:
        sec = int(max(0, float(sec)))
    except (TypeError, ValueError):
        return ""
    if sec < 60:
        return f"{sec}s"
    if sec < 3600:
        return f"{sec // 60}m{sec % 60:02d}s"
    return f"{sec // 3600}h{(sec % 3600) // 60:02d}m"


def normalize_proxy(value):
    """允许用户填 127.0.0.1:7897 或 http://127.0.0.1:7897；内部统一存 host:port。"""
    p = str(value or "").strip()
    p = re.sub(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", "", p).strip()
    return p.rstrip("/")


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    try:
        if CONFIG_FILE.exists():
            cfg.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
    except Exception:
        pass
    # 兼容旧版本里保存成 "/usr/bin/ffmpeg" 这类可执行文件路径的写法
    if cfg.get("ffmpeg_dir"):
        cfg["ffmpeg_dir"] = ffmpeg_dir_from_setting(cfg["ffmpeg_dir"])
    cfg["proxy"] = normalize_proxy(cfg.get("proxy"))
    return cfg


def save_config(cfg):
    try:
        CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def ffmpeg_names():
    return ["ffmpeg.exe"] if IS_WIN else ["ffmpeg"]


def ffmpeg_dir_from_setting(value):
    """把用户填写的 ffmpeg 设置规范成目录：既接受 /usr/bin/ffmpeg 也接受 /usr/bin。"""
    raw = str(value or "").strip().strip('"')
    if not raw:
        return ""
    p = Path(os.path.expanduser(raw))
    try:
        if p.is_file():
            return str(p.parent)
    except OSError:
        pass
    # 文件暂不存在但明确写的是 ffmpeg 可执行文件名时，也按“所在目录”处理
    if p.name.lower() in ("ffmpeg", "ffmpeg.exe"):
        return str(p.parent)
    return raw


def find_ffmpeg(cfg):
    """返回包含 ffmpeg 的目录；找不到返回 None。

    顺序：设置里的路径（目录或 ffmpeg 可执行文件均可） → 程序自带 bin/ →
    PATH → 各平台常见安装位置。
    macOS 打包后 ffmpeg 就在 .app 的 Resources/bin 里（RES_DIR/bin）。
    """
    cands = []
    if cfg.get("ffmpeg_dir"):
        raw_dir = ffmpeg_dir_from_setting(cfg["ffmpeg_dir"])
        base = Path(os.path.expanduser(raw_dir))
        # 用户直接填了可执行文件路径（例如 /usr/bin/ffmpeg）时优先用它本身
        cands.append(base)
        for n in ffmpeg_names():
            cands.append(base / n)
    for d in (RES_DIR / "bin", RES_DIR, SCRIPT_DIR / "bin", SCRIPT_DIR):
        for n in ffmpeg_names():
            cands.append(d / n)
    for p in os.environ.get("PATH", "").split(os.pathsep):
        if p.strip():
            for n in ffmpeg_names():
                cands.append(Path(p) / n)
    if IS_MAC:
        extra = ["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"]
    elif IS_LINUX:
        extra = ["/usr/bin", "/usr/local/bin", "/snap/bin"]
    else:
        extra = []
    for d in extra:
        for n in ffmpeg_names():
            cands.append(Path(d) / n)
    for c in cands:
        try:
            if c.is_file():
                # 若命中的正是目录下/设置里给出的 ffmpeg 文件，返回它所在目录
                return str(c.parent)
        except OSError:
            continue
    return None


def find_aria2c():
    """aria2c 是可选的加速器；macOS 上同样支持（brew install aria2）。"""
    dirs = [RES_DIR / "bin", SCRIPT_DIR / "bin", RES_DIR, SCRIPT_DIR]
    if IS_MAC:
        # .app 从 Finder 启动时通常没有 Homebrew 的 PATH，额外探测常见位置
        dirs += [Path("/opt/homebrew/bin"), Path("/usr/local/bin"), Path("/opt/local/bin")]
    for d in dirs:
        for n in (["aria2c.exe"] if IS_WIN else ["aria2c"]):
            f = d / n
            if f.is_file():
                return f
    w = shutil.which("aria2c")
    return Path(w) if w else None


def find_js_runtimes():
    """返回 yt-dlp 可用的 JS 运行时参数（如 ["node:/path/to/node"]）。

    YouTube 的高清格式（1440P/4K）需要解 JS challenge；yt-dlp 依赖
    yt-dlp-ejs（已随 vendor 提供）和 Deno/Node.js(22+)/QuickJS/Bun 之一。
    找不到运行时时 yt-dlp 往往只能拿到 1080P 或更少的格式。
    """
    if IS_WIN:
        dirs = [RES_DIR / "bin", SCRIPT_DIR / "bin", RES_DIR, SCRIPT_DIR]
        env = os.environ
        for base in (env.get("ProgramFiles"), env.get("ProgramFiles(x86)"),
                     os.path.join(env["LOCALAPPDATA"], "Programs")
                     if env.get("LOCALAPPDATA") else None):
            if base:
                dirs.append(Path(base))
        home = Path.home()
        dirs += [home / ".deno" / "bin", home / ".bun" / "bin"]
    else:
        dirs = [RES_DIR / "bin", SCRIPT_DIR / "bin", SCRIPT_DIR / "build_bin",
                RES_DIR, SCRIPT_DIR]
        dirs += [Path("/opt/homebrew/bin"), Path("/usr/local/bin"), Path("/opt/local/bin"),
                 Path.home() / ".deno" / "bin", Path.home() / ".bun" / "bin"]
        nvm = Path.home() / ".nvm" / "versions" / "node"
        if nvm.is_dir():
            def _vkey(p):
                return tuple(int(x) for x in re.findall(r"\d+", p.name)) or (0,)
            dirs += [d / "bin" for d in sorted(nvm.glob("v*"), key=_vkey, reverse=True)]
    # 优先顺序与 yt-dlp 一致：deno > node > quickjs > bun
    specs = (("deno", ("deno.exe",) if IS_WIN else ("deno",)),
             ("node", ("node.exe",) if IS_WIN else ("node",)),
             ("quickjs", ("qjs.exe",) if IS_WIN else ("qjs", "qjs-ng")),
             ("bun", ("bun.exe",) if IS_WIN else ("bun",)))
    found = []
    for runtime, names in specs:
        path = None
        for n in names:
            w = shutil.which(n)
            if w:
                path = Path(w)
                break
        if path is None:
            for d in dirs:
                for n in names:
                    p = d / n
                    if p.is_file():
                        path = p
                        break
                if path:
                    break
        if path:
            found.append(f"{runtime}:{path}")
    return found


def find_ytdlp():
    """返回 (可执行命令列表, 说明)。"""
    if FROZEN:
        # .app 里没有独立的 python 解释器，用自身的 --ytdlp 入口跑 yt-dlp CLI
        return [sys.executable, "--ytdlp"], "内置 yt-dlp"
    exe = RES_DIR / ("yt-dlp.exe" if IS_WIN else "yt-dlp")
    if exe.is_file() and exe.stat().st_size > 1_000_000:
        return [str(exe)], "内置 exe"
    return [sys.executable, "-m", "yt_dlp"], "Python 模块"


# ---------- 下载进度聚合与任务状态 ----------

def format_is_storyboard(f):
    """YouTube 的 storyboard（mhtml/jpg/png 缩略图拼图）不是可播放媒体。"""
    f = f or {}
    return (str(f.get("ext") or "").lower() in ("mhtml", "jpg", "jpeg", "png", "webp")
            or str(f.get("protocol") or "").lower().startswith("mhtml"))


def format_is_audio_only(f):
    """判断 yt-dlp 格式是否为纯音频。

    HLS 音频流（如 YouTube 的 233/234）可能没有 acodec 字段，需结合
    video_ext / audio_ext / resolution 判断，不能只依赖 acodec。
    storyboard 缩略图也不应被当成音频。
    """
    f = f or {}
    if format_is_storyboard(f):
        return False
    if (f.get("vcodec") or "none") != "none":
        return False
    if (f.get("acodec") or "none") not in ("none", ""):
        return True
    if str(f.get("video_ext") or "").lower() == "none":
        return True
    if str(f.get("audio_ext") or "").lower() not in ("", "none"):
        return True
    if "audio only" in str(f.get("resolution") or "").lower():
        return True
    return False


def format_tier(f):
    """返回通常意义上的分辨率档次：竖屏 1080x1920 视为 1080p，而非 1920p。"""
    f = f or {}
    try:
        w = int(f.get("width") or 0)
    except (TypeError, ValueError):
        w = 0
    try:
        h = int(f.get("height") or 0)
    except (TypeError, ValueError):
        h = 0
    if w > 0 and h > 0:
        return min(w, h)
    return h


def format_resolution_label(f):
    """格式表里显示真实宽高，避免竖屏视频被误显示成 1920p/2160p。"""
    f = f or {}
    try:
        w = int(f.get("width") or 0)
    except (TypeError, ValueError):
        w = 0
    try:
        h = int(f.get("height") or 0)
    except (TypeError, ValueError):
        h = 0
    if w > 0 and h > 0:
        return f"{w}×{h}"
    if h > 0:
        return f"{h}p"
    return str(f.get("resolution") or "视频")


class ProgressTracker:
    """把 yt-dlp / aria2c 的进度行聚合成单调递增的总体百分比。

    yt-dlp 在 HLS/分片下载时会因为总大小估算变化而输出上下跳动的百分比
    （例如 frag 0/159 先报 100%，frag 1 又跳回 0.3%）；多格式（视频+音频）
    时第二路还会从 0% 重新开始。这里按格式大小加权聚合，并在单个文件内
    保持单调不回退，避免进度条来回闪烁。
    """

    def __init__(self, info=None):
        self.info = info or {}
        self._lock = threading.RLock()
        self.formats = {}
        for f in self.info.get("formats") or []:
            fid = str(f.get("format_id") or "")
            if fid:
                self.formats[fid] = f
        self.weights = [1.0]
        self.file_pcts = [0.0]
        self.file_index = 0
        self.seen_destination = 0
        self.started = False

    def _weight_for(self, fid):
        f = self.formats.get(fid) or {}
        try:
            size = float(f.get("filesize") or f.get("filesize_approx") or 0)
        except (TypeError, ValueError):
            size = 0.0
        if size > 0:
            return size
        # 没有大小信息时按码率×时长粗略估算；再不行权重设为 1
        try:
            dur = float(self.info.get("duration") or 0)
            tbr = float(f.get("tbr") or f.get("abr") or 0)
            if dur > 0 and tbr > 0:
                return dur * tbr * 125.0
        except (TypeError, ValueError):
            pass
        return 1.0

    def set_formats(self, ids):
        parts = [p.strip() for p in str(ids).split("+") if p.strip()]
        if not parts:
            return
        with self._lock:
            self.weights = [self._weight_for(p) for p in parts]
            # HLS 音频流（233/234）常没有 filesize/tbr，权重会退化成 1，导致视频
            # 下完后进度一直卡在 100.0% 直到音频结束。多流任务里给这种缺元数据的
            # 音频一个约 2% 的权重，进度在合并前还能从 98% 平滑走到 100%。
            if len(parts) > 1:
                total = sum(self.weights) or 1.0
                for i, p in enumerate(parts):
                    f = self.formats.get(p) or {}
                    has_size = bool(f.get("filesize") or f.get("filesize_approx")
                                    or f.get("tbr") or f.get("abr"))
                    if (not has_size and format_is_audio_only(f)
                            and self.weights[i] <= total * 0.02):
                        self.weights[i] = total * 0.02
            old = self.file_pcts
            self.file_pcts = [0.0] * len(parts)
            for i in range(min(len(old), len(self.file_pcts))):
                self.file_pcts[i] = old[i]

    def on_destination(self):
        with self._lock:
            if self.seen_destination > 0:
                # 开始下载下一个文件：上一个文件必然已经完成
                self.file_pcts[self.file_index] = 100.0
                self.file_index += 1
                if self.file_index >= len(self.file_pcts):
                    self.file_pcts.append(0.0)
                    self.weights.append(1.0)
            self.seen_destination += 1
            self.started = True

    def update(self, pct, frag_done=None, frag_total=None):
        try:
            pct = max(0.0, min(100.0, float(pct)))
        except (TypeError, ValueError):
            return self.aggregate()
        if frag_done is not None and frag_total:
            try:
                done, total = int(frag_done), int(frag_total)
                if total > 0:
                    # frag_done 是已完成分片数；同一分片内的原始百分比最多推到
                    # 该分片的 95%，避免初始“100% of 1KiB”把进度瞬间拉到 100。
                    if done >= total:
                        cap = 100.0
                    else:
                        cap = (max(0, done) + 0.95) * 100.0 / total
                    pct = min(pct, cap)
            except (TypeError, ValueError):
                pass
        with self._lock:
            cur = max(self.file_pcts[self.file_index], pct)
            self.file_pcts[self.file_index] = cur
            self.started = True
            return self.aggregate()

    def aggregate(self):
        with self._lock:
            total_w = sum(self.weights) or 1.0
            done = 0.0
            for i, p in enumerate(self.file_pcts):
                w = self.weights[i] if i < len(self.weights) else 1.0
                done += w * p
            return done / total_w


class DownloadJob:
    """一次下载任务的状态：取消/暂停事件、当前子进程、临时信息与进度。"""

    def __init__(self, iid, url, outdir, fmt=None, selected_format=None,
                 expected_height=0):
        self.iid = iid
        self.url = url
        self.outdir = outdir
        self.fmt = fmt
        self.selected_format = selected_format
        self.audio_only = bool(selected_format and format_is_audio_only(selected_format))
        self.expected_height = int(expected_height or 0)
        self.cancel_event = threading.Event()
        self.pause_event = threading.Event()
        self.proc_lock = threading.Lock()
        self.proc = None
        self.before_files = set()
        self.started = time.time()
        self.progress_pct = 0.0
        self.paused = False
        self.tpl_index = 0
        self.used_existing = False
        self.destinations = []

    def output_template(self):
        """计算本次任务的输出文件名模板；需要避开同名冲突时递增后缀。"""
        if not self.selected_format:
            if self.tpl_index <= 0:
                return None
            label = (f"{self.expected_height}p" if self.expected_height else "新文件")
            if self.tpl_index > 1:
                label += f"-{self.tpl_index}"
        else:
            fid = re.sub(r"[^0-9A-Za-z_.-]+", "_",
                         str(self.selected_format.get("format_id") or "fmt"))
            label = f"f{fid}"
            if self.tpl_index > 0:
                label += f"-{self.tpl_index + 1}"
        return "%(title).110B [%(id)s " + label + "].%(ext)s"


def popen_kwargs():
    """子进程参数：Windows 隐藏黑窗；macOS 单独进程组（便于连同 ffmpeg 一起停掉）。"""
    if IS_WIN:
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
    return {"start_new_session": True}


def open_path(target):
    """用系统默认程序打开文件/文件夹。"""
    t = str(target)
    if IS_WIN:
        os.startfile(t)  # type: ignore[attr-defined]
    elif IS_MAC:
        subprocess.Popen(["open", t])
    else:
        cmd = "xdg-open" if shutil.which("xdg-open") else "open"
        try:
            subprocess.Popen([cmd, t])
        except OSError:
            pass


def reveal_path(target):
    """在系统文件管理器里定位文件：Windows 选中，macOS Finder 高亮，Linux 打开所在目录。"""
    t = os.path.normpath(str(target))
    if IS_WIN:
        subprocess.Popen(["explorer", "/select,", t])
    elif IS_MAC:
        subprocess.Popen(["open", "-R", t])
    else:
        folder = t if os.path.isdir(t) else os.path.dirname(t)
        open_path(folder or ".")


def site(url):
    """'youtube' | 'bilibili' | 'other' —— 决定代理、cookies、字幕、播放器参数。"""
    u = (url or "").lower()
    if any(h in u for h in ("bilibili.com", "b23.tv", "acg.tv")):
        return "bilibili"
    if any(h in u for h in ("youtube.com", "youtu.be", "youtube-nocookie.com")):
        return "youtube"
    return "other"


def parse_video_id(url):
    """YouTube 取 11 位视频 ID；B 站取 BV 号 / av 号；取不到返回 None。"""
    u = url or ""
    if site(u) == "bilibili":
        m = re.search(r"(BV[0-9A-Za-z]{10})", u) or re.search(r"/video/av(\d+)", u, re.I)
        if m:
            return m.group(1) if m.group(1).lower().startswith("bv") else "av" + m.group(1)
        return None
    m = re.search(r"(?:v=|/shorts/|youtu\.be/|/embed/|/live/|/v/)([A-Za-z0-9_-]+)", u)
    return m.group(1) if m else None


def check_url_problem(url):
    """返回 (问题说明, 级别)；没问题返回 (None, None)。"""
    u = url or ""
    if site(u) == "bilibili":
        if parse_video_id(u) is None and "b23.tv" not in u:
            return ("没找到 B 站视频号。请复制具体视频页的链接"
                    "（形如 bilibili.com/video/BV1xxxxxxxxx），而不是首页或搜索页。", "err")
        return (None, None)
    vid = parse_video_id(u)
    if vid is not None and len(vid) != 11:
        return (f"链接不完整：视频 ID 应该是 11 位，你的是 {len(vid)} 位（{vid}）。\n"
                f"请回浏览器地址栏重新复制完整链接。", "err")
    if site(u) == "youtube":
        if vid is None:
            return ("没找到视频 ID。请确认复制的是具体视频的链接"
                    "（形如 watch?v=xxxxxxxxxxx），而不是首页或搜索结果页。", "err")
    return (None, None)


def pid_ok(url):
    """粗略识别是否为单个视频链接（而非频道/播放列表）。"""
    if not url or not url.strip():
        return False
    u = url.strip()
    if not re.match(r"^https?://", u):
        return False
    return True


def is_playlist_like(url):
    u = (url or "").lower()
    if site(u) == "bilibili":
        # 合集 / 收藏夹 / UP 主空间：本工具只下单个视频，明确拒绝并给提示
        if any(k in u for k in ("/medialist/", "/favlist", "/space/", "/series/", "collectiondetail")):
            return True
        return False
    if "/playlist" in u or "/@" in u or "/channel/" in u or "/user/" in u or "/c/" in u:
        return True
    if "list=" in u and "watch?v=" not in u:
        return True
    return False


def subprocess_env():
    """给 yt-dlp 子进程准备环境变量（源码模式下让它能找到 vendor 里的包）。"""
    env = os.environ.copy()
    if not FROZEN and _VENDOR.is_dir():
        old = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = str(_VENDOR) + (os.pathsep + old if old else "")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return env


# ---------- 主窗口 ----------
class App(tk.Tk):
    def __init__(self):
        enable_dpi_awareness()
        # WM_CLASS 固定为 plume/Plume：与 Linux 的 StartupWMClass=Plume 对应，
        # 否则 GNOME 等桌面会把窗口当成无主 Tk 程序，显示默认齿轮图标。
        super().__init__(className="Plume")
        configure_platform_fonts()
        self.cfg = load_config()
        self.title(APP_TITLE)
        apply_window_icon(self)
        # 按系统 DPI 缩放窗口尺寸（125% 屏上不至于显得过小）
        if IS_MAC:
            # macOS 的 Tk 已按点（point）渲染，再乘 Windows 式比例会让窗口过大
            self.dpi_scale = 1.0
        else:
            try:
                self.dpi_scale = max(1.0, self.winfo_fpixels("1i") / 96.0)
            except tk.TclError:
                self.dpi_scale = 1.0
        # 窗口尺寸：夹到屏幕上并居中，四条边都要能被鼠标抓到（否则横向看着「拖不动」）
        try:
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        except tk.TclError:
            sw, sh = 1280, 800
        w = min(int(1120 * self.dpi_scale), max(900, sw - 120))
        h = min(int(760 * self.dpi_scale), max(600, sh - 160))
        self.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 3)}")
        self.minsize(900, 560)
        self.resizable(True, True)

        self.ytdlp_cmd, self.ytdlp_desc = find_ytdlp()
        self.ffmpeg_dir = find_ffmpeg(self.cfg)
        self.current_info = None
        self.downloading = False
        self._job = None
        self.rows = {}          # iid -> dict
        self._after_id = None
        self._ui_queue = queue.Queue()   # 工作线程 → 主线程 的 UI 更新

        self._build_ui()
        self._check_env()
        self._pump_queue()

    def _pump_queue(self):
        """主线程轮询队列，所有 UI 修改只在主线程执行。"""
        try:
            while True:
                fn = self._ui_queue.get_nowait()
                try:
                    fn()
                except Exception:
                    pass
        except queue.Empty:
            pass
        self.after(80, self._pump_queue)

    def post(self, fn):
        """线程安全：把 UI 更新排进队列。"""
        self._ui_queue.put(fn)

    # ---- 环境自检 ----
    def _check_env(self):
        msgs = []
        if not self.ffmpeg_dir:
            if IS_MAC:
                tip = "可运行 brew install ffmpeg，或在设置里指定 ffmpeg 目录"
            elif IS_LINUX:
                tip = "可运行 sudo apt install ffmpeg，或在设置里指定 ffmpeg 目录"
            else:
                tip = "请在设置中指定目录"
            msgs.append(f"未找到 ffmpeg —— 将无法合并高清音视频，{tip}")
            self.status_var.set("⚠ 缺少 ffmpeg")
        if not msgs:
            self.status_var.set(f"就绪 · ffmpeg: {self.ffmpeg_dir}")

    # ---- UI ----
    def _build_ui(self):
        style = ttk.Style(self)
        # clam 支持完整自定义配色；aqua/vista 会忽略颜色，无法做出 Motrix 那种
        # 白底卡片 + 中性灰 + 青色强调的观感（三个平台表现也更一致）。
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        self.configure(bg=UI_BG)
        style.configure(".", background=UI_BG, foreground=UI_FG,
                        font=(UI_FONT, 10), bordercolor=UI_BORDER,
                        lightcolor=UI_BORDER, darkcolor=UI_BORDER,
                        troughcolor=UI_SOFT, focuscolor=UI_ACCENT)
        style.configure("TFrame", background=UI_BG)
        style.configure("Sidebar.TFrame", background=UI_SIDEBAR)
        style.configure("TLabel", background=UI_BG, foreground=UI_FG)
        style.configure("Sidebar.TLabel", background=UI_SIDEBAR, foreground=UI_FG)
        style.configure("Title.TLabel", background=UI_BG, foreground=UI_FG,
                        font=(UI_FONT, 12, "bold"))
        style.configure("Muted.TLabel", background=UI_BG, foreground=UI_MUTED,
                        font=(UI_FONT, 9))
        style.configure("TButton", background=UI_SOFT, foreground=UI_FG,
                        borderwidth=0, relief="flat", padding=(12, 6),
                        lightcolor=UI_SOFT, darkcolor=UI_SOFT)
        style.map("TButton",
                  background=[("disabled", UI_SOFT), ("pressed", "#E5E5E5"),
                              ("active", "#ECECEC")],
                  foreground=[("disabled", "#A3A3A3")],
                  lightcolor=[("active", "#ECECEC"), ("pressed", "#E5E5E5")],
                  darkcolor=[("active", "#ECECEC"), ("pressed", "#E5E5E5")])
        style.configure("Accent.TButton", background=UI_ACCENT, foreground="#FFFFFF",
                        font=(UI_FONT, 10, "bold"), padding=(16, 7),
                        lightcolor=UI_ACCENT, darkcolor=UI_ACCENT)
        style.map("Accent.TButton",
                  background=[("disabled", UI_ACCENT_SOFT), ("pressed", UI_ACCENT_HOVER),
                              ("active", UI_ACCENT_HOVER)],
                  foreground=[("disabled", "#FFFFFF")],
                  lightcolor=[("active", UI_ACCENT_HOVER), ("pressed", UI_ACCENT_HOVER)],
                  darkcolor=[("active", UI_ACCENT_HOVER), ("pressed", UI_ACCENT_HOVER)])
        style.configure("TEntry", fieldbackground=UI_BG, foreground=UI_FG,
                        bordercolor=UI_BORDER, lightcolor=UI_BORDER, darkcolor=UI_BORDER,
                        insertcolor=UI_FG, padding=6, relief="flat", borderwidth=1)
        style.map("TEntry", bordercolor=[("focus", UI_ACCENT)],
                  lightcolor=[("focus", UI_ACCENT)], darkcolor=[("focus", UI_ACCENT)])
        style.configure("TCombobox", fieldbackground=UI_BG, background=UI_SOFT,
                        foreground=UI_FG, arrowcolor=UI_MUTED,
                        bordercolor=UI_BORDER, lightcolor=UI_BORDER, darkcolor=UI_BORDER,
                        padding=5)
        style.map("TCombobox", fieldbackground=[("readonly", UI_BG)],
                  bordercolor=[("focus", UI_ACCENT)])
        style.configure("TCheckbutton", background=UI_BG, foreground=UI_FG,
                        focuscolor=UI_BG)
        style.map("TCheckbutton", background=[("active", UI_BG)],
                  indicatorcolor=[("selected", UI_ACCENT), ("!selected", UI_BG)])
        style.configure("TLabelframe", background=UI_BG, bordercolor=UI_BORDER,
                        borderwidth=1, relief="solid", padding=8)
        style.configure("TLabelframe.Label", background=UI_BG, foreground=UI_FG,
                        font=(UI_FONT, 10, "bold"))
        style.configure("Sidebar.TLabelframe", background=UI_SIDEBAR,
                        bordercolor=UI_BORDER, borderwidth=1, relief="solid", padding=8)
        style.configure("Sidebar.TLabelframe.Label", background=UI_SIDEBAR,
                        foreground=UI_FG, font=(UI_FONT, 10, "bold"))
        style.configure("Treeview", background=UI_BG, fieldbackground=UI_BG,
                        foreground=UI_FG, rowheight=36, borderwidth=0,
                        relief="flat", font=(UI_FONT, 9))
        style.map("Treeview", background=[("selected", UI_SELECT)],
                  foreground=[("selected", UI_FG)])
        style.configure("Treeview.Heading", background=UI_SOFT, foreground=UI_MUTED,
                        font=(UI_FONT, 9), relief="flat", borderwidth=0,
                        lightcolor=UI_SOFT, darkcolor=UI_BORDER, padding=(6, 7))
        style.map("Treeview.Heading", background=[("active", "#ECECEC")])
        style.configure("Sidebar.Treeview", background=UI_SIDEBAR,
                        fieldbackground=UI_SIDEBAR, foreground=UI_FG,
                        rowheight=36, borderwidth=0, relief="flat", font=(UI_FONT, 9))
        style.map("Sidebar.Treeview", background=[("selected", UI_SELECT)],
                  foreground=[("selected", UI_FG)])
        style.configure("Horizontal.TProgressbar", troughcolor=UI_SOFT,
                        background=UI_ACCENT, bordercolor=UI_SOFT,
                        lightcolor=UI_ACCENT, darkcolor=UI_ACCENT, thickness=8)
        style.configure("Vertical.TScrollbar", background=UI_SOFT, troughcolor=UI_BG,
                        bordercolor=UI_BG, arrowcolor=UI_MUTED, relief="flat")
        style.map("Vertical.TScrollbar", background=[("active", "#E5E5E5")])

        # 顶部：URL 输入 + 工具按钮（一行）
        top = ttk.Frame(self, padding=(14, 12, 14, 6))
        top.pack(fill="x")

        # 按钮先 pack（side=right），输入框最后 fill=x 占剩余 —— 否则按钮会被挤出窗口
        ttk.Button(top, text="设置", width=6, command=self.open_settings).pack(side="right", padx=(4, 0))
        self.btn_go = ttk.Button(top, text="解析", width=6, command=self.resolve)
        self.btn_go.pack(side="right", padx=(4, 0))
        self.btn_paste = ttk.Button(top, text="粘贴", width=6, command=self.paste_and_go)
        self.btn_paste.pack(side="right")

        ttk.Label(top, text="链接", style="Muted.TLabel").pack(side="left")
        self.url_var = tk.StringVar()
        self.url_entry = ttk.Entry(top, textvariable=self.url_var, font=(MONO_FONT, 10))
        self.url_entry.pack(side="left", fill="x", expand=True, padx=(8, 8))
        self.url_entry.bind("<Return>", lambda e: self.resolve())
        self.url_var.trace_add("write", self._on_url_change)

        # 提示条：Motrix 风格的浅色状态条（不弹模态）
        self.banner = tk.Label(self, text="", anchor="w", justify="left",
                               bg="#FEF3C7", fg="#92400E", font=(UI_FONT, 9),
                               padx=10, pady=6, bd=0, wraplength=int(1020 * self.dpi_scale))
        # 初始隐藏

        # 中部：左右分栏（用固定宽右栏，不用 PanedWindow —— 后者的权重会把分隔条位置改回去，
        # 导致右侧面板被挤出窗口）
        mid = ttk.Frame(self)
        self.mid = mid

        # 右：下载队列（宽度随窗口走，先 pack 占位）—— 仿 Motrix 的浅灰侧栏
        right = tk.Frame(mid, width=int(360 * self.dpi_scale), bg=UI_SIDEBAR,
                         highlightthickness=1, highlightbackground=UI_BORDER)
        right.pack(side="right", fill="y", padx=(10, 0))
        right.pack_propagate(False)
        self.right_frame = right

        qf = ttk.LabelFrame(right, text="下载队列", padding=6, style="Sidebar.TLabelframe")
        qf.pack(fill="both", expand=True, padx=1, pady=1)

        qcols = ("title", "progress", "status")
        self.queue = ttk.Treeview(qf, columns=qcols, show="headings", height=8,
                                  style="Sidebar.Treeview")
        for c, w, t in zip(qcols, (150, 55, 115), ("标题", "进度", "状态")):
            self.queue.heading(c, text=t)
            self.queue.column(c, width=w, minwidth=40,
                              anchor="w" if c == "title" else "center")
        self.queue.tag_configure("run", foreground=UI_ACCENT)
        self.queue.tag_configure("done", foreground=UI_SUCCESS)
        self.queue.tag_configure("err", foreground=UI_DANGER)
        self.queue.tag_configure("paused", foreground="#B45309")
        self.queue.tag_configure("cancel", foreground=UI_MUTED)
        self.queue.tag_configure("odd", background="#F3F4F6")
        qvs = ttk.Scrollbar(qf, orient="vertical", command=self.queue.yview)
        self.queue.configure(yscrollcommand=qvs.set)
        self.queue.pack(side="left", fill="both", expand=True)
        qvs.pack(side="right", fill="y")
        self.queue.bind("<Double-1>", self.on_queue_double)

        # 左：信息/格式（占剩余全部宽度）
        left = ttk.Frame(mid)
        left.pack(side="left", fill="both", expand=True)

        info_box = ttk.LabelFrame(left, text="视频信息", padding=10)
        info_box.pack(fill="x")

        # 封面：用固定像素的 Frame 容器（Label 的 width/height 在纯文字时是字符/行数单位，
        # 直接在 Label 上设像素尺寸会把整块布局撑爆）
        thumb_wrap = tk.Frame(info_box, width=int(200 * self.dpi_scale),
                              height=int(112 * self.dpi_scale), bg=UI_SOFT,
                              highlightthickness=1, highlightbackground=UI_BORDER)
        thumb_wrap.pack(side="left", padx=(0, 12))
        thumb_wrap.pack_propagate(False)   # 保持 200x112，不被内容撑开
        self.thumb = tk.Label(thumb_wrap, text="", bg=UI_SOFT)
        self.thumb.pack(fill="both", expand=True)
        self._thumb_img = None   # 保持引用，防止被 GC

        meta = ttk.Frame(info_box)
        meta.pack(side="left", fill="both", expand=True)
        self.title_var = tk.StringVar(value="—")
        self.uploader_var = tk.StringVar(value="")
        self.dur_var = tk.StringVar(value="")

        self.title_lbl = ttk.Label(meta, textvariable=self.title_var,
                                   font=(UI_FONT, 12, "bold"),
                                   wraplength=int(430 * self.dpi_scale), justify="left")
        self.title_lbl.pack(anchor="w")
        self.uploader_lbl = ttk.Label(meta, textvariable=self.uploader_var, foreground=UI_MUTED,
                                      wraplength=int(430 * self.dpi_scale), justify="left")
        self.uploader_lbl.pack(anchor="w", pady=(8, 0))
        ttk.Label(meta, textvariable=self.dur_var, foreground=UI_MUTED).pack(anchor="w", pady=(2, 0))

        # 标题宽度跟随信息区实际宽度，避免换行后又被裁掉
        def _resize_meta(e=None):
            wpx = meta.winfo_width()
            if wpx > 120:
                self.title_lbl.configure(wraplength=wpx - 8)
                self.uploader_lbl.configure(wraplength=wpx - 8)
        meta.bind("<Configure>", _resize_meta)

        # 格式/清晰度
        fmt = ttk.Frame(left, padding=(0, 8, 0, 0))
        fmt.pack(fill="x")
        ttk.Label(fmt, text="清晰度").pack(side="left")
        self.quality_var = tk.StringVar(value=self.cfg.get("quality", "1080"))
        q = ttk.Combobox(fmt, textvariable=self.quality_var, width=10, state="readonly",
                         values=["最佳", "2160", "1440", "1080", "720", "480", "360"])
        q.pack(side="left", padx=(6, 14))
        q.bind("<<ComboboxSelected>>", lambda e: self._save_quick())

        self.subs_var = tk.BooleanVar(value=self.cfg.get("subs", True))
        ttk.Checkbutton(fmt, text="简体中文字幕", variable=self.subs_var,
                        command=self._save_quick).pack(side="left", padx=(0, 10))
        self.embed_var = tk.BooleanVar(value=self.cfg.get("embed_subs", True))
        ttk.Checkbutton(fmt, text="内嵌到视频", variable=self.embed_var,
                        command=self._save_quick).pack(side="left")

        # 输出目录
        out = ttk.Frame(left, padding=(0, 8, 0, 0))
        out.pack(fill="x")
        ttk.Label(out, text="保存到").pack(side="left")
        self.dir_var = tk.StringVar(value=self.cfg.get("download_dir", ""))
        ttk.Entry(out, textvariable=self.dir_var).pack(side="left", fill="x", expand=True, padx=6)
        ttk.Button(out, text="…", width=3, command=self.pick_dir).pack(side="left")

        # 格式表
        ft = ttk.LabelFrame(left, text="可用格式（双击可单下该格式）", padding=4)
        ft.pack(fill="both", expand=True, pady=(8, 0))
        cols = ("id", "ext", "res", "fps", "vcodec", "size")
        self.fmt_tree = ttk.Treeview(ft, columns=cols, show="headings", height=6)
        for c, w, t in zip(cols, (58, 68, 96, 48, 104, 82),
                           ("ID", "容器", "分辨率", "帧率", "编码", "大小")):
            self.fmt_tree.heading(c, text=t)
            self.fmt_tree.column(c, width=w, anchor="center")
        vs = ttk.Scrollbar(ft, orient="vertical", command=self.fmt_tree.yview)
        self.fmt_tree.configure(yscrollcommand=vs.set)
        self.fmt_tree.pack(side="left", fill="both", expand=True)
        vs.pack(side="right", fill="y")
        self.fmt_tree.bind("<Double-1>", self.on_format_double)

        # 底部：主操作 + 进度（side="bottom" 先占位，避免被上方 expand 控件挤出窗口）
        bottom = ttk.Frame(self, padding=(14, 8, 14, 8))
        bottom.pack(side="bottom", fill="x")

        self.btn_download = ttk.Button(bottom, text="下载这个视频", command=self.download,
                                       width=16, state="disabled", style="Accent.TButton")
        self.btn_download.pack(side="left")

        self.btn_pause = ttk.Button(bottom, text="暂停", width=6, command=self.toggle_pause,
                                    state="disabled")
        self.btn_pause.pack(side="left", padx=(8, 0))

        self.btn_cancel = ttk.Button(bottom, text="取消", width=6, command=self.cancel_download,
                                     state="disabled")
        self.btn_cancel.pack(side="left", padx=(6, 8))

        # 打开下载文件夹：有刚下好的文件就选中它，否则直接打开「保存到」目录
        self.btn_open_dir = ttk.Button(bottom, text="打开文件夹", width=11,
                                       command=self.open_download_dir)
        self.btn_open_dir.pack(side="left", padx=(0, 14))

        self.pbar = ttk.Progressbar(bottom, mode="determinate", maximum=100)
        self.pbar.pack(side="left", fill="x", expand=True, padx=(0, 12))

        self.status_var = tk.StringVar(value="就绪")
        ttk.Label(bottom, textvariable=self.status_var, width=34, anchor="w",
                  style="Muted.TLabel").pack(side="left")

        # 底部输出路径（可点击打开）
        self.path_bar = tk.Label(self, text="", anchor="w", fg=UI_ACCENT,
                                 bg=UI_BG, font=(UI_FONT, 9), cursor="hand2", padx=14, pady=2)
        self.path_bar.pack(side="bottom", fill="x")
        self.path_bar.bind("<Button-1>", self._open_last_file)
        self._last_file = None

        # 中部：左右分栏 —— 最后才 pack，独占剩余空间
        self.mid.pack(fill="both", expand=True, padx=14, pady=(6, 0))

        # 菜单/快捷键：macOS 用 Command+V，Windows 用 Ctrl+V
        if IS_MAC:
            self.bind("<Command-v>", lambda e: self.paste_and_go())
        else:
            self.bind("<Control-v>", lambda e: self.paste_and_go())
        self.bind("<Configure>", self._on_resize)

    def _on_resize(self, event):
        """窗口尺寸变化时同步右栏宽度与提示条换行，避免横向缩放后留死白/文字被裁。"""
        if event.widget is not self:
            return
        try:
            w = self.winfo_width()
            self.banner.configure(wraplength=max(240, w - 24))
            rw = max(300, min(int(w * 0.30), 480))
            self.right_frame.configure(width=rw)
        except (tk.TclError, AttributeError):
            pass

    # ---- 交互 ----
    def _on_url_change(self, *a):
        """粘贴即自动解析：输入变化后 0.6 秒防抖。"""
        if self._after_id:
            self.after_cancel(self._after_id)
        self._after_id = self.after(600, self._auto_resolve)

    def _auto_resolve(self):
        u = self.url_var.get().strip()
        if not pid_ok(u):
            return
        # 只在链接看起来完整时才自动解析，避免输入过程中反复报错
        if "youtube.com" in u or "youtu.be" in u:
            vid = parse_video_id(u)
            if not vid or len(vid) != 11:
                return
        if not self.current_info or self.current_info.get("url") != u:
            self.resolve()

    def paste_and_go(self):
        try:
            txt = self.clipboard_get().strip()
        except tk.TclError:
            self.show_banner("剪贴板是空的")
            return
        self.url_var.set(txt)
        self.resolve()

    def pick_dir(self):
        d = filedialog.askdirectory(initialdir=self.dir_var.get() or str(Path.home()))
        if d:
            self.dir_var.set(d)
            self.cfg["download_dir"] = d
            save_config(self.cfg)

    def _save_quick(self):
        self.cfg["quality"] = self.quality_var.get()
        self.cfg["subs"] = self.subs_var.get()
        self.cfg["embed_subs"] = self.embed_var.get()
        save_config(self.cfg)

    def show_banner(self, msg, level="warn"):
        colors = {"warn": ("#FEF3C7", "#92400E"), "err": ("#FEE2E2", "#991B1B"),
                  "info": ("#E0F2FE", "#075985")}
        bg, fg = colors.get(level, colors["warn"])
        self.banner.configure(text=msg, bg=bg, fg=fg)
        if not self.banner.winfo_ismapped():
            self.banner.pack(fill="x", padx=14, pady=(0, 6), after=self.url_entry.master)

    def clear_banner(self):
        if self.banner.winfo_ismapped():
            self.banner.pack_forget()

    # ---- 解析 ----
    def resolve(self):
        url = self.url_var.get().strip()
        if not pid_ok(url):
            self.show_banner("请先粘贴一个视频链接（以 http:// 或 https:// 开头）")
            return
        if is_playlist_like(url):
            self.show_banner("这看起来是频道/合集/收藏夹链接。本工具只下载单个视频：\n"
                             "请打开具体视频页面，复制那一条视频的链接再解析。", "warn")
            return

        # 本地先验一遍链接，残缺链接不必打扰 yt-dlp（也避免误报成"验证身份"）
        problem, level = check_url_problem(url)
        if problem:
            self.show_banner(problem, level)
            self.status_var.set("链接有问题")
            self.btn_download.configure(state="disabled")
            return

        self.clear_banner()
        self.btn_download.configure(state="disabled")
        self.status_var.set("解析中…")
        # 每个新链接重新判断要不要 cookies（上个视频可能已把它排除）
        self._no_cookies_for_this = False
        self._resolve_quality = self.quality_var.get()
        # 网络慢时解析要十几秒，光靠底部小字容易被当成没反应，这里给明确提示
        self.show_banner("正在解析视频信息…（网络慢时要等十几秒，别急）", "info")
        threading.Thread(target=self._resolve_worker, args=(url,), daemon=True).start()

    def _cookies_file_for(self, url):
        """按站点取 cookies：YouTube 与 B 站分开配置（B 站的登录 cookies 不能给 YouTube 用）。"""
        key = "cookies_file_bili" if site(url) == "bilibili" else "cookies_file"
        cf = self.cfg.get(key) or ""
        return cf if cf and os.path.isfile(cf) else ""

    def _cookies_active(self, url=""):
        return bool(self._cookies_file_for(url)) and not getattr(self, "_no_cookies_for_this", False)

    def _want_proxy(self, url=""):
        """B 站在国内直连更快、也更少风控，默认不走代理。"""
        if site(url) == "bilibili":
            return bool(self.cfg.get("use_proxy_bilibili", False)) and bool(self.cfg.get("proxy"))
        return bool(self.cfg.get("use_proxy")) and bool(self.cfg.get("proxy"))

    def _base_args(self, url, use_cookies=True, client=None):
        args = list(self.ytdlp_cmd)
        args += ["--no-warnings", "--no-playlist"]
        use_ck = bool(use_cookies and self._cookies_active(url))
        if self._want_proxy(url):
            args += ["--proxy", f"http://{self.cfg['proxy']}"]
        if self.ffmpeg_dir:
            args += ["--ffmpeg-location", self.ffmpeg_dir]
        # cookies：VPN 出口 IP 被 YouTube 标记时，带上浏览器 cookies 就能过。
        # 但也有反作用：某些视频在带账号会话时反而返回 Video unavailable
        # （账号地区/年龄设置），实测同一视频带 cookies 失败、不带则正常，
        # 所以失败时会自动去掉 cookies 重试一次。
        cf = self._cookies_file_for(url)
        if use_ck:
            args += ["--cookies", cf]
        if site(url) == "youtube":
            # 2026 起 YouTube 的 JS challenge 不解决就拿不到 1440P/4K 格式；
            # yt-dlp 默认只启用 deno，这里把本机找到的 Deno/Node 等都显式启用。
            for rt in find_js_runtimes():
                args += ["--js-runtimes", rt]
            if client:
                args += ["--extractor-args", f"youtube:player_client={client}"]
            elif use_ck:
                # 带 cookies 时优先支持 cookies 且能给出高分辨率的客户端；
                # 其余客户端只在它失败时兜底。
                args += ["--extractor-args",
                         "youtube:player_client=tv_samsung,tv_downgraded,web_embedded,web_safari,web"]
            else:
                # 与 yt-dlp 默认客户端一致：tv_samsung + visionos。旧版固定为
                # visionos,tv_downgraded,web_embedded,... 在这类 4K 视频上只返回
                # 1080P 及以下的 HLS 格式，导致解析不到 1440P/2160P。
                args += ["--extractor-args",
                         "youtube:player_client=tv_samsung,visionos"]
        return args

    @staticmethod
    def _max_video_height(info):
        best = 0
        for f in (info or {}).get("formats") or []:
            if format_is_storyboard(f) or format_is_audio_only(f):
                continue
            best = max(best, format_tier(f))
        return best

    def _resolve_info_try(self, url, **kwargs):
        """按当前 _base_args 解析一次，返回 info 或 None。"""
        args = self._base_args(url, **kwargs) + ["-J", "--no-flat-playlist", url]
        try:
            r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=120, env=subprocess_env())
        except Exception:
            return None
        if r.returncode != 0 or not r.stdout.strip():
            return None
        try:
            return json.loads(r.stdout)
        except json.JSONDecodeError:
            return None

    def _maybe_upgrade_youtube_info(self, url, info):
        """请求高分辨率但 YouTube 本次只返回 1080P 及以下时，重试解析。

        带账号时某些客户端（如 web_embedded）最高只给 1080P；网络抖动/限流
        也会让同一视频的格式列表残缺。这里先去掉 cookies 重试，再带 cookies
        重试；拿到更高分辨率的格式列表就替换。视频本身最高只有 1080P 时只是
        多解析一两次，结果不变。
        """
        if site(url) != "youtube":
            return info
        want = getattr(self, "_resolve_quality", "") or ""
        if want == "最佳":
            target = None
        elif want.isdigit() and int(want) >= 1440:
            target = int(want)
        else:
            return info

        want = want.strip()

        def _has_hls(info_obj, height):
            """目标档位是否有 HLS 格式（YouTube HLS 可用时原生分片并发更快）。"""
            if height < 1080:
                return True
            for f in (info_obj or {}).get("formats") or []:
                if format_is_audio_only(f):
                    continue
                if (str(f.get("protocol") or "").startswith("m3u8")
                        and format_tier(f) == height):
                    return True
            return False

        def _enough(height, info_obj=None):
            ok_h = height >= 1440 if target is None else height >= target
            if not ok_h:
                return False
            if info_obj is None:
                return True
            # 例如 4K 只拿到 DASH 格式时，再换客户端试一次，争取拿到 HLS 4K
            # （原生 16 分片并发比 aria2c 更稳更快）。
            return _has_hls(info_obj, height)

        best, best_h, best_no_ck = info, self._max_video_height(info), False
        if _enough(best_h, best):
            return best

        # 依次尝试：去 cookies 重试、高分辨率客户端组合、兜底组合。
        # YouTube 偶尔会对某次请求返回机器人校验或残缺格式列表，不同客户端的
        # 结果可能不同；选择实际解析到最高分辨率的那个结果。与首次解析完全
        # 相同的组合不重复请求。
        ck_active = self._cookies_active(url)
        used = getattr(self, "_resolve_used", None) or (
            ck_active, "tv_samsung,tv_downgraded,web_embedded,web_safari,web"
            if ck_active else "tv_samsung,visionos")
        seen = {(bool(used[0]), str(used[1]))}
        attempts = []
        if ck_active:
            attempts.append({"use_cookies": False})
        attempts += [
            {"use_cookies": False, "client": "tv_samsung,visionos"},
            # 实测不同时间点各客户端可用性会来回变化：有时默认组合被机器人
            # 校验拦住，而单独 visionos 却能返回带 HLS 4K/1440P 的完整列表。
            {"use_cookies": False, "client": "visionos"},
            {"use_cookies": False,
             "client": "tv_samsung,tv_downgraded,web_embedded,web_safari,web"},
            {"use_cookies": False, "client": "tv_samsung"},
            {"use_cookies": False,
             "client": "tv_downgraded,web_embedded,web_safari,web"},
        ]
        if ck_active:
            attempts += [
                {"use_cookies": True, "client": "tv_samsung,visionos"},
                {"use_cookies": True, "client": "visionos"},
                {"use_cookies": True,
                 "client": "tv_samsung,tv_downgraded,web_embedded,web_safari,web"},
                {"use_cookies": True, "client": "tv_samsung"},
            ]
        for kw in attempts:
            eff_ck = bool(kw.get("use_cookies", True) and self._cookies_active(url))
            norm_client = kw.get("client") or (
                "tv_samsung,tv_downgraded,web_embedded,web_safari,web"
                if eff_ck else "tv_samsung,visionos")
            key = (eff_ck, norm_client)
            if key in seen:
                continue
            seen.add(key)
            alt = self._resolve_info_try(url, **kw)
            h = self._max_video_height(alt) if alt else 0
            better = h > best_h
            # 同分辨率但补上了 HLS 格式（如 4K 的 625/1440P 的 620）也采用。
            if (not better and alt and h == best_h and h >= 1080
                    and _has_hls(alt, h) and not _has_hls(best, best_h)):
                better = True
            if better:
                best, best_h = alt, h
                best_no_ck = not eff_ck
                self._resolve_used = (eff_ck, norm_client)
                if _enough(best_h, best):
                    break
            # 换组合后既没有更高分辨率、也没有补上 HLS：不必再换下去。
            # 视频本身很可能只到这一档，避免每次解析都多等几十秒。
            elif h > 0 and h >= best_h:
                break
        # 记住最终选中的解析结果是否要带 cookies，下载时保持一致
        self._no_cookies_for_this = best_no_ck
        return best

    def _resolve_worker(self, url):
        ck_active = self._cookies_active(url)
        self._resolve_used = (
            ck_active,
            "tv_samsung,tv_downgraded,web_embedded,web_safari,web"
            if ck_active else "tv_samsung,visionos")
        args = self._base_args(url) + ["-J", "--no-flat-playlist", url]
        try:
            r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=120, env=subprocess_env())
        except subprocess.TimeoutExpired:
            self.post(lambda: self._resolve_fail("解析超时（120 秒）。检查代理是否可用。"))
            return
        except Exception as e:
            self.post(lambda: self._resolve_fail(str(e)))
            return

        # 解析失败时换客户端/去掉 cookies 重试：
        # - YouTube 偶尔对单次请求返回机器人校验或残缺格式列表；
        # - 带 cookies 反而被拒时，去掉 cookies 往往就正常。
        if r.returncode != 0 or not r.stdout.strip():
            err = (r.stderr or "").lower()
            if self._cookies_active(url) and ("unavailable" in err or "private" in err):
                self.post(lambda: self.show_banner(
                    "带 cookies 解析失败，正在不带 cookies 重试一次…", "info"))
            ck_active = self._cookies_active(url)
            if site(url) == "youtube":
                fallback_attempts = []
                if ck_active:
                    fallback_attempts.append({"use_cookies": False})
                fallback_attempts += [
                    {"use_cookies": False, "client": "tv_samsung,visionos"},
                    {"use_cookies": False, "client": "visionos"},
                    {"use_cookies": False,
                     "client": "tv_samsung,tv_downgraded,web_embedded,web_safari,web"},
                    {"use_cookies": False, "client": "tv_samsung"},
                    {"use_cookies": False,
                     "client": "tv_downgraded,web_embedded,web_safari,web"},
                ]
            elif ck_active:
                fallback_attempts = [{"use_cookies": False}]
            else:
                fallback_attempts = []
            seen = {(ck_active, "tv_samsung,tv_downgraded,web_embedded,web_safari,web"
                            if ck_active else "tv_samsung,visionos")}
            for kw in fallback_attempts:
                eff_ck = bool(kw.get("use_cookies", True) and self._cookies_active(url))
                norm_client = kw.get("client") or (
                    "tv_samsung,tv_downgraded,web_embedded,web_safari,web"
                    if eff_ck else "tv_samsung,visionos")
                key = (eff_ck, norm_client)
                if key in seen:
                    continue
                seen.add(key)
                try:
                    rr = subprocess.run(
                        self._base_args(url, **kw) + ["-J", "--no-flat-playlist", url],
                        capture_output=True, text=True, encoding="utf-8",
                        errors="replace", timeout=120, env=subprocess_env())
                except Exception:
                    continue
                if rr.returncode == 0 and rr.stdout.strip():
                    r = rr
                    self._resolve_used = (eff_ck, norm_client)
                    if not eff_ck:
                        self._no_cookies_for_this = True
                    break

        if r.returncode != 0 or not r.stdout.strip():
            self.post(lambda: self._resolve_fail(self._pretty_error(r.stderr, url)))
            return
        try:
            info = json.loads(r.stdout)
        except json.JSONDecodeError as e:
            self.post(lambda: self._resolve_fail(f"解析返回异常：{e}"))
            return
        info = self._maybe_upgrade_youtube_info(url, info)
        self.post(lambda: self._resolve_ok(url, info))

    def _pretty_error(self, stderr, url=""):
        """把 yt-dlp 的原始报错翻成人话。顺序很重要：先精确的，后宽泛的。"""
        s = stderr or ""
        is_bili = site(url) == "bilibili"

        # —— B 站专属：先判，免得被 YouTube 文案误伤 ——
        if is_bili:
            if "-403" in s or ("403" in s and "Forbidden" in s):
                return ("B 站接口拒绝（-403）：视频可能要大会员、已下架，或需要登录 cookies。\n"
                        "在「设置 → B 站 cookies」导入登录后的 cookies.txt 再试。")
            if "大会员" in s:
                return "这个清晰度是大会员专享，需要导入登录（大会员）账号的 B 站 cookies。"
            if "risk" in s.lower() or "request is rejected" in s.lower():
                return ("B 站风控拦了。先确认是直连（设置里「B 站也走代理」不勾），"
                        "或在设置里导入 B 站 cookies。")
            if "Requested format is not available" in s:
                return ("B 站没给出这个清晰度（1080P+/4K 通常要登录）。\n"
                        "把清晰度降一档，或在设置里导入 B 站 cookies。")
            if "Unsupported URL" in s or "404" in s:
                return "这个 B 站链接不支持或视频不存在（BV 号/av 号可能抄错）。"

        # 链接本身的问题 —— 必须排在所有网络类判断之前
        if "truncated_id" in s or "Incomplete YouTube ID" in s or "looks truncated" in s:
            return ("链接不完整：视频 ID 少了几位。请回浏览器地址栏重新复制完整链接"
                    "（11 位，形如 watch?v=xxxxxxxxxxx）。")
        if "Unsupported URL" in s or "is not a valid URL" in s:
            return "这个链接 yt-dlp 不支持，或格式不对。请确认是具体视频页面的地址。"

        if "Requested format is not available" in s:
            return ("该站点这次没给出所选清晰度的格式（YouTube 限流或解析结果残缺时常见）。\n"
                    "程序不会悄悄降级到低分辨率：请稍后重试，或手动把清晰度调低一档。")
        if "Sign in to confirm" in s or "not a bot" in s:
            return ("YouTube 判定当前代理出口或自动化客户端可疑（不是链接问题）。\n"
                    "① 浏览器能正常看、这里却被拦，通常是浏览器已登录：在设置里导入 YouTube cookies；\n"
                    "② 或换一个代理节点（当前 {p}；Clash Verge 默认 127.0.0.1:7897，v2rayN 默认 10808）；\n"
                    "③ 代理地址直接写 127.0.0.1:端口，程序会自动补 http://。").replace(
                        "{p}", str(self.cfg.get("proxy")))
        if "Private video" in s or "video is private" in s.lower():
            return "这是私享视频，需要账号权限。"
        if "members-only" in s or "Join this channel" in s:
            return "会员专享视频，需要相应频道会员身份。"
        if "age" in s.lower() and ("restrict" in s.lower() or "confirm your age" in s.lower()):
            return "年龄限制视频，需要登录账号才能下载。"
        if "HTTP Error 429" in s:
            return "请求太频繁被限流，等几分钟再试。"
        if "This video is unavailable" in s or "Video unavailable" in s:
            return ("该视频不可用。常见三种原因：\n"
                    "① 链接里的视频 ID 抄错了 —— _ 和 - 很像，0 和 O 也很像，"
                    "建议从地址栏重新完整复制；\n"
                    "② 账号地区限制：cookies 里的账号所在地区可能看不了这个视频，"
                    "程序已自动尝试不带 cookies 重试；\n"
                    "③ 视频真的被删除或设为私享。")
        if "ProxyError" in s or ("proxy" in s.lower() and "refused" in s.lower()):
            return f"代理连不上（{self.cfg.get('proxy')}）。请在设置里改代理端口或关闭代理。"
        if "Unable to download webpage" in s or "timed out" in s.lower():
            return f"网络连不上 YouTube。检查代理（当前 {self.cfg.get('proxy')}）是否在运行。"
        if "exited with code 16" in s or "errorCode=16" in s:
            return ("目标文件名被占用/无法写入（aria2c 错误 16）。\n"
                    "常见原因：同名 mp4 正被播放器或资源管理器打开，或上次残留文件被锁。\n"
                    "程序已自动换唯一文件名重试；若仍失败，请关闭占用该文件的程序，"
                    "或在设置里换一个保存目录。\n"
                    f"日志：{LOG_FILE}")
        if "aria2c exited with code" in s or "errorCode=" in s:
            if "errorcode=2" in s.lower() or "timeout" in s.lower():
                return ("aria2c 下载超时（连接被代理或服务器中断），内置下载器重试也未能完成。\n"
                        "请检查代理是否稳定、稍后重试；若反复出现，可在设置里换一个代理节点。\n"
                        f"日志：{LOG_FILE}")
            return ("aria2c 下载失败（多连接被代理/服务器中途掐断，或残留的断点控制文件不兼容）。\n"
                    "程序已自动清理临时文件并改用内置下载器重试；若仍失败，请检查代理稳定性后重试。\n"
                    f"日志：{LOG_FILE}")
        low = s.lower()
        # 只匹配真正的 ffmpeg 缺失/路径无效报错；不要因为合并日志里出现
        # "ffmpeg" 字样（例如 "has already been downloaded" 后的后处理失败）
        # 就一律误报成路径问题。
        ffmpeg_path_error = (
            "ffmpeg not found" in low
            or "ffprobe not found" in low
            or ("ffmpeg-location" in low and any(k in low for k in (
                "does not exist", "not found", "no such file", "is not a directory",
                "invalid", "not a valid")))
            or ("postprocessing" in low and "ffmpeg" in low and "not found" in low)
        )
        if ffmpeg_path_error:
            return "ffmpeg 路径有问题，请在设置里重新指定 ffmpeg 所在目录。"
        if "ffmpeg" in low and ("exited with code" in low or "conversion failed" in low):
            return ("ffmpeg 合并/转换音视频失败（不是 ffmpeg 路径缺失）。\n"
                    "请检查磁盘空间与目标文件是否被占用，或查看日志："
                    f"{LOG_FILE}")

        # 兜底：取最后一条 ERROR 行，原样给出，不要瞎猜
        for line in reversed(s.splitlines()):
            if "ERROR" in line:
                return line.replace("ERROR:", "").strip()[:400]
        return (s.strip().splitlines()[-1][:400] if s.strip() else "解析失败，未知原因")

    def _resolve_fail(self, msg):
        self.status_var.set("解析失败")
        self.show_banner(msg, "err")
        self.title_var.set("—")

    def _resolve_ok(self, url, info):
        self.current_info = {"url": url, "info": info}
        self.title_var.set(info.get("title") or "（无标题）")
        self.uploader_var.set("作者：" + (info.get("uploader") or "?"))
        d = info.get("duration")
        self.dur_var.set("时长：" + (self._fmt_dur(d) if d else "直播/未知"))

        # 格式表：视频优先、按分辨率降序，音频殿后
        for i in self.fmt_tree.get_children():
            self.fmt_tree.delete(i)

        vids, auds = [], []
        for f in info.get("formats") or []:
            vcodec = f.get("vcodec") or "none"
            acodec = f.get("acodec") or "none"
            # 只要 DASH/HLS 分离流或可播放的合并流，跳过 storyboard
            if format_is_storyboard(f):
                continue
            if format_is_audio_only(f):
                auds.append(f)
                continue
            if vcodec == "none" and acodec == "none":
                # 编码信息未知的直链格式（如部分 HTML5/通用解析）仍是可下载成品，
                # 按合并视频流展示；否则这些站点的“可用格式”列表会整个为空。
                if f.get("format_id") or f.get("url"):
                    vids.append(f)
                continue
            vids.append(f)

        vids.sort(key=lambda f: (format_tier(f), f.get("tbr") or 0), reverse=True)
        auds.sort(key=lambda f: (f.get("abr") or f.get("tbr") or 0), reverse=True)

        def fmt_size(f):
            size = f.get("filesize") or f.get("filesize_approx")
            return f"{size/1048576:.1f} MB" if size else "—"

        def fmt_ext(f):
            ext = f.get("ext") or ""
            proto = str(f.get("protocol") or "")
            if proto.startswith("m3u8"):
                return f"{ext}·HLS"
            return ext

        def fmt_fps(f):
            fps = f.get("fps")
            if not fps:
                return ""
            try:
                return int(fps) if float(fps).is_integer() else round(float(fps), 1)
            except (TypeError, ValueError):
                return fps

        for f in vids:
            self.fmt_tree.insert("", "end", values=(
                f.get("format_id", ""), fmt_ext(f),
                format_resolution_label(f), fmt_fps(f),
                (f.get("vcodec") or "")[:14], fmt_size(f)))
        for f in auds:
            self.fmt_tree.insert("", "end", values=(
                f.get("format_id", ""), fmt_ext(f), "纯音频",
                "", (f.get("acodec") or "未知")[:14], fmt_size(f)))

        self.btn_download.configure(state="normal")
        self.status_var.set("解析完成")
        self.clear_banner()
        self._load_thumb(info, url)

    def _load_thumb(self, info, url=""):
        """后台拉取封面图（不阻塞 UI）。代理下常被截断，故容错处理。"""
        s = site(url)
        vid = info.get("id")
        urls = []
        if s == "youtube" and vid:
            # 由大到小尝试
            urls += [f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg",
                     f"https://i.ytimg.com/vi/{vid}/default.jpg"]
        if info.get("thumbnail"):
            u = info["thumbnail"]
            # B 站封面常给 http，统一升成 https，免得某些网络环境被拦
            if s == "bilibili" and u.startswith("http://"):
                u = "https://" + u[len("http://"):]
            urls.append(u)
        if not urls:
            return
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        if s == "bilibili":
            headers["Referer"] = "https://www.bilibili.com/"   # i*.hdslb.com 会校验来源
        proxy = f"http://{self.cfg['proxy']}" if self._want_proxy(url) else None

        def work():
            import ssl
            import urllib.request, http.client
            from io import BytesIO
            from PIL import Image, ImageFile
            ImageFile.LOAD_TRUNCATED_IMAGES = True   # 半截图也能显示
            handlers = []
            if proxy:
                handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
            # 冻结包里 Python 的系统 CA 路径在 macOS/部分 Linux 上不可靠，
            # 优先用随包携带的 certifi CA 证书。
            try:
                import certifi
                ctx = ssl.create_default_context(cafile=certifi.where())
            except Exception:
                try:
                    ctx = ssl.create_default_context()
                except Exception:
                    ctx = None
            if ctx is not None:
                handlers.append(urllib.request.HTTPSHandler(context=ctx))
            opener = urllib.request.build_opener(*handlers)
            for u in urls:
                data = b""
                try:
                    req = urllib.request.Request(u, headers=headers)
                    with opener.open(req, timeout=15) as r:
                        data = r.read()
                except http.client.IncompleteRead as e:
                    data = e.partial or b""
                except Exception:
                    continue
                if not data:
                    continue
                try:
                    im = Image.open(BytesIO(data)).convert("RGB")
                    im.thumbnail((int(200 * self.dpi_scale), int(112 * self.dpi_scale)))
                    im.load()
                    # PhotoImage 只能主线程建：工作线程里建会抛
                    # RuntimeError: main thread is not in main loop，封面就永远空白
                    self.post(lambda img=im: self._set_thumb_pil(img))
                    return
                except Exception:
                    continue
        threading.Thread(target=work, daemon=True).start()

    def _set_thumb_pil(self, im):
        """主线程：PIL 图 → PhotoImage。"""
        try:
            from PIL import ImageTk
            photo = ImageTk.PhotoImage(im)
        except Exception:
            return
        self._set_thumb(photo)

    def _set_thumb(self, photo):
        try:
            self._thumb_img = photo
            self.thumb.configure(image=photo, text="")
        except tk.TclError:
            pass

    @staticmethod
    def _fmt_dur(s):
        s = int(s)
        h, m, sec = s // 3600, (s % 3600) // 60, s % 60
        return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"

    # ---- 下载 ----
    def download(self):
        self._start_download()

    def on_format_double(self, event):
        """格式表双击：只下载选中的这一条格式（视频流自动配最佳音轨）。"""
        if self.downloading:
            self.show_banner("已有下载任务进行中，请等待完成或取消后再单下格式。", "info")
            return
        if not self.current_info:
            return
        row = self.fmt_tree.identify_row(event.y)
        if not row:
            return
        vals = self.fmt_tree.item(row, "values")
        if not vals:
            return
        fid = str(vals[0])
        formats = (self.current_info.get("info") or {}).get("formats") or []
        fmt = next((f for f in formats if str(f.get("format_id")) == fid), None)
        if fmt is None:
            self.show_banner(f"找不到格式 {fid} 的解析信息，请重新解析后再试。", "warn")
            return
        vcodec = fmt.get("vcodec") or "none"
        acodec = fmt.get("acodec") or "none"
        is_hls = str(fmt.get("protocol") or "").startswith("m3u8")
        if format_is_audio_only(fmt):
            selector = fid
        elif vcodec != "none" and acodec == "none":
            # 纯视频流配最佳音轨，再合并成 mp4；HLS 优先配 HLS 音轨，
            # 这样整条任务都走 yt-dlp 原生分片并发下载，速度更快。
            if is_hls:
                selector = (f"{fid}+ba[protocol=m3u8_native]/"
                            f"{fid}+ba[acodec^=mp4a]/{fid}+ba/{fid}")
            else:
                selector = f"{fid}+ba[acodec^=mp4a]/{fid}+ba/{fid}"
        else:
            selector = fid
        self._start_download(fmt=selector, selected_format=fmt)

    def _start_download(self, fmt=None, selected_format=None):
        if self.downloading:
            self.show_banner("已有下载任务进行中，请等待完成或取消后再试。", "info")
            return
        if not self.current_info:
            return
        # 启动后才把 ffmpeg 放进来的情况：这里再找一次，不必重启程序
        if not self.ffmpeg_dir:
            self.ffmpeg_dir = find_ffmpeg(self.cfg)
        if not self.ffmpeg_dir:
            self.show_banner(
                "未找到 ffmpeg：1080p 及以上通常要把视频流和音频流合并成 mp4。\n"
                "请使用完整程序包（_internal/bin 自带 ffmpeg），"
                "或在「设置 → ffmpeg 目录」指定 ffmpeg 所在目录（也可以直接填 ffmpeg 可执行文件路径）。", "err")
            self.status_var.set("缺少 ffmpeg")
            return
        url = self.current_info["url"]
        title = self.current_info["info"].get("title") or "video"

        outdir = self.dir_var.get().strip()
        if not outdir:
            self.show_banner("请先选择保存目录")
            return
        Path(outdir).mkdir(parents=True, exist_ok=True)

        # YouTube 选了数字清晰度但本次解析到的格式列表最高都不到这个数：
        # 常见于限流/解析残缺。直接拦下并说明，不要下完低分辨率还标记“完成”。
        if not selected_format and site(url) == "youtube":
            q = (self.quality_var.get() or "").strip()
            if q.isdigit():
                avail = self._max_video_height(self.current_info.get("info") or {})
                req = int(q)
                if 0 < avail < req:
                    self.show_banner(
                        f"该视频本次解析到的最高分辨率只有 {avail}P，低于所选的 {req}P。\n"
                        "可能是 YouTube 限流导致格式列表残缺。请稍后重新解析，"
                        "或把清晰度改到「最佳」/更低一档再下载（程序不会悄悄降级）。", "err")
                    self.status_var.set("清晰度不足")
                    return

        iid = self.queue.insert("", "end", values=(title[:60], "0%", "启动下载…"),
                                tags=("run",))
        expected = self._expected_min_height(selected_format)
        job = DownloadJob(iid, url, outdir, fmt=fmt, selected_format=selected_format,
                          expected_height=expected)
        self.rows[iid] = {"title": title, "path": outdir, "url": url,
                          "job": job, "audio_only": job.audio_only}
        self._job = job
        self.queue.selection_set(iid)

        self.downloading = True
        self.btn_download.configure(state="disabled")
        self.btn_pause.configure(state="normal", text="暂停")
        self.btn_cancel.configure(state="normal")
        self.pbar["value"] = 0
        self.status_var.set("下载中…")

        threading.Thread(target=self._download_worker, args=(job,), daemon=True).start()

    def _youtube_prefer_hls(self, url, fmt=None, selected_format=None):
        """是否走 YouTube HLS 原生并发下载。

        实测 2160P/1440P/1080P 的 HLS 分片用 yt-dlp 原生 16 并发可达
        10-16 MiB/s；而全局套 aria2c 会把 HLS 分片退化成 3-4 MiB/s。
        低分辨率（360P 等）HLS 分片过小反而慢，继续用 aria2c 16 连接。
        双击单下时严格按所选格式自身的协议决定。
        """
        if site(url) != "youtube":
            return False
        if selected_format:
            return str(selected_format.get("protocol") or "").startswith("m3u8")
        info = (self.current_info or {}).get("info") or {}
        fmts = info.get("formats") or []
        hls_videos = [f for f in fmts
                      if str(f.get("protocol") or "").startswith("m3u8")
                      and not format_is_storyboard(f) and not format_is_audio_only(f)]
        if not hls_videos:
            return False
        hls_tiers = {format_tier(f) for f in hls_videos if format_tier(f) > 0}
        q = (self.quality_var.get() or "").strip()
        if q == "最佳" or not q.isdigit():
            max_tier = max((format_tier(f) for f in fmts
                            if not format_is_storyboard(f)
                            and not format_is_audio_only(f)), default=0)
            return max_tier >= 1080 and max_tier in hls_tiers
        try:
            req = int(q)
        except (TypeError, ValueError):
            return False
        return req >= 1080 and req in hls_tiers

    def _quality_format(self, use_hls=False):
        """返回 ( -f 参数, -S 排序参数 or None )。

        分辨率优先，编码只做同一分辨率下的次级偏好：
        用 -S "res:1440,codec:avc1" 而不是把编码写进 -f 里，因为
        bv*[height<=1440][vcodec^=avc1] 这种写法会匹配到 1080p 的 avc1，
        导致用户选了 1440 实际只下到 1080。
        """
        q = self.quality_var.get()
        if use_hls:
            # HLS：视频流与音频流都优先走 m3u8_native，配合原生分片并发最快。
            hls_fmt = ("bv*+ba[protocol=m3u8_native]/"
                       "bv*+ba[acodec^=mp4a]/bv*+ba/b")
            if q == "最佳":
                return hls_fmt, "res,proto:m3u8_native,codec:avc1"
            return hls_fmt, f"res:{q},proto:m3u8_native,codec:avc1"
        if q == "最佳":
            # 真正的最佳，不设上限；音轨仍优先 AAC（mp4 里 opus 老播放器不认）
            return "bv*+ba[acodec^=mp4a]/bv*+ba/b", None
        # 音轨优先 AAC(mp4a)：最终输出是 mp4，opus 装进 mp4 很多老播放器放不了。
        # codec:avc1 只在该分辨率内部做偏好；1440p 及以上 YouTube 没有 avc1，
        # 此时自然退到 vp9/av01，而不是降低分辨率。
        return "bv*+ba[acodec^=mp4a]/bv*+ba/b", f"res:{q},codec:avc1"

    def _wait_for_resume(self, job):
        """暂停状态阻塞等待继续或取消；返回 True 表示已取消。"""
        self.post(lambda: self._on_job_paused(job))
        while job.pause_event.is_set() and not job.cancel_event.is_set():
            time.sleep(0.1)
        if job.cancel_event.is_set():
            return True
        self.post(lambda: self._on_job_resumed(job))
        return False

    def _existing_file_ok(self, path, job):
        """判断已存在的同名成品是否能满足本次清晰度要求。"""
        if job.audio_only:
            return True, None
        dims = self._probe_video_height(path)
        if dims and job.expected_height and dims[1] < job.expected_height:
            return False, dims
        return True, dims

    def _tracker_formats(self, job):
        """推断本次下载会产生的格式 ID 列表，用于按大小加权聚合进度。"""
        info = (self.current_info or {}).get("info") or {}
        formats = info.get("formats") or []
        avail = {str(f.get("format_id") or "") for f in formats}
        ids = []

        def best_audio(video_fmt, want_hls):
            auds = [f for f in formats
                    if not format_is_storyboard(f) and format_is_audio_only(f)]
            if not auds:
                return None
            if want_hls:
                hls = [f for f in auds
                       if str(f.get("protocol") or "").startswith("m3u8")]
                if hls:
                    return max(hls, key=lambda f: (f.get("source_preference") or 0,
                                                   f.get("abr") or 0,
                                                   f.get("tbr") or 0))
            mp4a = [f for f in auds if str(f.get("acodec") or "").startswith("mp4a")]
            return max(mp4a or auds,
                       key=lambda f: (f.get("abr") or 0, f.get("tbr") or 0))

        sel = job.selected_format
        if sel:
            fid = str(sel.get("format_id") or "")
            if fid:
                ids.append(fid)
            if not format_is_audio_only(sel) and (sel.get("acodec") or "none") == "none":
                want_hls = str(sel.get("protocol") or "").startswith("m3u8")
                best_a = best_audio(sel, want_hls)
                if best_a and best_a.get("format_id"):
                    ids.append(str(best_a.get("format_id")))
        elif job.fmt:
            m = re.match(r"^\s*([0-9A-Za-z_.-]+(?:\+[0-9A-Za-z_.-]+)*)", str(job.fmt))
            if m:
                parts = m.group(1).split("+")
                if all(p in avail for p in parts):
                    ids = parts
        if not ids:
            q = (self.quality_var.get() or "").strip()
            limit = 10 ** 6 if (q == "最佳" or not q.isdigit()) else int(q)
            prefer_hls = self._youtube_prefer_hls(job.url, job.fmt, job.selected_format)

            def pick_videos(only_hls):
                out = []
                for f in formats:
                    if format_is_storyboard(f) or format_is_audio_only(f):
                        continue
                    t = format_tier(f)
                    if not (0 < t <= limit):
                        continue
                    if only_hls and not str(f.get("protocol") or "").startswith("m3u8"):
                        continue
                    out.append(f)
                return out

            vids = pick_videos(prefer_hls) if prefer_hls else pick_videos(False)
            if not vids and prefer_hls:
                vids = pick_videos(False)
            if vids:
                best_v = max(vids, key=lambda f: (format_tier(f), f.get("tbr") or 0))
                if best_v.get("format_id"):
                    ids.append(str(best_v.get("format_id")))
                if (best_v.get("acodec") or "none") == "none":
                    want_hls = str(best_v.get("protocol") or "").startswith("m3u8")
                    best_a = best_audio(best_v, want_hls)
                    if best_a and best_a.get("format_id"):
                        ids.append(str(best_a.get("format_id")))
        return [i for i in ids if i]

    def _new_tracker(self, job):
        info = (self.current_info or {}).get("info") or {}
        tr = ProgressTracker(info)
        ids = self._tracker_formats(job)
        if ids:
            tr.set_formats("+".join(ids))
        return tr

    def _iter_new_files(self, job, include_modified=False):
        """遍历本次任务开始后新增（或 include_modified 时含被本次更新）的文件。"""
        since = job.started - 2
        try:
            entries = list(Path(job.outdir).iterdir())
        except OSError:
            return
        for p in entries:
            try:
                if not p.is_file():
                    continue
                # 已存在的文件只在该操作确实更新了它（如续传写入）时才处理；
                # 新增文件即使 mtime 被 --remote-time 改回旧时间，也算本次产物。
                if p.name in job.before_files:
                    if not include_modified or p.stat().st_mtime < since:
                        continue
            except OSError:
                continue
            yield p

    @staticmethod
    def _is_temp_artifact(name):
        low = name.lower()
        if low.endswith((".part", ".ytdl", ".aria2", ".tmp", ".temp")):
            return True
        if ".part-" in low or low.endswith(".__embed.mp4"):
            return True
        return bool(re.search(r"\.f\d+\.[a-z0-9]+$", name, re.I))

    def _cleanup_partial_files(self, job, include_modified=True):
        """清理本任务产生的未完成文件（.part/.aria2/.ytdl/分离流中间文件）。

        不删除已经合并完成的成品；取消时只删本次新建的临时文件，保留任务开始前
        就存在的文件。
        """
        for p in self._iter_new_files(job, include_modified=include_modified):
            if self._is_temp_artifact(p.name):
                try:
                    p.unlink()
                except OSError:
                    pass
        if include_modified:
            # yt-dlp 在 --continue 下会给 aria2c 传 --remove-control-file=false：
            # 上次异常退出/被强杀留下的损坏 .aria2 控制文件会让 aria2c 每次都
            # 以 "Unsupported ctrl file version" 退出码 1。这里连同本次目标
            # 对应的旧控制文件/临时文件一并清掉，避免切到内置下载器后再次踩雷。
            for dest in list(getattr(job, "destinations", []) or []):
                try:
                    parent, name = Path(dest).parent, Path(dest).name
                    for f in parent.iterdir():
                        low = f.name.lower()
                        if not low.startswith((name + ".").lower()):
                            continue
                        if f.is_file() and (low.endswith((".part", ".aria2", ".ytdl"))
                                            or ".part-" in low):
                            try:
                                f.unlink()
                            except OSError:
                                pass
                except OSError:
                    continue

    def _cleanup_cancelled_job(self, job):
        self._cleanup_partial_files(job, include_modified=False)

    def _download_worker(self, job):
        url, outdir, iid = job.url, job.outdir, job.iid
        try:
            job.before_files = ({p.name for p in Path(outdir).iterdir()}
                                if Path(outdir).is_dir() else set())
        except OSError:
            job.before_files = set()
        job.started = time.time()
        # 用解析时保存的 info JSON 下载，不再重新解析格式列表：
        # YouTube 同一视频两次解析偶尔会从 4K 列表退化成只有 1080P/360P，
        # 重新解析按排序可能悄悄下成低分辨率；用解析结果则所见即所得。
        info_path = None
        cur = self.current_info or {}
        if cur.get("url") == url and cur.get("info"):
            try:
                fd, tmp = tempfile.mkstemp(prefix="plume-info-", suffix=".json")
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(cur["info"], f, ensure_ascii=False)
                info_path = tmp
            except Exception:
                info_path = None
        used_info = bool(info_path)
        state = {"errors": "", "existing": None, "use_native": False,
                 "aria_conns": None, "aria_retried": False}
        tracker = [self._new_tracker(job)]

        def is_aria_error(errs):
            low = (errs or "").lower()
            return ("aria2c exited with code" in low or "errorcode=" in low
                    or ("aria2" in low and "exit" in low))

        def make_args(**kw):
            force_unique = kw.pop("force_unique", False)
            kw.setdefault("fmt", job.fmt)
            kw.setdefault("selected_format", job.selected_format)
            kw.setdefault("aria_conns", state["aria_conns"])
            if state["use_native"]:
                kw["native"] = True
            if force_unique:
                kw["unique"] = True
            else:
                kw.setdefault("out_tpl", job.output_template())
            return self._build_download_args(url, outdir, with_subs=False, **kw)

        def stage(reset=False, clear_tmp=False, **kw):
            """运行一个下载阶段；暂停后继续时用同一参数断点续传。"""
            if reset:
                tracker[0] = self._new_tracker(job)
                job.progress_pct = 0.0
                self.post(lambda: self._set_progress(iid, 0.0))
            if clear_tmp:
                self._cleanup_partial_files(job)
            while True:
                if job.cancel_event.is_set():
                    return "cancelled"
                if job.pause_event.is_set():
                    if self._wait_for_resume(job):
                        return "cancelled"
                st, errs, existing = self._run_download(make_args(**kw), job, tracker[0])
                state["errors"] = errs or ""
                state["existing"] = existing
                if st == "cancelled":
                    return "cancelled"
                if st == "paused":
                    self.post(lambda: self._on_job_paused(job))
                    while job.pause_event.is_set() and not job.cancel_event.is_set():
                        time.sleep(0.1)
                    if job.cancel_event.is_set():
                        return "cancelled"
                    self.post(lambda: self._on_job_resumed(job))
                    continue
                return st

        try:
            # 阶段一：只下音视频主体。字幕单独走 _attach_subs ——
            # 之前把字幕和主体放在一条命令里，YouTube 给字幕回 429 会让整个下载
            # 判成失败（视频其实已经下好了），这是必须拆开的原因。
            st = "cancelled" if job.cancel_event.is_set() else stage(
                **({"info_json": info_path} if info_path else {}))

            # 用同一解析结果做恢复尝试，避免重新解析拿到残缺格式列表：
            # - aria2c 多连接被代理/服务器中断：先降到 8 连接，保留 .part/.aria2
            #   让 aria2c 断点续传，不丢弃已经下好的大部分数据；
            # - aria2c 8 连接仍失败：才清理临时文件改用单线程内置下载器重下；
            # - 非 aria 错误（直链临时 403/超时）：原参数断点续传重试一次。
            retried_non_aria = False
            while st == "failed" and info_path and not job.cancel_event.is_set():
                errs = state["errors"]
                if is_aria_error(errs):
                    if not state["aria_retried"]:
                        state["aria_retried"] = True
                        state["aria_conns"] = 8
                        self.post(lambda: self.show_banner(
                            "aria2c 多连接被中断，正在降到 8 连接断点续传…", "info"))
                        st = stage(info_json=info_path, reset=True)
                        continue
                    if not state["use_native"]:
                        state["use_native"] = True
                        self.post(lambda: self.show_banner(
                            "aria2c 下载中断，正在改用内置下载器重新下载…", "info"))
                        st = stage(info_json=info_path, reset=True, clear_tmp=True,
                                   native=True, restart=True)
                        continue
                    break
                if not retried_non_aria and not state["use_native"]:
                    retried_non_aria = True
                    self.post(lambda: self.show_banner(
                        "下载连接中断，正在用同一解析结果断点续传重试…", "info"))
                    st = stage(info_json=info_path)
                    continue
                break

            # 同一解析结果重试后仍失败（比如直链过期）：重新解析一次再下
            if st == "failed" and used_info and not job.cancel_event.is_set():
                self.post(lambda: self.show_banner("解析缓存已失效，正在重新解析后重试…", "info"))
                st = stage(reset=True, clear_tmp=True)

            # 机器人校验/限流：换 player_client 重试一次（仅 YouTube 有这个概念）
            if st == "failed" and not job.cancel_event.is_set() and site(url) == "youtube" and any(
                    k in state["errors"] for k in
                    ("Sign in to confirm", "not a bot", "HTTP Error 429")):
                self.post(lambda: self.show_banner("第一次被 YouTube 拦了，正在换线路重试…", "info"))
                # 重试时仍优先 tv_samsung 高分辨率客户端，其余仅作兜底
                st = stage(client="tv_samsung,visionos,tv_downgraded,web_embedded,web_safari,web",
                           reset=True, clear_tmp=True)

            # 注意：这里不再有「格式列表残缺就换保底格式下低分辨率」的分支。
            # 静默降级会让用户以为下到了 1440P/4K，实际却是 360P；失败就明确报错。

            # cookies 反而让视频被判不可用时，去掉 cookies 重试一次
            if st == "failed" and not job.cancel_event.is_set() and self._cookies_active(url) and \
                    "unavailable" in state["errors"].lower():
                self.post(lambda: self.show_banner(
                    "带 cookies 下载被拒，正在不带 cookies 重试…", "info"))
                self._no_cookies_for_this = True
                st = stage(reset=True, clear_tmp=True)

            # aria2c 报 16：目标文件名被占用/无法创建（常见于同名 mp4 正被播放器打开）。
            # 先换带视频 ID 的唯一文件名；仍不行就退回内置下载器。
            if st == "failed" and not job.cancel_event.is_set() and (
                    "exited with code 16" in state["errors"] or "errorCode=16" in state["errors"]):
                self.post(lambda: self.show_banner(
                    "目标文件名被占用或无法写入，正在换一个唯一文件名重试…", "info"))
                st = stage(force_unique=True, reset=True, clear_tmp=True)
                if st == "failed" and ("exited with code 16" in state["errors"] or
                                       "errorCode=16" in state["errors"]):
                    self.post(lambda: self.show_banner(
                        "换名后仍被占用，改用内置下载器再试一次…", "info"))
                    st = stage(force_unique=True, native=True, reset=True, clear_tmp=True)

            # 同名成品已存在：清晰度满足则直接完成；不满足（例如旧文件是
            # 1080P，这次选了 2160P）则换成带分辨率标记的新文件名重新下载。
            while (st == "ok" and state["existing"] and not job.cancel_event.is_set()
                   and Path(state["existing"]).is_file()):
                ok_existing, dims = self._existing_file_ok(Path(state["existing"]), job)
                if ok_existing:
                    job.used_existing = True
                    break
                if job.tpl_index >= 4:
                    break
                job.tpl_index += 1
                self.post(lambda d=dims: self.show_banner(
                    f"同名文件只有 {d[1] if d else '未知'}P，低于所选的 "
                    f"{job.expected_height or '更高'}P，正在另存为新文件重新下载…", "info"))
                st = stage(reset=True, **({"info_json": info_path} if info_path else {}))

            if st == "cancelled":
                self._cleanup_cancelled_job(job)
                self.post(lambda: self._download_cancelled(job))
                return
            if st != "ok":
                errs = state["errors"]
                self.post(lambda: self._download_done(iid, False, errs))
                return

            existing = state["existing"]
            video = Path(existing) if existing and Path(existing).is_file() else None
            if video is None:
                video = self._find_output_video(
                    outdir, job.before_files, job.started - 2,
                    audio_only=job.audio_only)
            if video is None:
                self.post(lambda: self._download_done(
                    iid, False,
                    (state["errors"] + "\n" if state["errors"] else "") +
                    "下载进程结束了，但没有生成成品文件。\n"
                    "常见原因：同名文件已存在且不满足所选清晰度、ffmpeg 合并失败，"
                    "或下载中途被中断。\n"
                    f"日志：{LOG_FILE}"))
                return

            # 下载完成后用 ffprobe 校验实际分辨率：防止“请求 1440P，实际拿到 360P”
            # 却因进程退出码为 0 被当成完成。
            expected = job.expected_height
            if not job.audio_only:
                dims = self._probe_video_height(video)
                if dims and expected and dims[1] < expected:
                    self.post(lambda v=str(video), d=dims, e=expected: self._download_done(
                        iid, False,
                        f"实际下载到的视频只有 {d[0]}×{d[1]}（{d[1]}P），低于所选清晰度（至少 {e}P）。\n"
                        "已阻止将其标记为完成，不会悄悄用低分辨率顶替。\n"
                        "常见原因：YouTube 被限流、只返回了残缺格式列表，或该视频本身没有更高清晰度。\n"
                        "请稍后重试，或把清晰度调低一档。\n"
                        f"低分辨率文件保留在：{v}\n"
                        f"日志：{LOG_FILE}", plain=True))
                    return
            self.rows[iid]["file"] = str(video)

            # 阶段二：字幕（尽力而为，失败不影响已完成的主体）
            if self.subs_var.get() and not job.audio_only and not job.cancel_event.is_set():
                self._attach_subs(url, outdir, iid, video)
            if job.cancel_event.is_set():
                # 主体已经下好；取消发生在取字幕阶段，保留成品，只结束任务状态
                self.post(lambda: self._download_cancelled(job))
                return

            note = ("文件已存在且清晰度符合所选设置，无需重复下载，已直接标记为完成。"
                    if job.used_existing else None)
            errs_final = state["errors"]
            self.post(lambda: self._download_done(iid, True, errs_final, note=note))
        finally:
            if info_path:
                try:
                    os.unlink(info_path)
                except OSError:
                    pass

    def _size_estimate(self):
        """估算本次要下载的音视频总大小（字节）；未知返回 None。"""
        info = (self.current_info or {}).get("info") or {}
        direct = info.get("filesize") or info.get("filesize_approx")
        if direct:
            try:
                return int(direct)
            except (TypeError, ValueError):
                pass
        fmts = info.get("formats") or []

        def fsize(f):
            try:
                return int(f.get("filesize") or f.get("filesize_approx") or 0)
            except (TypeError, ValueError):
                return 0

        q = self.quality_var.get()
        limit = 10 ** 6 if q == "最佳" or not q.isdigit() else int(q)
        vids = [f for f in fmts
                if not format_is_storyboard(f) and not format_is_audio_only(f)
                and 0 < format_tier(f) <= limit]
        auds = [f for f in fmts
                if not format_is_storyboard(f) and format_is_audio_only(f)]
        total = 0
        if vids:
            best_v = max(vids, key=lambda f: (format_tier(f), fsize(f)))
            total += fsize(best_v)
            if auds:
                total += fsize(max(auds, key=fsize))
        return total or None

    def _build_download_args(self, url, outdir, client=None, with_subs=True, fmt=None,
                             selected_format=None, unique=False, native=False,
                             info_json=None, restart=False, out_tpl=None, aria_conns=None):
        args = self._base_args(url, client=client)
        args += [
            # —— 抗中断：v2rayN 这类代理容易中途断流，这几项是主要防线 ——
            "--retries", "20",              # 单文件重试次数
            "--fragment-retries", "20",     # 分片重试
            "--file-access-retries", "5",
            "--retry-sleep", "exp=2:30",    # 指数退避：2 秒起，封顶 30 秒
            "--socket-timeout", "30",
        ]
        # 内置下载器回退时，旧的 .part 可能是 aria2c 多线程写的稀疏文件，
        # 无法安全续传，必须从头下（外层会先清掉本次产生的临时文件）。
        args += ["--no-continue"] if restart else ["--continue"]
        # —— 下载器选择 ——
        # YouTube 1440P/2160P/1080P 优先走 HLS 原生分片并发（16 并发实测可达
        # 10-16 MiB/s）；若全局套 aria2c，HLS 分片反而退化成 3-4 MiB/s。
        # 非 HLS/DASH 直链用 aria2c 16 连接（单连接限速下比 8 连接快约 3 倍）。
        # aria2c 找不到时退回内置下载器。
        use_hls = self._youtube_prefer_hls(url, fmt, selected_format)
        if use_hls:
            # HLS 走 yt-dlp 原生分片并发，不需要查找/启动 aria2c。
            args += ["--concurrent-fragments", "16"]
        else:
            aria = find_aria2c()
        ca = (aria.parent / "cacert.pem") if (not use_hls and aria) else None
        if not use_hls and aria and aria.is_file() and not native:
            # 按 Motrix 思路：文件大小 + 文件系统决定连接数/分片/缓存/预分配；
            # 同时开本机临时 RPC，用真实字节数/速度驱动界面进度（aria2c 的
            # 控制台进度行在管道里是块缓冲的，不能及时刷新 UI）。
            dargs = aria2_transfer_args(self._size_estimate(), outdir,
                                        max_conns=aria_conns,
                                        rpc=aria_rpc_endpoint())
            if ca and ca.is_file():
                # 正斜杠 + 引号：路径里有空格（如 D:\InvoVault for windows）时，
                # 不加引号会被 shlex 拆成两段，aria2c 直接退出。
                ca_arg = str(ca).replace(os.sep, "/")
                dargs += f' --ca-certificate="{ca_arg}"'
            if self._want_proxy(url):
                dargs += f" --all-proxy=http://{self.cfg['proxy']}"
            args += ["--downloader", f"http:{aria}",
                     "--downloader-args", f"aria2c:{dargs}"]
        elif not use_hls:
            args += ["--http-chunk-size", "10M", "--concurrent-fragments", "1"]
        # 格式选择：分辨率优先，编码只做同分辨率内的次级偏好
        # fmt 参数用于限流兜底重试（传死格式，不走排序）
        q_fmt, q_sort = self._quality_format(use_hls=use_hls)
        if fmt:
            q_fmt, q_sort = fmt, None
        args += ["-f", q_fmt]
        if q_sort:
            args += ["-S", q_sort]
        args += [
            "--merge-output-format", "mp4",
            "--newline", "--progress",
            "-o", os.path.join(outdir, out_tpl or (
                "%(title).120B [%(id)s].%(ext)s" if unique
                else "%(title).150B.%(ext)s")),
        ]
        if with_subs and self.subs_var.get():
            if site(url) == "bilibili":
                # B 站没有 "--write-auto-subs" 概念：字幕是 UP 主上传或 AI 字幕(ai-zh)
                args += ["--write-subs", "--sub-langs", "zh-Hans,zh-CN,zh,ai-zh"]
            else:
                # 优先简体；没有则回退繁中（YouTube 台湾中文频道常只提供 zh-TW）
                args += ["--write-auto-subs", "--write-subs",
                         "--sub-langs", "zh-Hans,zh-CN,zh-TW,zh-Hant"]
            args += ["--convert-subs", "srt"]
            if self.embed_var.get():
                args += ["--embed-subs"]
        if info_json:
            args += ["--load-info-json", str(info_json)]
        else:
            args += [url]
        return args

    def _find_output_video(self, outdir, before_names, since=0, audio_only=False):
        """找出本次下载产出的成品文件（排除 .part/.ytdl/.f137.mp4 等中间文件）。"""
        try:
            exts = ((".m4a", ".mp3", ".opus", ".ogg", ".flac", ".wav", ".aac", ".webm", ".mp4")
                    if audio_only else (".mp4", ".mkv", ".webm"))
            cands = []
            for p in Path(outdir).iterdir():
                try:
                    if not p.is_file():
                        continue
                    if p.suffix.lower() not in exts:
                        continue
                    if self._is_temp_artifact(p.name):
                        continue
                    st = p.stat()
                    if st.st_size <= 0:
                        continue
                    # 新增文件不看 mtime（--remote-time 会把它改回服务器时间）；
                    # 同名文件被本次覆盖时要求 mtime 变新。
                    if p.name not in before_names or st.st_mtime >= since:
                        cands.append(p)
                except OSError:
                    continue
            if cands:
                return max(cands, key=lambda f: f.stat().st_mtime)
        except Exception:
            pass
        return None

    def _expected_min_height(self, selected_format=None):
        """本次下载至少要达到的高度。

        - 双击单下某一格式：以该格式自己的高度为准（纯音频不校验分辨率）；
        - YouTube 数字档位：严格按所选值校验（下载前已拦住解析结果本身不足的情况）；
        - 其他站点（如 B 站）：按所选值与解析到的最好值取较小者，保持原有“最高可用”行为；
        - 「最佳」：按解析到的最好值校验，防止下载阶段重新解析退化成低分辨率。
        """
        if selected_format:
            if format_is_audio_only(selected_format):
                return 0
            return format_tier(selected_format) or int(selected_format.get("height") or 0)
        q = (getattr(self, "quality_var", None).get() if hasattr(self, "quality_var") else "") or ""
        cur = self.current_info or {}
        avail = self._max_video_height(cur.get("info") or {})
        if q.isdigit():
            req = int(q)
            if site(cur.get("url", "")) == "youtube":
                return req
            return min(req, avail) if avail else req
        return avail

    def _probe_video_height(self, path):
        """用 ffprobe/ffmpeg 读取成品视频的实际宽高，返回 (width, height) 或 None。"""
        ffdir = self.ffmpeg_dir or find_ffmpeg(self.cfg)
        exe_names = (lambda base: [base + ".exe", base]) if IS_WIN else (lambda base: [base])
        probe = None
        if ffdir:
            base = Path(ffdir)
            if base.is_file():
                base = base.parent
            for n in exe_names("ffprobe"):
                p = base / n
                if p.is_file():
                    probe = str(p)
                    break
        if not probe:
            probe = shutil.which("ffprobe")
        if probe:
            try:
                r = subprocess.run(
                    [probe, "-v", "error", "-select_streams", "v:0",
                     "-show_entries", "stream=width,height", "-of", "json", str(path)],
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                    timeout=60, env=subprocess_env())
                if r.returncode == 0 and r.stdout.strip():
                    for st in (json.loads(r.stdout) or {}).get("streams") or []:
                        w, h = int(st.get("width") or 0), int(st.get("height") or 0)
                        if h > 0:
                            return w, h
            except Exception:
                pass
        # ffprobe 不在时退回 ffmpeg -i 的文本输出里解析分辨率
        ff = None
        if ffdir:
            base = Path(ffdir)
            if base.is_file():
                base = base.parent
            for n in exe_names("ffmpeg"):
                p = base / n
                if p.is_file():
                    ff = str(p)
                    break
        if not ff:
            ff = shutil.which("ffmpeg")
        if ff:
            try:
                r = subprocess.run([ff, "-hide_banner", "-i", str(path)],
                                   capture_output=True, text=True, encoding="utf-8",
                                   errors="replace", timeout=60, env=subprocess_env())
                m = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", r.stderr or "")
                if m:
                    return int(m.group(1)), int(m.group(2))
            except Exception:
                pass
        return None

    def _attach_subs(self, url, outdir, iid, video_path=None):
        """单独取字幕。失败只提示，绝不影响已经下好的视频。

        关键：只认本次下载产生的字幕文件。
        之前用「目录里最新的 .srt」，结果把别的视频残留的字幕嵌进了当前视频
        （实测：唐密那集被嵌成了伊朗纪录片的中文字幕）。
        """
        try:
            before = {p.name for p in Path(outdir).glob("*.srt")}
            is_bili = site(url) == "bilibili"
            sub_flags = (["--write-subs", "--sub-langs", "zh-Hans,zh-CN,zh,ai-zh"] if is_bili else
                         ["--write-auto-subs", "--write-subs",
                          "--sub-langs", "zh-Hans,zh-CN,zh-TW,zh-Hant"])
            args = self._base_args(url) + [
                "--skip-download"] + sub_flags + [
                "--convert-subs", "srt",
                "-o", os.path.join(outdir, "%(title).150B.%(ext)s"),
                url,
            ]
            p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", env=subprocess_env(), timeout=240,
                               **popen_kwargs())

            # 只取本次新增的字幕
            after = [f for f in Path(outdir).glob("*.srt") if f.name not in before]

            # 再按视频文件名过滤：字幕名必须属于这个视频
            if video_path:
                stem = Path(video_path).stem
                same = [f for f in after if f.name.startswith(stem)]
                after = same or []

            # 一集本来就没有字幕 → 什么都不做（不要拿别人的字幕凑数）
            if not after:
                if p.returncode != 0:
                    msg = ("视频已下好，但字幕没取到（B 站字幕多为 AI 字幕，需要登录 cookies）。"
                           if is_bili else
                           "视频已下好，但字幕没取到（YouTube 限流）。稍后可重试。")
                    self.post(lambda m=msg: self.show_banner(m, "warn"))
                else:
                    site_name = "B 站" if is_bili else "YouTube"
                    self.post(lambda s=site_name: self.show_banner(
                        f"视频已下好。这集 {s} 上没有中文字幕，未生成字幕。", "info"))
                return

            if self.embed_var.get():
                self._embed_srt(video_path, after[0])
        except Exception as e:
            self.post(lambda: self.show_banner(f"字幕步骤出错（视频已完成）：{e}", "warn"))

    def _embed_srt(self, video_path, srt):
        """把 srt 软嵌进指定视频（mov_text）。失败保留外挂 srt，不动原文件。"""
        tmp = None
        try:
            if not video_path:
                return
            video = Path(video_path)
            if not video.is_file():
                return
            ffdir = find_ffmpeg(self.cfg) or self.ffmpeg_dir
            if ffdir and Path(ffdir).is_file():
                ffdir = str(Path(ffdir).parent)
            ff = str(Path(ffdir) / ffmpeg_names()[0]) if ffdir else (
                "ffmpeg.exe" if IS_WIN else "ffmpeg")
            tmp = video.with_name(video.stem + ".__embed.mp4")
            cmd = [ff, "-y", "-i", str(video), "-i", str(srt),
                   "-map", "0", "-map", "1", "-c", "copy", "-c:s", "mov_text",
                   "-metadata:s:s:0", "language=chi", str(tmp)]
            r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=900, **popen_kwargs())
            if r.returncode == 0 and tmp.is_file() and tmp.stat().st_size > 0:
                os.replace(tmp, video)
                tmp = None
        except Exception:
            pass
        finally:
            if tmp is not None:
                try:
                    tmp.unlink()
                except OSError:
                    pass

    def _signal_job_proc(self, job, force=False, p=None):
        """终止下载子进程（POSIX 连同整个进程组，Windows 连同进程树）。"""
        if p is None:
            with job.proc_lock:
                p = job.proc
        if p is None:
            return
        if IS_WIN:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            # Windows 的 taskkill 不加 /F 只会给 GUI 窗口发关闭消息，控制台子进程
            # 可能根本不退出；暂停/取消都直接强制结束整棵进程树，.part 会保留。
            cmd = ["taskkill", "/F", "/T", "/PID", str(p.pid)]
            try:
                subprocess.run(cmd, capture_output=True, creationflags=flags, timeout=15)
            except Exception:
                pass
            try:
                if p.poll() is None:
                    p.kill()
            except Exception:
                pass
            return
        if p.poll() is not None:
            return
        try:
            # macOS/Linux：连 ffmpeg/aria2c 等子进程一起停，否则会留下孤儿进程
            os.killpg(os.getpgid(p.pid), signal.SIGKILL if force else signal.SIGTERM)
        except Exception:
            try:
                p.kill() if force else p.terminate()
            except Exception:
                pass

    def _signal_job_proc_async(self, job, force=False):
        """从 UI 线程发终止信号；优雅终止 3 秒内没退出就升级为强杀。"""
        with job.proc_lock:
            p = job.proc
        self._signal_job_proc(job, force=force, p=p)
        if force or p is None:
            return

        def escalate():
            for _ in range(30):
                if p.poll() is not None:
                    return
                time.sleep(0.1)
            if job.pause_event.is_set() and not job.cancel_event.is_set():
                self._signal_job_proc(job, force=True, p=p)

        threading.Thread(target=escalate, daemon=True).start()

    def _run_download(self, args, job, tracker=None):
        """运行一次 yt-dlp 下载进程。

        返回 (status, errors, existing_path)；status 为 ok / failed / paused / cancelled。
        """
        try:
            p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, encoding="utf-8", errors="replace",
                                 bufsize=1, env=subprocess_env(), **popen_kwargs())
        except Exception as e:
            return "failed", str(e), None
        with job.proc_lock:
            job.proc = p
            stop_now = job.cancel_event.is_set() or job.pause_event.is_set()
        if stop_now:
            self._signal_job_proc(job, force=job.cancel_event.is_set(), p=p)

        # 完整输出留档：界面只显示摘要，排障要看原文
        # Windows: %APPDATA%\VideoDownloader\last-download.log
        log = None
        try:
            if LOG_FILE.stat().st_size > 2 * 1024 * 1024:
                LOG_FILE.replace(LOG_FILE.with_name("last-download.1.log"))
        except OSError:
            pass
        try:
            log = open(LOG_FILE, "a", encoding="utf-8", errors="replace")
            log.write("\n" + "=" * 70 + "\n")
            log.write(time.strftime("%Y-%m-%d %H:%M:%S") + "\n")
            safe_args = [re.sub(r"--rpc-secret=\S+", "--rpc-secret=***", str(a)) for a in args]
            log.write(" ".join(f'"{a}"' if " " in str(a) else str(a) for a in safe_args) + "\n")
            log.flush()
        except OSError:
            log = None

        errors = []
        existing = None
        rc = -1
        aria_dl = "--downloader" in args
        hls_dl = False
        try:
            _i = args.index("--concurrent-fragments")
            hls_dl = int(args[_i + 1]) > 1
        except (ValueError, IndexError, TypeError):
            pass

        def stage(text):
            self.post(lambda t=text: self._set_stage_status(job.iid, t))

        # aria2c 的 stdout 进度行在管道中会被块缓冲（几行凑满缓冲区或进程退出
        # 才一起输出），只在日志里解析会出现“0% → 97%”的假跳变。这里额外通过
        # aria2c 的本地 JSON-RPC 轮询真实已完成字节数与速度，持续更新界面。
        rpc_cfg = aria_rpc_from_args(args) if aria_dl else None
        stop_rpc = threading.Event()
        rpc_thread = None
        if rpc_cfg and tracker is not None:
            def aria_progress_loop(cfg=rpc_cfg):
                stopped_gids = set()
                while not stop_rpc.is_set():
                    if job.pause_event.is_set() or job.cancel_event.is_set():
                        break
                    try:
                        res = aria_rpc_active(cfg[0], cfg[1], timeout=0.25)
                        if res is not None:
                            done, total, speed = res
                            if total > 0 and done >= 0:
                                pct = min(100.0, done * 100.0 / total)
                                total_pct = tracker.update(pct)
                                sp_text = fmt_speed_bps(speed)
                                if sp_text and speed > 0 and done < total:
                                    eta_text = fmt_eta_sec((total - done) / speed)
                                else:
                                    eta_text = ""
                                if not (job.pause_event.is_set() or job.cancel_event.is_set()):
                                    self.post(lambda v=total_pct, s=sp_text, e=eta_text:
                                              self._set_progress(job.iid, v, s, e))
                        else:
                            # 启用了 RPC 的 aria2c 下载完成后会驻留等指令；检测到
                            # 当前任务结束时终止它（保留成功/失败退出码），让 yt-dlp
                            # 立刻进入下一路音频或合并。
                            stopped = aria_rpc_request(
                                "aria2.tellStopped", [0, 20], cfg[0], cfg[1], timeout=0.25)
                            if isinstance(stopped, list) and stopped:
                                item = stopped[-1]
                                gid = str(item.get("gid") or "")
                                if gid not in stopped_gids:
                                    stopped_gids.add(gid)
                                    ok_task = str(item.get("status") or "") == "complete"
                                    if not stop_aria_child_process(p.pid, ok_task):
                                        aria_rpc_request(
                                            "aria2.shutdown", [], cfg[0], cfg[1], timeout=0.25)
                                    stop_rpc.wait(0.25)
                                    continue
                    except Exception:
                        pass
                    stop_rpc.wait(0.35)
            rpc_thread = threading.Thread(target=aria_progress_loop, daemon=True)
            rpc_thread.start()

        try:
            assert p.stdout is not None
            for line in p.stdout:
                line = line.rstrip()
                if not line:
                    continue
                if log:
                    try:
                        log.write(line + "\n")
                    except OSError:
                        pass
                # —— 首包/首个进度之前的阶段提示 ——
                if line.startswith("[info]") and "Downloading" in line:
                    m_fmt = re.search(r"Downloading\s+.*?format\(s\):\s*(\S+)", line)
                    stage(f"准备 {m_fmt.group(1)}…" if m_fmt else "读取格式信息…")
                    continue
                if line.startswith("[hlsnative] Downloading m3u8 manifest"):
                    stage("获取分片列表…")
                    continue
                if line.startswith("[hlsnative] Total fragments:"):
                    m_frag = re.search(r"Total fragments:\s*(\d+)", line)
                    stage(f"准备 {m_frag.group(1)} 个分片…" if m_frag else "准备分片下载…")
                    continue
                if "Writing temporary cookies file" in line:
                    if aria_dl:
                        stage("传递 cookies…")
                    continue
                if line.startswith("[download] Resuming download at byte"):
                    stage("断点续传…")
                    continue
                # "Destination:" 行表示开始下载下一个文件（视频+音频分离流等）
                if line.startswith("[download] Destination:"):
                    dest = line.split("Destination:", 1)[1].strip()
                    if dest and dest not in job.destinations:
                        job.destinations.append(dest)
                    if tracker is not None:
                        tracker.on_destination()
                    if aria_dl:
                        stage("aria2c 连接中…")
                    elif hls_dl:
                        stage("连接分片服务器…")
                    else:
                        stage("连接服务器…")
                    continue
                m_already = re.match(r"^\[download\]\s+(.+?)\s+has already been downloaded(?:\s|$)",
                                     line)
                if m_already:
                    existing = m_already.group(1).strip().strip('"')
                    continue
                mp = re.search(r"\[download\]\s+([\d.]+)%", line)
                if mp:
                    pct = float(mp.group(1))
                    mf = re.search(r"\(frag\s+(\d+)/(\d+)\)", line)
                    fd = int(mf.group(1)) if mf else None
                    ft = int(mf.group(2)) if mf else None
                    ms = re.search(r"\bat\s+([\d.]+\s*[KMGi]*B/s)", line)
                    me = re.search(r"\bETA\s+([\d:]+)", line)
                    speed = ms.group(1).replace(" ", "") if ms else ""
                    eta = me.group(1) if me else ""
                    total = tracker.update(pct, fd, ft) if tracker is not None else pct
                    self.post(lambda v=total, sp=speed, e=eta: self._set_progress(job.iid, v, sp, e))
                    continue
                # aria2c 的进度输出：
                # [#2d4a41 55MiB/121MiB(46%) CN:8 DL:7.5MiB ETA:8s]
                if line.startswith("[#"):
                    ma = re.search(
                        r"\((\d+)%\)\s*CN:\d+\s*DL:([\d.]+[KMGT]?i?B)(?:\s+ETA:([0-9hms:]+))?",
                        line)
                    if ma:
                        pct = float(ma.group(1))
                        sp = ma.group(2) + "/s"
                        eta = ma.group(3) or ""
                        total = tracker.update(pct) if tracker is not None else pct
                        self.post(lambda v=total, spv=sp, e=eta: self._set_progress(
                            job.iid, v, spv, e))
                        continue
                if "ERROR" in line or "Exception:" in line or "errorCode=" in line:
                    errors.append(line)
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._signal_job_proc(job, force=True, p=p)
                try:
                    p.wait(timeout=10)
                except Exception:
                    pass
            rc = p.returncode if p.returncode is not None else -1
        finally:
            stop_rpc.set()
            if rpc_thread is not None:
                rpc_thread.join(timeout=1.0)
            with job.proc_lock:
                if job.proc is p:
                    job.proc = None
            if log:
                try:
                    log.write(f"EXIT {rc}\n")
                    log.flush()
                    log.close()
                except OSError:
                    pass

        err_text = "\n".join(errors)
        if job.cancel_event.is_set():
            self._signal_job_proc(job, force=True, p=p)
            return "cancelled", err_text, existing
        if job.pause_event.is_set():
            # 暂停时子进程可能还没被信号杀掉（刚 Popen/刚结束），补一次信号兜底
            self._signal_job_proc(job, force=False, p=p)
            return "paused", err_text, existing
        if rc == 0:
            return "ok", err_text, existing
        return "failed", err_text, existing

    def _set_stage_status(self, iid, text):
        """下载等待首包/分片时在状态列显示当前阶段，避免长时间只有“准备中”。"""
        if not getattr(self, "downloading", False):
            return
        job = getattr(self, "_job", None)
        if job is not None and (job.pause_event.is_set() or job.cancel_event.is_set()):
            return
        try:
            vals = list(self.queue.item(iid, "values"))
            if not vals or vals[2] in ("完成", "失败", "已暂停", "已取消"):
                return
            vals[2] = text
            self.queue.item(iid, values=vals, tags=("run",))
        except (tk.TclError, IndexError, ValueError):
            pass

    def _set_progress(self, iid, pct, speed="", eta=""):
        try:
            pct = max(0.0, min(100.0, float(pct)))
            self.pbar["value"] = pct
            vals = list(self.queue.item(iid, "values"))
            vals[1] = f"{pct:.1f}%"
            if speed:
                # 状态列宽度有限，压缩成 "1.2M/s 剩05:32"
                sp = speed.replace("iB/s", "/s").replace("B/s", "/s")
                # aria2c 的 ETA 可能是纯秒数（如 44）或带单位（21m/1m23s）
                if eta and eta.isdigit():
                    eta = eta + "s"
                vals[2] = f"{sp}" + (f" 剩{eta}" if eta else "")
            else:
                vals[2] = "下载中"
            self.queue.item(iid, values=vals, tags=("run",))
        except (tk.TclError, ValueError):
            pass

    def _download_done(self, iid, ok, err, plain=False, note=None):
        self.downloading = False
        self._job = None
        self.btn_download.configure(state="normal")
        self.btn_pause.configure(state="disabled", text="暂停")
        self.btn_cancel.configure(state="disabled")
        if ok:
            # 只认成品视频：绝不把分离的 .m4a 音轨当成下载结果
            d = self.rows.get(iid) or {}
            best = d.get("file") or ""
            if not (best and Path(best).is_file()):
                best, best_t = "", 0
                try:
                    for f in Path(d.get("path", "")).iterdir():
                        if f.suffix.lower() not in (
                                ".mp4", ".mkv", ".webm", ".m4a", ".mp3",
                                ".opus", ".ogg", ".flac", ".wav", ".aac"):
                            continue
                        if self._is_temp_artifact(f.name):
                            continue
                        t = f.stat().st_mtime
                        if t > best_t:
                            best, best_t = str(f), t
                except OSError:
                    pass
                if best:
                    d["file"] = best
                    self.rows[iid] = d
        try:
            vals = list(self.queue.item(iid, "values"))
            vals[1] = "100%" if ok else vals[1]
            vals[2] = "完成" if ok else "失败"
            self.queue.item(iid, values=vals, tags=("done",) if ok else ("err",))
        except tk.TclError:
            pass
        if ok:
            self.pbar["value"] = 100
            self.status_var.set("下载完成")
            self.clear_banner()
            if note:
                self.show_banner(note, "info")
            f = (self.rows.get(iid) or {}).get("file")
            if f:
                self._last_file = f
                self.path_bar.configure(text="📁 " + f + "   （点击打开）")
        else:
            if err:
                msg = err if plain else self._pretty_error(err, (self.rows.get(iid) or {}).get("url", ""))
            else:
                msg = "下载失败，未知原因"
            self.status_var.set("下载失败")
            self.show_banner(msg, "err")

    def _on_job_paused(self, job):
        if self._job is not job or not self.downloading:
            return
        self.btn_pause.configure(state="normal", text="继续")
        self.status_var.set("已暂停（点「继续」断点续传，或点「取消」放弃）")
        try:
            vals = list(self.queue.item(job.iid, "values"))
            vals[2] = "已暂停"
            self.queue.item(job.iid, values=vals, tags=("paused",))
        except tk.TclError:
            pass

    def _on_job_resumed(self, job):
        if self._job is not job or not self.downloading:
            return
        self.btn_pause.configure(state="normal", text="暂停")
        self.status_var.set("继续下载…")
        try:
            vals = list(self.queue.item(job.iid, "values"))
            vals[2] = "下载中"
            self.queue.item(job.iid, values=vals, tags=("run",))
        except tk.TclError:
            pass

    def _download_cancelled(self, job):
        if self._job is not None and self._job is not job:
            return
        self._job = None
        self.downloading = False
        self.btn_download.configure(state="normal")
        self.btn_pause.configure(state="disabled", text="暂停")
        self.btn_cancel.configure(state="disabled")
        try:
            vals = list(self.queue.item(job.iid, "values"))
            vals[2] = "已取消"
            self.queue.item(job.iid, values=vals, tags=("cancel",))
        except tk.TclError:
            pass
        self.pbar["value"] = 0
        self.status_var.set("已取消下载")
        self.show_banner("已取消下载，未完成的临时文件已清理。", "info")

    def toggle_pause(self):
        job = self._job
        if not self.downloading or job is None or job.cancel_event.is_set():
            return
        if not job.pause_event.is_set():
            job.pause_event.set()
            self.btn_pause.configure(text="继续")
            self.status_var.set("正在暂停…")
            self._signal_job_proc_async(job, force=False)
            self.post(lambda: self._on_job_paused(job))
        else:
            job.pause_event.clear()
            self.btn_pause.configure(text="暂停")
            self._on_job_resumed(job)

    def cancel_download(self):
        job = self._job
        if not self.downloading or job is None:
            return
        job.cancel_event.set()
        job.pause_event.clear()
        self.btn_pause.configure(state="disabled", text="暂停")
        self.btn_cancel.configure(state="disabled")
        self.status_var.set("正在取消…")
        self._signal_job_proc_async(job, force=True)

    def _open_last_file(self, event=None):
        if self._last_file and os.path.isfile(self._last_file):
            try:
                open_path(self._last_file)
            except OSError:
                pass
        elif self._last_file:
            try:
                open_path(os.path.dirname(self._last_file))
            except OSError:
                pass

    def open_download_dir(self):
        """打开下载文件夹；刚下好的文件在的话，直接在文件管理器里选中它。"""
        f = getattr(self, "_last_file", None)
        if f and os.path.isfile(f):
            reveal_path(f)
            return
        d = self.dir_var.get().strip()
        if not d:
            self.show_banner("还没设置保存目录（在「保存到」里选一个）。", "warn")
            return
        try:
            Path(d).mkdir(parents=True, exist_ok=True)
            open_path(d)
        except OSError:
            self.show_banner("打不开：" + d, "warn")

    def on_queue_double(self, event):
        sel = self.queue.selection()
        if not sel:
            return
        d = self.rows.get(sel[0])
        if not d:
            return
        # 优先用实际下载到的文件
        target = d.get("file")
        if target and os.path.isfile(target):
            try:
                open_path(target)
                return
            except OSError:
                pass
        try:
            open_path(d["path"])
        except OSError:
            self.show_banner("打不开目录：" + d["path"])

    # ---- 设置 ----
    def open_settings(self):
        w = tk.Toplevel(self)
        w.title("设置")
        w.geometry("660x470")
        w.transient(self)
        w.grab_set()

        frm = ttk.Frame(w, padding=14)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="ffmpeg 目录").grid(row=0, column=0, sticky="w", pady=6)
        ff = tk.StringVar(value=self.ffmpeg_dir or self.cfg.get("ffmpeg_dir", ""))
        ttk.Entry(frm, textvariable=ff, width=40).grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Button(frm, text="…", width=3,
                   command=lambda: ff.set(filedialog.askdirectory() or ff.get())
                   ).grid(row=0, column=2)

        ttk.Label(frm, text="代理地址").grid(row=1, column=0, sticky="w", pady=6)
        px = tk.StringVar(value=self.cfg.get("proxy", ""))
        ttk.Entry(frm, textvariable=px, width=40).grid(row=1, column=1, sticky="ew", padx=6)

        up = tk.BooleanVar(value=self.cfg.get("use_proxy", True))
        prow = ttk.Frame(frm)
        prow.grid(row=2, column=1, sticky="w", padx=6)
        ttk.Checkbutton(prow, text="YouTube 走代理", variable=up).pack(side="left")
        upb = tk.BooleanVar(value=self.cfg.get("use_proxy_bilibili", False))
        ttk.Checkbutton(prow, text="B 站也走代理（一般不用）", variable=upb).pack(side="left", padx=(12, 0))

        ttk.Label(frm, text="YouTube cookies").grid(row=3, column=0, sticky="w", pady=6)
        ck = tk.StringVar(value=self.cfg.get("cookies_file", ""))
        ttk.Entry(frm, textvariable=ck, width=40).grid(row=3, column=1, sticky="ew", padx=6)

        def pick_ck():
            p = filedialog.askopenfilename(
                title="选择 cookies.txt",
                filetypes=[("Cookies 文本", "*.txt"), ("所有文件", "*.*")])
            if p:
                ck.set(p)
        ttk.Button(frm, text="…", width=3, command=pick_ck).grid(row=3, column=2)

        ttk.Label(frm, text="B 站 cookies").grid(row=4, column=0, sticky="w", pady=6)
        cb = tk.StringVar(value=self.cfg.get("cookies_file_bili", ""))
        ttk.Entry(frm, textvariable=cb, width=40).grid(row=4, column=1, sticky="ew", padx=6)

        def pick_cb():
            p = filedialog.askopenfilename(
                title="选择 B 站 cookies.txt",
                filetypes=[("Cookies 文本", "*.txt"), ("所有文件", "*.*")])
            if p:
                cb.set(p)
        ttk.Button(frm, text="…", width=3, command=pick_cb).grid(row=4, column=2)

        ttk.Label(frm, text="提示：代理端口可从系统 Internet 设置读取，\n"
                            "常见 7890（Clash/ClashX）或 10808（v2rayN）。\n"
                            "若提示「验证身份」，多半是 VPN 出口 IP 被标记：\n"
                            "换一条代理，或导入浏览器 cookies（Chrome 装\n"
                            "「Get cookies.txt LOCALLY」导出 youtube.com 即可）。\n"
                            "B 站：直连即可；1080P+/4K、大会员、UP 主字幕\n"
                            "需要导入 bilibili.com 的登录 cookies。",
                  foreground=UI_MUTED, justify="left").grid(row=5, column=1, sticky="w", padx=6, pady=8)

        def ok():
            self.cfg["ffmpeg_dir"] = ffmpeg_dir_from_setting(ff.get())
            self.cfg["proxy"] = normalize_proxy(px.get())
            self.cfg["use_proxy"] = up.get()
            self.cfg["use_proxy_bilibili"] = upb.get()
            self.cfg["cookies_file"] = ck.get().strip()
            self.cfg["cookies_file_bili"] = cb.get().strip()
            save_config(self.cfg)
            self.ffmpeg_dir = find_ffmpeg(self.cfg)
            self._check_env()
            w.destroy()

        btns = ttk.Frame(frm)
        btns.grid(row=6, column=0, columnspan=3, sticky="e", pady=10)
        ttk.Button(btns, text="保存", command=ok, width=10).pack(side="right")
        ttk.Button(btns, text="取消", command=w.destroy, width=10).pack(side="right", padx=6)

        frm.columnconfigure(1, weight=1)


def enable_dpi_awareness():
    """高 DPI 屏幕（如 125%/150% 缩放）下启用 DPI 感知，避免 Windows 位图拉伸导致界面模糊。"""
    if sys.platform != "win32":
        return 1.0
    try:
        # Windows 8.1+：system DPI aware
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        return 1.0
    return 1.0


def main():
    # 打包后：.app 里没有独立的 python 解释器，用它自身当 yt-dlp 的 CLI 入口
    if len(sys.argv) > 1 and sys.argv[1] == "--ytdlp":
        sys.argv = ["yt-dlp"] + sys.argv[2:]
        from yt_dlp import main as ytdlp_main
        ytdlp_main()
        return

    # PyInstaller 下 yt-dlp 若启用多进程/并发分片，需要这一步
    try:
        import multiprocessing
        multiprocessing.freeze_support()
    except Exception:
        pass

    enable_dpi_awareness()
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
