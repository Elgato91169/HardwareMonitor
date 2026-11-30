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

## Keterbatasan (jelaskan jujur saat presentasi)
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

## Panduan & Naskah Presentasi UAS (~8–10 Menit)

Pola hafalan cepat: **Kenalkan → Buktikan Real-Time → Demo per Bab (kiri ke kanan) → Tutup dengan Jujur.**

### 1. Pembukaan (~1 menit)
> "Selamat pagi/siang Pak/Bu, perkenalkan saya **Syaroful Haidar Sudaryono** (NIM **225443051**, Prodi TRII Politeknik Manufaktur Bandung). Untuk UAS Sistem Komputer, saya membuat aplikasi desktop **Hardware Monitor** pakai Python dan Tkinter.
>
> Tampilannya terinspirasi dari tiga aplikasi: **CPU-Z** untuk info spesifikasi, **HWMonitor** untuk sensor suhu dan voltase, serta **Task Manager** untuk grafik performa. Di dalamnya ada **14 tab** yang menghubungkan langsung materi **Bab 1 sampai Bab 9** ke kondisi asli laptop/PC yang sedang dipakai."

### 2. Cara Kerja & Bukti Real-Time (~1,5 menit)
*(Tunjuk status bar di bagian paling bawah aplikasi)*
> "Supaya tampilannya tetap lancar dan tidak nge-freeze, di balik layar kerjanya dibagi tiga bagian:
> 1. **Data statis**: info yang tidak berubah (seperti nama CPU, mainboard, detail RAM, dan ukuran cache) cukup dibaca sekali di awal.
> 2. **Data real-time**: metrik yang terus bergerak (beban CPU, kecepatan clock, pemakaian RAM, disk, jaringan, dan interrupt) diambil ulang **tiap 1 detik**. Sedangkan tugas yang lebih berat seperti daftar proses dan info baterai dipisah ke jalur sendiri supaya tidak mengganggu loop 1 detik tadi.
> 3. **Layar UI**: hanya menggambar ulang saat ada data baru yang masuk.
>
> Buktinya bisa dilihat langsung di status bar bawah (`LIVE | sampel 0.x dtk lalu`) dan grafik yang terus jalan. Saya juga siapkan mode cek otomatis (`python main.py --selftest`) yang membuktikan jarak antar datanya rata-rata sekitar 1 detik dan angkanya benar-benar bergerak."

### 3. Demo Tab Sesuai Materi Bab 1–9 (~5 menit)
Tinggal ikuti urutan tab dari kiri ke kanan:

1. **Tab `CPU` & `Mainboard` (Bab 1 & 2 — Arsitektur, Organisasi & Kecepatan Clock)**
   *(Tunjuk nama CPU, daftar instruksi, jumlah core/thread, dan angka clock per core yang naik-turun)*
   > "Di tab **CPU** ini kita bisa lihat langsung beda **Arsitektur** dan **Organisasi** komputer (Bab 1). Arsitekturnya itu hal yang dilihat programmer, seperti tipe ISA dan set instruksi (SSE, AVX). Sedangkan organisasinya itu wujud fisiknya, seperti jumlah core/thread dan **kecepatan clock per core** yang terus bergerak real-time. Angka clock ini diambil dari sistem performa Windows, jadi sama akuratnya dengan Task Manager. Di sebelahnya ada tab **Mainboard** untuk melihat info motherboard dan BIOS."

2. **Tab `Caches` (Bab 5 — Memori Cache)**
   *(Klik salah satu baris L1/L2/L3, lalu ubah angka **Lebar alamat (bit)**)*
   > "Di tab **Caches**, ukuran cache L1, L2, dan L3 ini dibaca langsung dari data asli sistem operasi. Kalau kita klik salah satu barisnya dan ubah lebar alamatnya (misal 48 bit), aplikasi otomatis menghitung berapa jumlah **Sets**-nya dan memecah alamat memori menjadi **Tag | Index | Offset**, persis seperti hitungan di Bab 5."

3. **Tab `Memory` & `SPD` (Bab 4, 6 & 9 — Hierarki Memori, RAM & Memori Virtual)**
   *(Tunjuk grafik RAM, swap/page fault, gambar piramida hierarki memori, lalu pindah ke tab **SPD**)*
   > "Di tab **Memory**, selain memantau pemakaian RAM secara live, kita bisa lihat **swap dan page fault** yang jadi bagian dari memori virtual (Bab 9), plus gambar **Hierarki Memori** dari yang paling cepat sampai paling lambat (Bab 4). Kalau pindah ke tab **SPD**, kita bisa lihat detail keping RAM fisiknya per slot, seperti tipe DDR, kapasitas, dan kecepatannya (Bab 6)."

4. **Tab `Storage` & `I/O` (Bab 3, 7 & 8 — Disk, Interrupt & Perangkat I/O)**
   *(Tunjuk kecepatan baca/tulis di **Storage**, lalu pindah ke tab **I/O**)*
   > "Di tab **Storage**, terlihat daftar SSD/HDD beserta **kecepatan baca dan tulisnya secara live** (Bab 7). Lalu di tab **I/O**, kita bisa lihat jumlah **interrupt** dan **context switch** yang terjadi setiap detik (Bab 3 & 8), lengkap dengan daftar perangkat **PCI/PCIe** dan **USB** yang terpasang."

5. **Tab `Graphics`, `Sensors`, `OS`, `Performance` (Bab 8 & 9 — Pemantauan Lengkap)**
   *(Klik satu per satu sebentar saja, 5–10 detik per tab)*
   > "Empat tab berikutnya untuk pemantauan lengkap: tab **Graphics** menampilkan data GPU NVIDIA secara live (dan sengaja hanya aktif saat tab ini dibuka supaya baterai laptop tetap hemat). Tab **Sensors** dibuat mirip **HWMonitor** untuk melihat semua sensor dalam bentuk pohon. Tab **OS** menampilkan daftar proses, jumlah thread, dan berapa lama komputer sudah menyala (Bab 9). Terakhir, tab **Performance** dibuat mirip **Task Manager** lengkap dengan grafik 60 detik terakhir."

6. **Tab `Bench` & `Calc` (Bab 2, 4, 5, 6, 7 — Tes Kinerja & Kalkulator Rumus)**
   *(Di tab **Bench**, tunjukkan hasil atau klik Jalankan Benchmark; lalu pindah ke tab **Calc** dan geser slider Amdahl & AMAT)*
   > "Nah, dua tab terakhir ini yang paling dekat dengan hitungan kuliah.
   > Di tab **Bench**, kita mengetes langsung kemampuan CPU dan RAM komputer ini:
   > - Tes **single-thread** (5 kali) untuk mengukur kecepatan proses dan membandingkan **rata-rata aritmatika, harmonik, dan geometris**. Karena hasilnya berupa kecepatan (laju), rata-rata yang paling benar adalah **harmonik**.
   > - Tes **multi-proses** (`1` sampai jumlah thread CPU) untuk melihat seberapa cepat kerjanya saat dibagi ke banyak core, lalu dibandingkan dengan batas teori **Hukum Amdahl**.
   > - Tes **bandwidth memori** dengan menyalin data `64 MB` di RAM untuk melihat kecepatan transfernya (GB/s).
   >
   > Sedangkan di tab **Calc**, semua rumus hitungan di Bab 2, 4, 5, dan 7 saya buat jadi **kalkulator interaktif**. Tinggal geser slider atau ubah angka, hasilnya langsung keluar: ada **Hukum Amdahl**, **AMAT** (waktu akses efektif cache + RAM), **Pemetaan Cache** (yang bisa langsung pakai data cache asli laptop ini), **Waktu Akses Disk HDD**, dan **3 Jenis Rata-rata**."

### 4. Library vs Buatan Sendiri & Penutup (~1 menit)
*(Buka tab **About** sebagai penutup — di sini ada tabel pemetaan Bab 1–9)*
> "Sebagai penutup, aplikasi ini saya bangun sendiri dari awal—mulai dari seluruh tampilan 14 tab, grafik, sistem real-time tiap 1 detik, pengambil data langsung dari Windows, benchmark, sampai kalkulator rumusnya. Library tambahan yang dipakai hanya `psutil` dan `py-cpuinfo` untuk membantu membaca info dasar OS dan CPU, plus tool bawaan seperti PowerShell dan `nvidia-smi`.
>
> Untuk keterbatasannya secara jujur: semua fitur utama jalan tanpa perlu hak Admin. Tapi khusus untuk membaca **suhu inti per core, voltase Vcore, dan bus speed asli**, Windows mengunci aksesnya kecuali memakai driver khusus, jadi perlu bantuan **LibreHardwareMonitor** yang bisa langsung dibuka dari tombol di tab **Sensors**.
>
> Sekian presentasi dari saya, terima kasih Pak/Bu. Silakan jika ada pertanyaan."

### Contekan Q&A (Kalau Ditanya Dosen)
- **Kenapa pakai rata-rata harmonik di benchmark?**
  > Karena hasil benchmark itu berupa **kecepatan/laju** (kerja per detik). Di Bab 2 dijelaskan, rata-rata aritmatika dipakai untuk waktu, sedangkan untuk kecepatan/laju yang benar adalah rata-rata harmonik.
- **Gimana tahunya data ini beneran real-time, bukan angka karangan?**
  > Di status bar bawah ada penunjuk umur data dalam detik, grafiknya bergerak tiap 1 detik, kecepatan clock-nya naik-turun mengikuti beban CPU, dan bisa dibuktikan juga pakai perintah `python main.py --selftest`.
- **Kenapa suhu inti CPU / voltase Vcore bisa `N/A` atau perkiraan?**
  > Karena untuk membaca sensor langsung dari dalam chip prosesor, Windows mewajibkan driver khusus (lewat LibreHardwareMonitor sebagai Admin). Tanpa itu, aplikasi tetap aman memakai sensor resmi bawaan Windows dan memberi label perkiraan secara jujur.
