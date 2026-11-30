"""Khusus Windows (ctypes, tanpa library tambahan).

1. cache_info()   -> ukuran/ways/line cache L1/L2/L3 dari API GetLogicalProcessorInformation.
2. PerfCounters   -> clock CPU real-time per core lewat PDH ("% Processor Performance"),
                     cara yang sama dengan Task Manager. Nama counter pakai versi Inggris
                     (PdhAddEnglishCounterW) jadi aman di Windows berbahasa Indonesia.
"""
import ctypes


# ---------------------------------------------------------------- cache
class _CacheDesc(ctypes.Structure):
    _fields_ = [("Level", ctypes.c_ubyte), ("Associativity", ctypes.c_ubyte),
                ("LineSize", ctypes.c_ushort), ("Size", ctypes.c_uint32),
                ("Type", ctypes.c_uint32)]


class _Union(ctypes.Union):
    _fields_ = [("Cache", _CacheDesc), ("Reserved", ctypes.c_ulonglong * 2)]


class _SLPI(ctypes.Structure):
    _fields_ = [("ProcessorMask", ctypes.c_size_t), ("Relationship", ctypes.c_uint32),
                ("u", _Union)]


_CACHE_TYPE = {0: "Unified", 1: "Instruction", 2: "Data", 3: "Trace"}


def cache_info():
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    length = ctypes.c_ulong(0)
    k32.GetLogicalProcessorInformation(None, ctypes.byref(length))  # tanya ukuran buffer
    if not length.value:
        return []
    n = length.value // ctypes.sizeof(_SLPI)
    buf = (_SLPI * n)()
    if not k32.GetLogicalProcessorInformation(buf, ctypes.byref(length)):
        return []
    groups = {}
    for e in buf:
        if e.Relationship == 2:  # RelationCache
            c = e.u.Cache
            key = (c.Level, _CACHE_TYPE.get(c.Type, "?"), c.Size, c.Associativity, c.LineSize)
            groups[key] = groups.get(key, 0) + 1
    out = []
    for (level, typ, size, assoc, line), inst in groups.items():
        out.append({"level": level, "type": typ, "size": size,
                    "ways": assoc if 0 < assoc < 255 else None,
                    "fully": assoc == 255, "line": line or None, "instances": inst})
    return out


# ---------------------------------------------------------------- PDH
class _PdhValue(ctypes.Structure):
    _fields_ = [("CStatus", ctypes.c_ulong), ("value", ctypes.c_double)]


PDH_FMT_DOUBLE = 0x200


class PerfCounters:
    def __init__(self, logical):
        p = ctypes.WinDLL("pdh")
        vp = ctypes.c_void_p
        p.PdhOpenQueryW.argtypes = [ctypes.c_wchar_p, ctypes.c_size_t, ctypes.POINTER(vp)]
        p.PdhAddEnglishCounterW.argtypes = [vp, ctypes.c_wchar_p, ctypes.c_size_t, ctypes.POINTER(vp)]
        p.PdhCollectQueryData.argtypes = [vp]
        p.PdhGetFormattedCounterValue.argtypes = [vp, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong),
                                                  ctypes.POINTER(_PdhValue)]
        for f in (p.PdhOpenQueryW, p.PdhAddEnglishCounterW, p.PdhCollectQueryData,
                  p.PdhGetFormattedCounterValue):
            f.restype = ctypes.c_ulong
        self.p = p
        self.q = vp()
        if p.PdhOpenQueryW(None, 0, ctypes.byref(self.q)) != 0:
            raise OSError("PdhOpenQuery gagal")
        self.counters = {}
        for i in range(logical):
            self._add(f"perf{i}", rf"\Processor Information(0,{i})\% Processor Performance")
            self._add(f"freq{i}", rf"\Processor Information(0,{i})\Processor Frequency")
        # cadangan: counter total (dipakai bila instans per-core tidak ada)
        self._add("perf_total", r"\Processor Information(_Total)\% Processor Performance")
        self._add("freq_total", r"\Processor Information(_Total)\Processor Frequency")
        self._add("pagefaults", r"\Memory\Page Faults/sec")
        # counter yang dipakai Task Manager (tab Performance)
        for name, path in (("handles", r"\Process(_Total)\Handle Count"),
                           ("committed", r"\Memory\Committed Bytes"), ("commit_limit", r"\Memory\Commit Limit"),
                           ("cache", r"\Memory\Cache Bytes"), ("pool_paged", r"\Memory\Pool Paged Bytes"),
                           ("pool_nonpaged", r"\Memory\Pool Nonpaged Bytes"),
                           ("disk_idle", r"\PhysicalDisk(_Total)\% Idle Time"),
                           ("disk_resp", r"\PhysicalDisk(_Total)\Avg. Disk sec/Transfer")):
            self._add(name, path)
        p.PdhCollectQueryData(self.q)

    def _add(self, name, path):
        h = ctypes.c_void_p()
        if self.p.PdhAddEnglishCounterW(self.q, path, 0, ctypes.byref(h)) == 0:
            self.counters[name] = h

    def collect(self):
        self.p.PdhCollectQueryData(self.q)
        out = {}
        for name, h in self.counters.items():
            v = _PdhValue()
            if self.p.PdhGetFormattedCounterValue(h, PDH_FMT_DOUBLE, None, ctypes.byref(v)) == 0 \
                    and v.CStatus == 0:
                out[name] = v.value
        return out


# ---------------------------------------------------------------- counter wildcard (banyak instans)
PDH_MORE_DATA = 0x800007D2


class _PdhItem(ctypes.Structure):
    """PDH_FMT_COUNTERVALUE_ITEM_W: nama instans + nilai (24 byte di x64)."""
    _fields_ = [("name", ctypes.c_wchar_p), ("CStatus", ctypes.c_ulong), ("value", ctypes.c_double)]


def parse_items(buf, count):
    """Buffer hasil PdhGetFormattedCounterArrayW -> {nama_instans: nilai}."""
    items = (_PdhItem * count).from_buffer(buf)
    return {it.name: it.value for it in items if it.name and it.CStatus in (0, 1)}


class PerfArrays:
    """Counter dengan wildcard, mis. \\Energy Meter(*)\\Power dan \\Thermal Zone Information(*)\\Temperature.
    Query sendiri (terpisah dari PerfCounters) supaya aman dipakai di thread lain."""

    def __init__(self, paths):
        p = ctypes.WinDLL("pdh")
        vp = ctypes.c_void_p
        p.PdhOpenQueryW.argtypes = [ctypes.c_wchar_p, ctypes.c_size_t, ctypes.POINTER(vp)]
        p.PdhAddEnglishCounterW.argtypes = [vp, ctypes.c_wchar_p, ctypes.c_size_t, ctypes.POINTER(vp)]
        p.PdhCollectQueryData.argtypes = [vp]
        p.PdhGetFormattedCounterArrayW.argtypes = [vp, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong),
                                                   ctypes.POINTER(ctypes.c_ulong), ctypes.c_void_p]
        for f in (p.PdhOpenQueryW, p.PdhAddEnglishCounterW, p.PdhCollectQueryData, p.PdhGetFormattedCounterArrayW):
            f.restype = ctypes.c_ulong
        self.p, self.q, self.counters = p, vp(), {}
        if p.PdhOpenQueryW(None, 0, ctypes.byref(self.q)) != 0:
            raise OSError("PdhOpenQuery gagal")
        for name, path in paths.items():
            h = vp()
            if p.PdhAddEnglishCounterW(self.q, path, 0, ctypes.byref(h)) == 0:
                self.counters[name] = h
        p.PdhCollectQueryData(self.q)

    def collect(self):
        self.p.PdhCollectQueryData(self.q)
        out = {}
        for name, h in self.counters.items():
            size, count = ctypes.c_ulong(0), ctypes.c_ulong(0)
            r = self.p.PdhGetFormattedCounterArrayW(h, PDH_FMT_DOUBLE, ctypes.byref(size), ctypes.byref(count), None)
            if r != PDH_MORE_DATA or not size.value:
                out[name] = {}
                continue
            buf = ctypes.create_string_buffer(size.value)
            r = self.p.PdhGetFormattedCounterArrayW(h, PDH_FMT_DOUBLE, ctypes.byref(size), ctypes.byref(count), buf)
            out[name] = parse_items(buf, count.value) if r == 0 else {}
        return out
