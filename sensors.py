"""Sensor ala HWMonitor.

Dua keluarga sumber data:
  1. TANPA driver/admin : clock aktual per core (PDH), daya paket CPU (Energy Meter), zona termal ACPI,
                          baterai, suhu SSD, GPU NVIDIA (nvidia-smi), beban/RAM/disk/jaringan (psutil).
  2. BUTUH driver       : suhu inti CPU, Vcore, bus speed, kipas -> hanya LibreHardwareMonitor
                          (pakai driver PawnIO). Dibaca lewat web server-nya: http://127.0.0.1:8085/data.json
Setiap sensor berupa dict: {hw, grp, name, v, u, sid, src}.
"""
import json
import re
import urllib.request

LHM_URL = "http://127.0.0.1:8085/data.json"
GROUP_ORDER = ["Load", "Clocks", "Temperatures", "Voltages", "Powers", "Fans", "Levels", "Data",
               "Throughput", "Controls", "Factors"]

_VAL = re.compile(r"^\s*([-+]?\d+(?:[.,]\d+)?)\s*(.*?)\s*$")


def parse_value(txt):
    """'55,0 °C' / '3200 MHz' -> (55.0, '°C'). Koma desimal (locale Indonesia) ikut didukung."""
    m = _VAL.match(str(txt if txt is not None else ""))
    if not m:
        return None, ""
    return float(m.group(1).replace(",", ".")), m.group(2)


def sensor(hw, grp, name, v, u, src, sid=""):
    return {"hw": hw, "grp": grp, "name": name, "v": v, "u": u, "sid": sid, "src": src}


# ------------------------------------------------------------------ LibreHardwareMonitor
def fetch_lhm(url=LHM_URL, timeout=1.0):
    with urllib.request.urlopen(url, timeout=timeout) as r:  # hanya localhost
        return json.loads(r.read().decode("utf-8", "replace"))


def parse_lhm_json(root):
    """Pohon data.json (Sensor > PC > Hardware > Grup > Sensor) -> daftar sensor datar."""
    out = []

    def walk(node, path):
        kids = node.get("Children") or []
        if kids:
            for k in kids:
                walk(k, path + [str(node.get("Text", ""))])
            return
        v, u = parse_value(node.get("Value"))
        if v is None or len(path) < 3:
            return
        out.append(sensor(path[-2], path[-1], str(node.get("Text", "")), v, u, "LHM", node.get("SensorId") or ""))
    walk(root, [])
    return out


_TYPE_GROUP = {"Temperature": "Temperatures", "Voltage": "Voltages", "Power": "Powers", "Clock": "Clocks",
               "Load": "Load", "Fan": "Fans", "Level": "Levels", "Data": "Data", "SmallData": "Data",
               "Throughput": "Throughput", "Control": "Controls", "Factor": "Factors"}
_TYPE_UNIT = {"Temperature": "°C", "Voltage": "V", "Power": "W", "Clock": "MHz", "Load": "%", "Fan": "RPM",
              "Level": "%", "Data": "GB", "SmallData": "MB", "Throughput": "B/s", "Control": "%", "Factor": ""}


def parse_lhm_wmi(sensor_rows, hw_rows):
    """Baris WMI root/LibreHardwareMonitor (Sensor + Hardware) -> daftar sensor datar."""
    names = {h.get("Identifier"): h.get("Name") for h in hw_rows or []}
    out = []
    for r in sensor_rows or []:
        t = r.get("SensorType")
        if r.get("Value") is None or t not in _TYPE_GROUP:
            continue
        hw = names.get(r.get("Parent")) or str(r.get("Parent") or "Hardware")
        out.append(sensor(hw, _TYPE_GROUP[t], str(r.get("Name", "")), float(r["Value"]), _TYPE_UNIT[t], "LHM",
                          str(r.get("Identifier") or "")))
    return out


def lhm_cpu_summary(sensors, cpu_name=""):
    """Ringkas sensor CPU dari LHM: suhu paket, Vcore, daya paket, bus speed."""
    cpu = [s for s in sensors if s["sid"].startswith(("/intelcpu", "/amdcpu")) or (cpu_name and s["hw"] == cpu_name)]
    temps = [s for s in cpu if s["grp"] == "Temperatures"]
    pkg = [s for s in temps if any(k in s["name"] for k in ("Package", "Tctl", "Tdie"))]
    volts = [s["v"] for s in cpu if s["grp"] == "Voltages" and s["v"] > 0]
    pw = [s for s in cpu if s["grp"] == "Powers" and "Package" in s["name"]]
    bus = [s for s in cpu if s["grp"] == "Clocks" and "Bus" in s["name"]]
    return {"temp": (pkg[0]["v"] if pkg else (max(s["v"] for s in temps) if temps else None)),
            "volt": (sum(volts) / len(volts) if volts else None),
            "power": (pw[0]["v"] if pw else None), "bus": (bus[0]["v"] if bus else None)}


# ------------------------------------------------------------------ sensor tanpa driver
def emi_watts(emi):
    """Counter Energy Meter (\\Energy Meter(*)\\Power): kebanyakan dalam miliwatt. Ambil paket CPU."""
    for name, raw in (emi or {}).items():
        if name.upper().endswith("_PKG") or "PKG" in name.upper():
            return raw / 1000.0 if raw > 1000 else raw
    return None


def thermal_celsius(zones):
    """Counter Thermal Zone Information (Kelvin) -> {nama: derajat C} yang masuk akal."""
    out = {}
    for name, k in (zones or {}).items():
        c = k - 273.15
        if 1 < c < 120:
            out[name.replace("\\", "").strip("_") or name] = c
    return out


def parse_battery(j):
    """Keluaran PowerShell BatteryStatus/FullChargedCapacity/StaticData -> dict ringkas atau None."""
    from util import as_list
    b = (as_list(j.get("bat")) or [None])[0] if j else None
    if not b:
        return None
    full = (as_list(j.get("full")) or [{}])[0].get("FullChargedCapacity")
    design = (as_list(j.get("design")) or [{}])[0].get("DesignedCapacity")
    rate = (b.get("ChargeRate") or 0) - (b.get("DischargeRate") or 0)   # mW: + mengisi, - memakai
    rem = b.get("RemainingCapacity")
    return {"volt": (b["Voltage"] / 1000.0 if b.get("Voltage") else None), "rate_w": rate / 1000.0,
            "remaining_wh": rem / 1000.0 if rem else None, "full_wh": full / 1000.0 if full else None,
            "design_wh": design / 1000.0 if design else None,
            "wear": (100.0 * (1 - full / design) if full and design and design > 0 else None),
            "level": (100.0 * rem / full if rem and full else None)}


def builtin_sensors(L, ext, slow, cpu_name):
    """Sensor yang tersedia tanpa LibreHardwareMonitor."""
    out = []
    cpu = cpu_name or "CPU"
    per, mh = L.get("cpu_per") or [], L.get("cpu_mhz") or []
    if per:
        out.append(sensor(cpu, "Load", "CPU Total", sum(per) / len(per), "%", "psutil"))
        out += [sensor(cpu, "Load", f"Core #{i + 1}", v, "%", "psutil") for i, v in enumerate(per)]
    src = L.get("cpu_mhz_src") or "psutil"
    out += [sensor(cpu, "Clocks", f"Core #{i + 1}", v, "MHz", src) for i, v in enumerate(mh) if v]
    emi = emi_watts(ext.get("emi"))
    if emi is not None:
        out.append(sensor(cpu, "Powers", "Package (EMI)", emi, "W", "EMI"))
    hm = L.get("hwmon") or {}
    for chip, rows in hm.items():
        for label, cur in rows:
            out.append(sensor(f"Sensor {chip}", "Temperatures", label or chip, cur, "°C", "hwmon"))
    for name, c in thermal_celsius(ext.get("thermal")).items():
        out.append(sensor("Platform (ACPI)", "Temperatures", f"Zona {name}", c, "°C", "ACPI"))
    for name, rpm in (L.get("fans") or {}).items():
        out.append(sensor("Sensor kipas", "Fans", name, rpm, "RPM", "hwmon"))
    m, sw = L.get("mem"), L.get("swap")
    if m:
        out += [sensor("Memory", "Load", "Memory", m["percent"], "%", "psutil"),
                sensor("Memory", "Data", "Memory Used", m["used"] / 1024 ** 3, "GB", "psutil"),
                sensor("Memory", "Data", "Memory Available", m["avail"] / 1024 ** 3, "GB", "psutil")]
        if sw and sw.get("total"):
            out.append(sensor("Memory", "Load", "Virtual Memory", sw["percent"], "%", "psutil"))
    for g in L.get("nvidia") or []:
        h = g["name"]
        for grp, nm, key, u in (("Load", "GPU Core", "util", "%"), ("Temperatures", "GPU Core", "temp", "°C"),
                                ("Powers", "GPU Power", "power", "W"), ("Fans", "GPU Fan", "fan", "%"),
                                ("Clocks", "GPU Core", "clk_gr", "MHz"), ("Clocks", "GPU Memory", "clk_mem", "MHz"),
                                ("Data", "GPU Memory Used", "mem_used", "MB")):
            if g.get(key) is not None:
                out.append(sensor(h, grp, nm, g[key], u, "nvidia-smi"))
    for d in (slow or {}).get("disks") or []:
        if d.get("Temp"):
            out.append(sensor(d.get("Name") or "Disk", "Temperatures", "Temperature", float(d["Temp"]), "°C", "Storage"))
        if d.get("Wear") is not None:
            out.append(sensor(d.get("Name") or "Disk", "Levels", "Wear", float(d["Wear"]), "%", "Storage"))
    io = L.get("disk_io")
    if io:
        out += [sensor("Disk I/O", "Throughput", "Read", io["r"], "B/s", "psutil"),
                sensor("Disk I/O", "Throughput", "Write", io["w"], "B/s", "psutil")]
    net = L.get("net")
    if net:
        out += [sensor("Network", "Throughput", "Download", net["rx"], "B/s", "psutil"),
                sensor("Network", "Throughput", "Upload", net["tx"], "B/s", "psutil")]
    bat = (slow or {}).get("battery")
    b = L.get("battery")
    if b or bat:
        if b:
            out.append(sensor("Battery", "Levels", "Charge Level", b["percent"], "%", "psutil"))
        if bat:
            if bat.get("volt"):
                out.append(sensor("Battery", "Voltages", "Voltage", bat["volt"], "V", "WMI"))
            out.append(sensor("Battery", "Powers", "Charge(+)/Discharge(-)", bat["rate_w"], "W", "WMI"))
            if bat.get("wear") is not None:
                out.append(sensor("Battery", "Levels", "Wear", bat["wear"], "%", "WMI"))
    return out


def format_value(v, u):
    """Teks nilai sensor yang enak dibaca."""
    if v is None:
        return "-"
    if u == "B/s":
        for unit, d in (("MB/s", 1e6), ("KB/s", 1e3)):
            if abs(v) >= d:
                return f"{v / d:.1f} {unit}"
        return f"{v:.0f} B/s"
    if u in ("MHz", "RPM"):
        return f"{v:,.0f} {u}"
    if u == "V":
        return f"{v:.3f} V"
    return f"{v:.1f} {u}".strip()
