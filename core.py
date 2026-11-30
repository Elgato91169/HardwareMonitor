"""Inti pengumpulan data Hardware Monitor.

CoreMonitor menggabungkan tiga mesin yang berjalan di thread latar (UI tidak pernah menunggu):
  - static.py : info yang dibaca sekali (CPU, cache, mainboard, SPD, GPU, disk, perangkat)
  - live.py   : metrik realtime tiap 1 detik (CPU per core, RAM, disk, jaringan, interrupt, proses, GPU, suhu)
  - bench.py  : benchmark mini (dijalankan saat tombol ditekan)

Sumber data: Windows -> PowerShell/CIM + ctypes (tanpa WMI/pywin32), Linux -> /sys + dmidecode, macOS -> sysctl.
"""
import threading

import bench
import live
import static


class CoreMonitor:
    def __init__(self):
        self.store = {}                           # data statis; diisi bertahap oleh thread latar
        self.sampler = live.Sampler(self.store)   # data realtime
        self.bench = bench.BenchRunner()
        self._started = False

    def start(self):
        if self._started:
            return
        self._started = True
        threading.Thread(target=static.load_all, args=(self.store,), daemon=True).start()
        self.sampler.start()

    def snapshot(self):
        """(data_live, riwayat_60_detik) - aman dipanggil dari thread UI kapan saja."""
        return self.sampler.snapshot()

    def stop(self):
        self.sampler.stop_flag.set()
