"""Antarmuka Hardware Monitor (Tkinter) - 12 tab ala CPU-Z, dipetakan ke Bab 1-9 materi kuliah.

Pola: tiap tab punya static(S) (dipanggil sekali begitu data statis siap) dan live(L, H, S)
(dipanggil hanya untuk tab yang sedang dibuka, dan hanya bila ada sampel BARU dari sampler).
"""
import time
import tkinter as tk
import traceback
import webbrowser
from tkinter import ttk

import calc
import lhm
import sensors
import widgets as W
from util import IS_WIN, fmt_bytes, fmt_dur, fmt_mhz, fmt_num, fmt_rate, fmt_size
from widgets import (ACC, AMBER, BG, CANVAS_BG, CYAN, GREEN, MUT, PANEL, PANEL2, RED, TEXT, VIOLET,
                     Card, Chart, HEAD, KV, Meter, Spark, StackBar, fill_tree, make_tree, rate_axis)

NAMA, NIM = "Syaroful Haidar Sudaryono", "225443051"
KAMPUS, MATKUL = "Politeknik Manufaktur Bandung", "Sistem Komputer"


# ------------------------------------------------------------------ helper
def avg(xs):
    xs = [x for x in (xs or []) if x is not None]
    return sum(xs) / len(xs) if xs else None


def cache_label(c):
    if c["level"] == 1:
        return "L1 " + {"Data": "Data", "Instruction": "Instr."}.get(c["type"], c["type"])
    return f"L{c['level']}" + ("" if c["type"] == "Unified" else " " + c["type"])


def cache_desc(c):
    ways = f"{c['ways']}-way" if c.get("ways") else ("fully assoc." if c.get("fully") else "")
    line = f"{c['line']} B line" if c.get("line") else ""
    return ", ".join(x for x in (f"{c['instances']} x {fmt_size(c['size'])}", ways, line) if x)


def two_cols(parent, w0=1, w1=1, pady=(0, 6)):
    f = tk.Frame(parent, bg=BG)
    f.pack(fill="both", expand=True, padx=10, pady=pady)
    f.columnconfigure(0, weight=w0, uniform="x")
    f.columnconfigure(1, weight=w1, uniform="x")
    f.rowconfigure(0, weight=1)
    return f


def label(parent, text, fg=MUT, font=None, **kw):
    return tk.Label(parent, text=text, bg=PANEL, fg=fg, font=font or W.FONT_S, anchor="w",
                    justify="left", **kw)


class Tab(tk.Frame):
    needs = ()      # kunci data statis yang dibutuhkan sebelum static() dipanggil
    always = False  # True -> live() dipanggil tiap siklus (bukan hanya saat ada sampel baru)

    def __init__(self, app):
        super().__init__(app.nb, bg=BG)
        self.app, self.core = app, app.core
        self.static_done = False
        self.build()

    def build(self):
        pass

    def static(self, S):
        pass

    def live(self, L, H, S):
        pass


# ------------------------------------------------------------------ 1. CPU
class CPUTab(Tab):
    needs = ("cpu", "caches")

    def build(self):
        top = two_cols(self, pady=(10, 6))
        c1 = Card(top, "Processor")
        c1.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        self.kv1 = KV(c1.body, [("name", "Name"), ("vendor", "Vendor"), ("arch", "Arsitektur (ISA)"),
                                ("socket", "Package"), ("fms", "Family/Model/Step"), ("cores", "Core / Thread"),
                                ("virt", "Virtualisasi"), ("isa", "Instruksi")], wrap=330)
        c2 = Card(top, "Clocks & Load (live)")
        c2.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
        self.kv2 = KV(c2.body, [("speed", "Core speed (rata2)"), ("fast", "Core tercepat"),
                                ("nom", "Nominal / Max OS"), ("mult", "Multiplier (est.)"),
                                ("src", "Sumber clock"), ("load", "Beban CPU"), ("times", "User/Sys/Idle"),
                                ("temp", "Suhu"), ("vp", "Voltase / Daya")], wrap=330)
        self.meter = Meter(c2.body, height=10)
        self.meter.pack(fill="x", pady=(6, 4))
        self.chart = Chart(c2.body, height=90)
        self.chart.pack(fill="both", expand=True)
        bot = tk.Frame(self, bg=BG)
        bot.pack(fill="both", expand=True, padx=10, pady=(0, 6))
        bot.columnconfigure(0, weight=1, uniform="b")
        bot.columnconfigure(1, weight=2, uniform="b")
        bot.rowconfigure(0, weight=1)
        c3 = Card(bot, "Cache")
        c3.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        self.cache_body = c3.body
        c4 = Card(bot, "Per core (live)")
        c4.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
        self.cores_frame = tk.Frame(c4.body, bg=PANEL)
        self.cores_frame.pack(fill="both", expand=True)
        self.core_w = []

    def static(self, S):
        c = S["cpu"]
        k = self.kv1
        k.set("name", c["name"], TEXT)
        k.set("vendor", c["vendor"])
        k.set("arch", c["arch"])
        k.set("socket", c["socket"])
        k.set("fms", c["fms"])
        k.set("cores", f"{c['physical']} core / {c['logical']} thread"
              + (f"  ({c['packages']} soket)" if c["packages"] > 1 else ""))
        k.set("virt", c["virt"])
        k.set("isa", c["isa"])
        rows = [(f"c{i}", cache_label(x)) for i, x in enumerate(S["caches"])] or [("c0", "Cache")]
        kv = KV(self.cache_body, rows, label_w=10, wrap=250)
        for i, x in enumerate(S["caches"]):
            kv.set(f"c{i}", cache_desc(x))
        if not S["caches"]:
            kv.set("c0", None)

    def live(self, L, H, S):
        c = S.get("cpu")
        per, mh = L.get("cpu_per") or [], L.get("cpu_mhz") or []
        a, mx = avg(mh), (max(mh) if mh else None)
        k = self.kv2
        k.set("speed", fmt_mhz(a) if a else None, GREEN)
        k.set("fast", fmt_mhz(mx) if mx else None)
        if c:
            k.set("nom", f"{fmt_mhz(c['base_mhz'])} / {fmt_mhz(c['max_mhz'])}")
        bus = L.get("cpu_bus")
        if a and bus:
            k.set("mult", f"x {a / bus:.1f}  (bus {bus:.0f} MHz, dari LibreHardwareMonitor)")
        else:
            k.set("mult", f"x {a / 100:.1f}  (estimasi, asumsi BCLK 100 MHz)" if a else None)
        src = L.get("cpu_mhz_src")
        k.set("src", {"PDH": "PDH - clock aktual, seperti Task Manager",
                      "psutil": "psutil - nominal OS (bisa tidak berubah)"}.get(src),
              GREEN if src == "PDH" else AMBER)
        total, t = L.get("cpu_total", 0.0), L.get("cpu_times") or {}
        k.set("load", f"{total:.1f}%")
        self.meter.set(total)
        k.set("times", f"{t.get('user', 0):.0f}% / {t.get('system', 0):.0f}% / {t.get('idle', 0):.0f}%")
        tmp = L.get("cpu_temp")
        if tmp:
            k.set("temp", f"{tmp['max']:.0f} °C" + ("  (zona ACPI, perkiraan)" if tmp.get("approx") else ""))
        else:
            k.set("temp", "N/A (butuh LibreHardwareMonitor)" if IS_WIN else None)
        v, p = L.get("cpu_volt"), L.get("cpu_power")
        k.set("vp", f"{v:.3f} V / {p:.1f} W" if v and p else (f"{v:.3f} V" if v else (f"{p:.1f} W" if p else None)))
        self.chart.set_time([(H.get("cpu", []), GREEN, "Beban CPU")], ymax=100)
        n = len(per)
        if n != len(self.core_w):
            for w in self.cores_frame.winfo_children():
                w.destroy()
            self.core_w = []
            cols = 4 if n > 4 else max(n, 1)
            for i in range(n):
                f = tk.Frame(self.cores_frame, bg=PANEL)
                f.grid(row=i // cols, column=i % cols, sticky="ew", padx=4, pady=3)
                lb = tk.Label(f, bg=PANEL, fg=TEXT, font=W.FONT_S, anchor="w")
                lb.pack(fill="x")
                m = Meter(f, height=7)
                m.pack(fill="x")
                self.core_w.append((lb, m))
            for ci in range(cols):
                self.cores_frame.columnconfigure(ci, weight=1, uniform="core")
        for i, (lb, m) in enumerate(self.core_w):
            f_ = mh[i] if i < len(mh) and mh[i] else None
            lb.config(text=(f"#{i:<2} {f_:>5,.0f} MHz {per[i]:>5.1f}%" if f_ else f"#{i:<2} {per[i]:>5.1f}%"))
            m.set(per[i])


# ------------------------------------------------------------------ 2. Cache
class CacheTab(Tab):
    needs = ("caches",)

    def build(self):
        c = Card(self, "Cache CPU (data nyata dari OS)")
        c.pack(fill="x", padx=10, pady=(10, 6))
        cols = [("lv", "Level", 60, "center"), ("tp", "Tipe", 100, "w"), ("sz", "Ukuran", 85, "e"),
                ("n", "Jumlah", 65, "e"), ("tot", "Total", 85, "e"), ("w", "Ways", 55, "e"),
                ("ln", "Line", 65, "e"), ("sets", "Sets", 85, "e"), ("tag", "Tag", 55, "e"),
                ("idx", "Index", 55, "e"), ("off", "Offset", 60, "e")]
        self.tree = make_tree(c.body, cols, height=5)
        self.tree.pack(fill="x")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.on_select())
        row = tk.Frame(c.body, bg=PANEL)
        row.pack(fill="x", pady=(8, 4))
        label(row, "Lebar alamat (bit):").pack(side="left")
        self.addr = tk.StringVar(value="48")
        ttk.Spinbox(row, from_=16, to=64, width=5, textvariable=self.addr, command=self.fill).pack(side="left", padx=6)
        self.addr.trace_add("write", lambda *a: self.fill())
        label(c.body, "Pembagian alamat pada baris yang dipilih:").pack(anchor="w", pady=(4, 2))
        self.bar = StackBar(c.body, height=30)
        self.bar.pack(fill="x")
        n = Card(self, "Bab 5 - Pemetaan cache")
        n.pack(fill="x", padx=10, pady=(0, 6))
        label(n.body, "Alamat memori dibagi menjadi  [ Tag | Index | Offset ].\n"
              "Sets = Ukuran / (Line x Ways)   Offset = log2(Line)   Index = log2(Sets)   "
              "Tag = bit alamat - Index - Offset.\n"
              "Direct-mapped = 1 way (Sets terbanyak). Fully associative = 1 set (tanpa Index).\n"
              "Catatan: L3 modern memakai hashing antar-slice, jadi Index di atas hanya pendekatan teori.",
              wraplength=1000).pack(anchor="w")
        self.caches, self.bits = [], {}

    def static(self, S):
        self.caches = S["caches"]
        self.tree.configure(height=max(4, min(len(self.caches), 10)))   # CPU hybrid: 7+ baris, jangan terpotong
        self.fill()

    def fill(self):
        try:
            A = int(self.addr.get())
        except ValueError:
            return
        if not 16 <= A <= 64 or not self.caches:
            return
        sel = self.tree.selection()
        idx = self.tree.index(sel[0]) if sel else 0
        self.tree.delete(*self.tree.get_children())
        self.bits = {}
        for ca in self.caches:
            b = calc.cache_bits(ca["size"], ca.get("line"), ca.get("ways"), A)
            ways = str(ca["ways"]) if ca.get("ways") else ("full" if ca.get("fully") else "?")
            iid = self.tree.insert("", "end", values=(
                f"L{ca['level']}", ca["type"], fmt_size(ca["size"]), f"x{ca['instances']}",
                fmt_size(ca["size"] * ca["instances"]), ways, f"{ca['line']} B" if ca.get("line") else "?",
                f"{b['sets']:,}" if b else "?", b["tag"] if b else "?", b["index"] if b else "?",
                b["offset"] if b else "?"))
            self.bits[iid] = b
        kids = self.tree.get_children()
        if kids:
            self.tree.selection_set(kids[min(idx, len(kids) - 1)])

    def on_select(self):
        sel = self.tree.selection()
        b = self.bits.get(sel[0]) if sel else None
        self.bar.set([(f"Tag {b['tag']}", b["tag"], VIOLET), (f"Index {b['index']}", b["index"], CYAN),
                      (f"Offset {b['offset']}", b["offset"], AMBER)] if b else [])


# ------------------------------------------------------------------ 3. Mainboard
class BoardTab(Tab):
    needs = ("board",)

    def build(self):
        self.holder = tk.Frame(self, bg=BG)
        self.holder.pack(fill="x", padx=10, pady=(10, 6))
        self.holder.columnconfigure((0, 1, 2), weight=1, uniform="b")

    def static(self, S):
        for i, (name, rows) in enumerate(S["board"].items()):
            c = Card(self.holder, name)
            c.grid(row=0, column=i, sticky="nsew", padx=4)
            kv = KV(c.body, [(k, k) for k in rows], label_w=11, wrap=240)
            for k, v in rows.items():
                kv.set(k, v, TEXT)
        if not S["board"]:
            label(self.holder, "Data mainboard tidak tersedia.", fg=AMBER).grid(row=0, column=0)
        label(self, "Chipset/southbridge dan versi PCIe tidak diekspos API OS; CPU-Z asli membacanya "
              "lewat driver kernel.").pack(anchor="w", padx=14)


# ------------------------------------------------------------------ 4. Memory
class MemoryTab(Tab):
    needs = ("modules",)

    def build(self):
        top = two_cols(self, pady=(10, 6))
        c1 = Card(top, "Memori umum")
        c1.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        self.kv1 = KV(c1.body, [("type", "Tipe"), ("inst", "Terpasang"), ("mods", "Jumlah modul"),
                                ("dram", "Frekuensi DRAM"), ("total", "Total (dilihat OS)")], wrap=300)
        c2 = Card(top, "Pemakaian (live)")
        c2.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
        self.kv2 = KV(c2.body, [("use", "Terpakai"), ("avail", "Tersedia"), ("swap", "Swap/pagefile"),
                                ("pf", "Page fault / dtk")], wrap=300)
        self.meter = Meter(c2.body, height=10)
        self.meter.pack(fill="x", pady=(6, 4))
        self.chart = Chart(c2.body, height=80)
        self.chart.pack(fill="both", expand=True)
        c3 = Card(self, "Hierarki memori (Bab 4/6) - makin ke bawah makin besar, lambat, dan murah")
        c3.pack(fill="x", padx=10, pady=(0, 6))
        self.pyr = tk.Canvas(c3.body, height=200, bg=CANVAS_BG, highlightthickness=0)
        self.pyr.pack(fill="x")
        self.rows = []

    def static(self, S):
        mods = S["modules"]
        types = sorted({m["type"] for m in mods if m.get("type")}) if mods else []
        sp = [m.get("configured") or m.get("rated") for m in (mods or []) if m.get("configured") or m.get("rated")]
        speed = max(sp) if sp else None
        dram = None
        if speed:
            dram = (f"{speed / 2:,.0f} MHz  ({speed:,.0f} MT/s)" if any("DDR" in t for t in types)
                    else f"{speed:,.0f} MT/s")
        k = self.kv1
        k.set("type", ", ".join(types) or None)
        k.set("inst", fmt_bytes(sum(m["size"] for m in mods)) if mods else None)
        k.set("mods", len(mods) if mods else None)
        k.set("dram", dram)

    def live(self, L, H, S):
        m, sw = L.get("mem"), L.get("swap") or {}
        if not m:
            return
        self.kv1.set("total", fmt_bytes(m["total"]))
        self.kv2.set("use", f"{m['percent']:.1f}%  ({fmt_bytes(m['used'])})")
        self.kv2.set("avail", fmt_bytes(m["avail"]))
        self.kv2.set("swap", f"{sw.get('percent', 0):.0f}%  ({fmt_bytes(sw.get('used'))} / {fmt_bytes(sw.get('total'))})")
        pf = L.get("pagefaults")
        mj = L.get("majfaults")
        self.kv2.set("pf", None if pf is None else fmt_num(pf) + (f"  (major {mj:.1f})" if mj is not None else ""))
        self.meter.set(m["percent"])
        self.chart.set_time([(H.get("mem", []), VIOLET, "RAM")], ymax=100)
        caches = S.get("caches") or []

        def csz(level, typ=None):
            xs = [x for x in caches if x["level"] == level and (typ is None or x["type"] == typ)]
            if not xs:
                return "N/A"
            s = fmt_size(sum(x["size"] for x in xs))
            return s + (f" (x{xs[0]['instances']})" if xs[0]["instances"] > 1 else "")
        disk = sum(p["total"] for p in (L.get("parts") or []))
        self.rows = [("Register", "< 1 KB", "~0,3 ns", "Flip-flop"),
                     ("L1 Cache", csz(1, "Data") + " data", "~1 ns", "SRAM"),
                     ("L2 Cache", csz(2), "~3-4 ns", "SRAM"), ("L3 Cache", csz(3), "~10-20 ns", "SRAM"),
                     ("RAM", fmt_bytes(m["total"], 0), "~60-100 ns", "DRAM"),
                     ("Disk SSD/HDD", fmt_bytes(disk, 0) if disk else "N/A", "0,05 ms / 5-10 ms", "NAND / magnetik")]
        self.draw()

    def draw(self):
        cv = self.pyr
        cv.delete("all")
        w = cv.winfo_width()
        if w < 200:
            return
        cols = [VIOLET, "#818CF8", CYAN, "#2DD4BF", GREEN, AMBER]
        for i, (name, cap, lat, tech) in enumerate(self.rows):
            ww = w * (0.38 + i * 0.124)
            x0, y0 = (w - ww) / 2, 4 + i * 32
            cv.create_rectangle(x0, y0, x0 + ww, y0 + 28, fill=PANEL2, outline=cols[i], width=2)
            cv.create_text(x0 + 10, y0 + 14, text=name, fill=cols[i], font=W.FONT_B, anchor="w")
            cv.create_text(x0 + ww * 0.36, y0 + 14, text=cap, fill=TEXT, font=W.FONT_S, anchor="w")
            cv.create_text(x0 + ww * 0.62, y0 + 14, text=lat, fill=MUT, font=W.FONT_S, anchor="w")
            cv.create_text(x0 + ww - 10, y0 + 14, text=tech, fill=TEXT, font=W.FONT_S, anchor="e")


# ------------------------------------------------------------------ 5. SPD
class SPDTab(Tab):
    needs = ("modules",)

    def build(self):
        c = Card(self, "SPD - modul memori terpasang")
        c.pack(fill="x", padx=10, pady=(10, 6))
        cols = [("slot", "Slot", 230, "w"), ("size", "Ukuran", 70, "e"), ("type", "Tipe", 60, "w"),
                ("rated", "Rated", 95, "e"), ("conf", "Configured", 100, "e"), ("maker", "Pabrikan", 110, "w"),
                ("part", "Part number", 150, "w"), ("form", "Form", 70, "w"), ("volt", "Voltase", 70, "e")]
        self.tree = make_tree(c.body, cols, height=6)
        self.tree.pack(fill="x")
        self.hint = label(c.body, "", fg=AMBER, wraplength=900)
        self.hint.pack(anchor="w", pady=(8, 0))

    def static(self, S):
        mods = S["modules"]
        if not mods:
            self.hint.config(text="Data modul RAM tidak tersedia (RAM solder / mesin virtual / butuh hak akses). "
                             + ("Linux: jalankan dengan sudo." if not IS_WIN else ""))
            return
        for m in mods:
            self.tree.insert("", "end", values=(
                m.get("slot"), fmt_bytes(m["size"], 0), m.get("type"),
                f"{m['rated']:,.0f} MT/s" if m.get("rated") else "-",
                f"{m['configured']:,.0f} MT/s" if m.get("configured") else "-",
                m.get("maker") or "-", m.get("part") or "-", m.get("form") or "-",
                f"{m['voltage']:,.0f} mV" if m.get("voltage") else "-"))


# ------------------------------------------------------------------ 6. Graphics
class GPUTab(Tab):
    needs = ("gpu",)

    def build(self):
        c = Card(self, "Graphics adapter")
        c.pack(fill="x", padx=10, pady=(10, 6))
        cols = [("name", "Adapter", 340, "w"), ("vram", "VRAM", 90, "e"), ("drv", "Driver", 130, "w"),
                ("mode", "Mode layar", 200, "w")]
        self.tree = make_tree(c.body, cols, height=3)
        self.tree.pack(fill="x")
        label(c.body, "Windows: AdapterRAM dibatasi 4 GB oleh API; VRAM sebenarnya lihat panel NVIDIA di bawah.").pack(
            anchor="w", pady=(6, 0))
        c2 = Card(self, "NVIDIA live (nvidia-smi)")
        c2.pack(fill="x", padx=10, pady=(0, 6))
        self.kv = KV(c2.body, [("name", "GPU"), ("load", "Beban"), ("vram", "VRAM"), ("clk", "Clock core / mem"),
                               ("tpf", "Suhu / Daya / Fan"), ("drv", "Driver")], wrap=700)
        self.meter = Meter(c2.body, height=10)
        self.meter.pack(fill="x", pady=(6, 4))
        self.chart = Chart(c2.body, height=100)
        self.chart.pack(fill="both", expand=True)
        self.note = label(c2.body, "")
        self.note.pack(anchor="w")

    def static(self, S):
        for g in S["gpu"] or []:
            v = g.get("vram")
            vt = fmt_bytes(v, 0) if isinstance(v, (int, float)) and v else (str(v) if v else "-")
            self.tree.insert("", "end", values=(g["name"], vt, g.get("driver") or "-", g.get("mode") or "-"))

    def live(self, L, H, S):
        gs = L.get("nvidia") or []
        if not gs:
            self.note.config(text="Membaca nvidia-smi..." if self.core.sampler.nvidia else
                             "Metrik live GPU hanya untuk NVIDIA (nvidia-smi). AMD/Intel: info statis saja.")
            for key in self.kv.vars:
                self.kv.set(key, None)
            return
        self.note.config(text="")
        g = gs[0]
        k = self.kv
        k.set("name", g["name"], TEXT)
        k.set("load", f"{fmt_num(g['util'])}%", GREEN)
        k.set("vram", f"{fmt_num(g['mem_used'])} / {fmt_num(g['mem_total'])} MB")
        k.set("clk", f"{fmt_num(g['clk_gr'])} / {fmt_num(g['clk_mem'])} MHz")
        k.set("tpf", f"{fmt_num(g['temp'])} °C / {g['power'] or 0:.0f} W / {fmt_num(g['fan'])} %")
        k.set("drv", g["driver"])
        self.meter.set(g["util"] or 0)
        self.chart.set_time([(H.get("gpu", []), GREEN, "Beban GPU")], ymax=100)


# ------------------------------------------------------------------ 7. Storage
class StorageTab(Tab):
    needs = ("disks",)

    def build(self):
        c = Card(self, "Drive fisik")
        c.pack(fill="x", padx=10, pady=(10, 6))
        cols = [("m", "Drive", 330, "w"), ("t", "Tipe", 70, "w"), ("b", "Bus", 80, "w"),
                ("s", "Ukuran", 100, "e"), ("h", "Kondisi", 110, "w")]
        self.tree = make_tree(c.body, cols, height=3)
        self.tree.pack(fill="x")
        c2 = Card(self, "Partisi")
        c2.pack(fill="x", padx=10, pady=(0, 6))
        self.pframe = tk.Frame(c2.body, bg=PANEL)
        self.pframe.pack(fill="x")
        self.prow, self.sig = [], None
        c3 = Card(self, "I/O disk (live) - Bab 7/8")
        c3.pack(fill="both", expand=True, padx=10, pady=(0, 6))
        self.kv = KV(c3.body, [("r", "Baca"), ("w", "Tulis"), ("iops", "IOPS baca / tulis")], wrap=500)
        self.chart = Chart(c3.body, height=100)
        self.chart.pack(fill="both", expand=True, pady=(6, 0))
        label(c3.body, "Waktu akses HDD  tB = tS (seek) + tL (rotational latency) + tT (transfer)  - hitung di tab Calc.").pack(
            anchor="w", pady=(6, 0))

    def static(self, S):
        for d in S["disks"] or []:
            self.tree.insert("", "end", values=(d["model"], d.get("type") or "-", d.get("bus") or "-",
                                                fmt_bytes(d.get("size"), 0), d.get("health") or "-"))

    def live(self, L, H, S):
        parts = (L.get("parts") or [])[:8]
        sig = tuple((p["dev"], p["mount"]) for p in parts)
        if sig != self.sig:
            for w in self.pframe.winfo_children():
                w.destroy()
            self.prow = []
            for _ in parts:
                f = tk.Frame(self.pframe, bg=PANEL)
                f.pack(fill="x", pady=2)
                lb = label(f, "", fg=TEXT, width=52)
                lb.pack(side="left")
                m = Meter(f, height=10)
                m.pack(side="left", fill="x", expand=True, padx=8)
                pc = label(f, "", width=6)
                pc.pack(side="left")
                self.prow.append((lb, m, pc))
            self.sig = sig
        for p, (lb, m, pc) in zip(parts, self.prow):
            lb.config(text=f"{p['dev']}  {p['mount']}  [{p['fs']}]  {fmt_bytes(p['used'], 0)} / {fmt_bytes(p['total'], 0)}")
            m.set(p["pct"])
            pc.config(text=f"{p['pct']:.0f}%")
        io = L.get("disk_io") or {}
        self.kv.set("r", fmt_rate(io.get("r")), GREEN)
        self.kv.set("w", fmt_rate(io.get("w")), RED)
        self.kv.set("iops", f"{fmt_num(io.get('riops'))} / {fmt_num(io.get('wiops'))}" if io else None)
        self.chart.set_time([(H.get("disk_r", []), GREEN, "Baca"), (H.get("disk_w", []), RED, "Tulis")],
                            yfmt=rate_axis, ymax_min=1024)


# ------------------------------------------------------------------ 8. I/O & Bus
class IOTab(Tab):
    needs = ("devices",)

    def build(self):
        c = Card(self, "Aktivitas CPU - I/O (live)  |  Bab 3, 8, 9")
        c.pack(fill="x", padx=10, pady=(10, 6))
        self.kv = KV(c.body, [("intr", "Interrupt / dtk"), ("soft", "Soft IRQ / dtk"),
                              ("ctx", "Context switch / dtk"), ("sys", "System call / dtk")], label_w=22, wrap=500)
        ch = tk.Frame(c.body, bg=PANEL)
        ch.pack(fill="x", pady=(6, 0))
        ch.columnconfigure((0, 1), weight=1, uniform="c")
        self.c_intr, self.c_ctx = Chart(ch, height=90), Chart(ch, height=90)
        self.c_intr.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.c_ctx.grid(row=0, column=1, sticky="ew", padx=(4, 0))
        label(ch, "Interrupt per detik", fg=VIOLET).grid(row=1, column=0)
        label(ch, "Context switch per detik", fg=CYAN).grid(row=1, column=1)
        label(c.body, "Modul I/O memberi sinyal ke CPU lewat interrupt (interrupt-driven I/O, Bab 8); "
              "context switch = OS berpindah antar proses (Bab 9).", wraplength=1000).pack(anchor="w", pady=(4, 0))
        row = tk.Frame(self, bg=BG)
        row.pack(fill="both", expand=True, padx=10, pady=(0, 6))
        row.columnconfigure(0, weight=3, uniform="r")
        row.columnconfigure((1, 2), weight=2, uniform="r")
        row.rowconfigure(0, weight=1)
        n = Card(row, "Jaringan (live)")
        n.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        self.tree = make_tree(n.body, [("n", "Antarmuka", 120, "w"), ("sp", "Kecepatan", 80, "e"),
                                       ("dn", "Unduh", 90, "e"), ("up", "Unggah", 90, "e")], height=3)
        self.tree.pack(fill="x")
        self.c_net = Chart(n.body, height=80)
        self.c_net.pack(fill="x", pady=(4, 0))
        self.lists = []
        for i, title in enumerate(("PCI / PCIe", "USB")):
            c2 = Card(row, title)
            c2.grid(row=0, column=i + 1, sticky="nsew", padx=4)
            lb = tk.Listbox(c2.body, bg=PANEL2, fg=TEXT, font=W.FONT_S, height=6, highlightthickness=0,
                            borderwidth=0, selectbackground=ACC, activestyle="none")
            lb.pack(fill="both", expand=True)
            cnt = label(c2.body, "")
            cnt.pack(anchor="w", pady=(2, 0))
            self.lists.append((lb, cnt))

    def static(self, S):
        d = S["devices"] or {}
        for (lb, cnt), key in zip(self.lists, ("pci", "usb")):
            for item in d.get(key) or []:
                lb.insert("end", str(item))
            if not d.get(key):
                lb.insert("end", "N/A")
            n = len(d.get(key) or [])
            cnt.config(text=f"{n} perangkat" + (" - gulir dengan roda mouse" if n > 6 else ""))

    def live(self, L, H, S):
        st, nics = L.get("stats") or {}, L.get("nics") or {}
        k = self.kv
        k.set("intr", fmt_num(st.get("intr")) if st else None, VIOLET)
        k.set("soft", fmt_num(st.get("soft")) if st else None)
        k.set("ctx", fmt_num(st.get("ctx")) if st else None, CYAN)
        k.set("sys", "n/a (Linux)" if not IS_WIN and st and not st.get("sys") else (fmt_num(st.get("sys")) if st else None))
        nf = lambda v: fmt_num(v)
        self.c_intr.set_time([(H.get("intr", []), VIOLET, None)], yfmt=nf)
        self.c_ctx.set_time([(H.get("ctx", []), CYAN, None)], yfmt=nf)
        rows = []
        for name, rx, tx in sorted(L.get("net_nics") or [], key=lambda r: -(r[1] + r[2])):
            info = nics.get(name, {})
            if info.get("up"):
                rows.append((name[:18], f"{info['speed']} Mbps" if info.get("speed") else "-",
                             fmt_rate(rx), fmt_rate(tx)))
        fill_tree(self.tree, rows[:3])
        self.c_net.set_time([(H.get("net_rx", []), GREEN, "Unduh"), (H.get("net_tx", []), AMBER, "Unggah")],
                            yfmt=rate_axis, ymax_min=1024)


# ------------------------------------------------------------------ 9. OS & proses
class OSTab(Tab):
    def build(self):
        f = two_cols(self, 2, 3, pady=(10, 6))
        c1 = Card(f, "Sistem operasi (Bab 9)")
        c1.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        self.kv = KV(c1.body, [("os", "Sistem operasi"), ("ver", "Versi / build"), ("mach", "Mesin"),
                               ("up", "Uptime"), ("proc", "Proses / Thread"), ("mem", "Memori virtual"),
                               ("pf", "Page fault / dtk"), ("bat", "Baterai"), ("py", "Python")],
                     label_w=17, wrap=250)
        c2 = Card(f, "Proses teratas - penjadwalan CPU")
        c2.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
        self.tree = make_tree(c2.body, [("pid", "PID", 60, "e"), ("name", "Proses", 190, "w"), ("cpu", "CPU %", 65, "e"),
                                        ("ram", "RAM", 85, "e"), ("thr", "Thread", 65, "e")], height=10)
        self.tree.pack(fill="both", expand=True)

    def live(self, L, H, S):
        o = S.get("os")
        pr, b = L.get("procs") or {}, L.get("battery")
        m, sw = L.get("mem") or {}, L.get("swap") or {}
        k = self.kv
        if o:
            k.set("os", o["name"], TEXT)
            k.set("ver", str(o["version"])[:34])
            k.set("mach", o["machine"])
            k.set("py", o["python"])
        k.set("up", fmt_dur(L["uptime"]) if L.get("uptime") else None)
        k.set("proc", f"{fmt_num(pr.get('count'))} / {fmt_num(pr.get('threads'))}" if pr else None)
        k.set("mem", f"RAM {m['percent']:.0f}% - swap {fmt_bytes(sw.get('used'))}/{fmt_bytes(sw.get('total'))}" if m else None)
        k.set("pf", fmt_num(L.get("pagefaults")) if L.get("pagefaults") is not None else None)
        k.set("bat", f"{b['percent']:.0f}% ({'dicas' if b['plugged'] else 'baterai'})" if b else "tidak ada")
        fill_tree(self.tree, [(p["pid"], p["name"][:26], f"{p['cpu']:.1f}", fmt_bytes(p["rss"], 0), p["threads"] or "-")
                              for p in pr.get("top") or []])


# ------------------------------------------------------------------ Sensors (gaya HWMonitor)
class SensorsTab(Tab):
    """Pohon Hardware > Grup > Sensor dengan kolom Value / Min / Max, seperti HWMonitor."""

    def build(self):
        top = Card(self, "Sumber sensor")
        top.pack(fill="x", padx=10, pady=(10, 6))
        self.src = label(top.body, "memuat...", fg=TEXT, wraplength=1040)
        self.src.pack(anchor="w")
        row = tk.Frame(top.body, bg=PANEL)
        row.pack(anchor="w", pady=(6, 0))
        ttk.Button(row, text="Buka LibreHardwareMonitor (admin)", command=self.open_lhm).pack(side="left")
        ttk.Button(row, text="Pasang via winget", command=self.install).pack(side="left", padx=8)
        ttk.Button(row, text="Halaman unduh", command=lambda: webbrowser.open(lhm.RELEASES)).pack(side="left")
        self.msg = label(top.body, "", fg=AMBER, wraplength=1040)
        self.msg.pack(anchor="w", pady=(4, 0))
        c = Card(self, "Sensor (live)  -  Value / Min / Max")
        c.pack(fill="both", expand=True, padx=10, pady=(0, 6))
        wrap = tk.Frame(c.body, bg=PANEL)
        wrap.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(wrap, columns=("v", "min", "max", "src"), show="tree headings", selectmode="browse")
        for cid, head, width, anc in (("#0", "Sensor", 330, "w"), ("v", "Value", 120, "e"), ("min", "Min", 110, "e"),
                                      ("max", "Max", 110, "e"), ("src", "Sumber", 100, "w")):
            self.tree.heading(cid, text=head)
            self.tree.column(cid, width=width, anchor=anc, stretch=cid == "#0")
        sb = ttk.Scrollbar(wrap, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.tag_configure("hw", foreground=HEAD, font=W.FONT_B)
        self.tree.tag_configure("grp", foreground=MUT)
        self.hw, self.grp, self.stat = {}, {}, {}

    def _hw_node(self, hw):
        if hw not in self.hw:
            self.hw[hw] = self.tree.insert("", "end", text=hw, open=True, tags=("hw",))
        return self.hw[hw]

    def _grp_node(self, hw, grp):
        key = (hw, grp)
        if key not in self.grp:
            parent = self._hw_node(hw)
            order = sensors.GROUP_ORDER.index(grp) if grp in sensors.GROUP_ORDER else 99
            idx = 0
            for kid in self.tree.get_children(parent):   # sisipkan sesuai urutan grup HWMonitor
                g = self.tree.item(kid, "text")
                if (sensors.GROUP_ORDER.index(g) if g in sensors.GROUP_ORDER else 99) <= order:
                    idx += 1
            self.grp[key] = self.tree.insert(parent, idx, text=grp, open=True, tags=("grp",))
        return self.grp[key]

    def live(self, L, H, S):
        for s in L.get("sensors") or []:
            key, v = (s["hw"], s["grp"], s["name"]), s["v"]
            st = self.stat.get(key)
            if st is None:
                iid = self.tree.insert(self._grp_node(s["hw"], s["grp"]), "end", text=s["name"])
                st = self.stat[key] = {"iid": iid, "min": v, "max": v, "txt": None}
            else:
                st["min"], st["max"] = min(st["min"], v), max(st["max"], v)
            vals = (sensors.format_value(v, s["u"]), sensors.format_value(st["min"], s["u"]),
                    sensors.format_value(st["max"], s["u"]), s["src"])
            if vals != st["txt"]:   # ubah hanya baris yang nilainya berganti
                self.tree.item(st["iid"], values=vals)
                st["txt"] = vals
        sr = L.get("sensor_src") or {}
        lhm_txt = ({"web": f"AKTIF lewat web server, {sr.get('lhm_count', 0)} sensor",
                    "wmi": f"AKTIF lewat WMI, {sr.get('lhm_count', 0)} sensor"}.get(sr.get("lhm")) if sr else None)
        yn = lambda b: "ada" if b else "tidak ada"
        if not sr:
            self.src.config(text="memuat...")
            return
        self.src.config(text=(
            f"LibreHardwareMonitor: {lhm_txt or 'tidak aktif (suhu inti CPU, Vcore, bus speed belum tersedia)'}\n"
            f"Tanpa driver: daya CPU (EMI) {yn(sr.get('emi'))}  |  zona termal ACPI {yn(sr.get('thermal'))}  |  "
            f"baterai {yn(sr.get('battery'))}  |  suhu SSD {yn(sr.get('disks'))}  |  clock per core, beban, RAM, "
            "disk, jaringan: selalu ada"))

    def open_lhm(self):
        if not IS_WIN:
            self.msg.config(text="LibreHardwareMonitor khusus Windows. Di Linux, sensor dibaca dari hwmon (psutil).")
            return
        exe = lhm.find_exe()
        if not exe:
            self.msg.config(text="LibreHardwareMonitor belum ditemukan. Klik 'Pasang via winget', atau unduh lalu ekstrak ke "
                                 f"{lhm.app_dir()}\\tools\\LibreHardwareMonitor\\ .")
            return
        lhm.enable_web_server(exe)
        ok, text = lhm.launch_admin(exe)
        self.msg.config(text=text + "  Bila data belum muncul: di LibreHardwareMonitor pilih Options > Remote Web Server > Run.")

    def install(self):
        if not IS_WIN:
            self.msg.config(text="Pemasangan lewat winget khusus Windows.")
            return
        lhm.install_winget()
        self.msg.config(text="Jendela winget dibuka. Setelah selesai, klik 'Buka LibreHardwareMonitor (admin)'.")


# ------------------------------------------------------------------ Performance (gaya Task Manager)
class PerfTab(Tab):
    """Sidebar sumber daya + grafik besar + statistik, seperti tab Performance di Task Manager."""
    needs = ("cpu", "caches", "modules", "disks")
    NAMES = ("CPU", "Memory", "Disk", "Network", "GPU")
    COLORS = {"CPU": CYAN, "Memory": VIOLET, "Disk": GREEN, "Network": AMBER, "GPU": "#2DD4BF"}

    def build(self):
        self.sel = None
        side = tk.Frame(self, bg=BG, width=250)
        side.pack(side="left", fill="y", padx=(10, 6), pady=10)
        side.pack_propagate(False)
        self.tiles = {}
        for name in self.NAMES:
            f = tk.Frame(side, bg=PANEL, highlightthickness=2, highlightbackground=W.LINE, cursor="hand2")
            f.pack(fill="x", pady=3)
            t = tk.Label(f, text=name, bg=PANEL, fg=TEXT, font=W.FONT_B, anchor="w")
            t.pack(fill="x", padx=8, pady=(4, 0))
            v = tk.Label(f, text="...", bg=PANEL, fg=MUT, font=W.FONT_S, anchor="w")
            v.pack(fill="x", padx=8)
            sp = Spark(f, height=34, color=self.COLORS[name])
            sp.pack(fill="x", padx=8, pady=(2, 6))
            for w in (f, t, v, sp):
                w.bind("<Button-1>", lambda e, n=name: self.select(n))
            self.tiles[name] = (f, v, sp)
        self.body = tk.Frame(self, bg=BG)
        self.body.pack(side="left", fill="both", expand=True, padx=(0, 10), pady=10)
        self.pages, self.w = {}, {}
        self._page("CPU", "CPU  -  % penggunaan selama 60 detik",
                   [("util", "Utilization"), ("speed", "Speed"), ("proc", "Processes"), ("thr", "Threads"),
                    ("hnd", "Handles"), ("up", "Up time")],
                   [("base", "Base speed"), ("sock", "Sockets"), ("cores", "Cores"), ("lp", "Logical processors"),
                    ("virt", "Virtualization"), ("l1", "L1 cache"), ("l2", "L2 cache"), ("l3", "L3 cache")], charts=1)
        self._page("Memory", "Memory  -  pemakaian selama 60 detik",
                   [("use", "In use"), ("avail", "Available"), ("commit", "Committed"), ("cache", "Cached"),
                    ("paged", "Paged pool"), ("nonpaged", "Non-paged pool")],
                   [("speed", "Speed"), ("slots", "Slots used"), ("form", "Form factor"), ("type", "Type"),
                    ("total", "Total")], charts=1)
        self._page("Disk", "Disk  -  waktu aktif dan laju transfer",
                   [("act", "Active time"), ("resp", "Average response time"), ("read", "Read speed"), ("write", "Write speed")],
                   [("cap", "Capacity"), ("type", "Type"), ("model", "Model")], charts=2)
        self._page("Network", "Network  -  laju unduh dan unggah",
                   [("send", "Send"), ("recv", "Receive")],
                   [("adapter", "Adapter name"), ("link", "Link speed"), ("ip", "IPv4 address")], charts=1)
        self._page("GPU", "GPU  -  penggunaan selama 60 detik (NVIDIA)",
                   [("util", "Utilization"), ("mem", "GPU memory"), ("temp", "Temperature"), ("pow", "Power")],
                   [("name", "Name"), ("drv", "Driver version"), ("clk", "Clock core / mem")], charts=1)
        self.select("CPU")

    def _page(self, name, title, left, right, charts):
        card = Card(self.body, title)
        cs = []
        for _ in range(charts):
            ch = Chart(card.body, height=150 if charts == 1 else 105)
            ch.pack(fill="both", expand=True, pady=(0, 4))
            cs.append(ch)
        row = tk.Frame(card.body, bg=PANEL)
        row.pack(fill="x", pady=(8, 0))
        row.columnconfigure((0, 1), weight=1, uniform="k")
        a, b = tk.Frame(row, bg=PANEL), tk.Frame(row, bg=PANEL)
        a.grid(row=0, column=0, sticky="nw")
        b.grid(row=0, column=1, sticky="nw")
        note = label(card.body, "")
        note.pack(anchor="w", pady=(6, 0))
        self.pages[name] = card
        self.w[name] = {"charts": cs, "l": KV(a, left, label_w=22, wrap=220), "r": KV(b, right, label_w=19, wrap=240),
                        "note": note}

    def select(self, name):
        self.sel = name
        for n, card in self.pages.items():
            card.pack_forget()
        self.pages[name].pack(fill="both", expand=True)
        for n, (f, v, sp) in self.tiles.items():
            f.configure(highlightbackground=ACC if n == name else W.LINE)

    def static(self, S):
        c = S["cpu"]
        r = self.w["CPU"]["r"]
        r.set("base", f"{c['base_mhz'] / 1000:.2f} GHz" if c.get("base_mhz") else None)
        r.set("sock", c.get("packages"))
        r.set("cores", c.get("physical"))
        r.set("lp", c.get("logical"))
        r.set("virt", c.get("virt"))
        for lv in (1, 2, 3):
            tot = sum(x["size"] * x["instances"] for x in S["caches"] if x["level"] == lv)
            r.set(f"l{lv}", fmt_size(tot) if tot else None)
        mods = S["modules"] or []
        sp = [m.get("configured") or m.get("rated") for m in mods if m.get("configured") or m.get("rated")]
        r = self.w["Memory"]["r"]
        r.set("speed", f"{max(sp):,.0f} MT/s" if sp else None)
        r.set("slots", len(mods) if mods else None)
        r.set("form", mods[0].get("form") if mods else None)
        r.set("type", ", ".join(sorted({m["type"] for m in mods if m.get("type")})) or None)
        d = S["disks"] or []
        r = self.w["Disk"]["r"]
        r.set("cap", fmt_bytes(sum(x.get("size") or 0 for x in d)) if d else None)
        r.set("type", d[0].get("type") if d else None)
        r.set("model", d[0].get("model") if d else None)

    def live(self, L, H, S):
        total, mh = L.get("cpu_total", 0.0), L.get("cpu_mhz") or []
        a = avg(mh)
        m, sysd, pr = L.get("mem") or {}, L.get("sys") or {}, L.get("procs") or {}
        io, net = L.get("disk_io") or {}, L.get("net") or {}
        g = (L.get("nvidia") or [None])[0]
        act = sysd.get("disk_active")
        add = lambda x, y: [(p or 0) + (q or 0) for p, q in zip(x, y)]
        GB = 1024 ** 3
        tiles = {"CPU": (f"{total:.0f}%" + (f"  {a / 1000:.2f} GHz" if a else ""), H.get("cpu", []), 100),
                 "Memory": ((f"{m['used'] / GB:.1f}/{m['total'] / GB:.1f} GB ({m['percent']:.0f}%)" if m else "-"), H.get("mem", []), 100),
                 "Disk": ((f"Aktif {act:.0f}%" if act is not None else rate_axis((io.get("r") or 0) + (io.get("w") or 0))),
                          H.get("disk_act") if act is not None else add(H.get("disk_r", []), H.get("disk_w", [])),
                          100 if act is not None else None),
                 "Network": (f"D {rate_axis(net.get('rx', 0))}  U {rate_axis(net.get('tx', 0))}",
                             add(H.get("net_rx", []), H.get("net_tx", [])), None),
                 "GPU": ((f"{g['util']:.0f}%" if g and g.get("util") is not None else "(buka tab ini)"), H.get("gpu", []), 100)}
        for n, (txt, data, ymax) in tiles.items():
            f, v, sp = self.tiles[n]
            v.config(text=txt)
            sp.set(data or [], ymax)
        sel, w = self.sel, self.w[self.sel]
        if sel == "CPU":
            w["charts"][0].set_time([(H.get("cpu", []), CYAN, "CPU")], ymax=100)
            k = w["l"]
            k.set("util", f"{total:.0f}%")
            k.set("speed", f"{a / 1000:.2f} GHz" if a else None)
            k.set("proc", fmt_num(pr.get("count")) if pr else None)
            k.set("thr", fmt_num(pr.get("threads")) if pr else None)
            k.set("hnd", fmt_num(sysd.get("handles")) if sysd.get("handles") is not None else None)
            k.set("up", fmt_dur(L["uptime"]) if L.get("uptime") else None)
        elif sel == "Memory":
            w["charts"][0].set_time([(H.get("mem", []), VIOLET, "Memory")], ymax=100)
            k, sw = w["l"], L.get("swap") or {}
            k.set("use", fmt_bytes(m.get("used")) if m else None)
            k.set("avail", fmt_bytes(m.get("avail")) if m else None)
            k.set("commit", (f"{fmt_bytes(sysd['committed'])} / {fmt_bytes(sysd['commit_limit'])}" if sysd.get("committed")
                             else (f"{fmt_bytes(sw.get('used'))} / {fmt_bytes(sw.get('total'))} (swap)" if sw else None)))
            k.set("cache", fmt_bytes(sysd.get("cached") or (m or {}).get("cached")) if (sysd.get("cached") or (m or {}).get("cached")) else None)
            k.set("paged", fmt_bytes(sysd.get("pool_paged")) if sysd.get("pool_paged") else None)
            k.set("nonpaged", fmt_bytes(sysd.get("pool_nonpaged")) if sysd.get("pool_nonpaged") else None)
            w["r"].set("total", fmt_bytes(m.get("total")) if m else None)
        elif sel == "Disk":
            w["charts"][0].set_time([(H.get("disk_act", []), GREEN, "Waktu aktif")], ymax=100)
            w["charts"][1].set_time([(H.get("disk_r", []), GREEN, "Baca"), (H.get("disk_w", []), RED, "Tulis")],
                                    yfmt=rate_axis, ymax_min=1024)
            k = w["l"]
            k.set("act", f"{act:.0f}%" if act is not None else None)
            k.set("resp", f"{sysd['disk_resp_ms']:.1f} ms" if sysd.get("disk_resp_ms") is not None else None)
            k.set("read", fmt_rate(io.get("r")) if io else None)
            k.set("write", fmt_rate(io.get("w")) if io else None)
            w["note"].config(text="" if act is not None else "Active time dan response time hanya tersedia di Windows (counter PDH).")
        elif sel == "Network":
            w["charts"][0].set_time([(H.get("net_rx", []), GREEN, "Unduh"), (H.get("net_tx", []), AMBER, "Unggah")],
                                    yfmt=rate_axis, ymax_min=1024)
            w["l"].set("send", fmt_rate(net.get("tx")) if net else None)
            w["l"].set("recv", fmt_rate(net.get("rx")) if net else None)
            nics = L.get("nics") or {}
            up = [r for r in (L.get("net_nics") or []) if (nics.get(r[0]) or {}).get("up")
                  and not r[0].lower().startswith(("lo", "loopback"))]
            top = max(up, key=lambda r: r[1] + r[2]) if up else None
            r = w["r"]
            r.set("adapter", top[0] if top else None)
            r.set("link", f"{nics[top[0]]['speed']} Mbps" if top and nics[top[0]].get("speed") else None)
            r.set("ip", (L.get("addrs") or {}).get(top[0]) if top else None)
        elif sel == "GPU":
            w["charts"][0].set_time([(H.get("gpu", []), "#2DD4BF", "GPU")], ymax=100)
            k, r = w["l"], w["r"]
            k.set("util", f"{g['util']:.0f}%" if g and g.get("util") is not None else None)
            k.set("mem", f"{fmt_num(g['mem_used'])} / {fmt_num(g['mem_total'])} MB" if g else None)
            k.set("temp", f"{g['temp']:.0f} °C" if g and g.get("temp") is not None else None)
            k.set("pow", f"{g['power']:.0f} W" if g and g.get("power") is not None else None)
            r.set("name", g["name"] if g else None)
            r.set("drv", g["driver"] if g else None)
            r.set("clk", f"{fmt_num(g['clk_gr'])} / {fmt_num(g['clk_mem'])} MHz" if g else None)
            w["note"].config(text="" if g else ("Membaca nvidia-smi..." if self.core.sampler.nvidia else
                                                "Metrik live GPU hanya untuk NVIDIA (nvidia-smi). Intel/AMD: tidak tersedia di sini."))


# ------------------------------------------------------------------ Bench
class BenchTab(Tab):
    always = True

    def build(self):
        c = Card(self, "Benchmark")
        c.pack(fill="x", padx=10, pady=(10, 6))
        row = tk.Frame(c.body, bg=PANEL)
        row.pack(fill="x")
        self.btn = ttk.Button(row, text="▶  Jalankan benchmark", command=self.start)
        self.btn.pack(side="left")
        self.status = label(row, "Klik tombol untuk memulai (sekitar 15-30 detik).", fg=AMBER, font=W.FONT_B)
        self.status.pack(side="left", padx=12)
        label(c.body, "Beban kerja: loop integer Python (1,5 juta iterasi per percobaan) dijalankan di proses "
              "terpisah supaya tampilan tidak mengganggu pengukuran.", wraplength=1000).pack(anchor="w", pady=(6, 0))
        f = two_cols(self, 2, 3)
        c1 = Card(f, "CPU single-thread")
        c1.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        self.t1 = make_tree(c1.body, [("n", "Percobaan", 90, "w"), ("v", "Juta iter/dtk", 120, "e")], height=5)
        self.t1.pack(fill="x")
        self.kv = KV(c1.body, [("am", "Rata2 aritmatika"), ("hm", "Rata2 harmonik"), ("gm", "Rata2 geometrik")],
                     label_w=17, wrap=150)
        label(c1.body, "Bab 2: untuk LAJU yang tepat adalah rata-rata harmonik; aritmatika cocok untuk WAKTU.",
              wraplength=300).pack(
            anchor="w", pady=(6, 0))
        c2 = Card(f, "Multi-proses & hukum Amdahl (Bab 2)")
        c2.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
        self.t2 = make_tree(c2.body, [("k", "Proses", 60, "e"), ("t", "Waktu", 80, "e"), ("s", "Speedup", 80, "e"),
                                      ("e", "Efisiensi", 80, "e"), ("a", "Amdahl (p est.)", 110, "e")], height=5)
        self.t2.pack(fill="x")
        self.chart = Chart(c2.body, height=110)
        self.chart.pack(fill="both", expand=True, pady=(4, 0))
        self.note = label(c2.body, "")
        self.note.pack(anchor="w")
        c3 = Card(self, "Bandwidth memori (copy 64 MB, Bab 6)")
        c3.pack(fill="x", padx=10, pady=(0, 6))
        self.mem = label(c3.body, "-", fg=TEXT, font=W.FONT_B)
        self.mem.pack(anchor="w")

    def start(self):
        self.core.bench.start()

    def live(self, L, H, S):
        B = self.core.bench.snapshot()
        txt, col = {"idle": ("Klik tombol untuk memulai (sekitar 15-30 detik).", AMBER),
                    "running": ("Berjalan: " + B["step"], CYAN), "done": ("Selesai.", GREEN),
                    "error": ("Error: " + str(B["error"]), RED)}[B["status"]]
        self.status.config(text=txt, fg=col)
        self.btn.state(["disabled"] if B["status"] == "running" else ["!disabled"])
        sg = B["single"]
        fill_tree(self.t1, [(f"#{i}", f"{v:,.2f}") for i, v in enumerate(sg, 1)])
        self.kv.set("am", f"{calc.arithmetic_mean(sg):,.2f}" if sg else None)
        self.kv.set("hm", f"{calc.harmonic_mean(sg):,.2f}" if sg else None, GREEN)
        self.kv.set("gm", f"{calc.geometric_mean(sg):,.2f}" if sg else None)
        mt = B["mt"]
        p = calc.parallel_fraction(mt[-1]["speedup"], mt[-1]["k"]) if mt else None
        fill_tree(self.t2, [(r["k"], f"{r['time']:.3f} s", f"{r['speedup']:.2f}x", f"{r['eff'] * 100:.0f}%",
                             f"{calc.amdahl(p, r['k']):.2f}x" if p is not None else "-") for r in mt])
        self.note.config(text=f"Estimasi fraksi paralel p = {p:.3f} (dibalik dari speedup terukur)" if p is not None else "")
        if len(mt) > 1:
            ks = [r["k"] for r in mt]
            ser = [{"pts": [(k, k) for k in ks], "color": MUT, "dash": (4, 3), "label": "Ideal"},
                   {"pts": [(r["k"], r["speedup"]) for r in mt], "color": GREEN, "label": "Terukur"}]
            if p is not None:
                ser.append({"pts": [(k, calc.amdahl(p, k)) for k in ks], "color": AMBER, "dash": (2, 3), "label": "Amdahl"})
            self.chart.set_xy(ser, 1, max(ks), ymax=max(ks), xticks=[(k, str(k)) for k in ks],
                              yfmt=lambda v: f"{v:.0f}x")
        mm = B["mem"]
        self.mem.config(text=(f"Rata-rata harmonik {calc.harmonic_mean(mm):.1f} GB/s   -   tertinggi {max(mm):.1f} GB/s"
                              if mm else "-"))


# ------------------------------------------------------------------ Kalkulator
class CalcTab(Tab):
    needs = ("caches",)

    def build(self):
        self.v = {k: tk.StringVar(value=val) for k, val in (
            ("t1", "1"), ("t2", "80"), ("cs", "32"), ("cl", "64"), ("cw", "8"), ("ca", "48"),
            ("seek", "9"), ("blk", "4"), ("rate", "150"), ("rpm", "7200"), ("means", "10, 20, 40"))}
        self.p, self.n, self.h = tk.DoubleVar(value=0.90), tk.DoubleVar(value=8), tk.DoubleVar(value=0.95)
        for var in self.v.values():
            var.trace_add("write", lambda *a: self.recalc())
        g = tk.Frame(self, bg=BG)
        g.pack(fill="both", expand=True, padx=10, pady=(10, 6))
        for c in range(6):
            g.columnconfigure(c, weight=1, uniform="g")
        # --- Amdahl
        a = Card(g, "Hukum Amdahl (Bab 2)")
        a.grid(row=0, column=0, columnspan=3, sticky="nsew", padx=(0, 4), pady=(0, 6))
        label(a.body, "p = fraksi yang bisa diparalelkan").pack(anchor="w")
        ttk.Scale(a.body, from_=0, to=1, variable=self.p, command=lambda v: self.recalc()).pack(fill="x")
        label(a.body, "n = jumlah prosesor").pack(anchor="w")
        ttk.Scale(a.body, from_=1, to=64, variable=self.n, command=lambda v: self.recalc()).pack(fill="x")
        self.a_out = label(a.body, "", fg=GREEN, font=W.FONT_B, wraplength=440)
        self.a_out.pack(anchor="w", pady=(4, 2))
        self.a_chart = Chart(a.body, height=120, yfmt=lambda v: f"{v:.0f}x")
        self.a_chart.pack(fill="x")
        # --- AMAT
        m = Card(g, "Waktu akses efektif (Bab 4/5)")
        m.grid(row=0, column=3, columnspan=3, sticky="nsew", padx=(4, 0), pady=(0, 6))
        label(m.body, "Hit ratio H").pack(anchor="w")
        ttk.Scale(m.body, from_=0, to=1, variable=self.h, command=lambda v: self.recalc()).pack(fill="x")
        r = tk.Frame(m.body, bg=PANEL)
        r.pack(fill="x", pady=2)
        for txt, key in (("T1 cache (ns)", "t1"), ("T2 RAM (ns)", "t2")):
            label(r, txt).pack(side="left")
            tk.Entry(r, textvariable=self.v[key], width=7, bg=PANEL2, fg=TEXT, insertbackground=TEXT,
                     relief="flat", font=W.FONT).pack(side="left", padx=(4, 14))
        self.m_out = label(m.body, "", fg=GREEN, font=W.FONT_B, wraplength=440)
        self.m_out.pack(anchor="w", pady=(2, 2))
        self.m_chart = Chart(m.body, height=120, yfmt=lambda v: f"{v:.0f} ns")
        self.m_chart.pack(fill="x")
        # --- Cache mapping
        c = Card(g, "Pemetaan cache (Bab 5)")
        c.grid(row=1, column=0, columnspan=2, sticky="nsew", padx=(0, 4))
        self.preset = ttk.Combobox(c.body, state="readonly", values=["- isi manual -"], width=30)
        self.preset.current(0)
        self.preset.pack(fill="x", pady=(0, 4))
        self.preset.bind("<<ComboboxSelected>>", lambda e: self.pick_cache())
        self.entry_row(c.body, (("Ukuran KB", "cs"), ("Line B", "cl")))
        self.entry_row(c.body, (("Ways", "cw"), ("Alamat bit", "ca")))
        self.c_out = label(c.body, "", fg=GREEN, font=W.FONT_B, wraplength=300)
        self.c_out.pack(anchor="w", pady=2)
        self.c_bar = StackBar(c.body, height=26)
        self.c_bar.pack(fill="x")
        # --- Disk
        d = Card(g, "Waktu akses disk HDD (Bab 7)")
        d.grid(row=1, column=2, columnspan=2, sticky="nsew", padx=4)
        r = tk.Frame(d.body, bg=PANEL)
        r.pack(fill="x", pady=(0, 4))
        label(r, "RPM").pack(side="left")
        cb = ttk.Combobox(r, textvariable=self.v["rpm"], values=["5400", "7200", "10000", "15000"], width=7)
        cb.pack(side="left", padx=(4, 0))
        self.entry_row(d.body, (("Seek ms", "seek"), ("Blok KB", "blk")))
        self.entry_row(d.body, (("MB/s", "rate"),))
        self.d_out = label(d.body, "", fg=GREEN, font=W.FONT_B, wraplength=330)
        self.d_out.pack(anchor="w", pady=2)
        self.d_bar = StackBar(d.body, height=26)
        self.d_bar.pack(fill="x")
        # --- Rata-rata
        e = Card(g, "Rata-rata kinerja (Bab 2)")
        e.grid(row=1, column=4, columnspan=2, sticky="nsew", padx=(4, 0))
        label(e.body, "Laju benchmark (pisah koma)\n* harmonik = benar untuk laju", wraplength=250).pack(anchor="w")
        tk.Entry(e.body, textvariable=self.v["means"], bg=PANEL2, fg=TEXT, insertbackground=TEXT, relief="flat",
                 font=W.FONT).pack(fill="x", pady=4)
        self.e_out = label(e.body, "", fg=TEXT, font=W.FONT_S, wraplength=250)
        self.e_out.pack(anchor="w")
        self.recalc()

    def entry_row(self, parent, items):
        r = tk.Frame(parent, bg=PANEL)
        r.pack(fill="x", pady=2)
        for txt, key in items:
            label(r, txt).pack(side="left")
            tk.Entry(r, textvariable=self.v[key], width=7, bg=PANEL2, fg=TEXT, insertbackground=TEXT,
                     relief="flat", font=W.FONT).pack(side="left", padx=(4, 12))

    def static(self, S):
        self.caches = S["caches"]
        self.preset.config(values=["- isi manual -"] + [f"{cache_label(c)}: {cache_desc(c)}" for c in self.caches])
        n = (S.get("cpu") or {}).get("logical")
        if n:
            self.n.set(min(64, n))
            self.recalc()

    def pick_cache(self):
        i = self.preset.current() - 1
        if 0 <= i < len(getattr(self, "caches", [])):
            c = self.caches[i]
            self.v["cs"].set(str(round(c["size"] / 1024)))
            if c.get("line"):
                self.v["cl"].set(str(c["line"]))
            if c.get("ways"):
                self.v["cw"].set(str(c["ways"]))

    def num(self, key, default=0.0):
        try:
            return float(self.v[key].get().replace(",", "."))
        except ValueError:
            return default

    def recalc(self):
        if not hasattr(self, "e_out"):
            return  # widget belum selesai dibangun
        p, n, h = round(self.p.get(), 2), max(1, round(self.n.get())), round(self.h.get(), 3)
        s = calc.amdahl(p, n)
        lim = calc.amdahl_limit(p)
        self.a_out.config(text=f"p={p:.2f} n={n}  Speedup={s:.2f}x  batas={'inf' if lim == float('inf') else f'{lim:.1f}x'}"
                          f"  efisiensi={s / n * 100:.0f}%")
        ks = list(range(1, 65))
        self.a_chart.set_xy([{"pts": [(k, k) for k in ks], "color": MUT, "dash": (4, 3)},
                             {"pts": [(k, calc.amdahl(p, k)) for k in ks], "color": CYAN},
                             {"pts": [(n, s)], "color": AMBER, "dot": (n, s)}], 1, 64, ymax=64,
                            xticks=[(1, "1"), (16, "16"), (32, "32"), (48, "48"), (64, "64")])
        t1, t2 = max(self.num("t1", 1), 0.01), max(self.num("t2", 80), 0.01)
        ts = calc.amat(h, t1, t2)
        self.m_out.config(text=f"H={h:.3f}  Ts = H*T1+(1-H)*(T1+T2) = {ts:.2f} ns  ({(t1 + t2) / ts:.1f}x vs tanpa cache)")
        hs = [i / 100 for i in range(101)]
        self.m_chart.set_xy([{"pts": [(x, calc.amat(x, t1, t2)) for x in hs], "color": VIOLET},
                             {"pts": [(h, ts)], "color": AMBER, "dot": (h, ts)}], 0, 1, ymax=t1 + t2,
                            xticks=[(0, "H=0"), (0.5, "0,5"), (1, "H=1")])
        b = calc.cache_bits(int(self.num("cs", 32) * 1024), int(self.num("cl", 64)), int(self.num("cw", 8)),
                            int(self.num("ca", 48)))
        if b:
            self.c_out.config(text=f"Sets={b['sets']:,}  Offset={b['offset']}  Index={b['index']}  Tag={b['tag']} bit")
            self.c_bar.set([(f"Tag {b['tag']}", b["tag"], VIOLET), (f"Index {b['index']}", b["index"], CYAN),
                            (f"Offset {b['offset']}", b["offset"], AMBER)], min_frac=0.16)
        else:
            self.c_out.config(text="Isi ukuran, line, dan ways dengan benar.")
            self.c_bar.set([])
        rpm = max(self.num("rpm", 7200), 1)
        r = calc.disk_times(rpm, self.num("seek", 9), self.num("blk", 4) * 1024, max(self.num("rate", 150), 1))
        self.d_out.config(text=f"tB = {r['tb']:.2f} ms  (tS {r['ts']:.2f} + tL {r['tl']:.2f} + tT {r['tt']:.3f})")
        self.d_bar.set([("tS", r["ts"], VIOLET), ("tL", r["tl"], CYAN), ("tT", r["tt"], AMBER)], min_frac=0.06)
        xs = []
        for tok in self.v["means"].get().replace(";", ",").replace(" ", ",").split(","):
            try:
                if float(tok) > 0:
                    xs.append(float(tok))
            except ValueError:
                pass
        self.e_out.config(text=(f"Aritmatika : {calc.arithmetic_mean(xs):.3f}\nHarmonik   : {calc.harmonic_mean(xs):.3f}"
                                f" *\nGeometrik  : {calc.geometric_mean(xs):.3f}") if xs else "-")


# ------------------------------------------------------------------ About
class AboutTab(Tab):
    def build(self):
        c = Card(self, "Hardware Monitor (CPU-Z clone) - UAS " + MATKUL)
        c.pack(fill="x", padx=10, pady=(10, 6))
        kv = KV(c.body, [("nama", "Dikembangkan oleh"), ("nim", "NIM"), ("kampus", "Institusi"),
                         ("mk", "Mata kuliah")], label_w=20, wrap=600)
        for key, val in (("nama", NAMA), ("nim", NIM), ("kampus", KAMPUS), ("mk", MATKUL)):
            kv.set(key, val, TEXT)
        c2 = Card(self, "Pemetaan ke materi kuliah")
        c2.pack(fill="x", padx=10, pady=(0, 6))
        t = make_tree(c2.body, [("b", "Bab", 50, "center"), ("m", "Materi", 420, "w"), ("t", "Tampil di tab", 300, "w")], height=9)
        t.pack(fill="x")
        for row in (("1", "Konsep dasar, arsitektur vs organisasi", "CPU (ISA, core/thread, instruksi)"),
                    ("2", "Kinerja: clock, benchmark, Amdahl, rata-rata", "CPU (clock live), Bench, Calc"),
                    ("3", "Fungsi & interkoneksi: bus, interrupt", "I/O (interrupt, PCI/PCIe), Mainboard"),
                    ("4", "Hierarki memori, lokalitas, waktu akses", "Memory (hierarki), Calc"),
                    ("5", "Memori cache: ukuran, pemetaan, tag/index/offset", "Caches, Calc"),
                    ("6", "Memori internal: DRAM/SRAM, modul", "Memory, SPD, Bench (bandwidth)"),
                    ("7", "Memori eksternal: HDD/SSD", "Storage, Calc (tB)"),
                    ("8", "Input/Output: interrupt, laju I/O", "I/O, Storage, Graphics"),
                    ("9", "Sistem operasi: proses, memori virtual", "OS (proses), Performance, Memory (swap, page fault)")):
            t.insert("", "end", values=row)
        c3 = Card(self, "Diagnostik & keterbatasan")
        c3.pack(fill="both", expand=True, padx=10, pady=(0, 6))
        self.diag = label(c3.body, "", wraplength=1000, fg=TEXT)
        self.diag.pack(anchor="w")
        label(c3.body, "Suhu/voltase/daya CPU butuh LibreHardwareMonitor (admin) berjalan; tanpa itu dipakai zona ACPI "
              "(perkiraan) atau N/A.  Multiplier hanya estimasi (clock / 100 MHz).  Chipset tidak tersedia tanpa driver "
              "kernel.  GPU live hanya NVIDIA.  Skor benchmark memakai loop Python, bukan setara skor CPU-Z.  "
              "Suhu inti, Vcore, dan bus speed asli (ala HWMonitor) butuh LibreHardwareMonitor: lihat tab Sensors.",
              wraplength=1000).pack(anchor="w", pady=(6, 0))
        label(c3.body, "Cek real-time & sumber data tanpa jendela:  HardwareMonitor.exe --selftest --bench  "
              "(hasil ditulis ke selftest_report.txt).", wraplength=1000, fg=CYAN).pack(anchor="w", pady=(6, 0))

    def live(self, L, H, S):
        errs = list(S.get("errors") or []) + list(L.get("errors") or [])
        loaded = [k for k in ("os", "cpu", "caches", "board", "modules", "gpu", "disks", "devices") if k in S]
        self.diag.config(text=f"Data statis termuat: {len(loaded)}/8" + ("   (selesai)" if S.get("done") else "   (memuat...)")
                         + ("\nGalat sensor/modul: " + "; ".join(errs[:4]) if errs else "\nTidak ada galat."))


# ------------------------------------------------------------------ aplikasi utama
TAB_DEFS = [("CPU", CPUTab), ("Caches", CacheTab), ("Mainboard", BoardTab), ("Memory", MemoryTab), ("SPD", SPDTab),
            ("Graphics", GPUTab), ("Storage", StorageTab), ("I/O", IOTab), ("OS", OSTab), ("Sensors", SensorsTab),
            ("Performance", PerfTab), ("Bench", BenchTab), ("Calc", CalcTab), ("About", AboutTab)]


class HardwareMonitorApp:
    def __init__(self, root, core):
        self.root, self.core = root, core
        root.title(f"Hardware Monitor - {NAMA} ({NIM})")
        root.geometry("1120x760")
        root.minsize(1040, 680)
        root.configure(bg=BG)
        root.report_callback_exception = self.on_error
        W.setup_styles(root)
        self.nb = ttk.Notebook(root)
        self.nb.pack(fill="both", expand=True, padx=8, pady=(8, 0))
        self.tabs = []
        for title, cls in TAB_DEFS:
            t = cls(self)
            self.nb.add(t, text=f" {title} ")
            self.tabs.append(t)
        foot = tk.Frame(root, bg=BG)
        foot.pack(fill="x", padx=10, pady=4)
        self.status = tk.Label(foot, text="memuat...", bg=BG, fg=MUT, font=W.FONT_S)
        self.status.pack(side="left")
        tk.Label(foot, text=f"{NAMA} | NIM {NIM} | {MATKUL}", bg=BG, fg="#6D558F",
                 font=(W.FAMILY, 9, "italic")).pack(side="right")
        self.nb.bind("<<NotebookTabChanged>>", lambda e: self.refresh(force=True))
        self.errors, self._last_t = [], None
        core.start()
        self.root.after(300, self.loop)

    def on_error(self, exc, val, tb):  # exe tanpa konsol -> tampilkan galat callback di status bar
        self.errors.append("".join(traceback.format_exception(exc, val, tb)))
        self.status.config(text=f"galat UI: {val!r}", fg=RED)

    def refresh(self, force=False):
        L, H = self.core.snapshot()
        S = self.core.store
        for t in self.tabs:  # tab yang datanya sudah siap -> isi bagian statisnya sekali
            if not t.static_done and all(k in S for k in t.needs):
                t.static_done = True
                try:
                    t.static(S)
                except Exception as e:
                    self.on_error(type(e), e, e.__traceback__)
        cur = self.tabs[self.nb.index("current")]
        if isinstance(cur, (GPUTab, SensorsTab)) or (isinstance(cur, PerfTab) and cur.sel == "GPU"):
            self.core.sampler.want_gpu.set()   # nvidia-smi hanya dipanggil bila datanya sedang ditampilkan
        else:
            self.core.sampler.want_gpu.clear()
        ts = L.get("t")                    # cap waktu sampel dari sampler
        age = (time.time() - ts) if ts else None
        if force or cur.always or ts is None or ts != self._last_t:   # gambar ulang hanya bila ada sampel BARU
            self._last_t = ts
            try:
                cur.live(L, H, S)
            except Exception as e:
                self.on_error(type(e), e, e.__traceback__)
        if not self.errors:
            if age is None:
                self.status.config(text="LIVE  menunggu sampel pertama...", fg=AMBER)
            elif age > 3:
                self.status.config(text=f"sampler tertunda {age:.0f} dtk - data bisa usang", fg=AMBER)
            else:
                self.status.config(text=f"LIVE  {time.strftime('%H:%M:%S')}  |  sampel {age:.1f} dtk lalu  |  "
                                        f"data statis: {'lengkap' if S.get('done') else 'memuat...'}", fg=GREEN)

    def loop(self):
        self.refresh()
        self.root.after(250, self.loop)   # cek tiap 250 ms; layar diperbarui begitu sampel baru tiba
