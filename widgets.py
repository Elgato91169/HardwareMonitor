"""Komponen UI Tkinter yang dipakai ui.py: tema, kartu, tabel key-value, meter, grafik, tabel."""
import math
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

# ---- warna (tema ungu asli proyek) ----
BG, PANEL, PANEL2, LINE = "#150B1E", "#241536", "#2F1C47", "#3A2557"
TEXT, MUT, HEAD, ACC = "#EAD8FD", "#9D86BD", "#C099FF", "#8A4FFF"
GREEN, YEL, RED, CYAN, AMBER, VIOLET = "#4ADE80", "#FACC15", "#F87171", "#38BDF8", "#FBBF24", "#A78BFA"
CANVAS_BG = "#1A0F28"

FAMILY = "Consolas"
FONT = FONT_B = FONT_S = FONT_BIG = None


def init_fonts(root):
    """Pilih font monospace yang ada di sistem (Consolas di Windows)."""
    global FAMILY, FONT, FONT_B, FONT_S, FONT_BIG
    fams = set(tkfont.families(root))
    for f in ("Consolas", "DejaVu Sans Mono", "Menlo", "Courier New"):
        if f in fams:
            FAMILY = f
            break
    FONT, FONT_B = (FAMILY, 10), (FAMILY, 10, "bold")
    FONT_S, FONT_BIG = (FAMILY, 9), (FAMILY, 18, "bold")


def rate_axis(v):
    """Label sumbu laju (desimal, bukan biner) supaya angka 'bulat' tetap terbaca wajar."""
    if v >= 1e6:
        return f"{v / 1e6:.1f} MB/s"
    if v >= 1e3:
        return f"{v / 1e3:.0f} KB/s"
    return f"{v:.0f} B/s"


def setup_styles(root):
    init_fonts(root)
    st = ttk.Style()
    st.theme_use("clam")
    st.configure(".", background=BG, foreground=TEXT, font=FONT)
    st.configure("TNotebook", background=BG, borderwidth=0, tabmargins=[0, 4, 0, 0])
    st.configure("TNotebook.Tab", background=PANEL, foreground=TEXT, font=(FAMILY, 9, "bold"), padding=[7, 5])
    st.map("TNotebook.Tab", background=[("selected", ACC)], foreground=[("selected", "#FFFFFF")])
    st.configure("TFrame", background=BG)
    st.configure("Treeview", background=PANEL2, fieldbackground=PANEL2, foreground=TEXT, rowheight=22,
                 borderwidth=0, font=FONT_S)
    st.configure("Treeview.Heading", background=PANEL, foreground=HEAD, font=(FAMILY, 9, "bold"),
                 relief="flat", borderwidth=0)
    st.map("Treeview", background=[("selected", ACC)], foreground=[("selected", "#FFFFFF")])
    st.map("Treeview.Heading", background=[("active", PANEL)])
    st.configure("TButton", background=ACC, foreground="#FFFFFF", font=FONT_B, padding=[14, 6], borderwidth=0)
    st.map("TButton", background=[("active", "#A070FF"), ("disabled", "#4A3A63")],
           foreground=[("disabled", "#9D86BD")])
    st.configure("TCombobox", fieldbackground=PANEL2, background=PANEL2, foreground=TEXT, arrowcolor=TEXT,
                 selectbackground=PANEL2, selectforeground=TEXT)
    st.map("TCombobox", fieldbackground=[("readonly", PANEL2)], foreground=[("readonly", TEXT)],
           selectbackground=[("readonly", PANEL2)], selectforeground=[("readonly", TEXT)])
    st.configure("TSpinbox", fieldbackground=PANEL2, background=PANEL2, foreground=TEXT, arrowcolor=TEXT)
    st.configure("Horizontal.TScale", background=PANEL, troughcolor=PANEL2)
    root.option_add("*TCombobox*Listbox.background", PANEL2)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", ACC)


# ---------------------------------------------------------------- kartu & key-value
class Card(tk.Frame):
    def __init__(self, master, title, **kw):
        super().__init__(master, bg=PANEL, highlightbackground=LINE, highlightthickness=1, **kw)
        tk.Label(self, text=title.upper(), bg=PANEL, fg=HEAD, font=FONT_B).pack(anchor="w", padx=12, pady=(8, 4))
        self.body = tk.Frame(self, bg=PANEL)
        self.body.pack(fill="both", expand=True, padx=12, pady=(0, 10))


class KV:
    """Daftar baris 'label : nilai' yang nilainya bisa diperbarui dengan set(kunci, teks)."""

    def __init__(self, parent, rows, label_w=19, wrap=360):
        self.frame = tk.Frame(parent, bg=PANEL)
        self.frame.pack(fill="x", anchor="n")
        self.vars = {}
        for i, (key, label) in enumerate(rows):
            tk.Label(self.frame, text=label, bg=PANEL, fg=MUT, font=FONT, anchor="w",
                     width=label_w).grid(row=i, column=0, sticky="nw", pady=1)
            v = tk.Label(self.frame, text="…", bg=PANEL, fg=MUT, font=FONT, anchor="w",
                         justify="left", wraplength=wrap)
            v.grid(row=i, column=1, sticky="nw", pady=1)
            self.vars[key] = v
        self.frame.columnconfigure(1, weight=1)

    def set(self, key, val, color=None):
        v = self.vars[key]
        txt = "N/A" if val is None or val == "" else str(val)
        if v.cget("text") != txt:
            v.config(text=txt)
        v.config(fg=color or (MUT if txt == "N/A" else TEXT))


# ---------------------------------------------------------------- meter / stacked bar
class Meter(tk.Canvas):
    def __init__(self, master, height=10, color=None, **kw):
        super().__init__(master, height=height, bg=CANVAS_BG, highlightthickness=0, **kw)
        self.pct, self.color = 0.0, color
        self.bind("<Configure>", lambda e: self.redraw())

    def set(self, pct):
        pct = max(0.0, min(100.0, float(pct or 0)))
        if abs(pct - self.pct) > 0.05:
            self.pct = pct
            self.redraw()

    def redraw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        col = self.color or (GREEN if self.pct < 50 else YEL if self.pct < 80 else RED)
        if self.pct > 0:
            self.create_rectangle(0, 0, w * self.pct / 100, h, fill=col, width=0)


class StackBar(tk.Canvas):
    """Batang bersegmen, mis. [Tag | Index | Offset] atau [tS | tL | tT]."""

    def __init__(self, master, height=28, **kw):
        super().__init__(master, height=height, bg=CANVAS_BG, highlightthickness=0, **kw)
        self.segs, self.min_frac = [], 0.0
        self.bind("<Configure>", lambda e: self.redraw())

    def set(self, segs, min_frac=0.0):
        self.segs, self.min_frac = segs, min_frac
        self.redraw()

    def redraw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if not self.segs or w < 20:
            return
        tot = sum(max(v, 0) for _, v, _ in self.segs) or 1
        vals = [max(v, tot * self.min_frac) for _, v, _ in self.segs]
        s = sum(vals)
        x = 0.0
        for (label, _, color), v in zip(self.segs, vals):
            ww = w * v / s
            self.create_rectangle(x, 0, x + ww, h, fill=color, width=0)
            txt = label if ww >= len(label) * 7 + 8 else label.split()[-1]   # sempit -> angka saja
            self.create_text(x + ww / 2, h / 2, text=txt, fill=BG, font=FONT_S)
            x += ww


# ---------------------------------------------------------------- grafik
def _nice(v):
    if v <= 0:
        return 1.0
    e = 10 ** math.floor(math.log10(v))
    f = v / e
    return (1 if f <= 1 else 2 if f <= 2 else 5 if f <= 5 else 10) * e


class Chart(tk.Canvas):
    """Grafik garis: set_time() untuk deret waktu 60 detik, set_xy() untuk kurva x-y."""
    N = 60

    def __init__(self, master, height=110, yfmt=None, **kw):
        super().__init__(master, height=height, bg=CANVAS_BG, highlightthickness=0, **kw)
        self.yfmt = yfmt or (lambda v: f"{v:.0f}%")
        self.series, self.opt = [], {}
        self.bind("<Configure>", lambda e: self.redraw())

    def set_time(self, series, ymax=None, yfmt=None, ymax_min=None):
        """series: [(data, warna, label)]"""
        if yfmt:
            self.yfmt = yfmt
        self.series = [{"pts": [(self.N - len(d) + i, v) for i, v in enumerate(d)], "color": c,
                        "label": lb, "fill": True} for d, c, lb in series]
        self.opt = {"xmin": 0, "xmax": self.N - 1, "ymax": ymax, "ymax_min": ymax_min,
                    "xticks": [(0, "-60 dtk"), (self.N - 1, "sekarang")]}
        self.redraw()

    def set_xy(self, series, xmin, xmax, ymax=None, xticks=(), yfmt=None):
        """series: [{'pts': [(x, y)], 'color', 'label', 'dash', 'dot'}]"""
        if yfmt:
            self.yfmt = yfmt
        self.series = series
        self.opt = {"xmin": xmin, "xmax": xmax, "ymax": ymax, "xticks": list(xticks)}
        self.redraw()

    def redraw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 90 or h < 50 or not self.series:
            return
        pr, pt, pb = 10, 10, 20
        o = self.opt
        xmin, xmax, ymax = o["xmin"], o["xmax"], o["ymax"]
        if ymax is None:
            vals = [p[1] for s in self.series for p in s["pts"] if p[1] is not None]
            ymax = max(_nice(max(vals + [0]) * 1.1), o.get("ymax_min") or 0)
        rows = 4 if h >= 100 else 2   # grafik pendek -> garis lebih sedikit supaya label tidak bertumpuk
        labels = [self.yfmt(ymax * (1 - i / rows)) for i in range(rows + 1)]
        pl = max(44, 7 * max(len(t) for t in labels) + 16)   # margin kiri mengikuti label terpanjang

        def X(x):
            return pl + (w - pl - pr) * (x - xmin) / ((xmax - xmin) or 1)

        def Y(y):
            return pt + (h - pt - pb) * (1 - min(max(y, 0), ymax) / ymax)
        for i in range(rows + 1):
            y = pt + (h - pt - pb) * i / rows
            self.create_line(pl, y, w - pr, y, fill=LINE)
            self.create_text(pl - 6, y, text=labels[i], fill=MUT, font=FONT_S, anchor="e")
        for x, t in o.get("xticks", ()):
            self.create_text(min(max(X(x), pl + 14), w - pr - 14), h - 8, text=t, fill=MUT, font=FONT_S)
        for s in self.series:
            pts = [(X(x), Y(y)) for x, y in s["pts"] if y is not None]
            if len(pts) >= 2:
                flat = [c for p in pts for c in p]
                if s.get("fill"):
                    self.create_polygon(*flat, pts[-1][0], h - pb, pts[0][0], h - pb,
                                        fill=s["color"], stipple="gray25", outline="")
                self.create_line(*flat, fill=s["color"], width=2, dash=s.get("dash"))
            if s.get("dot"):
                dx, dy = X(s["dot"][0]), Y(s["dot"][1])
                self.create_oval(dx - 4, dy - 4, dx + 4, dy + 4, fill=s["color"], outline="")
        lx = pl + 8
        for s in self.series:  # legenda
            if s.get("label"):
                self.create_rectangle(lx, pt + 4, lx + 9, pt + 13, fill=s["color"], width=0)
                self.create_text(lx + 13, pt + 9, text=s["label"], fill=TEXT, font=FONT_S, anchor="w")
                lx += 24 + 7 * len(s["label"])


# ---------------------------------------------------------------- tabel
def make_tree(parent, cols, height=6):
    """cols: [(id, judul, lebar, anchor)]"""
    tv = ttk.Treeview(parent, columns=[c[0] for c in cols], show="headings", height=height,
                      selectmode="browse")
    for cid, head, width, anc in cols:
        tv.heading(cid, text=head)
        tv.column(cid, width=width, anchor=anc, stretch=True)
    return tv


def fill_tree(tv, rows):
    """Isi ulang tabel tanpa berkedip (memakai baris yang ada bila jumlahnya sama)."""
    kids = tv.get_children()
    if len(kids) != len(rows):
        if kids:
            tv.delete(*kids)
        kids = [tv.insert("", "end") for _ in rows]
    for iid, vals in zip(kids, rows):
        tv.item(iid, values=vals)


class Spark(tk.Canvas):
    """Grafik mini tanpa sumbu (sidebar gaya Task Manager)."""

    def __init__(self, master, height=36, color=GREEN, **kw):
        super().__init__(master, height=height, bg=CANVAS_BG, highlightthickness=0, **kw)
        self.data, self.color, self.ymax = [], color, None
        self.bind("<Configure>", lambda e: self.redraw())

    def set(self, data, ymax=None, color=None):
        self.data, self.ymax = list(data)[-60:], ymax
        if color:
            self.color = color
        self.redraw()

    def redraw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if len(self.data) < 2 or w < 20:
            return
        top = self.ymax or _nice(max(self.data + [0]) * 1.1)
        n = 60
        pts = []
        for i, v in enumerate(self.data):
            x = w * (n - len(self.data) + i) / (n - 1)
            y = h - 2 - (h - 4) * min(max(v or 0, 0), top) / top
            pts += [x, y]
        self.create_polygon(*pts, pts[-2], h, pts[0], h, fill=self.color, stipple="gray25", outline="")
        self.create_line(*pts, fill=self.color, width=2)
