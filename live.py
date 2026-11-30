"""Sampler realtime: thread latar yang mengukur ulang semua metrik tiap 1 detik.

Tiap sampel diberi cap waktu ("t") supaya UI bisa menampilkan umur data dan hanya menggambar
ulang bila ada sampel BARU.
"""
import os
import shutil
import socket
import threading
import time
from collections import deque

import psutil

import sensors
from util import IS_LINUX, IS_WIN, as_list, powershell_json, run

HIST = 60  # simpan 60 detik terakhir untuk grafik mini


def _find_nvidia_smi():
    p = shutil.which("nvidia-smi")
    if p:
        return p
    for c in (r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe",
              r"C:\Windows\System32\nvidia-smi.exe"):
        if os.path.exists(c):
            return c
    return None


def _f(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None  # mis. "[N/A]" dari nvidia-smi


class Sampler(threading.Thread):
    def __init__(self, static):
        super().__init__(daemon=True)
        self.static = static
        self.lock = threading.Lock()
        self.data = {}
        self.hist = {k: deque(maxlen=HIST) for k in
                     ("cpu", "mem", "disk_r", "disk_w", "disk_act", "net_rx", "net_tx", "ctx", "intr", "gpu")}
        self.n = psutil.cpu_count(True) or 1
        self.pdh = None
        self.pdh_vals = {}
        self.nvidia = _find_nvidia_smi()
        self.ext = {}     # sumber sensor cepat (LHM, EMI, zona termal), diperbarui tiap ~1 dtk
        self.slow = {}    # sumber sensor lambat (baterai, suhu SSD), diperbarui tiap ~10 dtk
        self._prev = {}
        self._tick = 0
        self.timing = {}                     # ms per blok metrik (untuk diagnostik --selftest)
        self.want_gpu = threading.Event()    # nvidia-smi hanya dipanggil bila tab Graphics dibuka
        self.stop_flag = threading.Event()

    # ---------------------------------------------------------- util
    def _rates(self, key, vals):
        """Selisih counter per detik; None pada pemanggilan pertama."""
        now = time.time()
        prev = self._prev.get(key)
        self._prev[key] = (now, vals)
        if not prev:
            return None
        dt = max(now - prev[0], 1e-3)
        return [(a - b) / dt for a, b in zip(vals, prev[1])]

    # ---------------------------------------------------------- blok metrik
    def _cpu(self, d):
        if self.pdh:
            self.pdh_vals = self.pdh.collect()
        per = psutil.cpu_percent(percpu=True)
        total = sum(per) / len(per) if per else 0.0
        t = psutil.cpu_times_percent()
        d["cpu_per"], d["cpu_total"] = per, total
        d["cpu_times"] = {k: getattr(t, k) for k in t._fields}
        self.hist["cpu"].append(total)

        mhz, src = None, None
        nominal = (self.static.get("cpu") or {}).get("base_mhz")
        if self.pdh_vals:  # Windows: clock aktual = nominal x %performance (seperti Task Manager)
            tmp = []
            for i in range(self.n):
                perf = self.pdh_vals.get(f"perf{i}", self.pdh_vals.get("perf_total"))
                nom = self.pdh_vals.get(f"freq{i}") or self.pdh_vals.get("freq_total") or nominal
                tmp.append(nom * perf / 100 if perf is not None and nom else None)
            if all(v is not None for v in tmp):
                mhz, src = tmp, "PDH"
        if mhz is None:
            try:
                f = psutil.cpu_freq(percpu=True)
                if f:
                    mhz = [x.current for x in f]
                    if len(mhz) != self.n:
                        mhz = [mhz[0]] * self.n
                    src = "psutil"
            except Exception:
                pass
        if mhz is None:
            try:
                f = psutil.cpu_freq()
                if f:
                    mhz, src = [f.current] * self.n, "psutil"
            except Exception:
                pass
        d["cpu_mhz"], d["cpu_mhz_src"] = mhz, src

    def _mem(self, d):
        vm, sw = psutil.virtual_memory(), psutil.swap_memory()
        d["mem"] = {"total": vm.total, "used": vm.used, "avail": vm.available,
                    "percent": vm.percent, "cached": getattr(vm, "cached", None),
                    "buffers": getattr(vm, "buffers", None)}
        d["swap"] = {"total": sw.total, "used": sw.used, "percent": sw.percent,
                     "sin": sw.sin, "sout": sw.sout}
        self.hist["mem"].append(vm.percent)

    def _disk(self, d):
        io = psutil.disk_io_counters()
        if io:
            r = self._rates("disk", [io.read_bytes, io.write_bytes, io.read_count, io.write_count])
            if r:
                d["disk_io"] = {"r": r[0], "w": r[1], "riops": r[2], "wiops": r[3]}
                self.hist["disk_r"].append(r[0])
                self.hist["disk_w"].append(r[1])

    def _parts(self, d):
        """Partisi (thread lambat): disk_usage bisa macet lama pada drive jaringan yang terputus."""
        parts, seen = [], set()
        for p in psutil.disk_partitions(all=False):
            if p.device in seen or not p.fstype or p.fstype == "squashfs" or "cdrom" in (p.opts or ""):
                continue
            seen.add(p.device)
            try:
                u = psutil.disk_usage(p.mountpoint)
            except Exception:
                continue
            parts.append({"dev": p.device, "mount": p.mountpoint, "fs": p.fstype,
                          "total": u.total, "used": u.used, "pct": u.percent})
        d["parts"] = parts

    def _net(self, d):
        now = time.time()
        pn = psutil.net_io_counters(pernic=True)
        prev = self._prev.get("pernic")
        self._prev["pernic"] = (now, pn)
        if prev:
            dt = max(now - prev[0], 1e-3)
            rows = []
            for name, c in pn.items():
                p = prev[1].get(name)
                if p:
                    rows.append((name, (c.bytes_recv - p.bytes_recv) / dt,
                                 (c.bytes_sent - p.bytes_sent) / dt))
            d["net_nics"] = rows
            real = [r for r in rows if not r[0].lower().startswith(("lo", "loopback"))]
            rx, tx = sum(r[1] for r in real), sum(r[2] for r in real)
            d["net"] = {"rx": rx, "tx": tx}
            self.hist["net_rx"].append(rx)
            self.hist["net_tx"].append(tx)

    def _nics(self, d):
        d["nics"] = {k: {"up": v.isup, "speed": v.speed} for k, v in psutil.net_if_stats().items()}
        addrs = {}
        for k, lst in psutil.net_if_addrs().items():
            ip = next((a.address for a in lst if a.family == socket.AF_INET), None)
            if ip:
                addrs[k] = ip
        d["addrs"] = addrs

    def _stats(self, d):
        s = psutil.cpu_stats()
        r = self._rates("stats", [s.ctx_switches, s.interrupts, s.soft_interrupts, s.syscalls])
        if r:
            d["stats"] = {"ctx": r[0], "intr": r[1], "soft": r[2], "sys": r[3]}
            self.hist["ctx"].append(r[0])
            self.hist["intr"].append(r[1])

    def _procs(self, d):
        rows, threads, count = [], 0, 0
        for p in psutil.process_iter(["pid", "name", "cpu_percent", "num_threads"]):
            i = p.info
            count += 1
            threads += i.get("num_threads") or 0
            if i["pid"] != 0:  # "System Idle Process" (Windows) = total idle semua core, bukan beban
                rows.append((p, i))
        rows.sort(key=lambda r: r[1].get("cpu_percent") or 0, reverse=True)
        top = []
        for p, i in rows[:10]:
            try:                       # memory_info mahal di Windows -> hanya untuk 10 teratas
                rss = p.memory_info().rss
            except Exception:
                rss = None
            top.append({"pid": i["pid"], "name": i.get("name") or "?",
                        "cpu": (i.get("cpu_percent") or 0) / self.n,  # dinormalisasi spt Task Manager
                        "rss": rss, "threads": i.get("num_threads")})
        d["procs"] = {"count": count, "threads": threads, "top": top}

    def _gpu(self, d):
        if not self.nvidia:
            return
        out = run([self.nvidia, "--query-gpu=name,utilization.gpu,memory.used,memory.total,"
                   "temperature.gpu,clocks.gr,clocks.mem,power.draw,fan.speed,driver_version",
                   "--format=csv,noheader,nounits"], timeout=5)
        rows = []
        for line in out.splitlines():
            x = [s.strip() for s in line.split(",")]
            if len(x) >= 10:
                rows.append({"name": x[0], "util": _f(x[1]), "mem_used": _f(x[2]),
                             "mem_total": _f(x[3]), "temp": _f(x[4]), "clk_gr": _f(x[5]),
                             "clk_mem": _f(x[6]), "power": _f(x[7]), "fan": _f(x[8]),
                             "driver": x[9]})
        d["nvidia"] = rows
        if rows and rows[0]["util"] is not None:
            self.hist["gpu"].append(rows[0]["util"])

    def _sensors(self, d):
        ext, slow = self.ext, self.slow
        cpu_name = (self.static.get("cpu") or {}).get("name")
        lhm = ext.get("lhm") or []
        summ = sensors.lhm_cpu_summary(lhm, cpu_name or "") if lhm else {}
        # suhu CPU: LHM (suhu inti) > hwmon Linux > zona ACPI (perkiraan)
        if summ.get("temp") is not None:
            d["cpu_temp"] = {"chip": "LibreHardwareMonitor", "max": summ["temp"], "approx": False}
        else:
            hw = {}
            if hasattr(psutil, "sensors_temperatures"):
                try:
                    t = psutil.sensors_temperatures() or {}
                except Exception:
                    t = {}
                hw = {chip: [(x.label or chip, x.current) for x in rows if x.current] for chip, rows in t.items()}
                for chip in ("coretemp", "k10temp", "zenpower", "cpu_thermal", "cpu-thermal", "acpitz"):
                    if hw.get(chip):
                        d["cpu_temp"] = {"chip": chip, "max": max(c for _, c in hw[chip]), "approx": False}
                        break
            d["hwmon"] = {k: v for k, v in hw.items() if v}
            zones = sensors.thermal_celsius(ext.get("thermal"))
            if "cpu_temp" not in d and zones:
                d["cpu_temp"] = {"chip": "ACPI", "max": max(zones.values()), "approx": True}
        d["cpu_volt"] = summ.get("volt")
        d["cpu_power"] = summ.get("power") if summ.get("power") is not None else sensors.emi_watts(ext.get("emi"))
        d["cpu_bus"] = summ.get("bus")
        if hasattr(psutil, "sensors_fans"):
            try:
                d["fans"] = {f"{chip} {x.label or i + 1}": x.current for chip, rows in (psutil.sensors_fans() or {}).items()
                             for i, x in enumerate(rows)}
            except Exception:
                pass
        try:
            b = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
        except Exception:
            b = None
        d["battery"] = ({"percent": b.percent, "plugged": b.power_plugged,
                         "secsleft": b.secsleft} if b else None)
        # daftar sensor ala HWMonitor: sensor bawaan + semua sensor LibreHardwareMonitor
        snap = {**self.data, **d}   # data terbaru termasuk metrik cepat yang baru diukur
        taken = {(x["hw"], x["grp"], x["name"]) for x in lhm}   # sensor LHM menang bila namanya kembar
        d["sensors"] = [x for x in sensors.builtin_sensors(snap, ext, slow, cpu_name)
                        if (x["hw"], x["grp"], x["name"]) not in taken] + lhm
        d["sensor_raw"] = {"emi": ext.get("emi"), "thermal": ext.get("thermal")}   # mentah, untuk diagnostik
        d["sensor_src"] = {"lhm": ext.get("lhm_state"), "emi": ext.get("emi") is not None and bool(ext.get("emi")),
                           "thermal": bool(ext.get("thermal")), "battery": bool(slow.get("battery")),
                           "disks": bool(slow.get("disks")), "lhm_count": len(lhm)}

    def _misc(self, d):
        d["uptime"] = time.time() - psutil.boot_time()
        if IS_WIN:
            d["pagefaults"] = self.pdh_vals.get("pagefaults")
            v = self.pdh_vals
            idle = v.get("disk_idle")
            d["sys"] = {"handles": v.get("handles"), "committed": v.get("committed"),
                        "commit_limit": v.get("commit_limit"), "cached": v.get("cache"),
                        "pool_paged": v.get("pool_paged"), "pool_nonpaged": v.get("pool_nonpaged"),
                        "disk_active": (max(0.0, min(100.0, 100.0 - idle)) if idle is not None else None),
                        "disk_resp_ms": (v["disk_resp"] * 1000.0 if v.get("disk_resp") is not None else None)}
            if d["sys"]["disk_active"] is not None:
                self.hist["disk_act"].append(d["sys"]["disk_active"])
        elif IS_LINUX:
            vm = {}
            try:
                with open("/proc/vmstat") as f:
                    for line in f:
                        k, v = line.split()
                        if k in ("pgfault", "pgmajfault"):
                            vm[k] = int(v)
                r = self._rates("vmstat", [vm.get("pgfault", 0), vm.get("pgmajfault", 0)])
                if r:
                    d["pagefaults"], d["majfaults"] = r[0], r[1]
            except OSError:
                pass

    # ---------------------------------------------------------- sensor Windows
    _LHM_WMI = ("$s=@(Get-CimInstance -Namespace root/LibreHardwareMonitor -ClassName Sensor | "
                "Select-Object Name,SensorType,Value,Identifier,Parent);"
                "$h=@(Get-CimInstance -Namespace root/LibreHardwareMonitor -ClassName Hardware | "
                "Select-Object Name,Identifier);[ordered]@{s=$s;h=$h} | ConvertTo-Json -Depth 4 -Compress")

    def _lhm_wmi(self):
        j = powershell_json(self._LHM_WMI, timeout=12)
        if not j or not j.get("s"):
            return []
        return sensors.parse_lhm_wmi(as_list(j["s"]), as_list(j.get("h")))

    def _sensor_loop(self):
        """Tiap ~1 dtk: (1) LibreHardwareMonitor via web server (cepat) atau WMI (dicoba tiap ~30 dtk),
        (2) counter PDH tanpa admin: daya paket CPU (Energy Meter) dan zona termal ACPI."""
        arrays = None
        try:
            import winapi
            arrays = winapi.PerfArrays({"emi": r"\Energy Meter(*)\Power",
                                        "thermal": r"\Thermal Zone Information(*)\Temperature"})
        except Exception:
            arrays = None
        n = 0
        while not self.stop_flag.is_set():
            t0 = time.time()
            ext = {"lhm": [], "lhm_state": None}
            try:
                ext["lhm"], ext["lhm_state"] = sensors.parse_lhm_json(sensors.fetch_lhm()), "web"
            except Exception:
                if n % 30 == 0 or self.ext.get("lhm_state") == "wmi":
                    try:
                        ext["lhm"] = self._lhm_wmi()
                        ext["lhm_state"] = "wmi" if ext["lhm"] else None
                    except Exception:
                        pass
            if arrays:
                try:
                    v = arrays.collect()
                    ext["emi"], ext["thermal"] = v.get("emi") or {}, v.get("thermal") or {}
                except Exception:
                    pass
            self.ext = ext
            n += 1
            self.stop_flag.wait(max(0.2, 1.0 - (time.time() - t0)))

    _HW_PS = ("$o=[ordered]@{};"
              "$o.bat=@(Get-CimInstance -Namespace root/wmi -ClassName BatteryStatus | "
              "Select-Object Voltage,ChargeRate,DischargeRate,RemainingCapacity);"
              "$o.full=@(Get-CimInstance -Namespace root/wmi -ClassName BatteryFullChargedCapacity | "
              "Select-Object FullChargedCapacity);"
              "$o.design=@(Get-CimInstance -Namespace root/wmi -ClassName BatteryStaticData | "
              "Select-Object DesignedCapacity);"
              "$o.disks=@(Get-PhysicalDisk | ForEach-Object { $r=$_ | Get-StorageReliabilityCounter; "
              "[pscustomobject]@{Name=$_.FriendlyName;Temp=$r.Temperature;Wear=$r.Wear;Hours=$r.PowerOnHours} });"
              "$o | ConvertTo-Json -Depth 4 -Compress")

    def _hw_loop(self):
        """Tiap ~10 dtk (PowerShell lambat): baterai (tegangan, laju daya, keausan) dan suhu/keausan SSD."""
        while not self.stop_flag.is_set():
            t0 = time.time()
            try:
                j = powershell_json(self._HW_PS, timeout=30) or {}
                self.slow = {"battery": sensors.parse_battery(j), "disks": as_list(j.get("disks"))}
            except Exception:
                pass
            self.stop_flag.wait(max(1.0, 10.0 - (time.time() - t0)))

    # ---------------------------------------------------------- loop
    def _guard(self, fn, d):
        """Jalankan satu blok metrik; galat dan durasinya dicatat, thread tidak boleh mati."""
        t0 = time.perf_counter()
        try:
            fn(d)
        except Exception as e:
            d.setdefault("errors", []).append(f"{fn.__name__}: {e}")
        self.timing[fn.__name__.lstrip("_")] = round((time.perf_counter() - t0) * 1000)

    def _publish(self, d):
        with self.lock:
            self.data.update(d)

    def _slow_loop(self):
        """Pekerjaan berat (daftar proses, partisi, NIC) di thread sendiri supaya sampel utama
        tetap tepat 1 detik. Daftar proses tiap 2 dtk; partisi & NIC tiap ~6 dtk."""
        n = 0
        while not self.stop_flag.is_set():
            t0 = time.time()
            d = {}
            for fn in (self._procs,) + ((self._parts, self._nics) if n % 3 == 0 else ()):
                self._guard(fn, d)
            n += 1
            self._publish(d)
            self.stop_flag.wait(max(0.2, 2.0 - (time.time() - t0)))

    def _gpu_loop(self):
        """nvidia-smi hanya dijalankan saat tab Graphics terbuka: memanggilnya terus-menerus
        membuat GPU NVIDIA di laptop tidak pernah tidur (boros baterai)."""
        while not self.stop_flag.is_set():
            if not self.nvidia or not self.want_gpu.is_set():
                self.stop_flag.wait(0.3)
                continue
            t0 = time.time()
            d = {}
            self._guard(self._gpu, d)
            self._publish(d)
            self.stop_flag.wait(max(0.2, 1.0 - (time.time() - t0)))

    def run(self):
        if IS_WIN:
            try:
                import winapi
                self.pdh = winapi.PerfCounters(self.n)
            except Exception:
                self.pdh = None
            threading.Thread(target=self._sensor_loop, daemon=True).start()
            threading.Thread(target=self._hw_loop, daemon=True).start()
        threading.Thread(target=self._slow_loop, daemon=True).start()
        threading.Thread(target=self._gpu_loop, daemon=True).start()
        psutil.cpu_percent(percpu=True)  # "priming": panggilan pertama selalu 0
        psutil.cpu_times_percent()
        self.stop_flag.wait(0.5)  # sampel pertama harus mengukur selang yang berarti, bukan ~0 dtk
        while not self.stop_flag.is_set():   # loop CEPAT: hanya metrik ringan, target 1 sampel / detik
            t0 = time.time()
            d = {}
            for fn in (self._cpu, self._mem, self._disk, self._net, self._stats, self._sensors, self._misc):
                self._guard(fn, d)
            d["t"] = time.time()  # cap waktu sampel -> UI bisa menunjukkan umur data
            d["timing"] = dict(self.timing)
            self._publish(d)
            self._tick += 1
            self.stop_flag.wait(max(0.05, 1.0 - (time.time() - t0)))

    def snapshot(self):
        with self.lock:
            return dict(self.data), {k: list(v) for k, v in self.hist.items()}
