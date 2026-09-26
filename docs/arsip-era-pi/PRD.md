# PRD — Product Requirements Document

> ⚠️ **DOKUMEN ERA RASPBERRY PI — SEBAGIAN SUDAH TIDAK BERLAKU (penanda 2026-09-26).**
> Ditulis sebelum target hardware diganti ke **NVIDIA Jetson Nano B01** (keputusan
> 2026-08-24, perangkat sudah dibeli). Alasan & prinsip teknisnya sebagian besar masih
> relevan, tetapi **angka dan spesifikasi perangkat di dalamnya mengacu ke Raspberry Pi 5
> (8 GB, CPU Cortex-A76) — BUKAN Jetson Nano B01 (4 GB shared, Cortex-A57 + GPU Maxwell)**.
> Sumber kebenaran terkini: `docs/riset/desain-penelitian.md` dan `docs/panduan/jetson-nano.md`.
> Dipertahankan apa adanya sebagai jejak keputusan, bukan untuk dirujuk sebagai spesifikasi.

> Dokumen persyaratan produk untuk proyek skripsi: **Kompresi VLM Grounding untuk
> Raspberry Pi 5**. Dibuat 2026-08-20.

---

## 1. Product Vision

Membangun pipeline end-to-end yang membuktikan secara empiris: **VLM grounding 3B parameter bisa dikompresi ke format GGUF dan berjalan di Raspberry Pi 5 8GB dengan degradasi akurasi yang terukur secara statistik**, sambil mempertahankan kemampuan multi-task (detection, pointing, visual prompting, OCR).

## 2. Goals & Non-Goals

### 2.1 Goals (Harus Tercapai)

| ID | Goal | Metrik Keberhasilan |
|---|---|---|
| G1 | Seleksi model terbaik dari 5 kandidat | 1 pemenang Pareto teridentifikasi |
| G2 | Kompresi model pemenang ke 6 level GGUF | 6 file GGUF berhasil dikonversi |
| G3 | Evaluasi akurasi lintas task | mAP/F1 terhitung untuk 4 task × 6 level |
| G4 | Analisis statistik ketat | p-value, effect size, CI, FDR terlapor |
| G5 | Bundle deploy siap | `bundle.tar.gz` bisa dijalankan di Pi (simulasi) |
| G6 | Dokumentasi lengkap | Semua dokumen di `docs/` terisi & konsisten |

### 2.2 Non-Goals (Tidak Dikerjakan)

| ID | Non-Goal | Alasan |
|---|---|---|
| NG1 | Eksekusi hardware fisik | Pi belum dibeli; TA = koding & evaluasi saja |
| NG2 | Benchmark latency di Pi riil | Tidak ada hardware; pakai estimasi teoretis |
| NG3 | Fine-tuning semua 5 model | Hanya pemenang Pareto yang di-tune |
| NG4 | Real-time detection di Kaggle | Kaggle = evaluasi, bukan production |
| NG5 | Deploy ke production server | Skripsi, bukan produk komersial |

## 3. User Stories

### 3.1 Primary User: Mahasiswa (Peneliti)

| ID | User Story | Acceptance Criteria |
|---|---|---|
| US1 | Saya ingin menjalankan evaluasi 5 model pada 4 task sehingga saya tahu model mana yang terbaik | Hasil tersimpan di JSONL, F1@IoU=0.5 terhitung untuk semua kombinasi |
| US2 | Saya ingin mengompresi model pemenang ke 6 level GGUF sehingga saya tahu level mana yang optimal | 6 file GGUF berhasil dibuat, ukuran & latensi tercatat |
| US3 | Saya ingin hasil evaluasi bisa di-resume jika session Kaggle timeout | Resume tanpa inferensi ulang; manifest terupdate |
| US4 | Saya ingin analisis statistik yang ketat sehingga hasil saya bisa dipertahankan di seminar | Wilcoxon, Holm, FDR, effect size, CI semua terlapor |
| US5 | Saya ingin bundle deploy siap sehingga saya bisa mendemonstrasikan di Pi nanti | `bundle.tar.gz` berisi GGUF + mmproj + script |

### 3.2 Secondary User: Reviewer/Dosen

| ID | User Story | Acceptance Criteria |
|---|---|---|
| US6 | Saya ingin melihat reproduced numbers dari paper asli Rex-Omni | Kalibrasi harness menunjukkan selisih ≤0.5% dari angka paper |
| US7 | Saya ingin memahami metodologi tanpa baca seluruh kode | `docs/riset/desain-penelitian.md` lengkap + `docs/arsip-era-pi/Architecture.md` jelas |
| US8 | Saya ingin tahu apakah temuan ini generalis lintas model | 5 model diuji, bukan 1; task coverage dilaporkan |

## 4. Functional Requirements

### 4.1 Fase A — Seleksi Model

| ID | Requirement | Priority |
|---|---|---|
| FR-A1 | Load 5 model dari Hugging Face (auto-detect GPU/TPU/CPU) | P0 |
| FR-A2 | Inferensi 4 task × 5 model pada subset 300 gambar/task | P0 |
| FR-A3 | Hitung mAP, F1@IoU=0.5, F1@IoU=0.95, latency, RAM | P0 |
| FR-A4 | Output per-gambar ke JSONL (append-only) | P0 |
| FR-A5 | Upload JSONL + manifest ke Kaggle Dataset tiap ~25 sampel | P0 |
| FR-A6 | Hitung Pareto frontier (akurasi × latensi × ukuran × RAM) | P1 |
| FR-A7 | Identifikasi pemenang Pareto secara otomatis | P1 |

### 4.2 Fase B — Kompresi

| ID | Requirement | Priority |
|---|---|---|
| FR-B1 | Konversi model pemenang ke 6 level GGUF | P0 |
| FR-B2 | Evaluasi 6 level × 4 task pada subset 500 gambar/task (OCR 200) | P0 |
| FR-B3 | Bandingkan degradasi akurasi per level | P0 |
| FR-B4 | Analisis sensitivitas task terhadap kuantisasi | P1 |

### 4.3 Fase C — Tuning QLoRA

| ID | Requirement | Priority |
|---|---|---|
| FR-C1 | Fine-tune model pemenang dengan QLoRA (NF4) | P0 |
| FR-C2 | Resume per epoch via `resume_from_checkpoint` | P0 |
| FR-C3 | Evaluasi 2×2 design (FP16/Q4 × untuned/tuned) | P0 |
| FR-C4 | Two-Way RM-ANOVA untuk analisis interaksi | P1 |

### 4.4 Fase D — Bundle Deploy

| ID | Requirement | Priority |
|---|---|---|
| FR-D1 | Generate `bundle.tar.gz` (GGUF + mmproj + script setup) | P0 |
| FR-D2 | `setup_pi.sh` otomatis install dependencies | P1 |
| FR-D3 | Validasi bundle bisa dijalankan di simulasi Pi (ARM64 QEMU) | P2 |

## 5. Non-Functional Requirements

| ID | Requirement | Metrik |
|---|---|---|
| NFR-1 | Checkpoint/resume | Resume < 5 detik; tidak ada inferensi ulang |
| NFR-2 | Reproducibilitas | Seed tetap; hash dataset tercatat |
| NFR-3 | Statistical rigor | α=0.05, power ≥ 0.8, N ≥ 365 |
| NFR-4 | Fairness | Prompt sama; parsing dinormalisasi; resolusi native + kontrol 640×640 |
| NFR-5 | Documentation | Semua keputusan ada di `docs/`; istilah teknis tetap asli |
| NFR-6 | Bahasa | Seluruh dokumen Bahasa Indonesia |
| NFR-7 | No hardware during TA | Tidak beli/eksekusi Pi sampai Fase A+B selesai |

## 6. Data Requirements

### 6.1 Input

| Data | Sumber | Format |
|---|---|---|
| Model weights | Hugging Face Hub | `.safetensors` |
| Eval datasets | `Mountchicken/Rex-Omni-EvalData` (HF mirror) | Image + JSON |
| Training data (QLoRA) | COCO 2017 (`awsaf49/coco-2017-dataset`) | Image + JSON |

### 6.2 Output

| Data | Format | Lokasi |
|---|---|---|
| Eval results | JSONL | Kaggle Dataset privat |
| Progress manifest | JSON | Kaggle Dataset privat |
| Model artifacts | `.gguf`, `.safetensors` | Kaggle Dataset privat |
| Statistical report | Markdown | `docs/` |
| Bundle deploy | `.tar.gz` | `data/bundles/` |

## 7. Constraints

| Constraint | Dampak | Mitigasi |
|---|---|---|
| Kaggle session timeout (±12 jam) | Evaluasi terputus | JSONL append + manifest resume |
| Kaggle TPU session limit (1) | Tidak bisa parallel TPU | Tunggu slot; fallback GPU/CPU |
| RAM laptop 5.2GB | Konversi GGUF lokal tidak feasible | Konversi di Kaggle CPU-only |
| Tidak ada hardware Pi | Tidak bisa benchmark real | Estimasi teoretis (FLOPs × ARM efficiency) |
| Waktu terbatas | Tidak bisa evaluasi full dataset | Subset 300–500 gambar + power analysis |
| Budget terbatas | Tidak bisa beli GPU sendiri | Kaggle gratis |

## 8. Success Criteria

| Kriteria | Metrik | Target |
|---|---|---|
| Model terbaik teridentifikasi | 1 pemenang Pareto | Tercapai |
| Kompresi berhasil | 6 GGUF terkonversi | Tercapai |
| Analisis statistik valid | p-value + effect size + CI | p < 0.05 pada ≥3 level |
| Bundle deploy valid | Bisa run di simulasi | Tanpa error |
| Angka paper tereproduksi | Selisih ≤ 0.5% | Tercapai |
| Dokumentasi lengkap | Semua doc terisi | Tercapai |

## 9. Milestones

| Fase | Output | Estimasi Waktu |
|---|---|---|
| Fase A | Seleksi model + pemenang Pareto | 1–2 minggu |
| Fase B | Kompresi 6 level + evaluasi | 1–2 minggu |
| Fase C | QLoRA tuning + analisis interaksi | 1 minggu |
| Fase D | Bundle deploy + dokumentasi | 3–5 hari |
| **Total** | **Skripsi selesai** | **4–6 minggu** |

> **Contingency**: Fase A+B saja sudah cukup sebagai skripsi defensibel
> (komparasi kuantisasi lintas task, tanpa tuning).
