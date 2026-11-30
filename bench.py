"""Benchmark mini (tab Bench): CPU single/multi-proses, scaling Amdahl, bandwidth memori."""
import os
import threading
import time
from concurrent.futures import ProcessPoolExecutor

ITER = 1_500_000


def work(n):
    x = 0
    for i in range(n):
        x = (x * 31 + i) & 0xFFFFFFFF
    return x


def timed_work(n):
    """Dijalankan DI DALAM proses anak -> waktu murni, tidak terganggu thread UI."""
    t = time.perf_counter()
    work(n)
    return time.perf_counter() - t


class BenchRunner:
    def __init__(self):
        self.lock = threading.Lock()
        self.state = self._fresh()
        self.thread = None

    @staticmethod
    def _fresh():
        return {"status": "idle", "step": "", "single": [], "mt": [], "mem": [], "error": None}

    def running(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self):
        if self.running():
            return
        with self.lock:
            self.state = self._fresh()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def snapshot(self):
        with self.lock:
            return {k: (list(v) if isinstance(v, list) else v) for k, v in self.state.items()}

    def _set(self, **kw):
        with self.lock:
            self.state.update(kw)

    def _push(self, key, val):
        with self.lock:
            self.state[key].append(val)

    def _run(self):
        try:
            n = os.cpu_count() or 1
            self._set(status="running", step="Menyiapkan proses worker...")
            with ProcessPoolExecutor(max_workers=n) as ex:
                list(ex.map(work, [10_000] * n))  # pemanasan: proses sudah hidup
                self._set(step="Single-thread (5 percobaan)...")
                for _ in range(5):
                    dt = ex.submit(timed_work, ITER).result()
                    self._push("single", ITER / dt / 1e6)  # juta iterasi / detik
                ks = [k for k in (1, 2, 4, 8, 16, 32, 64) if k <= n]
                if n not in ks:
                    ks.append(n)
                self._set(step="Multi-proses (scaling)...")
                base = None
                for k in ks:
                    dts = list(ex.map(timed_work, [ITER] * k))
                    dt = max(dts)
                    base = dt if base is None else base  # k=1 jadi baseline (1,00x)
                    s = k * base / dt
                    self._push("mt", {"k": k, "time": dt, "speedup": s, "eff": s / k})
            self._set(step="Bandwidth memori (copy 64 MB)...")
            size = 64 * 1024 * 1024
            src, dst = bytearray(size), bytearray(size)
            dst[:] = src  # sentuh semua halaman dulu
            for _ in range(5):
                t = time.perf_counter()
                dst[:] = src
                self._push("mem", size / (time.perf_counter() - t) / 1e9)
            self._set(status="done", step="Selesai")
        except Exception as e:
            self._set(status="error", error=repr(e), step="")
