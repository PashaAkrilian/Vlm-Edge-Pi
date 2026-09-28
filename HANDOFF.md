# Handoff — VLM Edge Jetson

## Eksekusi & Tooling
- **Python**: `python3` (bukan `python` — tidak ada symlink)
- **LaTeX**: `pdflatex` + `biber` (urutan: pdflatex → biber → pdflatex ×2)
- **GPU**: Kaggle T4 (saat ini), target deploy Jetson Nano (2,8 GB RAM)
- **Colab**: Terbukti setara Kaggle (commit `3abedf7`)

## Struktur Directori
```
Vlm Edge Jetson/
├── scripts/
│   ├── analysis/
│   │   ├── fase_a_komparasi.py     # Tabel Komparasi Fase A (740 baris)
│   │   ├── fase_a_tables.py         # Tabel A1/A2a lama
│   │   ├── measure_model_footprint.py
│   │   └── visualisasi_prediksi.py
│   ├── tuning/
│   │   └── qlora_finetune.py        # Rewrite total (833 baris)
│   ├── eval/
│   │   ├── datasets/                # OCR TotalText, dll
│   │   ├── test_harness_local.py    # Test harness
│   │   └── results/
│   │       ├── fase_a/              # 24 JSONL + scenario_registry.jsonl
│   │       └── pelengkap/           # determinisme, footprint, yolo_tau
├── deliverable/metopen/
│   ├── latex/                       # Proposal (main.tex → main.pdf)
│   ├── docs/                        # proposal.md, proposal.pdf, reference-a4.docx
│   └── article/                     # PDF referensi jurnal
├── docs/riset/                      # Desain penelitian, kandidat model, dll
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
python3 scripts/analysis/fase_a_komparasi.py \
    --results-dir scripts/eval/results/fase_a \
    --pelengkap-dir scripts/eval/results/pelengkap \
    --markdown docs/riset/hasil-komparasi-fase-a.md \
    --json /tmp/komparasi.json
```

## Metodologi
- **QC Score**: QC = 0,6·Ā + 0,4·Stabilitas, Stabilitas = 1/(1+CV)
- **CI 95%**: Bootstrap persentil bias-corrected (BC, Efron 1987), B=1000
- **Uji statistik**: Friedman per tugas + Wilcoxon signed-rank (Rex-Omni vs lainnya), koreksi BH-FDR
- **Effect size**: rank-biserial correlation (BERTANDA)
- **Skenario**: 4 tugas (detection, pointing, visual_prompting, OCR) × 5 domain × 5 model

## Keputusan Desain Kunci
- LocateAnything-3B dipensiunkan (tidak ada jalur GGUF)
- InternVL2-2B diwakili InternVL3-2B (satu keluarga, selisih A_bar 0,0075)
- A21 Colab F1 = 0,2633 (sensitivitas robustness)
- Urutan tampil model: rex-omni > qwen2.5-vl > internvl3 > yolo-world > locateanything

## Branch Git
- `docs/kaggle-eksekusi-log-20260902` — branch utama, 39+ commit
- Origin: `https://github.com/PashaAkrilian/Vlm-Edge-Pi.git`

## Next Steps
1. Run Fase A cross-domain (A25–A40) untuk mengisi Tabel A3
2. Fase B: QLoRA fine-tuning di Jetson Nano
3. Fase C: Kuantisasi GGUF
4. Fase D: Evaluasi akhir lintas tugas

## Last Updated
2026-09-28 — Fase A complete, comparison tables generated
