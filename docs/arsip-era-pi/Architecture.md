# Architecture — Arsitektur Teknis Sistem

> ⚠️ **DOKUMEN ERA RASPBERRY PI — SEBAGIAN SUDAH TIDAK BERLAKU (penanda 2026-09-26).**
> Ditulis sebelum target hardware diganti ke **NVIDIA Jetson Nano B01** (keputusan
> 2026-08-24, perangkat sudah dibeli). Alasan & prinsip teknisnya sebagian besar masih
> relevan, tetapi **angka dan spesifikasi perangkat di dalamnya mengacu ke Raspberry Pi 5
> (8 GB, CPU Cortex-A76) — BUKAN Jetson Nano B01 (4 GB shared, Cortex-A57 + GPU Maxwell)**.
> Sumber kebenaran terkini: `docs/riset/desain-penelitian.md` dan `docs/panduan/jetson-nano.md`.
> Dipertahankan apa adanya sebagai jejak keputusan, bukan untuk dirujuk sebagai spesifikasi.

> Dokumen arsitektur teknis proyek skripsi: kompresi VLM grounding untuk Raspberry Pi 5.
> Seluruh dokumen proyek menulis dalam Bahasa Indonesia; istilah teknis tetap asli.

---

## 1. Overview

```
┌─────────────────────────────────────────────────────────────┐
│                     KAGGLE (Cloud)                           │
│                                                             │
│  ┌──────────┐   ┌──────────┐   ┌──────────┐               │
│  │ Kernel A  │   │ Kernel B  │   │ Kernel C  │               │
│  │ Seleksi   │   │ Kompresi  │   │ Tuning    │               │
│  │ (GPU/TPU) │   │ (CPU/GPU) │   │ (GPU)     │               │
│  └─────┬────┘   └─────┬────┘   └─────┬────┘               │
│        │              │              │                      │
│        ▼              ▼              ▼                      │
│  ┌─────────────────────────────────────────┐               │
│  │         Kaggle Dataset Privat           │               │
│  │    (JSONL append-only + manifest)        │               │
│  └─────────────────────────────────────────┘               │
└─────────────────────────────────────────────────────────────┘
                          │
                          │ (bundle.tar.gz)
                          ▼
┌─────────────────────────────────────────────────────────────┐
│               RASPBERRY PI 5 8GB (Edge)                     │
│                                                             │
│  ┌──────────┐   ┌──────────┐   ┌──────────┐               │
│  │ llamacpp  │   │ OpenCV    │   │ PID       │               │
│  │ server    │──▶│ Tracker   │──▶│ Controller│               │
│  │ (GGUF)    │   │ (CSRT)    │   │           │               │
│  └──────────┘   └──────────┘   └─────┬────┘               │
│       ▲                               │                     │
│       │ (keyframe)                    ▼                     │
│  ┌──────────┐                ┌──────────────┐              │
│  │ Camera   │                │ Servo HAT    │              │
│  │ Module 3 │                │ (Pan-Tilt)   │              │
│  │ IMX708   │                └──────────────┘              │
│  └──────────┘                                               │
└─────────────────────────────────────────────────────────────┘
```

## 2. Layer Arsitektur

### 2.1 Layer 1 — Komputasi Model (Kaggle)

| Komponen | Teknologi | Fungsi |
|---|---|---|
| **Runtime** | Kaggle Notebook (Python 3.10+, GPU T4/P100) | Eksekusi inferensi & training |
| **Framework** | Hugging Face Transformers + PEFT (QLoRA) | Load model, fine-tuning |
| **Konversi** | `transformers` → GGUF (llama.cpp converter) | Konversi model ke format edge |
| **Evaluasi** | Custom eval harness (JSONL output) | Hitung mAP, IoU, latensi, RAM |

**Auto-detect runtime**: kernel mendeteksi GPU/TPU/CPU secara otomatis:
- GPU (T4/P100) → default, FP16/BF16
- TPU v4-8 → JAX/PyTorch XLA
- CPU → fallback GGUF conversion only

### 2.2 Layer 2 — Persistensi (Kaggle Dataset)

| Komponen | Format | Fungsi |
|---|---|---|
| **Output eval** | JSONL (append-only) | 1 baris per gambar, semua metrik |
| **Manifest** | JSON | Progress tracker: total, selesai, gagal, timestamp |
| **Model artifacts** | `.safetensors` / `.gguf` | Model hasil training/konversi |

**Resume mechanism**: saat kernel dijalankan ulang, baca manifest → skip sample_id yang sudah selesai → lanjut dari yang terakhir.

### 2.3 Layer 3 — Deployment (Raspberry Pi 5)

| Komponen | Teknologi | Fungsi |
|---|---|---|
| **Inference server** | `llama-server` (llama.cpp) | Jalankan model GGUF + mmproj |
| **Vision pipeline** | OpenCV 4.x + libcamera | Capture CM3 30 FPS, preprocessing |
| **Tracker** | CSRT / ByteTrack | Melacak objek antar keyframe (30 FPS) |
| **Segmentasi** | MobileSAM (opsional) | Segmentasi ROI lokal |
| **Kontrol** | PID controller + RPi.GPIO | Output servo pan-tilt |
| **OS** | Raspberry Pi OS Lite 64-bit | Headless, hemat RAM |

### 2.4 Layer 4 — Hardware (Physical)

| Komponen | Spesifikasi |
|---|---|
| CPU | BCM2712, 4× Cortex-A76 @2.4GHz (OC 2.8GHz) |
| RAM | 8GB LPDDR4X |
| Kamera | Camera Module 3 (IMX708, PDAF, 12MP) |
| Aktuator | Motor/Servo HAT + Pan-Tilt bracket |
| Storage | SanDisk Extreme 64GB A2 ×2 |

## 3. Data Flow

### 3.1 Evaluasi (Kaggle)

```
Input: dataset JSONL + image
  │
  ▼
Load model (FP16 / GGUF Q8/Q5/Q4)
  │
  ▼
For each sample:
  ├─ Load image + text prompt
  ├─ Inference → raw output (tokens)
  ├─ Parse output → normalized [ymin,xmin,ymax,xmax] (0–1000)
  ├─ Compute: IoU, precision, recall, F1, latency, RAM
  └─ Append 1 baris ke JSONL
  │
  ▼
Upload JSONL + manifest ke Kaggle Dataset (tiap ~25 sampel)
```

### 3.2 Pipeline Edge (Raspberry Pi)

```
Camera CM3 30 FPS
  │
  ├─▶ OpenCV Capture + Preprocess
  │       │
  │       ▼
  │   [VLM Keyframe] ◀── N detik / target hilang / instruksi baru
  │       │                     (llama-server, ±30-90 detik)
  │       ▼
  │   Koordinat box [ymin,xmin,ymax,xmax]
  │       │
  │       ▼
  │   [CSRT Tracker] ◀── 30 FPS
  │       │
  │       ▼
  │   PID Controller
  │       │
  │       ▼
  │   Servo HAT → Pan-Tilt Motor
  │
  └─▶ (MobileSAM opsional: segmentasi dalam ROI)
```

## 4. Dependency Stack

### 4.1 Kaggle (Development)

```
Python 3.10+
├── transformers >= 4.40
├── peft >= 0.10 (QLoRA)
├── bitsandbytes (NF4 quantization)
├── accelerate
├── torch (CUDA)
├── safetensors
├── datasets
├── numpy, pandas
├── scipy (stats tests)
└── pycocotools (evaluasi COCO)
```

### 4.2 Raspberry Pi (Production)

```
Raspberry Pi OS Lite 64-bit
├── llama.cpp (build from source, OpenBLAS/NEON)
├── OpenCV 4.x (with contrib)
├── libcamera
├── Python 3.11+
├── RPi.GPIO / gpiozero
├── zram-tools
└── ByteTrack / MobileSAM (opsional)
```

## 5. Security & Isolation

| Aspek | Implementasi |
|---|---|
| **Data isolation** | Kaggle Dataset bersifat **privat** — tidak public |
| **No secrets in code** | API key HF/Kaggle pakai environment variable, bukan hardcoded |
| **Model access** | Rex-Omni-EvalData via HF mirror di kernel, bukan download manual |
| **No production credentials** | Tidak ada API key yang di-commit ke repo |
| **File permissions** | `scripts/` executable, `data/` read-write, `docs/` read-only |

## 6. Scaling Considerations

| Aspek | Saat Ini | Skala Masa Depan |
|---|---|---|
| Evaluasi | 1 kernel Kaggle serial | Parallel multi-kernel per model |
| Model | 1 model per run | Batch semua model dalam 1 kernel |
| Dataset | Subset 300–500 gambar | Full COCO 5K / LVIS |
| Deploy | 1 Pi | Multi-Pi fleet (edge cluster) |

## 7. Failure Modes & Recovery

| Kegagalan | Dampak | Recovery |
|---|---|---|
| Kaggle session timeout | Evaluasi terputus di tengah | Resume via manifest (skip sample_id selesai) |
| GPU OOM | Model tidak muat | Fallback ke CPU + GGUF (Q4_K_M) |
| GGUF conversion gagal | Model tidak bisa di-deploy | Plan B: GPTQ/AWQ/NF4 via HF Transformers |
| JSONL corrupt | Data hasil hilang | Append-only + backup di Kaggle Dataset |
| Pi SD card corrupt | Model + OS hilang | Restore dari cadangan (SanDisk Extreme ×2) |
| Servo feedback noise | Pan-tilt tidak stabil | Kalibrasi PID + low-pass filter |
