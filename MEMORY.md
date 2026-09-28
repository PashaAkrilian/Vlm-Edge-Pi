# Project Memory — VLM Edge Jetson

## Proyek
Studi eksperimental degradasi akurasi kuantisasi GGUF pada model Vision-Language Grounding lintas-tugas untuk perangkat edge berbatas memori (Jetson Nano).

## Judul Final
"Komparasi Model Vision-Language Grounding dan Degradasi Akurasi Kuantisasi GGUF Lintas Tugas untuk Perangkat Edge Berbatas Memori"

## Model yang Digunakan
| Model | Status | Jalur Deploy |
|---|---|---|
| Rex-Omni-3B | 🏆 Pemenang Fase A | GGUF (llama.cpp) |
| Qwen2.5-VL-3B | LOLOS | GGUF (llama.cpp) |
| InternVL3-2B | LOLOS | GGUF resmi (1,46 GB) |
| YOLO-World S | GUGUR (cakupan 2/4) | ringan (bukan GGUF) |
| LocateAnything-3B | GUGUR (tidak ada jalur deploy) | — |
| InternVL2-2B | Diwakili InternVL3-2B | — |

## Fase A — Status
- **24/24 skenario N=300 selesai** (A1–A24)
- Cross-domain tambahan A25–A40 (VisDrone, Brain Tumor, Carparts, HAM10000) — **belum di-run**
- Metode: QC = 0,6·Ā + 0,4·Stabilitas, Stabilitas = 1/(1+CV)
- Bootstrap CI 95% (B=1000), Friedman per tugas + Wilcoxon BH-FDR

## Fase Lintas Domain (Cross-Domain) — Baru Dibuat
- **Script**: `scripts/eval/run_all_crossdomain.py` — orchestrator 5 domain × 4 model × N=200
- **Visualisasi**: `scripts/analysis/visualisasi_crossdomain.py` — bar chart, heatmap, radar, monitoring dashboard HTML
- **Tabel A3**: format Rex-Omni (Type | Model | Zero-Shot | ... | R@0,5 | P@0,5 | F1@0,5 | ... R@mIoU)
- **Status**: Script sudah siap, BELUM dijalankan (butuh GPU)
- **Jalankan di**: Kaggle Pro / Colab Pro / runPod
- **Command**: `python scripts/eval/run_all_crossdomain.py --n-samples 200 --time-budget-hours 11.5`
- **Total inference**: 20 sel × 200 sampel = 4,000

## Literatur Scopus (Direkomendasikan)
- **Jiang et al. (2026), CVPR** — Rex-Omni: Detect Anything via Next Point Prediction (arXiv:2510.12798)
- **Shin et al. (2026), ICML Workshop** — Rethinking Small VLM Quantization (arXiv:2607.08029) — component-wise quantization di Jetson
- **Egashira et al. (2025), ICML** — Mind the Gap: A Practical Attack on GGUF Quantization (PMLR 267)
- **Abdelkader et al. (2026), Scientific Reports** — Cross-domain eval methods (metode Tabel A3)

## File Penting
- `deliverable/metopen/latex/main.tex` — proposal skripsi 37 halaman (compile bersih)
- `scripts/analysis/fase_a_komparasi.py` — generator Tabel Komparasi Fase A (740 baris)
- `scripts/analysis/visualisasi_prediksi.py` — visualisasi prediksi per sampel (tanpa GPU)
- `scripts/analysis/visualisasi_crossdomain.py` — visualisasi lintas domain (baru)
- `scripts/eval/run_all_crossdomain.py` — orchestrator lintas domain (baru)
- `scripts/tuning/qlora_finetune.py` — rewrite total QLoRA (resep resmi Rex-Omni)
- `scripts/eval/results/fase_a/` — 24 JSONL hasil Fase A
- `scripts/eval/results/pelengkap/` — determinisme, model_footprint, yolo_world_tau
- `docs/riset/hasil-komparasi-fase-a.md` — tabel komparasi lengkap (dengan angka)
- `docs/riset/tabel-komparasi-skeleton.md` — tabel tanpa angka (untuk review struktur)

## Hasil Utama
- Rex-Omni-3B menang mutlak: QC = 0,6671, menang di 21/21 titik sensitivitas bobot
- Determinisme 30/30 sampel A21 identik
- RQ3: Rex-Omni vs YOLO-World, ΔF1 detection = 0,143, pointing = 0,200
- Rasio ukuran bobot: 313× (Rex-Omni vs YOLO-World)

## CLI Tool Sync
- File ini (`MEMORY.md`) adalah sumber tunggal konteks untuk sync lintas CLI tool (opencode, claude code)
- Update setelah setiap commit besar atau perubahan keputusan desain
- Lihat juga `HANDOFF.md` untuk detail teknis eksekusi
- `HANDOFF.md` berisi: struktur direktori, cara compile, cara generate tabel, keputusan desain

## Langkah Selanjutnya
1. **Jalankan cross-domain** di Kaggle Pro / Colab Pro / runPod (`scripts/eval/run_all_crossdomain.py`)
2. **Visualisasi** — jalankan `scripts/analysis/visualisasi_crossdomain.py` setelah data tersedia
3. **Fase B** — QLoRA fine-tuning di Jetson Nano (menggunakan `scripts/tuning/qlora_finetune.py`)
4. **Update proposal** — jika cross-domain mengubah hasil signifikan

## Last Updated
2026-09-29 — Cross-domain scripts created, visualization framework ready, ready to run
