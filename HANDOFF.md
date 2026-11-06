# Handoff — VLM Edge Jetson

## Eksekusi & Tooling
- **Python**: `python3` (bukan `python`)
- **LaTeX**: `pdflatex` + `biber` (urutan: pdflatex → biber → pdflatex ×2)
- **GPU**: Kaggle T4 (saat ini), target deploy Jetson Nano (2,8 GB RAM)
- **Colab**: Terbukti setara Kaggle
- **Cloud GPU**: runPod/vast.ai T4 ~$0.10-0.25/jam
- **Kaggle CLI 2.2.4** (pipx: `/home/pasha/.local/share/pipx/venvs/kaggle/bin/kaggle`):
  - `kaggle kernels run` **TIDAK ADA** → **`kaggle kernels push` = trigger run** (flag `-t/--accelerator`)
  - Log live: `kaggle kernels logs <slug> -f` (tanpa `-f` sering kosong; `-f` = follow →
    bungkus `timeout 25 ... -f | tail`); status: `kaggle kernels status <slug>`
  - List butuh `--page-size 200`; resume = **push ulang konfigurasi SAMA** (checkpoint per-sample pulih)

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
│   └── run_all.py
├── deliverable/metopen/
│   ├── latex/                        # Proposal (main.tex → main.pdf, 38 hal)
│   ├── docs/                         # proposal/ (jalur Word) + tabel-bab4/ (Dokumen_Tabel_Bab4_Lengkap + pecahan Fase0–D)
│   └── article/                      # PDF referensi jurnal
├── docs/riset/                       # Desain penelitian
│   ├── desain-penelitian.md          # DESAIN INI = SUMBER KEBENARAN
│   ├── hasil-komparasi-fase-a.md     # Tabel lengkap dengan angka
│   ├── tabel-komparasi-skeleton.md   # Tabel tanpa angka (review)
│   └── ...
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
Hasil: `main.pdf` (38 halaman, ~466KB)
> **[2026-10-05]** Format mengikuti PDF2 rujukan (`reference/4111421048 Proposal Skrips - Sabrina
> Aziz Auliai.pdf`): tanpa halaman persetujuan pembimbing & Alternatif Judul, daftar isi/gambar/
> tabel saling masuk ToC, bab kapital, caption "Gambar 2.1." tebal+titik, pustaka Harvard + DOI/URL.
> Verifikasi: 0 error, 0 overfull, scan piksel seluruh halaman = 0 konten di luar margin (4/3/3/3 cm).

## Generate Tabel Komparasi
```bash
# Tabel lengkap dengan angka:
python3 scripts/analysis/fase_a_komparasi.py \
    --results-dir scripts/eval/results/fase_a \
    --pelengkap-dir scripts/eval/results/pelengkap \
    --markdown docs/riset/hasil-komparasi-fase-a.md \
    --json /tmp/komparasi.json

# Visualisasi lintas domain (setelah cross-domain jalan):
python3 scripts/analysis/visualisasi_crossdomain.py \
    --results-dir scripts/eval/results/crossdomain \
    --out visualisasi_crossdomain
```

## Run Cross-Domain Evaluation (ALL SAMPLES)
```bash
# SEMUA sampel (~57,888 inference, ~64 jam GPU):
python scripts/eval/run_all_crossdomain.py \
    --output-dir /kaggle/working/crossdomain \
    --n-samples -1 \
    --time-budget-hours 11.5 \
    --kaggle-dataset username/crossdomain-all

# N=200 (lama):
python scripts/eval/run_all_crossdomain.py \
    --output-dir /kaggle/working/crossdomain \
    --n-samples 200 \
    --time-budget-hours 11.5

# Resume domain tertentu (setelah Kaggle timeout):
python scripts/eval/run_all_crossdomain.py --only visdrone --output-dir /kaggle/working/crossdomain

# Penyelesaian (hanya skenario belum selesai):
python scripts/eval/run_all_crossdomain.py --resume-incomplete --output-dir /kaggle/working/crossdomain
```

## Dry-Run Testing
```bash
# Test ALL mode (mock model):
python scripts/eval/run_all_crossdomain.py --dry-run --n-samples -1

# Test domain filter:
python scripts/eval/run_all_crossdomain.py --dry-run --n-samples -1 --only visdrone
```
✅ Dry-run BERHASIL — code jalan dengan mock model, `--only domain` berfungsi.

## Metodologi
- **QC Score**: QC = 0,6·Ā + 0,4·Stabilitas, Stabilitas = 1/(1+CV)
- **CI 95%**: Bootstrap persentil bias-corrected (BC, Efron 1987), B=1000
- **Uji statistik**: Friedman per tugas + Wilcoxon signed-rank (Rex-Omni vs lainnya), koreksi BH-FDR
- **Effect size**: rank-biserial correlation (BERTANDA)
- **Skenario**: 5 domain × 4 model (cross-domain hanya detection)
- **Sampling**: **[KOREKSI 2026-09-30] N=300 per sel** (desain-penelitian.md §7 — sumber kebenaran; A25–A40 SUDAH dijalankan dgn N=300). `run_all_crossdomain.py` (N=200 / ALL ±64 jam GPU) adalah jalur PARALEL yang belum dijalankan & belum disetujui user — jangan dijalankan tanpa keputusan user, hasilnya tidak sebanding dgn A25–A40.
  Justifikasi N=300 berujuk (analisis daya a priori, MDE d_z 0,166): desain-penelitian.md §7.
- **Populasi**: COCO=4,952 | VisDrone=548 | Brain Tumor=1,101 | Carparts=401 | HAM10000=7,470

## Keputusan Desain Kunci
- LocateAnything-3B dipensiunkan (tidak ada jalur GGUF)
- InternVL2-2B diwakili InternVL3-2B (satu keluarga, selisih A_bar 0,0075)
- Cross-domain: 5 domain × 4 model (loos gate: yolo-world, rex-omni, qwen2.5-vl, internvl3)
- `--n-samples -1` = semua sampel per domain (otomatis dari populasi aktual loader)
- Format tabel A1-rinci: Type | Model | Zero-Shot | Score Thresh | R@0,5 | P@0,5 | F1@0,5 | R@0,95 | P@0,95 | F1@0,95 | R@mIoU | P@mIoU | F1@mIoU

## Platform & Kuota
| Platform | GPU | Estimasi Waktu (ALL mode) | Estimasi Biaya | Cocok Untuk |
|---|---|---|---|---|
| Kaggle Free | T4 | 9 jam/minggu → ~7 minggu | $0 | Multi-notebook |
| Kaggle Pro | T4/P100 | 12 jam/minggu → ~5,4 minggu | $10/bulan | 1-2 minggu |
| Colab Pro | T4 | 12 jam/hari → ~5,4 hari | $10/bulan | 1-2 hari |
| runPod/vast.ai | T4 | 24/7 → ~1-3 hari | ~$6-10 | Tercepat |

## Branch Git
- `docs/kaggle-eksekusi-log-20260902` — branch utama, commit aktif (lihat `git log`)
- Origin: `https://github.com/PashaAkrilian/Vlm-Edge-Pi.git`

## Next Steps
1. **A40 resume** (kernel `fase-a-orchestrator-gpu` v16, `only=A40`, budget 11,5 j, RUNNING sejak
   2026-10-05 18:09 UTC) → pantau status → **push ulang konfigurasi sama** utk run 2 (sisa > limit
   12 j) → 300/300 → unduh → `fase_a_komparasi.py --update-doc`
2. **Fase B** — kuantisasi GGUF (kontribusi inti, RQ4). Perbaiki dulu `scripts/gguf/convert.py`
   (mmproj FP16) sebelum B29–B32
3. **Fase C** — QLoRA penuh (`scripts/tuning/qlora_finetune.py`, GPU Kaggle; kernel `scripts/kaggle/fase-c-train/`)
4. **Fase D** — Ketahanan degradasi (setelah pemenang & level kuantisasi final diketahui)
> **JANGAN** jalankan `run_all_crossdomain.py` (jalur paralel N=200/ALL) tanpa keputusan user (K4 di STATUS.md).

## Contingency
Jika kuota GPU habis sebelum Fase C/D selesai, **Fase A+B+Lintas Domain sudah cukup berdiri sendiri** sebagai skripsi komparasi (RQ1–RQ4 terjawab). Fase C & D bersifat penguat.

## Last Updated
2026-11-07 — naskah `deliverable/kapita_selekta/artikel_smds`: build `latexmk -pdf main.tex` (biber otomatis); kit Jetson `deliverable/kapita_selekta/skrip/` (`README_LANJUTAN.md`); status & tabel langkah di `.agent/STATUS.md`;
sebelumnya 2026-10-05 sesi 2 — A40 RESUME kernel v16 (kaidah kaggle CLI: push = run, logs -f); Dokumen Tabel
Bab 4 +1 rujukan artikel/fase (10 hal); Next Steps diluruskan (tanpa cross-domain ALL tanpa keputusan);
sebelumnya 2026-10-05 — Format proposal LaTeX meniru PDF2 (38 hal, 0 error/overfull/overflow, verifikasi piksel)
