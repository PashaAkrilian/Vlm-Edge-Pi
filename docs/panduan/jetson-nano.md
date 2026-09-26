# Panduan NVIDIA Jetson Nano B01 — Target Deployment Proyek

> Dokumen acuan tunggal untuk Jetson Nano di proyek ini. Dibuat 2026-08-24 setelah
> perubahan target dari Raspberry Pi 5 → Jetson Nano B01 Basic Kit.
> Bahasa Indonesia; istilah teknis lazim berbahasa Inggris tetap asli.

---

## 1. Keputusan & Konteks

- **Target deploy FINAL (2026-08-24): NVIDIA Jetson Nano B01 Basic Kit 4GB** — menggantikan
  rencana Raspberry Pi 5 8GB. Dibeli langsung (second/buka-dus, dites nyala, ±Rp 2–2,5 jt,
  termasuk adaptor DC + casing akrilik) tanpa menunggu validasi Fase A+B.
- **Komparasi model tetap 100% di Kaggle** (Fase 0–C). Kode `scripts/` tidak berubah —
  semua fase kompresi/evaluasi hardware-agnostic. Nano masuk gambar hanya di Fase D
  (deployment, eksekusi fisik = future work).
- **Judul skripsi tidak terdampak** — ketiga pilihan judul di `docs/riset/pilihan-judul.md`
  tidak menyebut hardware spesifik.
- Riwayat keputusan lama (Pi 5): lihat `.agent/MEMORY.md` §Target Hardware dan
  `docs/arsip-era-pi/panduan-raspberry-pi.md` (usang; §6 benchmark SD card masih relevan).

## 2. Spesifikasi Resmi (verifikasi developer.nvidia.com, 2026-08-24)

| Komponen | Spek |
|---|---|
| AI Performance | 472 GFLOPS |
| GPU | 128-core NVIDIA Maxwell, max 921MHz, CUDA compute capability 5.3 |
| CPU | Quad-core ARM Cortex-A57 @ 1.43GHz |
| Memory | **4GB 64-bit LPDDR4 @1600MHz (25.6 GB/s) — SHARED CPU+GPU** |
| Storage | microSD (dev kit); module punya 16GB eMMC 5.1 |
| Camera | Up to 4 kamera via MIPI CSI-2 (15-pin, **bukan** 22-pin Pi) |
| Power | 5W–10W; Micro-USB 5V (mode 5W) atau DC barrel 5V/4A (mode MAXN) |
| Display / USB | HDMI + DP; 4× USB 3.0 + USB 2.0 Micro-B |
| Software | **JetPack 4.6.x (FINAL untuk Nano)** = Ubuntu 18.04, Python 3.6, CUDA 10.2 |
| Status | **DISCONTINUED/EOL** — image JetPack 4.6 masih tersedia resmi dari NVIDIA |

> RAM tidak bisa ditambah: LPDDR4 di-solder BGA ke module, dan memory controller Tegra X1
> memang limit 4GB. "Upgrade" pada carrier board clone = ganti module utuh (Xavier NX),
> bukan tambah RAM — totalnya lebih mahal daripada beli board 8GB sejak awal.

## 3. Analisis Risiko Deployment & Solusi

### Risiko 1 🔴 — Kamera rencana lama TIDAK kompatibel
- **Masalah**: Pi Camera Module 3 (IMX708) tidak didukung Jetson Nano — driver tidak ada,
  konektor CSI beda (22-pin Pi vs 15-pin Nano).
- **Solusi**: kamera **IMX219** (Pi Camera V2/clone, ±Rp 150–250 rb) — didukung resmi
  JetPack out-of-the-box. IMX477 juga didukung tapi lebih mahal.

### Risiko 2 🔴 — Stack software beku (Python 3.6)
- **Masalah**: `transformers` modern butuh Python ≥3.9 → jalur HF Transformers MATI di Nano.
- **Solusi**: inferensi di Nano = **GGUF via llama.cpp** (binari C++ mandiri, tak peduli
  versi Python) — sudah sesuai desain proyek. Konversi GGUF tetap di Kaggle; client
  kontrol cukup Python 3.6 memanggil `llama-server` via HTTP.

### Risiko 3 🟠 — RAM 4GB shared: model 3B mepet
```
Rex-Omni-3B Q4_K_M + mmproj F16   ≈ 3.3 GB
OS headless                        ≈ 0.8–1.0 GB
───────────────────────────────────────────
Total                              ≈ 4.1–4.3 GB  >  4 GB  ❌ OOM
```
- **Solusi bertingkat**: (1) headless mode hemat ~0.5–1GB; (2) ZRAM + swap kecil sebagai
  jaring pengaman; (3) **Q2_K + mmproj dikuant ≈ 2.0 GB ✅** (konsekuensi degradasi —
  persis objek studi Fase B); (4) kalau pemenang Fase A = InternVL2-2B (~1.6GB Q4)
  atau YOLO-World S → masalah hilang sendiri.
- **Angka penentu**: `ram_peak_mb` dari Fase B. Pemenang ram_peak ≤ ~2.8GB → aman.

### Risiko 4 🟡 — Kecepatan inferensi lambat
- **Masalah**: CPU A57 → LLM 3B kuant ~1–3 tok/detik (satu deteksi bisa 30–90 detik).
  Mode CUDA llama.cpp di Maxwell (CC 5.3) marginal & mulai ditinggalkan upstream.
- **Solusi**: arsitektur **keyframe VLM + CSRT tracker 30 FPS** memang dirancang untuk
  VLM lambat — tracker realtime, VLM dipanggil tiap 30–90 detik saja. Aktifkan
  `sudo jetson_clocks` + power mode MAXN. Untuk YOLO-World: TensorRT (habitat asli
  Nano — paper #28: 47.51 FPS).

### Risiko 5 🟡 — Termal & daya
- **Masalah**: tanpa pendinginan aktif → throttle; load penuh butuh 5V/4A barrel jack.
- **Solusi**: fan 5V via konektor resmi board (±Rp 30–50rb). Verifikasi adaptor bawaan
  B01 outputnya 5V/4A; kalau kurang, beli terpisah.

### Risiko 6 🟡 — Produk EOL
- **Masalah**: bug baru tidak difix, forum makin sepi.
- **Solusi**: image JetPack 4.6 masih diunduh resmi; jetson-containers (dustynv) masih
  menyediakan prebuilt JetPack 4.x. Umur skripsi ~1 tahun → bukan penghalang; catat
  sebagai limitasi di skripsi.

### Risiko 7 🟢 — Konversi GGUF Rex-Omni belum terverifikasi
- Independen dari hardware (risiko yang sama sejak rencana Pi). Plan B tetap berlaku:
  pemenang alternatif (InternVL2-2B terbukti dikonversi komunitas) atau YOLO-World via
  TensorRT. Lihat `desain-penelitian.md` §11.

## 4. Checklist Pembelian

| Item | Status | Harga (±) |
|---|---|---|
| Jetson Nano B01 Basic Kit (module + adaptor + casing) | 🛒 DIBELI | Rp 2–2,5 jt |
| microSD SanDisk Extreme 64GB A2 ×2 | Beli (keputusan lama tetap valid) | ±Rp 500 rb |
| Kamera **IMX219** 160° | GANTI dari rencana lama (IMX708 tidak kompatibel!) | ±Rp 200 rb |
| Fan 5V (konektor resmi) | Tambah | ±Rp 50 rb |
| **Total tambahan di luar kit** | | **±Rp 750 rb** |

> ⚠️ Saat barang datang: verifikasi **module 4GB ikut paket** (listing clone sering
> cuma jual carrier board kosong), cek kondisi konektor CSI & port DC, dan tes boot
> sebelum masa garansi/tiket tokoshi tutup.

## 5. Setup JetPack 4.6 (ringkas)

1. **Flash image** resmi `jp46-nano-sd-card-image` via NVIDIA SDK Manager (PC x86) atau
   balenaEtcher ke microSD.
2. **First boot**: layar+keyboard, ikon wizard → set username/locale. Atau headless
   langsung: sambungkan kabel LAN, cari IP di router, SSH masuk (`user: nvidia / pass: nvidia`).
3. **Update**: `sudo apt update && sudo apt full-upgrade -y`.
4. **Power mode MAXN** (10W): `sudo nvpmodel -m 0 && sudo jetson_clocks`.
5. **Headless** (hemat RAM): matikan desktop manager —
   `sudo systemctl set-default multi-user.target && sudo reboot`.
6. **ZRAM + swap**: aktifkan zram-tools / ubah konfigurasi swap bawaan; swap file kecil
   (2GB) di microSD hanya jaring pengaman anti-OOM, bukan solusi utama.

## 6. Jalur Deployment VLM di Nano (Fase D)

```
Kaggle (Fase B)                    Nano (Fase D)
─────────────────                  ─────────────
model GGUF per level      ──►      llama.cpp build CPU-only
konversi + kuantisasi              flag: -t 4 --cache-type-k q8_0
                                   + mmproj untuk vision encoder
                                   client Python 3.6 → HTTP :8080
```

- Build llama.cpp: `cmake -B build -DGGML_NATIVE=ON && cmake --build build -j4`.
- Mode CUDA tidak direkomendasikan (Maxwell CC 5.3 marginal) → inferensi CPU-only.
- YOLO-World (jika menang): jalur TensorRT/jetson-inference, bukan llama.cpp.
- Arsitektur aplikasi tetap: keyframe VLM + CSRT tracker + PID pan-tilt
  (lihat `docs/arsip-era-pi/Architecture.md`; servo pakai GPIO/PWM header atau PCA9685 I2C).

## 7. Kaitan dengan Dokumen Lain

| Dokumen | Isi terkait Nano |
|---|---|
| `.agent/MEMORY.md` | Keputusan perubahan hardware + implikasi wajib ingat |
| `docs/riset/desain-penelitian.md` | §8.3 estimasi daya teoretis (A57 + Maxwell); §11 limitasi |
| `docs/arsip-era-pi/panduan-raspberry-pi.md` | Usang — §6 benchmark SD card masih dipakai |
| `docs/arsip-era-pi/Architecture.md` | Layer deployment; keyframe pipeline |
| `artikel/README.md` | Paper #28 (NanoOWL di Jetson), #24, #27 |

_Terakhir diupdate: 2026-08-24._
