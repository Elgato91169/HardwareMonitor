import multiprocessing
import sys
import time


def selftest(with_bench):
    """Diagnostik tanpa jendela:  python main.py --selftest [--bench]
    atau  HardwareMonitor.exe --selftest   -> hasil ditulis ke selftest_report.txt
    (exe tanpa konsol tidak punya layar teks, jadi laporan disimpan ke file)."""
    from core import CoreMonitor
    lines = []

    def emit(s=""):
        lines.append(s)
        if sys.stdout:
            print(s, flush=True)

    core = CoreMonitor()
    core.start()
    t0 = time.time()
    while not core.store.get("done") and time.time() - t0 < 150:
        time.sleep(0.5)
    S = core.store
    emit("HARDWARE MONITOR - SELFTEST")
    emit(f"[Data statis] selesai dalam {time.time() - t0:.1f} dtk" if S.get("done") else "[Data statis] BELUM selesai (timeout)")
    emit(f"  CPU      : {(S.get('cpu') or {}).get('name')}")
    emit(f"  OS       : {(S.get('os') or {}).get('name')}")
    emit(f"  Cache    : {len(S.get('caches') or [])} entri  -> {[(c['level'], c['type'], c['size'], c.get('ways')) for c in (S.get('caches') or [])]}")
    emit(f"  Mainboard: {S.get('board')}")
    mods = S.get("modules")
    emit(f"  Modul RAM: {'TIDAK TERBACA' if not mods else str(len(mods)) + ' modul -> ' + str([(m['slot'], m['size'] >> 30, m['type'], m.get('configured') or m.get('rated')) for m in mods])}")
    emit(f"  GPU      : {[g['name'] for g in (S.get('gpu') or [])] or 'TIDAK TERBACA'}")
    emit(f"  Drive    : {[(d['model'], d.get('type'), d.get('bus')) for d in (S.get('disks') or [])] or 'TIDAK TERBACA'}")
    dev = S.get("devices") or {}
    emit(f"  PCI/USB  : {len(dev.get('pci') or [])} / {len(dev.get('usb') or [])} perangkat")
    emit(f"  Galat    : {S.get('errors') or 'tidak ada'}")

    core.sampler.want_gpu.set()   # selftest ikut membaca GPU (di aplikasi hanya saat tab Graphics terbuka)
    samples, last_t, t_wait = [], None, time.time()
    while len(samples) < 8 and time.time() - t_wait < 45:   # tunggu sampel BARU (bukan tidur lalu baca ulang)
        L = core.snapshot()[0]
        if L.get("t") and L["t"] != last_t:
            samples.append(L)
            last_t = L["t"]
        time.sleep(0.05)
    ts = [x["t"] for x in samples]
    dts = [round(b - a, 2) for a, b in zip(ts, ts[1:])]

    def series(fn):
        out = []
        for x in samples:
            try:
                out.append(fn(x))
            except (KeyError, TypeError, IndexError):
                out.append(None)
        return out
    cpu = series(lambda x: round(x["cpu_total"], 1))
    mhz = series(lambda x: round(x["cpu_mhz"][0]))
    intr = series(lambda x: round(x["stats"]["intr"]))
    ctx = series(lambda x: round(x["stats"]["ctx"]))
    rx = series(lambda x: round(x["net"]["rx"]))
    rd = series(lambda x: round(x["disk_io"]["r"]))
    last = samples[-1] if samples else {}
    emit(f"[Real-time] {len(samples)} sampel baru berturut-turut")
    emit(f"  jarak antar sampel (dtk): {dts}   -> rata2 {sum(dts) / len(dts):.2f}, maks {max(dts):.2f}" if dts else "  (tidak ada sampel)")
    emit(f"  waktu per blok (ms)     : {last.get('timing')}")
    emit(f"  beban CPU %        : {cpu}")
    emit(f"  sumber clock       : {last.get('cpu_mhz_src')}   (PDH = clock aktual seperti Task Manager; psutil = nominal OS)")
    emit(f"  clock core#0 (MHz) : {mhz}   -> {'BERGERAK' if len(set(m for m in mhz if m)) > 1 else 'konstan'}")
    emit(f"  interrupt / dtk    : {intr}")
    emit(f"  context switch/dtk : {ctx}")
    emit(f"  jaringan unduh B/s : {rx}")
    emit(f"  disk baca B/s      : {rd}")
    emit(f"  proses             : {(last.get('procs') or {}).get('count')} proses, {(last.get('procs') or {}).get('threads')} thread")
    emit(f"  NVIDIA (nvidia-smi): {'ada' if last.get('nvidia') else 'tidak ada / tidak terbaca'}")
    emit(f"  suhu CPU           : {last.get('cpu_temp') or 'N/A (butuh LibreHardwareMonitor)'}")
    emit(f"  galat sampler      : {last.get('errors') or 'tidak ada'}")
    import collections
    import lhm
    sens = last.get("sensors") or []
    emit("[Sensor ala HWMonitor]")
    emit(f"  jumlah sensor      : {len(sens)}  per sumber: {dict(collections.Counter(x['src'] for x in sens))}")
    emit(f"  sumber             : {last.get('sensor_src')}")
    emit(f"  EMI/termal mentah  : {last.get('sensor_raw')}   (EMI dibaca miliwatt bila > 1000)")
    emit(f"  suhu/volt/daya CPU : {last.get('cpu_temp')} | {last.get('cpu_volt')} V | {last.get('cpu_power')} W | bus {last.get('cpu_bus')}")
    emit(f"  metrik Task Manager: {last.get('sys')}")
    emit(f"  LibreHardwareMonitor.exe: {lhm.find_exe() or 'tidak ditemukan (tombol di tab Sensors membantu memasang)'}")
    varied = any(len(set(v for v in x if v is not None)) > 1 for x in (cpu, intr, ctx, rx, rd))
    median = sorted(dts)[len(dts) // 2] if dts else 99
    ok = len(samples) >= 8 and max(dts) < 2.5 and median < 1.3 and varied
    emit("  VONIS: " + ("REAL-TIME OK - sampel baru tiap ~1 dtk dan nilai berubah." if ok else
                        "PERLU DICEK - sampel terlambat/tidak teratur atau nilai tidak berubah."))

    if with_bench:
        emit("[Benchmark]")
        core.bench.start()
        t1 = time.time()
        while time.time() - t1 < 120:
            time.sleep(0.5)
            if not core.bench.running():
                break
        B = core.bench.snapshot()
        emit(f"  status: {B['status']} {B.get('error') or ''}")
        emit(f"  single (juta iter/dtk): {[round(v, 2) for v in B['single']]}")
        emit(f"  multi (proses, speedup): {[(r['k'], round(r['speedup'], 2)) for r in B['mt']]}")
        emit(f"  bandwidth memori GB/s : {[round(v, 1) for v in B['mem']]}")
    core.stop()
    try:
        with open("selftest_report.txt", "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    except OSError:
        pass


def main():
    multiprocessing.freeze_support()   # wajib untuk .exe PyInstaller (benchmark memakai proses anak)
    if "--selftest" in sys.argv:
        selftest("--bench" in sys.argv)
        return
    import tkinter as tk
    from core import CoreMonitor
    from ui import HardwareMonitorApp
    try:                               # teks tajam di layar High-DPI Windows
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    root = tk.Tk()
    core = CoreMonitor()
    HardwareMonitorApp(root, core)

    def on_close():
        core.stop()
        root.destroy()
    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()


if __name__ == "__main__":
    main()
