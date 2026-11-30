"""Rumus-rumus dari materi kuliah (Bab 2, 4, 5, 7)."""
import math


# ---- Bab 2: kinerja ----
def amdahl(p, n):
    """Speedup = 1 / ((1-p) + p/n)."""
    return 1.0 / ((1.0 - p) + p / n)


def amdahl_limit(p):
    return math.inf if p >= 1 else 1.0 / (1.0 - p)


def parallel_fraction(speedup, n):
    """Balik rumus Amdahl: estimasi p dari speedup terukur pada n prosesor."""
    if n <= 1 or speedup <= 0:
        return None
    return max(0.0, min(1.0, (1 - 1 / speedup) / (1 - 1 / n)))


def arithmetic_mean(xs):
    return sum(xs) / len(xs)


def harmonic_mean(xs):
    return len(xs) / sum(1 / x for x in xs)


def geometric_mean(xs):
    return math.exp(sum(math.log(x) for x in xs) / len(xs))


# ---- Bab 4/5: memori & cache ----
def amat(hit, t1, t2):
    """Waktu akses efektif 2 tingkat: Ts = H*T1 + (1-H)*(T1+T2)."""
    return hit * t1 + (1 - hit) * (t1 + t2)


def cache_bits(size, line, ways, addr_bits=48):
    """Pembagian alamat: [ tag | index | offset ]."""
    if not size or not line or not ways:
        return None
    sets = max(1, size // (line * ways))
    offset = int(math.log2(line))
    index = math.ceil(math.log2(sets)) if sets > 1 else 0
    return {"sets": sets, "offset": offset, "index": index, "tag": addr_bits - index - offset}


# ---- Bab 7: disk ----
def disk_times(rpm, seek_ms, block_bytes, rate_mb_s):
    """tB = tS + tL + tT (seek + rotational latency + transfer)."""
    tl = 0.5 * 60000.0 / rpm
    tt = block_bytes / (rate_mb_s * 1e6) * 1000.0
    return {"ts": seek_ms, "tl": tl, "tt": tt, "tb": seek_ms + tl + tt}
