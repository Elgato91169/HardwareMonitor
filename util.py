"""Fungsi bantu umum: jalankan perintah OS / PowerShell, format angka."""
import base64
import json
import re
import subprocess
import sys

IS_WIN = sys.platform.startswith("win")
IS_LINUX = sys.platform.startswith("linux")
IS_MAC = sys.platform == "darwin"


def run(cmd, timeout=20, encoding=None, need_ok=True):
    """Jalankan perintah dan kembalikan stdout (str). Kalau gagal -> ''."""
    kw = {"creationflags": 0x08000000} if IS_WIN else {}  # CREATE_NO_WINDOW
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           encoding=encoding, errors="replace",
                           stdin=subprocess.DEVNULL, **kw)
    except Exception:
        return ""
    if need_ok and r.returncode != 0:
        return ""
    return (r.stdout or "").strip()


_PS_HEAD = ("$ErrorActionPreference='SilentlyContinue';$ProgressPreference='SilentlyContinue';"
            "[Console]::OutputEncoding=[Text.Encoding]::UTF8;")


def powershell_json(script, timeout=40):
    """Jalankan skrip PowerShell (yang berakhir dengan ConvertTo-Json) -> objek Python."""
    if not IS_WIN:
        return None
    enc = base64.b64encode((_PS_HEAD + script).encode("utf-16-le")).decode()
    out = run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
               "-EncodedCommand", enc], timeout=timeout, encoding="utf-8", need_ok=False)
    if not out:
        return None
    try:
        return json.loads(out)
    except ValueError:
        return None


def as_list(x):
    """ConvertTo-Json mengembalikan objek tunggal (bukan list) kalau isinya satu."""
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


def parse_size(v):
    """'32K', '1 MiB', 1048576 -> byte (int)."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return int(v)
    m = re.match(r"\s*([\d.]+)\s*([KMG]?)", str(v).upper().replace("IB", "B"))
    if not m:
        return None
    mult = {"": 1, "K": 1024, "M": 1024 ** 2, "G": 1024 ** 3}[m.group(2)]
    return int(float(m.group(1)) * mult)


def fmt_bytes(n, digits=1):
    if n is None:
        return "N/A"
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB", "PB"):
        if abs(n) < 1024 or unit == "PB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.{digits}f} {unit}"
        n /= 1024


def fmt_size(n):
    """Ukuran cache tanpa pembulatan menyesatkan: 1310720 -> '1.25 MB', 49152 -> '48 KB'."""
    if n is None:
        return "N/A"
    n = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            txt = f"{n:.0f}" if abs(n - round(n)) < 0.005 else f"{n:.2f}".rstrip("0").rstrip(".")
            return f"{txt} {unit}"
        n /= 1024


def fmt_rate(bps):
    return "N/A" if bps is None else fmt_bytes(bps) + "/s"


def fmt_mhz(mhz):
    return "N/A" if mhz is None else f"{mhz:,.0f} MHz"


def fmt_num(n):
    return "N/A" if n is None else f"{n:,.0f}"


def fmt_dur(sec):
    sec = int(sec)
    d, r = divmod(sec, 86400)
    h, r = divmod(r, 3600)
    m, s = divmod(r, 60)
    return (f"{d}h " if d else "") + f"{h:02d}:{m:02d}:{s:02d}"
