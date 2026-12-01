# Hardware Monitor (CPU-Z clone) - UAS Sistem Komputer

Dikembangkan oleh **Syaroful Haidar Sudaryono** - NIM **225443051** - Politeknik Manufaktur Bandung.

Aplikasi desktop (Tkinter) yang menampilkan spesifikasi dan kinerja komputer secara **real-time**
(diperbarui tiap 1 detik), dengan 14 tab yang dipetakan ke materi Bab 1-9.
Acuan tampilan: **CPU-Z** (spesifikasi), **HWMonitor** (tab Sensors), **Task Manager** (tab Performance).

## Menjalankan
```bash
pip install -r requirements.txt
python main.py
```

## Membuat .exe (Windows)
Klik dua kali **`build.bat`** (atau: `python -m PyInstaller --noconfirm --clean HardwareMonitor.spec`).
Hasil: `dist\HardwareMonitor.exe`. Tidak perlu hak administrator.

## Tab
| Tab | Isi | Bab |
|---|---|---|
| CPU | nama, ISA, instruksi, core/thread, **clock live per core**, beban, grafik 60 dtk, cache | 1, 2 |
| Caches | ukuran/ways/line/sets L1-L3 + bit Tag/Index/Offset (lebar alamat bisa diubah) | 5 |
| Mainboard | mainboard, BIOS, model sistem | 1, 3 |
| Memory | tipe DDR, frekuensi DRAM, pemakaian live, swap, page fault, **hierarki memori** | 4, 6, 9 |
| SPD | modul RAM per slot (pabrikan, part number, speed, voltase) | 6 |
| Graphics | adapter + metrik live NVIDIA | 8 |
| Storage | drive (SSD/HDD), partisi, **laju baca/tulis live** | 7, 8 |
| I/O | **interrupt & context switch per detik**, jaringan live, perangkat PCI/USB | 3, 8, 9 |
| OS | versi, uptime, proses/thread, proses teratas | 9 |
| Sensors | **gaya HWMonitor**: pohon Hardware > Grup > Sensor dengan Value/Min/Max (suhu, voltase, daya, clock, beban, kipas, baterai, SSD) | 1, 2, 8 |
| Performance | **gaya Task Manager**: sidebar CPU/Memory/Disk/Network/GPU, grafik 60 dtk, statistik (handles, committed, active time, ...) | 2, 4, 6, 7, 9 |
| Bench | benchmark + rata-rata aritmatika/harmonik/geometrik, scaling multi-proses + Amdahl, bandwidth memori | 2, 6 |
| Calc | kalkulator interaktif: Amdahl, waktu akses efektif, pemetaan cache, waktu akses disk, rata-rata | 2, 4, 5, 7 |
| About | identitas, pemetaan Bab-tab, diagnostik | - |

## Cara membuktikan "real-time"
- Sampler dibagi: **loop cepat** (CPU/clock/RAM/disk/jaringan/interrupt, target 1 sampel/detik) dan **thread lambat**
  (daftar proses, partisi). `nvidia-smi` hanya dipanggil saat tab Graphics terbuka (hemat baterai laptop).
- Status bar menampilkan **umur sampel** ("sampel 0.4 dtk lalu"); layar digambar ulang tiap ada sampel baru.
- Diagnostik tanpa jendela (hasil ke `selftest_report.txt`):
  ```
  python main.py --selftest --bench
  HardwareMonitor.exe --selftest --bench
  ```
  Laporan memuat jarak antar sampel baru, waktu per blok (ms), nilai metrik per detik, **sumber clock (PDH atau psutil)**,
  dan vonis real-time (butuh jarak rata-rata < 1,3 dtk dan maksimum < 2,5 dtk).

## Struktur kode
```
main.py     entry point (+ mode --selftest)
core.py     CoreMonitor: menggabungkan mesin data (thread latar)
static.py   info sekali baca (CPU, cache, board, SPD, GPU, disk, perangkat)
live.py     sampler real-time tiap 1 dtk + riwayat 60 dtk
winapi.py   khusus Windows: cache (GetLogicalProcessorInformation), clock live (PDH)
bench.py    benchmark mini (single/multi-proses, bandwidth memori)
calc.py     rumus kuliah (Amdahl, AMAT, bit cache, waktu disk, rata-rata)
sensors.py  pengolah sensor bawaan + parser LibreHardwareMonitor
lhm.py      integrasi opsional LibreHardwareMonitor
ui.py       14 tab + aplikasi utama
widgets.py  komponen UI (kartu, meter, grafik, tabel)
util.py     helper lintas-OS (PowerShell, konversi format)
```

## Sumber data
- **Windows**: PowerShell `Get-CimInstance` (tanpa modul WMI/pywin32), `ctypes` (cache, clock via PDH).
- **Linux**: `/sys`, `dmidecode` (SPD butuh sudo), `lsblk`, `lspci`, `lsusb`. **macOS**: `sysctl`, `system_profiler`.

## Keterbatasan
- **Clock live di Windows** memakai counter PDH (`% Processor Performance`), cara yang sama dengan Task Manager.
  Bila gagal, dipakai `psutil` (nominal OS, bisa tidak berubah) dan baris "Sumber clock" berwarna amber.
- **Suhu/voltase/daya CPU** butuh LibreHardwareMonitor (jalan sebagai Administrator). Tanpa itu dipakai zona termal
  ACPI (perkiraan, diberi label) atau `N/A`.
- **Multiplier** hanya estimasi (clock / 100 MHz). **Chipset** tidak tersedia tanpa driver kernel.
- **GPU live** hanya NVIDIA (`nvidia-smi`). **Skor benchmark** memakai loop Python, bukan setara skor CPU-Z.
- Kode khusus Windows (PowerShell, PDH) diuji dengan data tiruan di Linux; jalankan `--selftest` di PC Windows
  untuk memastikan semua sumber data terbaca.

## Sensor ala HWMonitor: apa yang bisa dan tidak bisa
**Tanpa driver dan tanpa admin** (selalu jalan): clock aktual per core (PDH), daya paket CPU (counter Windows *Energy Meter*),
zona termal ACPI, baterai (tegangan, laju daya, keausan), suhu dan keausan SSD, GPU NVIDIA (`nvidia-smi`),
beban/RAM/disk/jaringan (psutil).

**Butuh driver** (suhu inti CPU, Vcore, bus speed, kipas): hanya bisa lewat **LibreHardwareMonitor** (driver PawnIO, harus Administrator).
Cara menyalakannya, sekali saja:
1. Buka tab **Sensors**, klik **Pasang via winget** (atau unduh dari halaman rilisnya lalu ekstrak ke `tools\LibreHardwareMonitor\`).
2. Klik **Buka LibreHardwareMonitor (admin)** dan setujui jendela UAC.
3. Bila data belum muncul, di LibreHardwareMonitor pilih *Options > Remote Web Server > Run* (port 8085).
Aplikasi membaca `http://127.0.0.1:8085/data.json` (hanya komputer ini). Lisensi LibreHardwareMonitor: MPL 2.0.

Tanpa langkah itu, suhu inti/Vcore tampil `N/A` atau memakai zona ACPI (diberi label "perkiraan"). Ini batas Windows, bukan kekurangan kode:
membaca register CPU membutuhkan driver kernel, sama seperti HWMonitor dan CPU-Z.

---

## Arsitektur Sistem

Aplikasi ini memisahkan pengumpulan data dan tampilan ke dalam thread latar (`core.py`) agar antarmuka Tkinter tetap responsif dan tidak macet:

1. **Data Statis (`static.py`)** — info yang tidak berubah (nama CPU, mainboard, BIOS, SPD RAM, detail cache, dan daftar perangkat PCI/USB) dibaca sekali di awal.
2. **Sampler Real-Time (`live.py`)** — diperbarui tiap **1 detik** untuk metrik ringan (beban CPU, clock aktual per core, RAM/swap, disk I/O, jaringan, dan interrupt/context switch). Tugas yang lebih berat dipisah ke jalur sendiri: daftar proses (~2 dtk), partisi & NIC (~6 dtk), serta baterai & suhu SSD (~10 dtk).
3. **Antarmuka UI (`ui.py`, `widgets.py`)** — hanya menggambar ulang saat ada timestamp sampel baru dari sampler, dengan indikator umur data (`LIVE | sampel 0.x dtk lalu`) di status bar.

## Pemetaan Fitur ke Materi Kuliah (Bab 1–9)

- **`CPU` & `Mainboard` (Bab 1 & 2):** Membedakan **Arsitektur** (ISA dan set instruksi yang terlihat programmer seperti SSE/AVX) dan **Organisasi** (jumlah core/thread, motherboard, BIOS, serta kecepatan clock aktual per core yang bergerak real-time via PDH Windows).
- **`Caches` (Bab 5):** Membaca ukuran cache L1–L3 asli dari OS (`GetLogicalProcessorInformation`), lalu menghitung jumlah **Sets** dan memecah alamat memori menjadi **Tag | Index | Offset** sesuai lebar bit alamat yang dipilih.
- **`Memory` & `SPD` (Bab 4, 6 & 9):** Menampilkan pemakaian RAM live, **swap & page fault** (memori virtual, Bab 9), diagram **Hierarki Memori** (Bab 4), serta detail modul RAM fisik per slot di tab `SPD` (Bab 6).
- **`Storage` & `I/O` (Bab 3, 7 & 8):** Menampilkan informasi SSD/HDD beserta **laju baca/tulis live** (Bab 7), serta aktivitas **interrupt per detik**, **context switch per detik**, dan daftar perangkat **PCI/PCIe & USB** (Bab 3 & 8).
- **`Graphics`, `Sensors`, `OS`, `Performance` (Bab 8 & 9):**
  - `Graphics`: metrik live GPU NVIDIA via `nvidia-smi` (aktif hanya saat tab terkait dibuka agar hemat baterai).
  - `Sensors`: tampilan pohon ala **HWMonitor** (*Hardware → Grup → Sensor* dengan nilai *Value / Min / Max*).
  - `OS`: versi OS, *uptime*, jumlah proses/thread aktif, dan proses teratas.
  - `Performance`: tampilan gaya **Task Manager** lengkap dengan grafik riwayat 60 detik.
- **`Bench` (Bab 2 & 6):** Pengujian kinerja nyata memakai `ProcessPoolExecutor` di proses terpisah:
  - *Single-thread* (5 percobaan): mengukur laju iterasi/detik dan membandingkan **rata-rata aritmatika, harmonik, dan geometris**.
  - *Multi-proses* (`1` hingga jumlah thread CPU): mengukur *speedup* dan efisiensi nyata terhadap teori **Hukum Amdahl**.
  - *Bandwidth memori*: menyalin blok `64 MB` di RAM (dalam satuan GB/s).
- **`Calc` (Bab 2, 4, 5 & 7):** 5 kalkulator interaktif yang otomatis menghitung saat slider atau nilai diubah: **Hukum Amdahl**, **AMAT** ($T_s = H \cdot T_1 + (1-H)(T_1 + T_2)$), **Pemetaan Cache** (bisa memakai preset cache asli CPU), **Waktu Akses Disk HDD** ($t_B = t_S + t_L + t_T$), dan **3 Jenis Rata-rata**.

## Implementasi & Dependensi

- **Dibangun sendiri:** Seluruh UI 14 tab & komponen grafik (`ui.py`, `widgets.py`), arsitektur multi-thread real-time (`core.py`, `live.py`), akses Windows API via `ctypes`/PDH (`winapi.py`), pengolah sensor (`sensors.py`), mesin benchmark (`bench.py`), rumus kuliah (`calc.py`), dan mode diagnostik `--selftest` (`main.py`).
- **Library & tool eksternal:** `psutil` (metrik OS), `py-cpuinfo` (ISA & set instruksi CPU), serta antarmuka bawaan sistem (`PowerShell Get-CimInstance`, `nvidia-smi`, dan opsional `LibreHardwareMonitor` untuk sensor berbasis driver kernel).

## FAQ Teknis

- **Mengapa rata-rata harmonik digunakan pada hasil benchmark?**
  Skor benchmark berupa **laju** (*rate*, yaitu iterasi per detik). Rata-rata aritmatika tepat untuk waktu eksekusi, sedangkan untuk data berupa laju, nilai yang akurat adalah **rata-rata harmonik** (dan rata-rata geometris untuk rasio perbandingan).
- **Apa perbedaan pembacaan clock `PDH` dengan `psutil` di Windows?**
  `psutil` di Windows umumnya hanya membaca frekuensi nominal CPU yang nilainya tetap, sedangkan **PDH** (`% Processor Performance`) membaca clock aktual yang berubah dinamis mengikuti *turbo boost*, sama seperti Task Manager.
- **Bagaimana memverifikasi bahwa data benar-benar real-time?**
  Status bar menampilkan umur sampel dalam detik, grafik diperbarui setiap ~1 detik, dan dapat diuji secara objektif lewat `python main.py --selftest` untuk melihat selisih waktu antar sampel serta perubahan nilai metriknya.
- **Mengapa beberapa sensor (suhu inti CPU, Vcore, bus speed) bisa tampil `N/A` atau perkiraan?**
  Membaca register sensor internal prosesor di Windows memerlukan driver kernel (`PawnIO` melalui LibreHardwareMonitor sebagai Administrator). Tanpa hak Administrator, aplikasi tetap aman menggunakan counter resmi Windows (PDH, Energy Meter, ACPI) dan memberi label perkiraan secara transparan.
