# Handoff — VLM Edge Jetson

## Eksekusi & Tooling
- **Python**: `python3` (bukan `python`)
- **LaTeX**: `pdflatex` + `biber` (urutan: pdflatex → biber → pdflatex ×2)
- **GPU**: Kaggle T4 (saat ini), target deploy Jetson Nano (2,8 GB RAM)
- **Colab**: Terbukti setara Kaggle
- **Cloud GPU**: runPod/vast.ai T4 ~$0.10-0.25/jam

## Struktur Directori
```
Vlm Edge Jetson/
├── scripts/
│   ├── analysis/
│   │   ├── fase_a_komparasi.py     # Tabel Komparasi Fase A (740 baris)
│   │   ├── fase_a_tables.py          # Tabel A1/A2a lama
│   │   ├── measure_model_footprint.py
│   │   ├── visualisasi_prediksi.py   # Visualisasi per sampel (tanpa GPU)
│   │   ├── visualisasi_crossdomain.py # Visualisasi lintas domain (BARU)
│   │   └── yolo_world_threshold_dump.py
│   ├── tuning/
│   │   └── qlora_finetune.py        # Rewrite total (833 baris)
│   ├── eval/
│   │   ├── datasets/                 # 5 domain loader
│   │   │   ├── coco_detection.py, coco_pointing.py, coco_visual_prompting.py
│   │   │   ├── ocr_totaltext.py
│   │   │   ├── visdrone_detection.py, brain_tumor_detection.py
│   │   │   ├── carparts_detection.py, ham10000_detection.py
│   │   │   └── _domain.py, base.py
│   │   ├── run_eval.py               # Entry point evaluasi
│   │   ├── run_fase_a.py             # Orchestrator Fase A
│   │   ├── run_all_crossdomain.py    # Orchestrator lintas domain (BARU)
│   │   ├── scenario_matrix.py        # Generator matriks skenario
│   │   ├── scenario_registry.py      # Registry status skenario
│   │   ├── metrics.py                # Aggregate F1, match_predictions
│   │   ├── checkpoint.py             # Resumable checkpoint
│   │   ├── kaggle_checkpoint.py      # Kaggle dataset sync
│   │   ├── time_budget.py            # Anti-timeout
│   │   ├── test_harness_local.py     # Test harness
│   │   └── results/
│   │       ├── fase_a/               # 24 JSONL (A1-A24 selesai)
│   │       └── pelengkap/            # determinisme, footprint, tau
│   ├── analysis/visualisasi_prediksi.py
│   ├── gguf/                         # GGUF quantization scripts
│   ├── kaggle/                       # Kaggle kernel wrappers
│   └── run_all.py
├── deliverable/metopen/
│   ├── latex/                        # Proposal (main.tex → main.pdf)
│   ├── docs/                         # proposal.md, proposal.pdf, reference-a4.docx
│   └── article/                      # PDF referensi jurnal
├── docs/riset/                       # Desain penelitian
│   ├── desain-penelitian.md          # DESAIN INI = SUMBER KEBENARAN
│   ├── hasil-komparasi-fase-a.md     # Tabel lengkap dengan angka
│   ├── tabel-komparasi-skeleton.md   # Tabel tanpa angka (review)
│   ├── kandidat-model-jetson.md
│   ├── pemilihan-model.md
│   ├── pilihan-judul.md
│   ├── rencana-eksekusi.md
│   ├── riset-uav-jetson-nano.md
│   ├── rujukan-teknik-komparasi.md
│   └── skema-evaluasi.md
└── deliverable/metopen/latex/referensi.bib
```

## Kompilasi Proposal
```bash
cd deliverable/metopen/latex/
pdflatex -interaction=nonstopmode main.tex
biber main
pdflatex -interaction=nonstopmode main.tex
pdflatex -interaction=nonstopmode main.tex
```
Hasil: `main.pdf` (37 halaman, ~449KB)

## Generate Tabel Komparasi
```bash
# Tabel lengkap dengan angka:
python3 scripts/analysis/fase_a_komparasi.py \
    --results-dir scripts/eval/results/fase_a \
    --pelengkap-dir scripts/eval/results/pelengkap \
    --markdown docs/riset/hasil-komparasi-fase-a.md \
    --json /tmp/komparasi.json

# Tabel skeleton tanpa angka:
cat docs/riset/tabel-komparasi-skeleton.md

# Visualisasi lintas domain (setelah cross-domain jalan):
python3 scripts/analysis/visualisasi_crossdomain.py \
    --results-dir scripts/eval/results/crossdomain \
    --out visualisasi_crossdomain
```

## Run Cross-Domain Evaluation
```bash
# Kaggle (Pro atau Free dengan multi-notebook):
python scripts/eval/run_all_crossdomain.py \
    --output-dir /kaggle/working/crossdomain \
    --kaggle-dataset username/crossdomain-eval \
    --n-samples 200 \
    --time-budget-hours 11.5

# Resume domain tertentu:
python scripts/eval/run_all_crossdomain.py --only visdrone

# Penyelesaian (hanya skenario belum selesai):
python scripts/eval/run_all_crossdomain.py --resume-incomplete

# Jalankan visualisasi setelah selesai:
python scripts/analysis/visualisasi_crossdomain.py \
    --results-dir scripts/eval/results/crossdomain
```

## Metodologi
- **QC Score**: QC = 0,6·Ā + 0,4·Stabilitas, Stabilitas = 1/(1+CV)
- **CI 95%**: Bootstrap persentil bias-corrected (BC, Efron 1987), B=1000
- **Uji statistik**: Friedman per tugas + Wilcoxon signed-rank (Rex-Omni vs lainnya), koreksi BH-FDR
- **Effect size**: rank-biserial correlation (BERTANDA)
- **Skenario**: 5 domain × 4 model × 4 tugas (cross-domain hanya detection)
- **Sampling**: N=200 per domain (desain baru), disjoint antar fase (offset berbeda)

## Keputusan Desain Kunci
- LocateAnything-3B dipensiunkan (tidak ada jalur GGUF)
- InternVL2-2B diwakili InternVL3-2B (satu keluarga, selisih A_bar 0,0075)
- Cross-domain: 5 domain × 4 model (loos gate: yolo-world, rex-omni, qwen2.5-vl, internvl3)
- N=200 per domain (bukan 300) untuk cross-domain
- Format tabel A1-rinci: Type | Model | Zero-Shot | Score Thresh | R@0,5 | P@0,5 | F1@0,5 | R@0,95 | P@0,95 | F1@0,95 | R@mIoU | P@mIoU | F1@mIoU

## Platform & Kuota
| Platform | GPU | Waktu | Estimasi Biaya | Cocok Untuk |
|---|---|---|---|---|
| Kaggle Free | T4 | 9 jam/minggu | $0 | Multi-notebook (1-2 minggu) |
| Kaggle Pro | T4/P100 | 12 jam/minggu | $10/bulan | 1-2 hari |
| Colab Pro | T4 | 12 jam/hari | $10/bulan | 2-4 jam |
| runPod/vast.ai | T4 | 24/7 | ~$0.10-0.25/jam | Tercepat (~$20) |

## Branch Git
- `docs/kaggle-eksekusi-log-20260902` — branch utama, commit aktif
- Origin: `https://github.com/PashaAkrilian/Vlm-Edge-Pi.git`

## Next Steps
1. **Jalankan cross-domain** di platform GPU (Kaggle Pro / Colab Pro / runPod)
2. **Generate visualisasi** dengan `visualisasi_crossdomain.py`
3. **Update proposal** jika cross-domain mengubah hasil signifikan
4. **Fase B** — QLoRA fine-tuning (`scripts/tuning/qlora_finetune.py`)
5. **Fase C** — Kuantisasi GGUF
6. **Fase D** — Ketahanan degradasi

## Contingency
Jika kuota GPU habis sebelum Fase C/D selesai, **Fase A+B+Lintas Domain sudah cukup berdiri sendiri** sebagai skripsi komparasi (RQ1–RQ4 terjawab). Fase C & D bersifat penguat.

## Last Updated
2026-09-29 — Cross-domain scripts created, visualization framework ready, ready to run
