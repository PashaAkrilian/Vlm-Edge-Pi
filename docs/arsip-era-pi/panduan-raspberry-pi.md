# Panduan Raspberry Pi 5 — Peran & Setup untuk Proyek Skripsi

> ⚠️ **DOKUMEN ERA RASPBERRY PI — SEBAGIAN SUDAH TIDAK BERLAKU (penanda 2026-09-26).**
> Ditulis sebelum target hardware diganti ke **NVIDIA Jetson Nano B01** (keputusan
> 2026-08-24, perangkat sudah dibeli). Alasan & prinsip teknisnya sebagian besar masih
> relevan, tetapi **angka dan spesifikasi perangkat di dalamnya mengacu ke Raspberry Pi 5
> (8 GB, CPU Cortex-A76) — BUKAN Jetson Nano B01 (4 GB shared, Cortex-A57 + GPU Maxwell)**.
> Sumber kebenaran terkini: `docs/riset/desain-penelitian.md` dan `docs/panduan/jetson-nano.md`.
> Dipertahankan apa adanya sebagai jejak keputusan, bukan untuk dirujuk sebagai spesifikasi.

> ⚠️ **USANG (2026-08-24)**: Target deploy berubah menjadi **NVIDIA Jetson Nano B01**
> — lihat `docs/panduan/jetson-nano.md` dan catatan perubahan di `.agent/MEMORY.md`.
> Dokumen ini DIPERTAHANKAN sebagai referensi: §6 (benchmark microSD) masih dipakai
> karena Nano juga boot dari microSD; sisanya historis.

> Dokumen acuan tunggal untuk Raspberry Pi di proyek ini. Dibuat 2026-08-20 agar tidak
> perlu riset ulang: spesifikasi, peran, anggaran, arsitektur, langkah setup, dan
> cara deploy bundle GGUF semuanya ada di sini. Bahasa Indonesia; istilah teknis lazim
> berbahasa Inggris tetap asli.

---

## 1. Keputusan Final

- **Raspberry Pi 5 varian 8GB** — FINAL, tidak diganti ke mini PC.
- **Tidak dibeli saat ini** — pembelian dilakukan SETELAH Fase A+B (seleksi model &
  kompresi di Kaggle) tervalidasi. Sesuai constraint proyek: "wajib simulasi dulu
  sebelum beli hardware" (lihat `.agent/MEMORY.md`).
- Target RAM 8GB dipilih karena model VLM grounding 3B terkuantisasi (GGUF Q4_K_M
  ±2.2GB + vision encoder F16 ±1–2GB + sistem operasi + buffer) muat dengan nyaman.

## 2. Peran Raspberry Pi dalam Proyek

Pi 5 adalah **target deployment (Fase D — future work)**. Penelitian berlangsung di
Kaggle (kompresi & evaluasi), lalu hasil terbaik dikemas menjadi **bundle** yang siap
dikirim dan dijalankan di Pi.

**Kontribusi Pi ke skripsi (tanpa mengeksekusi sekarang):**
1. Menjadi justifikasi pemilihan format kuantisasi (format mana yang muat di RAM 8GB).
2. Menjadi target perhitungan **estimasi daya teoretis** (FLOPs × efisiensi ARM
   Cortex-A76) — pengganti pengukuran hardware riil (lihat `desain-penelitian.md` §8.3).
3. Basis arsitektur aplikasi **Active Pan-Tilt Object Tracking Camera Head**
   (robotik nyata, closed-loop PID).

## 3. Spesifikasi & Anggaran Hardware

| Komponen | Spesifikasi | Peran | Harga (±) |
|---|---|---|---|
| **Raspberry Pi 5 8GB** | Broadcom BCM2712, 4× Cortex-A76 @2.4GHz (OC 2.8GHz), 8GB LPDDR4X, USB3, PCIe 2.0 | Komputasi utama VLM + tracker | ±Rp 1,8 jt |
| **Camera Module 3 (Standard)** | IMX708 12MP, **PDAF autofocus**, HDR, video 1080p50/4K30 | Kamera input real-time | ±Rp 600 rb |
| **Active Cooler (kipas + heatsink)** | **WAJIB** untuk sustain load inference | Pendingin CPU | ±Rp 200 rb |
| **Motor/Servo HAT** + Pan-Tilt bracket | Driver servo untuk gerakan kamera | Aktuasi pan-tilt | ±Rp 500 rb |
| **Power Supply** | USB-C 27W (5V/5A) resmi | Catu daya stabil | ±Rp 250 rb |
| **microSD (SanDisk Extreme 64GB A2)** | **A2, Class 10, U3, V30** (rekomendasi utama) | Penyimpanan OS + model | ±Rp 150 rb |
| **Aksesori lain** | kabel, enclosure, dll (opsional cadangan SD kedua) | — | ±Rp 200 rb |
| **Total** | | | **±Rp 3,7–4,0 jt** |

> ⚠️ **Budget total lebih kecil dari estimasi sebelumnya (±Rp 8,4 jt)** — selisihnya untuk
> komponen opsional (servo kit lengkap, monitor, keyboard) atau upgrade NVMe. Rincian
> final disesuaikan saat pembelian.

> ⚠️ **Camera Module 3 STANDARD, BUKAN AI Camera (IMX500)**. Alasan: NPU IMX500 hanya
> ±8MB — tidak bisa menjalankan VLM 3B. Camera Module 3 Standard dipilih karena punya
> PDAF autofocus dan didukung penuh oleh libcamera/OpenCV.

## 4. Perbandingan Spesifikasi Pi 5 vs Komputer Lain (Referensi)

| Aspek | Raspberry Pi 5 (8GB) | Laptop lokal (Ryzen 3 3250U) |
|---|---|---|
| CPU | 4× Cortex-A76 (ARM64) | 4× Zen+ (x86-64) |
| RAM | 8GB | 5.2GB (hanya ±2.3GB available) |
| Arsitektur target | ARM64 — llama.cpp NEON/OpenBLAS | x86-64 |
| Kemampuan load 3B Q4_K_M | ✅ muat (≈2.2GB) | ⚠️ tidak untuk konversi (butuh ~6GB F16) |

**Konsekuensi**: semua pekerjaan berat (konversi GGUF, kuantisasi, evaluasi) dilakukan di
Kaggle (GPU/CPU cloud). Laptop lokal TIDAK dipakai untuk komputasi model.

## 5. Arsitektur Aplikasi: Modular Keyframe Pipeline

VLM 3B TIDAK bisa 30 FPS di Pi — itu mustahil (latensi keyframe ±30–90 detik). Solusinya:

```
[Kamera CM3 30 FPS]
        │
        ▼
[OpenCV Capture + Preprocessing] ────────┐ (frame real-time)
        │                                │
        ▼                                ▼
  [VLM Rex-Omni GGUF]           [OpenCV Tracker (ByteTrack/CSRT)]
  hanya di KEYFRAME                    30 FPS tracking
  (inisialisasi objek)                      ▲
        │ box target                        │
        └──────────────► [Koordinat box] ───┘
                                │
                                ▼
                      [PID Controller]
                                │
                                ▼
                 [Motor/Servo HAT → Pan-Tilt]
```

- **Keyframe** = frame terpilih (mis. tiap N detik / saat target hilang / saat instruksi
  baru) di mana VLM dipanggil untuk deteksi & re-inisialisasi.
- **Tracker** = melacak box antar keyframe pada 30 FPS.
- **Opsional**: MobileSAM untuk segmentasi lokal di dalam ROI (Region of Interest).

## 6. Pemilihan microSD Card (Rekomendasi Utama & Datasheet)

Untuk menjamin OS berjalan mulus dan load model GGUF (2–3 GB) berjalan cepat tanpa bottleneck, pemilihan microSD tidak boleh sembarangan.

### 6.1 Rekomendasi Utama: **SanDisk Extreme 64GB (A2, U3, V30)**

Kartu ini adalah *sweet spot* terbaik untuk proyek Anda dibanding varian lain:

| Spesifikasi (Datasheet) | **SanDisk Extreme** 64GB | **SanDisk Extreme PRO** 64GB | **SanDisk High Endurance** 64GB | **Samsung PRO Plus** 128GB |
|---|---|---|---|---|
| **App Class** | **A2** (Gigi Penting) | **A2** | **A2** (Lini Baru) | **A2** |
| **Random IOPS (Min)** | 4000 rd / 2000 wr | 4000 rd / 2000 wr | 4000 rd / 2000 wr | 4000 rd / 2000 wr |
| **Max Read (Sustained)** | 160–190 MB/s | 170–200 MB/s | 100 MB/s | 160–180 MB/s |
| **Max Write (Sustained)** | 60–130 MB/s | 90–140 MB/s | 40 MB/s | 120–130 MB/s |
| **Garansi** | Lifetime | Lifetime | 2 Tahun | 10 Tahun (Non-CCTV) |
| **Harga (±)** | **~Rp 150.000** | ~Rp 200.000 | ~Rp 160.000 | ~Rp 190.000 |

### 6.2 Mengapa Ini Pilihan Terbaik? (Alasan Teknis)
1. **Pentingnya Kelas A2 (Application Performance Class 2)**: Menjamin minimal **4.000 IOPS baca acak** dan **2.000 IOPS tulis acak**. OS Linux terus-menerus mengakses file sistem berukuran kecil. Kelas A2 membuat sistem operasi 2,7× lebih responsif dibanding kartu A1 biasa (1.500/500 IOPS).
2. **Limitasi Fisik Slot Pi 5**: Kecepatan baca teoritis kartu PRO (170-200 MB/s) membutuhkan card reader khusus. Slot SD Pi 5 mentok di standar **UHS-I SDR104 (maksimal ±100 MB/s)**. Menggunakan Extreme PRO hanya membuang uang karena kelebihan kecepatannya tidak bisa dimanfaatkan penuh oleh Pi.
3. **Hasil Benchmark Nyata di Pi 5 (Kecepatan Riil)**:
   * **SanDisk Extreme / Samsung PRO Plus**: Baca berurutan **~67-71 MB/s**, Tulis berurutan **~25-33 MB/s**.
   * **SanDisk High Endurance**: Baca berurutan **~38.7 MB/s**, Tulis berurutan **~20.7 MB/s**.
   * *Kesimpulan*: Varian High Endurance jauh lebih lambat karena trade-off ketahanan sel NAND. Karena proyek ini adalah skripsi evaluasi terbatas (bukan server CCTV 24/7), kecepatan SanDisk Extreme biasa jauh lebih menguntungkan untuk siklus boot dan loading model.
4. **Rekomendasi Cadangan**: Dibanding membeli satu kartu Extreme PRO yang mahal, jauh lebih disarankan membeli **dua kartu SanDisk Extreme 64GB A2** (satu untuk backup). Kartu SD pada sistem Linux headless yang melakukan logging rentan korup saat kehilangan daya mendadak; memiliki cadangan instan adalah *best-practice* nyata di lapangan.

---

## 7. 8 Langkah Setup Raspberry Pi (untuk Fase 6–7 nanti)

> Langkah-langkah ini dijalankan SETELAH bundle deploy diterima dari Kaggle. Semua sudah
> diriset — tinggal ikuti urutannya.

1. **Install OS**: Raspberry Pi OS **Lite 64-bit** (tanpa desktop, hemat RAM).
   Flashing via Raspberry Pi Imager; aktifkan SSH + WiFi saat first boot.
2. **Update & perbaiki konfigurasi dasar**:
   ```bash
   sudo apt update && sudo apt full-upgrade -y
   sudo raspi-config   # expand filesystem, enable I2C (untuk servo HAT), set GPU mem 16MB
   ```
3. **Siapkan swap/ZRAM** (RAM 8GB cukup, tapi tambah buffer):
   ```bash
   sudo apt install -y zram-tools
   # /etc/default/zramswap: ALGO=zstd, SIZE=2048 (2GB)
   # /etc/dphys-swapfile: CONF_SWAPSIZE=2048
   ```
4. **Overclock CPU 2.4 → 2.8GHz** (wajib ada Active Cooler):
   ```bash
   # /boot/firmware/config.txt tambahkan:
   #   over_voltage_delta=50000
   #   arm_freq=2800
   ```
5. **Build llama.cpp dari source** (optimasi ARM):
   ```bash
   git clone https://github.com/ggerganov/llama.cpp && cd llama.cpp
   cmake -B build -DCMAKE_BUILD_TYPE=Release \
     -DGGML_OPENBLAS=ON -DGGML_BLAS_VENDOR=OpenBLAS
   cmake --build build -j4
   # Versi lama pakai: make -j4 LLAMA_OPENBLAS=1
   ```
6. **Letakkan bundle deploy**: ekstrak `bundle.tar.gz` (berisi GGUF + mmproj + script).
7. **Jalankan inferensi** (opsi flag penting):
   ```bash
   llama-server -m model-q4_k_m.gguf --mmproj mmproj-f16.gguf \
     -t 4 -c 4096 --cache-type-k q8_0 --cache-type-v q8_0
   ```
   - `-t 4` = gunakan 4 core (biarkan 1 core untuk sistem/tracker)
   - `-c 4096` = context window secukupnya (hemat RAM)
   - KV-cache quant `q8_0` = hemat RAM ±50%
8. **Integrasi kamera + tracker + servo**: jalankan script pipeline modular (OpenCV +
   ByteTrack/CSRT + MobileSAM opsional + PID servo).

## 8. Ekspektasi Performa (dari benchmark paper & komunitas)

| Metrik | Nilai | Sumber |
|---|---|---|
| Qwen2.5-3B Q4_K_M | ±8.2 tok/s, ±2.0GB RAM | Benchmark komunitas 2026 |
| Model 1B–3B via Ollama/Llamafile di Pi 5 | Model <1B terbaik; 3B usable | `artikel/#24` (arXiv:2511.07425) |
| LLM terkuantisasi di Pi 5 (LLMPi) | Q4_K_M optimal; hingga 28.5 tok/s (Llamafile) | `artikel/#27` (CVPR 2025 WS) |
| YOLOv4-Tiny INT8 (detector cepat) | 35 FPS, 13.85W | `artikel/#8` (arXiv:2506.09300) |

**Ekspektasi untuk Rex-Omni-3B Q4_K_M di Pi 5**:
- VLM sekali panggil (keyframe): **±30–90 detik** (prefill gambar adalah bottleneck).
- Tracker antar frame: **30 FPS** (OpenCV, hampir gratis).
- **Total RAM puncak sistem**: ±5–6GB (masih muat di 8GB).

## 9. Kaitan dengan Dokumen Lain

| Dokumen | Isi terkait Pi |
|---|---|
| `README.md` | Ringkasan proyek & workflow 3 tahap |
| `.agent/PROGRESS.md` | Fase 5 (beli & setup Pi), Fase 6 (deploy & kamera), Fase 7 (uji & data) |
| `.agent/MEMORY.md` | Keputusan hardware & constraint beli-setelah-simulasi |
| `docs/riset/desain-penelitian.md` | Metodologi; Pi sebagai future work + estimasi daya teoretis |
| `docs/riset/pemilihan-model.md` | Alasan GGUF Q4_K_M & toolchain llama.cpp |
| `docs/arsip-era-pi/Architecture.md` | Arsitektur teknis: 4 layer (Kaggle → Dataset → Pi → Hardware) |
| `docs/arsip-era-pi/Design.md` | Alasan keputusan desain (mengapa Pi, mengapa keyframe+tracker, dll) |
| `docs/arsip-era-pi/PRD.md` | Requirements & success criteria proyek |
| `docs/arsip-era-pi/Rules.md` | Aturan coding, evaluasi, deployment untuk Pi |
| `docs/riset/skema-evaluasi.md` | Skema data bundle deploy (model_config.json, pipeline_config.json) |
| `artikel/README.md` | Paper #8, #24, #27 (benchmark langsung di Pi 5) |

## 10. Checklist Pembelian (Saat Waktunya Tiba)

- [ ] Raspberry Pi 5 8GB
- [ ] Active Cooler (wajib)
- [ ] Power Supply USB-C 27W resmi
- [ ] Camera Module 3 Standard
- [ ] Motor/Servo HAT + Pan-Tilt bracket
- [ ] SanDisk Extreme 64GB A2 (×2 untuk cadangan; atau NVMe SSD + HAT)
- [ ] Kabel & enclosure

> Pastikan Fase A+B di Kaggle sudah menghasilkan: (1) format GGUF terbaik teridentifikasi,
> (2) bundle deploy berhasil dibangun, (3) estimasi RAM/format sesuai 8GB — baru beli.