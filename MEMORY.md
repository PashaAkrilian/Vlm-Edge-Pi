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

## File Penting
- `deliverable/metopen/latex/main.tex` — proposal skripsi 37 halaman (compile bersih)
- `scripts/analysis/fase_a_komparasi.py` — generator Tabel Komparasi Fase A (740 baris)
- `scripts/tuning/qlora_finetune.py` — rewrite total QLoRA (resep resmi Rex-Omni)
- `scripts/eval/results/fase_a/` — 24 JSONL hasil Fase A
- `scripts/eval/results/pelengkap/` — determinisme, model_footprint, yolo_world_tau

## Hasil Utama
- Rex-Omni-3B menang mutlak: QC = 0,6671, menang di 21/21 titik sensitivitas bobot
- Determinisme 30/30 sampel A21 identik
- RQ3: Rex-Omni vs YOLO-World, ΔF1 detection = 0,143, pointing = 0,200
- Rasio ukuran bobot: 313× (Rex-Omni vs YOLO-World)

## CLI Tool Sync
- File ini (`MEMORY.md`) adalah sumber tunggal konteks untuk sync lintas CLI tool (opencode, claude code)
- Update setelah setiap commit besar atau perubahan keputusan desain
- Lihat juga `HANDOFF.md` untuk detail teknis eksekusi

## Last Updated
2026-09-28 — Fase A complete, proposal compile, comparison tables generated
