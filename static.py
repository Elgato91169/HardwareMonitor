"""Info statis (dibaca sekali di awal) -> tab CPU, Caches, Mainboard, Memory, SPD, Graphics.

Dijalankan di thread latar supaya UI langsung muncul. Hasil diisi bertahap ke dict `store`;
UI menampilkan '...' untuk kunci yang belum ada.
Sumber data: Windows -> PowerShell/CIM + ctypes, Linux -> /sys + dmidecode/lsblk/lspci,
macOS -> sysctl/system_profiler.
"""
import json
import os
import platform
import re
import shutil

import psutil

from util import IS_LINUX, IS_MAC, IS_WIN, as_list, parse_size, powershell_json, run

SMBIOS_MEM_TYPE = {18: "DDR", 19: "DDR2", 20: "DDR2 FB-DIMM", 24: "DDR3", 26: "DDR4",
                   27: "LPDDR", 28: "LPDDR2", 29: "LPDDR3", 30: "LPDDR4", 32: "HBM",
                   33: "HBM2", 34: "DDR5", 35: "LPDDR5", 36: "HBM3"}
FORM_FACTOR = {8: "DIMM", 12: "SODIMM", 21: "BGA (solder)"}

ISA = [("MMX", ("mmx",)), ("SSE", ("sse",)), ("SSE2", ("sse2",)), ("SSE3", ("sse3", "pni")),
       ("SSSE3", ("ssse3",)), ("SSE4.1", ("sse4_1",)), ("SSE4.2", ("sse4_2",)),
       ("AVX", ("avx",)), ("AVX2", ("avx2",)), ("AVX-512", ("avx512f",)), ("FMA3", ("fma",)),
       ("AES", ("aes",)), ("SHA", ("sha_ni", "sha")), ("BMI1", ("bmi1",)), ("BMI2", ("bmi2",)),
       ("VT-x", ("vmx",)), ("AMD-V", ("svm",)), ("NEON", ("neon", "asimd"))]

_WIN_SCRIPT = r"""
$o=[ordered]@{}
$o.cpu=@(Get-CimInstance Win32_Processor | Select-Object Name,Manufacturer,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed,SocketDesignation,L2CacheSize,L3CacheSize,VirtualizationFirmwareEnabled)
$o.board=@(Get-CimInstance Win32_BaseBoard | Select-Object Manufacturer,Product,Version)
$o.bios=@(Get-CimInstance Win32_BIOS | Select-Object Manufacturer,SMBIOSBIOSVersion,@{n='ReleaseDate';e={ if($_.ReleaseDate){$_.ReleaseDate.ToString('yyyy-MM-dd')} }})
$o.sys=@(Get-CimInstance Win32_ComputerSystem | Select-Object Manufacturer,Model)
$o.mem=@(Get-CimInstance Win32_PhysicalMemory | Select-Object BankLabel,DeviceLocator,Capacity,Speed,ConfiguredClockSpeed,Manufacturer,PartNumber,SMBIOSMemoryType,FormFactor,ConfiguredVoltage)
$o.gpu=@(Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM,DriverVersion,CurrentHorizontalResolution,CurrentVerticalResolution,CurrentRefreshRate)
$o.disk=@(Get-PhysicalDisk | Select-Object FriendlyName,MediaType,BusType,Size,HealthStatus)
$o | ConvertTo-Json -Depth 4 -Compress
"""

_WIN_DEVICES = r"""
$e=@(Get-CimInstance Win32_PnPEntity)
$o=[ordered]@{}
$o.pci=@($e | Where-Object { $_.PNPDeviceID -like 'PCI\*' } | ForEach-Object { $_.Name })
$o.usb=@($e | Where-Object { $_.PNPDeviceID -like 'USB\*' } | ForEach-Object { $_.Name })
$o | ConvertTo-Json -Compress
"""


def _read(path):
    try:
        with open(path, errors="replace") as f:
            return f.read().strip()
    except OSError:
        return None


def _num(s):
    m = re.search(r"\d+(\.\d+)?", s or "")
    return float(m.group()) if m else None


# ------------------------------------------------------------------ OS
def os_info():
    d = {"system": platform.system(), "release": platform.release(),
         "version": platform.version(), "machine": platform.machine(),
         "python": platform.python_version()}
    name = None
    if IS_WIN:
        try:
            build = int(platform.version().split(".")[2])
        except (IndexError, ValueError):
            build = 0
        ver = "11" if build >= 22000 else platform.release()   # Windows 11 = build >= 22000
        name = f"Windows {ver}" + (f" (build {build})" if build else "")
    elif IS_LINUX:
        try:
            name = platform.freedesktop_os_release().get("PRETTY_NAME")
        except Exception:
            name = None
    elif IS_MAC:
        name = f"macOS {platform.mac_ver()[0]}"
    d["name"] = name or f"{platform.system()} {platform.release()}"
    return d


# ------------------------------------------------------------------ CPU
def cpu_info(bundle):
    try:
        import cpuinfo
        ci = cpuinfo.get_cpu_info() or {}
    except Exception:
        ci = {}
    w = (as_list(bundle.get("cpu")) or [{}])[0]
    flags = set(ci.get("flags") or [])
    name = re.sub(r"\s+", " ", (w.get("Name") or ci.get("brand_raw") or platform.processor()
                                or "Unknown")).strip()
    vendor_raw = ci.get("vendor_id_raw") or w.get("Manufacturer") or ""
    vendor = {"GenuineIntel": "Intel", "AuthenticAMD": "AMD"}.get(vendor_raw, vendor_raw or "N/A")
    base = w.get("MaxClockSpeed")  # di Windows ini = clock nominal
    if not base:
        hz = ci.get("hz_advertised")
        if hz and hz[0]:
            base = hz[0] / 1e6
    maxf = None
    try:
        f = psutil.cpu_freq()
        maxf = (f.max or None) if f else None
    except Exception:
        pass
    isa = [label for label, cands in ISA if any(c in flags for c in cands)]
    virt = []
    if "vmx" in flags:
        virt.append("VT-x")
    if "svm" in flags:
        virt.append("AMD-V")
    if "VirtualizationFirmwareEnabled" in w:
        virt.append("aktif di BIOS" if w["VirtualizationFirmwareEnabled"] else "nonaktif di BIOS")
    l2 = parse_size(ci.get("l2_cache_size"))
    l3 = parse_size(ci.get("l3_cache_size"))
    if w.get("L2CacheSize"):
        l2 = int(w["L2CacheSize"]) * 1024
    if w.get("L3CacheSize"):
        l3 = int(w["L3CacheSize"]) * 1024
    fam, mod, step = ci.get("family"), ci.get("model"), ci.get("stepping")
    fms = None
    if fam is not None and mod is not None:
        fms = f"{fam} ({fam:#x}) / {mod} ({mod:#x}) / {step}" if isinstance(fam, int) and \
            isinstance(mod, int) else f"{fam} / {mod} / {step}"
    return {
        "name": name, "vendor": vendor,
        "arch": f"{ci.get('arch_string_raw') or platform.machine()} ({ci.get('bits', '?')}-bit)",
        "socket": w.get("SocketDesignation"), "fms": fms,
        "isa": ", ".join(isa) if isa else None,
        "physical": psutil.cpu_count(False), "logical": psutil.cpu_count(True),
        "packages": len(as_list(bundle.get("cpu"))) or 1,
        "base_mhz": base, "max_mhz": maxf, "virt": ", ".join(virt) or None,
        "l2_size": l2, "l3_size": l3,
    }


# ------------------------------------------------------------------ cache
def _linux_caches():
    base = "/sys/devices/system/cpu"
    groups = {}
    for cpu in os.listdir(base):
        if not re.fullmatch(r"cpu\d+", cpu):
            continue
        cdir = f"{base}/{cpu}/cache"
        if not os.path.isdir(cdir):
            continue
        for idx in os.listdir(cdir):
            if not idx.startswith("index"):
                continue
            p = f"{cdir}/{idx}/"
            level, typ, size = _read(p + "level"), _read(p + "type"), parse_size(_read(p + "size"))
            if not level or not size:
                continue
            ways, line = _read(p + "ways_of_associativity"), _read(p + "coherency_line_size")
            ways = int(ways) if ways and ways.isdigit() and int(ways) > 0 else None
            line = int(line) if line and line.isdigit() else None
            shared = _read(p + "shared_cpu_list") or cpu
            groups.setdefault((int(level), typ, size, ways, line), set()).add(shared)
    return [{"level": k[0], "type": k[1], "size": k[2], "ways": k[3], "fully": False,
             "line": k[4], "instances": len(v)} for k, v in groups.items()]


def _mac_caches():
    def sc(name):
        v = run(["sysctl", "-n", name])
        return int(v) if v.isdigit() else None
    line = sc("hw.cachelinesize")
    out = []
    for lvl, typ, name in ((1, "Data", "hw.l1dcachesize"), (1, "Instruction", "hw.l1icachesize"),
                           (2, "Unified", "hw.l2cachesize"), (3, "Unified", "hw.l3cachesize")):
        s = sc(name)
        if s:
            out.append({"level": lvl, "type": typ, "size": s, "ways": None, "fully": False,
                        "line": line, "instances": 1})
    return out


def cache_info(cpu):
    caches = []
    try:
        if IS_WIN:
            import winapi
            caches = winapi.cache_info()
        elif IS_LINUX:
            caches = _linux_caches()
        elif IS_MAC:
            caches = _mac_caches()
    except Exception:
        caches = []
    if not caches:  # cadangan: cuma ukuran total dari py-cpuinfo / WMI
        for lvl, key in ((2, "l2_size"), (3, "l3_size")):
            if cpu.get(key):
                caches.append({"level": lvl, "type": "Unified", "size": cpu[key], "ways": None,
                               "fully": False, "line": None, "instances": 1})
    caches.sort(key=lambda c: (c["level"], c["type"]))
    return caches


# ------------------------------------------------------------------ mainboard
def board_info(bundle):
    if IS_WIN:
        b = (as_list(bundle.get("board")) or [{}])[0]
        bi = (as_list(bundle.get("bios")) or [{}])[0]
        s = (as_list(bundle.get("sys")) or [{}])[0]
        return {"Mainboard": {"Produsen": b.get("Manufacturer"), "Model": b.get("Product"),
                              "Versi": b.get("Version")},
                "BIOS": {"Vendor": bi.get("Manufacturer"), "Versi": bi.get("SMBIOSBIOSVersion"),
                         "Tanggal": bi.get("ReleaseDate")},
                "Sistem": {"Produsen": s.get("Manufacturer"), "Model": s.get("Model")}}
    if IS_LINUX:
        def dmi(n):
            return _read(f"/sys/class/dmi/id/{n}")
        return {"Mainboard": {"Produsen": dmi("board_vendor"), "Model": dmi("board_name"),
                              "Versi": dmi("board_version")},
                "BIOS": {"Vendor": dmi("bios_vendor"), "Versi": dmi("bios_version"),
                         "Tanggal": dmi("bios_date")},
                "Sistem": {"Produsen": dmi("sys_vendor"), "Model": dmi("product_name")}}
    if IS_MAC:
        return {"Sistem": {"Produsen": "Apple", "Model": run(["sysctl", "-n", "hw.model"])}}
    return {}


# ------------------------------------------------------------------ RAM / SPD
def _dmidecode_memory():
    if not shutil.which("dmidecode") or (hasattr(os, "geteuid") and os.geteuid() != 0):
        return None
    out = run(["dmidecode", "-t", "memory"])
    if not out:
        return None
    mods = []
    for blk in out.split("\n\n"):
        if "Memory Device" not in blk:
            continue
        f = dict(re.findall(r"^\s*([^:\n]+):\s*(.*)$", blk, re.M))
        m = re.match(r"(\d+)\s*(MB|GB)", f.get("Size", ""))
        if not m:
            continue  # slot kosong
        size = int(m.group(1)) * (1024 ** 3 if m.group(2) == "GB" else 1024 ** 2)
        mods.append({"slot": f.get("Locator"), "size": size, "type": f.get("Type"),
                     "rated": _num(f.get("Speed")),
                     "configured": _num(f.get("Configured Memory Speed")
                                        or f.get("Configured Clock Speed")),
                     "maker": f.get("Manufacturer"), "part": f.get("Part Number"),
                     "form": f.get("Form Factor"), "voltage": _num(f.get("Configured Voltage"))})
    return mods


def memory_modules(bundle):
    """List modul RAM (tab SPD) atau None kalau tidak bisa dibaca."""
    if IS_WIN:
        mods = []
        for m in as_list(bundle.get("mem")):
            mods.append({"slot": m.get("DeviceLocator") or m.get("BankLabel"),
                         "size": int(m.get("Capacity") or 0),
                         "type": SMBIOS_MEM_TYPE.get(m.get("SMBIOSMemoryType"), "?"),
                         "rated": m.get("Speed"), "configured": m.get("ConfiguredClockSpeed"),
                         "maker": (m.get("Manufacturer") or "").strip(),
                         "part": (m.get("PartNumber") or "").strip(),
                         "form": FORM_FACTOR.get(m.get("FormFactor"), m.get("FormFactor")),
                         "voltage": m.get("ConfiguredVoltage")})
        return mods or None
    if IS_LINUX:
        return _dmidecode_memory()
    return None


# ------------------------------------------------------------------ GPU
def gpu_info(bundle):
    out = []
    if IS_WIN:
        for g in as_list(bundle.get("gpu")):
            res = None
            if g.get("CurrentHorizontalResolution"):
                res = (f"{g['CurrentHorizontalResolution']}x{g['CurrentVerticalResolution']}"
                       f" @ {g.get('CurrentRefreshRate')} Hz")
            out.append({"name": g.get("Name"), "vram": g.get("AdapterRAM"),
                        "driver": g.get("DriverVersion"), "mode": res})
    elif IS_LINUX and shutil.which("lspci"):
        for line in run(["lspci"]).splitlines():
            if re.search(r"VGA|3D controller|Display controller", line):
                out.append({"name": line.split(": ", 1)[-1], "vram": None, "driver": None,
                            "mode": None})
    elif IS_MAC:
        try:
            data = json.loads(run(["system_profiler", "SPDisplaysDataType", "-json"]))
            for g in data.get("SPDisplaysDataType", []):
                out.append({"name": g.get("sppci_model") or g.get("_name"),
                            "vram": g.get("spdisplays_vram") or g.get("spdisplays_vram_shared"),
                            "driver": None, "mode": None})
        except Exception:
            pass
    return out


# ------------------------------------------------------------------ storage
_MEDIA = {3: "HDD", 4: "SSD", 5: "SCM"}
_BUS = {3: "ATA", 7: "USB", 8: "RAID", 11: "SATA", 17: "NVMe", 10: "SAS"}
_HEALTH = {0: "Healthy", 1: "Warning", 2: "Unhealthy"}


def disk_info(bundle):
    out = []
    if IS_WIN:
        for d in as_list(bundle.get("disk")):
            mt, bt, hs = d.get("MediaType"), d.get("BusType"), d.get("HealthStatus")
            out.append({"model": d.get("FriendlyName"),
                        "type": _MEDIA.get(mt, mt) if isinstance(mt, int) else mt,
                        "bus": _BUS.get(bt, bt) if isinstance(bt, int) else bt,
                        "size": d.get("Size"),
                        "health": _HEALTH.get(hs, hs) if isinstance(hs, int) else hs})
    elif IS_LINUX and shutil.which("lsblk"):
        try:
            data = json.loads(run(["lsblk", "-b", "-d", "-J", "-o", "NAME,MODEL,SIZE,ROTA,TRAN,TYPE"]))
            for b in data.get("blockdevices", []):
                if b.get("type") != "disk" or b["name"].startswith(("loop", "zram", "ram")):
                    continue
                rota = b.get("rota") in (True, "1", 1)
                out.append({"model": (b.get("model") or b["name"]).strip(),
                            "type": "HDD" if rota else "SSD",
                            "bus": (b.get("tran") or "").upper() or None,
                            "size": int(b.get("size") or 0), "health": None})
        except Exception:
            pass
    return out


# ------------------------------------------------------------------ PCI / USB
def device_info():
    d = {"pci": [], "usb": []}
    if IS_WIN:
        j = powershell_json(_WIN_DEVICES, timeout=60) or {}
        d["pci"], d["usb"] = as_list(j.get("pci")), as_list(j.get("usb"))
    elif IS_LINUX:
        if shutil.which("lspci"):
            d["pci"] = [l.split(" ", 1)[-1] for l in run(["lspci"]).splitlines()]
        if shutil.which("lsusb"):
            d["usb"] = [l.split("ID ", 1)[-1] for l in run(["lsusb"]).splitlines()]
    return d


# ------------------------------------------------------------------ orkestrasi
def load_all(store):
    steps = [("os", lambda: os_info())]
    bundle = {}

    def do_bundle():
        nonlocal bundle
        bundle = (powershell_json(_WIN_SCRIPT, timeout=90) or {}) if IS_WIN else {}
        return bundle
    steps += [("_bundle", do_bundle),
              ("cpu", lambda: cpu_info(bundle)),
              ("caches", lambda: cache_info(store.get("cpu", {}))),
              ("board", lambda: board_info(bundle)),
              ("modules", lambda: memory_modules(bundle)),
              ("gpu", lambda: gpu_info(bundle)),
              ("disks", lambda: disk_info(bundle)),
              ("devices", device_info)]
    for key, fn in steps:
        try:
            val = fn()
        except Exception as e:  # satu langkah gagal tidak boleh menghentikan yang lain
            val = None
            store.setdefault("errors", []).append(f"{key}: {e}")
        if not key.startswith("_"):
            store[key] = val
    store["done"] = True
