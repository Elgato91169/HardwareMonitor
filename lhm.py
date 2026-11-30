"""Pembantu LibreHardwareMonitor (sumber sensor yang butuh driver: suhu inti CPU, Vcore, bus speed).

LibreHardwareMonitor memakai driver PawnIO dan harus jalan sebagai Administrator. Aplikasi ini membaca
datanya lewat web server bawaan LHM (http://127.0.0.1:8085/data.json, hanya komputer ini).
Lisensi LibreHardwareMonitor: MPL 2.0 (https://github.com/LibreHardwareMonitor/LibreHardwareMonitor).
"""
import glob
import os
import subprocess
import sys
import xml.etree.ElementTree as ET

RELEASES = "https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases"
WINGET_CMD = "winget install LibreHardwareMonitor.LibreHardwareMonitor"


def app_dir():
    return os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))


def find_exe():
    """Cari LibreHardwareMonitor.exe: folder tools\\ di samping aplikasi, Program Files, atau hasil winget."""
    cands = [os.path.join(app_dir(), "tools", "LibreHardwareMonitor", "LibreHardwareMonitor.exe"),
             os.path.join(app_dir(), "LibreHardwareMonitor", "LibreHardwareMonitor.exe"),
             r"C:\Program Files\LibreHardwareMonitor\LibreHardwareMonitor.exe",
             r"C:\Program Files (x86)\LibreHardwareMonitor\LibreHardwareMonitor.exe"]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        cands += glob.glob(os.path.join(local, "Microsoft", "WinGet", "Packages", "LibreHardwareMonitor*",
                                        "LibreHardwareMonitor.exe"))
        cands += glob.glob(os.path.join(local, "Programs", "LibreHardwareMonitor", "LibreHardwareMonitor.exe"))
    return next((c for c in cands if os.path.isfile(c)), None)


def enable_web_server(exe):
    """Best-effort: tulis pengaturan agar web server LHM aktif (port 8085) di LibreHardwareMonitor.config.
    Gagal diam-diam bila folder tidak bisa ditulis; pengguna tetap bisa mencentang Options > Remote Web Server."""
    cfg = os.path.join(os.path.dirname(exe), "LibreHardwareMonitor.config")
    try:
        if os.path.exists(cfg):
            tree = ET.parse(cfg)
            root = tree.getroot()
        else:
            root = ET.Element("configuration")
            tree = ET.ElementTree(root)
        app = root.find("appSettings")
        if app is None:
            app = ET.SubElement(root, "appSettings")
        for key, val in (("runWebServerMenuItem", "true"), ("listenerPort", "8085"),
                         ("startMinMenuItem", "true"), ("minTrayMenuItem", "true")):
            el = next((e for e in app.findall("add") if e.get("key") == key), None)
            if el is None:
                ET.SubElement(app, "add", key=key, value=val)
            else:
                el.set("value", val)
        tree.write(cfg, encoding="utf-8", xml_declaration=True)
        return True
    except Exception:
        return False


def launch_admin(exe):
    """Jalankan LHM sebagai Administrator (jendela UAC muncul). -> (berhasil, pesan)"""
    try:
        import ctypes
        r = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, None, os.path.dirname(exe), 7)  # 7 = minimized
        return (r > 32), ("LibreHardwareMonitor dijalankan. Setujui jendela UAC; data muncul dalam beberapa detik."
                          if r > 32 else "Dibatalkan atau gagal dijalankan (kode %s)." % r)
    except Exception as e:
        return False, f"Gagal menjalankan: {e}"


def install_winget():
    """Buka jendela cmd yang menjalankan winget (pemasangan driver PawnIO minta persetujuan admin)."""
    subprocess.Popen(["cmd", "/c", "start", "cmd", "/k", WINGET_CMD])
