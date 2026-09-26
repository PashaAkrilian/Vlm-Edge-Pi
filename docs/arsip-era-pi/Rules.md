# Rules — Aturan Coding & Constraint

> Aturan yang mengikat seluruh kode dan dokumen dalam proyek ini. Semua contributor
> (manusia & AI) wajib mengikuti aturan ini.

---

## 1. General Rules

| ID | Aturan | Penjelasan |
|---|---|---|
| R1 | **Bahasa Indonesia untuk dokumen** | Semua `.md` di `docs/` ditulis dalam Bahasa Indonesia. Istilah teknis lazim (mAP, GGUF, IoU) tetap asli. |
| R2 | **Bahasa Inggris untuk kode** | Semua variabel, fungsi, komentar kode, dan commit message dalam Bahasa Inggris. |
| R3 | **Jangan sentuh `scripts/` tanpa persetujuan** | Scaffold kode hanya dibuat saat user secara eksplisit meminta. |
| R4 | **Satu file, satu tanggung jawab** | Jangan campur eval logic dan deployment logic dalam satu file. |
| R5 | **Dokumentasi dulu, kode kemudian** | Setiap fitur baru: buat/baca dokumen desain terlebih dahulu. |

## 2. Coding Standards

### 2.1 Python

| ID | Aturan | Contoh |
|---|---|---|
| P1 | **Python 3.10+** | `match/case`, type hints (`list[str]`, `X \| Y`) |
| P2 | **Black formatter** | `line-length = 88`, default settings |
| P3 | **No commented-out code** | Hapus atau pakai `# TODO:` dengan alasan |
| P4 | **Minimal imports** | Jangan import library yang tidak dipakai |
| P5 | **Type hints di semua fungsi publik** | `def parse_output(raw: str) -> list[dict]:` |
| P6 | **f-string untuk string formatting** | `f"IoU = {iou:.4f}"` bukan `"IoU = %.4f" % iou` |
| P7 | **Pathlib untuk file paths** | `Path("data/results/") / filename` bukan `os.path.join(...)` |
| P8 | **logging, bukan print** | `logging.info(...)`, `logging.error(...)` untuk semua output |
| P9 | **No global state** | Fungsi harus independently testable; config via argument/kwargs |
| P10 | **Early return** | Hindari nesting dalam; guard clause di awal fungsi |

### 2.2 File & Naming

| ID | Aturan | Contoh |
|---|---|---|
| F1 | **snake_case untuk semua nama file & variabel** | `eval_coco.py`, `parse_output()` |
| F2 | **Suffix deskriptif untuk file output** | `results_coco_rexomni_q4km.jsonl` |
| F3 | **Prefix numerik untuk script urut** | `01_select_model.py`, `02_compress.py` |
| F4 | **Tidak ada spasi atau karakter khusus di filename** | ❌ `eval coco results.py` ✅ `eval_coco_results.py` |
| F5 | **Dataset ID pakai snake_case** | `coco_val2017`, `lvis_v1_val`, `refcocog_test` |

### 2.3 Git

| ID | Aturan |
|---|---|
| G1 | Branch `main` = stabil; `dev` = active development |
| G2 | Commit message: `type(scope): description` (conventional commits) |
| G3 | Jangan commit secrets, API keys, atau model weights besar |
| G4 | `.gitignore` termasuk: `*.gguf`, `*.safetensors`, `__pycache__/`, `.env`, `data/results/` |
| G5 | PR sebelum merge ke `main`; review minimal 1× |

## 3. Project Structure Rules

```
Vlm Edge Pi/
├── artikel/              # Paper PDFs + README.md index
├── data/
│   ├── bundles/          # Output: bundle.tar.gz untuk Pi
│   └── results/          # Output: JSONL hasil evaluasi
├── docs/                 # Dokumentasi (Bahasa Indonesia)
│   ├── Architecture.md
│   ├── Design.md
│   ├── PRD.md
│   ├── Rules.md
│   ├── Schema.md
│   ├── desain-penelitian.md
│   ├── panduan-raspberry-pi.md
│   └── pemilihan-model.md
├── scripts/
│   ├── eval/             # Evaluasi (belum dibuat)
│   ├── gguf/             # Konversi GGUF (belum dibuat)
│   ├── deploy/           # Bundle builder (belum dibuat)
│   └── kaggle/           # Kernel Kaggle
│       ├── rex-omni-baseline/
│       └── push.sh
├── .agent/HANDOFF.md
├── .agent/MEMORY.md
├── .agent/PROGRESS.md
└── README.md
```

| ID | Aturan |
|---|---|
| S1 | Jangan pindahkan file antar folder tanpa update semua rujukan |
| S2 | `docs/` = dokumentasi manusiawi; `scripts/` = kode; `data/` = output |
| S3 | File di `artikel/` = PDF paper; jangan simpan kode di sana |
| S4 | `.agent/MEMORY.md` hanya di-update saat ada keputusan jangka panjang |
| S5 | `.agent/HANDOFF.md` di-update di akhir setiap sesi kerja |

## 4. Evaluation Rules

| ID | Aturan | Alasan |
|---|---|---|
| E1 | **Seed tetap = 42** | Reproducibilitas |
| E2 | **Warmup 5 run, median 5 run** | Eliminasi noise pertama kali |
| E3 | **RAM di-sample per 50ms** | Akurat tapi tidak terlalu overhead |
| E4 | **Parse failure → IoU = 0** | Konservatif; jangan asumsikan benar |
| E5 | **Normalisasi ke [0, 1000]** | Fairness antar model |
| E6 | **Resolusi native + kontrol 640×640** | Fairness + robustness test |
| E7 | **Prompt semantik sama** | Kontrol variabel; chat template native per model |
| E8 | **Sampling disjoint antar fase** | Cegah double-dipping |
| E9 | **Kalibrasi harness sebelum evaluasi** | Pastikan pipeline benar |
| E10 | **Upload tiap ~25 sampel** | Loss minimal saat timeout |

## 5. Statistical Rules

| ID | Aturan |
|---|---|
| ST1 | α = 0.05 untuk semua test |
| ST2 | Power analysis: N ≥ 365 (power 0.8, dz = 0.15) |
| ST3 | Wilcoxon signed-rank untuk paired comparison (non-parametric) |
| ST4 | Koreksi Holm-Bonferroni untuk FWER |
| ST5 | FDR Benjamini-Hochberg untuk banyak perbandingan simultan |
| ST6 | Effect size (Cohen's dz) wajib dilaporkan bersama p-value |
| ST7 | CI bootstrap 95% untuk semua metrik utama |
| ST8 | Jangan lapor p-value tanpa effect size |

## 6. Deployment Rules

| ID | Aturan |
|---|---|
| D1 | Bundle harus bisa dijalankan di Pi tanpa internet |
| D2 | Script setup otomatis install dependencies |
| D3 | Model harus muat di RAM 8GB (total sistem) |
| D4 | Flag `-t 4 -c 4096 --cache-type-k/v q8_0` sebagai default |
| D5 | Active Cooler wajib untuk overclock |
| D6 | SD card cadangan wajib dibeli bersamaan |

## 7. Documentation Rules

| ID | Aturan |
|---|---|
| DOC1 | Setiap keputusan teknis harus ada rujukan ke alasan (di `Design.md` atau `.agent/MEMORY.md`) |
| DOC2 | Jangan hapus fakta lama; catat perubahan beserta alasannya |
| DOC3 | Tabel lebih disukai dari paragraf panjang untuk data |
| DOC4 | Kode example harus runnable (bukan pseudocode kecuali eksplisit) |
| DOC5 | Referensi paper selalu sertakan arXiv ID atau DOI |

## 8. Anti-Patterns (Jangan Lakukan Ini)

| ID | Anti-Pattern | Mengapa |
|---|---|---|
| AP1 | Hardcode path absolut | Tidak portabel antar mesin |
| AP2 | Print statement sebagai logging | Tidak bisa di-disable; tidak ada level |
| AP3 | Catch exception tanpa handling | Error sunyi; debug sulit |
| AP4 | Copy-paste kode antar file | Violation DRY; maintenance nightmare |
| AP5 | Commit model weights ke git | Repository jadi ratusan GB |
| AP6 | Evaluasi tanpa kalibrasi dulu | Hasil tidak valid |
| AP7 | Tuning semua model | Boros waktu; pemenang Pareto saja |
| AP8 | Ignore task coverage | Model yang tidak mampu tetap harus dilaporkan |
