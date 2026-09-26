# Design — Keputusan Desain & Komponen

> ⚠️ **DOKUMEN ERA RASPBERRY PI — SEBAGIAN SUDAH TIDAK BERLAKU (penanda 2026-09-26).**
> Ditulis sebelum target hardware diganti ke **NVIDIA Jetson Nano B01** (keputusan
> 2026-08-24, perangkat sudah dibeli). Alasan & prinsip teknisnya sebagian besar masih
> relevan, tetapi **angka dan spesifikasi perangkat di dalamnya mengacu ke Raspberry Pi 5
> (8 GB, CPU Cortex-A76) — BUKAN Jetson Nano B01 (4 GB shared, Cortex-A57 + GPU Maxwell)**.
> Sumber kebenaran terkini: `docs/riset/desain-penelitian.md` dan `docs/panduan/jetson-nano.md`.
> Dipertahankan apa adanya sebagai jejak keputusan, bukan untuk dirujuk sebagai spesifikasi.

> Dokumen desain teknis: alasan di balik setiap keputusan arsitektural dalam proyek.
> Berbeda dari Architecture.md (apa & bagaimana), dokumen ini fokus pada **mengapa**.

---

## 1. Design Principles

| Prinsip | Implementasi |
|---|---|
| **YAGNI** | Tidak ada fitur yang belum diminta; scaffold minimal, tambah saat butuh |
| **Fail-fast** | Validasi input di awal pipeline; gagal lebih baik daripada output salah sunyi |
| **Append-only** | JSONL hanya ditambah, tidak ditimpa — memungkinkan resume tanpa inferensi ulang |
| **Single source of truth** | `.agent/MEMORY.md` untuk keputusan jangka panjang; dokumen lain untuk domain spesifik |
| **Determinism** | Seed tetap untuk reproduksibilitas; hash dataset untuk verifikasi integritas |
| **Edge-first** | Semua keputusan dikembalikan ke pertanyaan: "apakah ini muat di Pi 5 8GB?" |

## 2. Model Selection Design

### 2.1 Mengapa Rex-Omni-3B sebagai Model Utama

| Kandidat | Alasan Ditolak/Diprioritaskan |
|---|---|
| LocateAnything-3B | Parallel Box Decoding sulit dikonversi ke GGUF; keputusan diambil SEBELUM bobot publik tersedia → tetap di Fase A sebagai pembanding riset |
| Qwen2.5-VL-3B | Base architecture Rex-Omni → pembanding apakah fine-tune grounding khusus perlu |
| YOLO-World S | Vocabulary di-offline-kan → bukan referring expression penuh; kategori terbatas |
| InternVL2-2B | Batas bawah ukuran VLM → apakah lebih kecil = lebih baik di edge? |

### 2.2 Mengapa 5 Model, Bukan 1

Dua alasan utama:
1. **Validitas ilmiah**: studi tunggal-model tidak bisa membedakan "efek kompresi" dari "kelemahan model tertentu". Multi-model memisahkan keduanya.
2. **Generalisasi**: temuan yang berlaku lintas model lebih kuat dari temuan pada satu model saja.

### 2.3 Mengapa 4 Task, Bukan Lebih

Keypointing di-drop karena:
- Tidak ada data evaluasi resmi di `Rex-Omni-EvalData` (terkonfirmasi dari `evaluation/README.md`)
- Script eval resmi Rex-Omni hanya punya 3 eval_type: `box_eval`, `point_eval`, `visual_prompt_eval`

4 task yang tersisa cukup untuk menunjukkan **sensitivitas kompresi terhadap tipe output berbeda**:
- Detection (bbox) → presisi spatial tinggi
- Pointing (point) → presisi lebih rendah (1 titik)
- Visual Prompting (box dari contoh) → generalisasi visual
- OCR (polygon) → presisi tinggi + kompleksitas parsing

## 3. Compression Design

### 3.1 Mengapa GGUF, Bukan ONNX/TFLite

| Format | Kelebihan | Kekurangan | Keputusan |
|---|---|---|---|
| **GGUF** | Native support llama.cpp, CPU ARM, quantization fleksibel (Q2–Q8) | Tidak semua arsitektur didukung | ✅ Pilihan utama |
| ONNX | Universal, banyak runtime | QoL support VLM terbatas di edge | ❌ |
| TFLite | Optimasi mobile | Tidak support VLM 3B dengan baik | ❌ |
| GPTQ/AWQ | Kualitas baik | Butuh GPU untuk inferensi | Plan B jika GGUF gagal |

### 3.2 Mengapa Q4_K_M sebagai Target Utama

Dari benchmark komunitas (arXiv:2511.07425, LLMPi CVPR 2025 WS):
- Q4_K_M = **sweet spot** antara ukuran, kecepatan, dan akurasi
- Q2/Q3 terlalu agresif (akurasi drop signifikan)
- Q5/Q6 hanya sedikit lebih baik dari Q4_K_M tapi ukuran lebih besar
- Q8_0 terlalu besar untuk muat nyaman di 8GB RAM

### 3.3 Mengapa 6 Level Kuantisasi

| Level | Alasan |
|---|---|
| FP16 | Baseline tanpa kompresi |
| Q8_0 | Kompresi ringan (2×) |
| Q5_K_M | Kompresi menengah (3×) |
| Q4_K_M | Target utama (4×) |
| Q4_K_S | Lebih agresif dari Q4_K_M |
| Q4_0 | Kompresi maksimum yang masih reasonable |

Enam level memberikan **resolusi yang cukup** untuk curve kualitas tanpa terlalu banyak data point.

## 4. Evaluation Design

### 4.1 Mengapa Sampling Disjoint

```
Fase A: 300 gambar/task → Seleksi model
Fase B: 500 gambar/task → Kompresi (BEDA dari A)
Fase C: 300 gambar → Tuning QLoRA (BEDA dari A & B)
```

**Mengapa?** Jika dataset yang sama dipakai untuk seleksi DAN kompresi, ada risiko **double-dipping** — model yang secara kebetulan bagus di subset tertentu akan terlihat lebih baik dari kenyataannya. Sampling disjoint memastikan generalisasi.

### 4.2 Mengapa Kalibrasi Harness Wajib

Sebelum evaluasi apapun, pipeline harus:
1. Load Rex-Omni-3B FP16
2. Inferensi di **full COCO val2017** (5000 gambar)
3. Bandingkan F1@IoU=0.5 dengan angka paper resmi
4. Jika selisih > 0.5% → pipeline bermasalah, JANGAN lanjut

**Mengapa?** Tanpa sanity check ini, selisih akurasi bisa berasal dari bug pipeline, bukan efek kuantisasi.

### 4.3 Mengapa Parsing Normalisasi ke [0, 1000]

Rex-Omni menggunakan koordinat relatif 0–999. Semua output dari model (apapun format aslinya) harus dinormalisasi ke rentang [0, 1000] sebelum evaluasi. Ini memastikan:
- Fairness antar model (semua model diukur di skala yang sama)
- Konsistensi dengan evaluasi paper resmi Rex-Omni
- Kemudahan debugging (angka mudah dibaca manusia)

## 5. Checkpoint Design

### 5.1 Mengapa JSONL Append-only

| Alternatif | Masalah |
|---|---|
| CSV | Header harus ditulis ulang saat resume; corrupt lebih sulit dideteksi |
| SQLite | Overhead terlalu besar untuk kernel Kaggle; tidak mudah di-upload |
| JSON (array) | Harus parse seluruh file saat append → lambat untuk file besar |
| **JSONL** | ✅ 1 baris = 1 record; append = tambah baris baru; mudah di-parse; mudah di-upload |

### 5.2 Mengapa Upload ke Kaggle Dataset

- Kaggle Dataset = storage persisten (tidak hilang saat session expire)
- Bisa diakses dari kernel manapun (termasuk kernel baru)
- Akses via API (tidak perlu download manual)
- Privat by default

### 5.3 Format Manifest

```json
{
  "project": "vlm-edge-pi",
  "phase": "A",
  "model": "rex-omni-3b",
  "task": "detection",
  "dataset": "coco",
  "subset_size": 300,
  "completed": 245,
  "failed": 3,
  "skipped": 0,
  "last_sample_id": "coco_val2017_000000245",
  "last_updated": "2026-08-20T14:30:00Z",
  "runtime": "gpu_t4",
  "metrics_summary": {
    "mean_f1": 0.72,
    "mean_latency_ms": 1250,
    "mean_ram_mb": 2100
  }
}
```

## 6. Deployment Design

### 6.1 Mengapa Keyframe + Tracker, Bukan VLM di Setiap Frame

| Pendekatan | FPS | Latensi per Frame | Akurasi |
|---|---|---|---|
| VLM setiap frame | 0.01–0.1 FPS | 10–90 detik | Tinggi tapi tidak real-time |
| **Keyframe + Tracker** | **30 FPS** (tracker) + 0.01–0.1 FPS (VLM) | Tracker: 33ms; VLM: 30–90 detik | Tinggi di keyframe, cukup di tracking |

**Mengapa?** VLM 3B tidak bisa 30 FPS di Pi 5 — ini物理 constraint (CPU ARM, 8GB RAM). Keyframe pipeline adalah kompromi realistis yang tetap memberikan akurasi tinggi saat inisialisasi.

### 6.2 Mengapa CSRT, Bukan KCF/MOSSE

| Tracker | Kecepatan | Akurasi | Robustness |
|---|---|---|---|
| MOSSE | 300+ FPS | Rendah | Rentan drift |
| KCF | 100+ FPS | Sedang | Sedang |
| **CSRT** | **25–50 FPS** | **Tinggi** | **Tinggi** (adaptive template) |

CSRT memberikan keseimbangan terbaik untuk Pi 5: cukup cepat untuk 30 FPS, akurasi tinggi untuk pan-tilt tracking.

## 7. Hardware Design

### 7.1 Mengapa Pi 5, Bukan Arduino/ESP32/Microcontroller

| Platform | RAM | CPU | OS | VLM 3B? |
|---|---|---|---|---|
| Arduino Uno | 2 KB | 8-bit 16 MHz | Tidak ada | ❌ Mustahil |
| ESP32 | 520 KB | 240 MHz dual-core | FreeRTOS | ❌ Mustahil |
| Jetson Nano | 4 GB | 128-core GPU | Linux | ⚠️ Marginal (4GB) |
| **Pi 5 8GB** | **8 GB** | **4× Cortex-A76** | **Linux** | **✅ Muat** |
| Mini PC | 16+ GB | x86-64 | Linux | ✅ Tapi overkill |

### 7.2 Mengapa Camera Module 3 Standard, Bukan AI Camera

- **AI Camera (IMX500)**: punya NPU tapi hanya ±8MB — tidak bisa menjalankan VLM 3B
- **Camera Module 3 Standard**: IMX708, PDAF autofocus, 12MP — didukung penuh libcamera/OpenCV

### 7.3 Mengapa SanDisk Extreme 64GB A2

Dari datasheet & benchmark (lihat `panduan-raspberry-pi.md` §6):
- A2 = 4000/2000 IOPS (boot + load model responsif)
- Slot Pi 5 mentok ±100 MB/s → Extreme PRO (170-200 MB/s) sia-sia
- High Endurance lebih lambat (38.7 MB/s di benchmark nyata) — trade-off ketahanan untuk 24/7
- Cadangan 2 kartu > 1 kartu mahal (SD card rentan corrupt di Linux headless)

## 8. Statistical Design

### 8.1 Mengapa Wilcoxon, Bukan t-test Biasa

- Data IoU **tidak normal** (terbatas 0–1, sering right-skewed)
- **Paired** karena comparison dilakukan pada gambar yang sama
- Wilcoxon signed-rank = non-parametric → tidak asumsikan normalitas

### 8.2 Mengapa FDR Benjamini-Hochberg

Dengan 5 model × 4 task × 6 level = **120 perbandingan simultan**, family-wise error rate (FWER) Holm-Bonferroni terlalu konservatif. FDR (False Discovery Rate) lebih cocok untuk banyak perbandingan — menjaga proporsi false positive yang diharapkan, bukan zero false positive.
