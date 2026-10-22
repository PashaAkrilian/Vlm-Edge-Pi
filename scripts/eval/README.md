# Eval Harness

Implementasi kode dari `docs/riset/desain-penelitian.md`. Kini mencakup **4 task
(Detection, Pointing, Visual Prompting, OCR)** × dataset COCO val2017 + TotalText +
BDD100K/cross-domain. Status LIVE di Kaggle (per 2026-10-16): **Rex-Omni** (Fase 0 & A
asli), **Qwen2.5-VL, InternVL3, YOLO-World** (A-fix). **InternVL2 & LocateAnything
dipensiunkan 2026-09** (lihat docstring masing-masing & `.agent/MEMORY.md`).
Adapter GGUF `models/rex_omni_gguf.py` = jalur resmi **Fase B** (llama.cpp); orkestrasi
via `run_fase_b_matrix.py` (bagian 4).

## Struktur

```
scripts/eval/
├── run_eval.py            # CLI utama (4 task; --resize, checkpoint per-sampel, registry)
├── run_fase_a.py          # Orkestrator Fase A & A-fix (skip skenario done; sync whole-dir)
├── run_fase_b_matrix.py   # Orkestrator Fase B (32 skenario kuantisasi; lihat bagian 4)
├── run_all_crossdomain.py # Fase A2c cross-domain (COCO/BDD/Brain/CarParts/HAM10k/VisDrone)
├── run_fase_t.py          # Fase A2d thermal (IRVI)
├── scenario_matrix.py     # Definisi skenario Fase A (A1–A24)
├── scenario_registry.py   # API registry.jsonl (append-only; skip done / force / resume)
├── checkpoint.py          # Resumable JSONL checkpoint per sampel (desain §8.2)
├── kaggle_checkpoint.py   # Sync per-file ke Kaggle Dataset (HATI-HATI: ganti isi dataset)
├── time_budget.py         # Fair-share budget antar skenario
├── label_norm.py          # Normalisasi label GT↔pred (casefold/punkt/dll.)
├── metrics.py             # Normalisasi box, IoU, matching, F1@0.5
├── degradation.py         # Sintetis degradasi citra (skenario degradasi)
├── adapter_fetch.py       # Baca adapter dari registry (crossdomain)
├── analyze_precision_gap.py # Analisis gap presisi (paritas HF↔GGUF)
├── test_harness_local.py  # Self-test 100% lokal (JALANKAN INI DULU)
├── test_afix_local.py     # Self-test mesin A-fix
├── uji_adapter_gguf_lokal.py # Uji adapter GGUF tanpa llama.cpp (patch palsu)
├── models/
│   ├── base.py            # Interface ModelAdapter
│   ├── mock.py            # Model palsu deterministik — HANYA untuk test lokal
│   ├── accelerator.py     # Deteksi GPU/TPU/CPU bersama
│   ├── kaggle_cache.py    # Cache model HF → Kaggle Model privat
│   ├── rex_omni.py        # ✅ LIVE (Fase 0 & A asli); basis model pemenang
│   ├── rex_omni_gguf.py   # ✅ Jalur resmi Fase B (llama-server GGUF; prompt parity HF)
│   ├── qwen25vl.py        # ✅ LIVE (A-fix)
│   ├── internvl3.py       # ✅ LIVE (A-fix); gantikan internvl2.py
│   ├── internvl2.py       # ⛔ Dipensiunkan 2026-09 (superseded by internvl3)
│   ├── locate_anything.py # ⛔ Dipensiunkan 2026-09 (3 bug fundamental; lihat MEMORY)
│   └── yolo_world.py      # ✅ LIVE (A-fix; FP32)
├── datasets/
│   ├── base.py            # Interface SampleRef (lazy image loading)
│   ├── coco_detection.py / coco_pointing.py / coco_visual_prompting.py  # COCO val2017
│   ├── ocr_totaltext.py   # TotalText (OCR Subset C; Kaggle only)
│   ├── bdd100k_detection.py (+ bdd100k_selection_frozen.json) # Domain B (frozen 405)
│   ├── brain_tumor_detection.py / carparts_detection.py / ham10000_detection.py / visdrone_detection.py  # A2c
│   └── synthetic.py       # Dataset palsu — HANYA untuk test lokal
├── checkpoints/           # Registry & checkpoint Kaggle-sync (gitignored)
└── results/               # Output JSONL (gitignored — fase0, fase_a, fase_a_afix, ...)
```

Semua file `models/*.py` (termasuk yang butuh `torch`/`transformers`) SENGAJA
bisa di-*import* dengan aman di lokal walau `torch` tidak terinstall (semua
import berat ditaruh di dalam fungsi/method, bukan level modul) — sudah
diverifikasi 2026-08-20 (`python3 -c "import models.<nama>"` untuk keenamnya,
tanpa error). Ini murni untuk keamanan tooling/syntax-check, BUKAN berarti
`load()`/`predict_detection()`-nya bisa dieksekusi di lokal.

## Cara pakai

### 1. Validasi harness (WAJIB dijalankan dulu, di laptop mana pun, <1 detik)

```bash
python3 scripts/eval/test_harness_local.py
```

22 test: format handle cache Kaggle Model, normalisasi box, IoU, matching TP/FP/FN,
checkpoint dasar, **resume menghasilkan angka identik dengan run utuh** (test
paling penting), dan baris JSONL rusak (simulasi crash) tidak menggagalkan resume.

### 2. Coba CLI lengkap secara lokal (dry-run, tanpa GPU)

```bash
python3 scripts/eval/run_eval.py --dry-run --n-samples 20
python3 scripts/eval/run_eval.py --dry-run --n-samples 20   # jalankan lagi -> harus skip semua (resume)
```

### 3. Caching model ke Kaggle Model privat (otomatis, tidak perlu langkah manual)

Setiap adapter model (mis. `RexOmniAdapter.load()`) otomatis: (1) cek dulu apakah
model sudah pernah di-cache sebagai **Kaggle Model privat** di akunmu lewat
`kagglehub.model_download()` — kalau ADA (cache hit), pakai itu, **tidak download
dari HF sama sekali**; (2) kalau BELUM ADA (cache miss), download dari HF pakai
`huggingface_hub.snapshot_download()`, lalu otomatis upload hasilnya ke Kaggle
Model privat (`kagglehub.model_upload()`) supaya run berikutnya cache hit.

Ini murni optimisasi kecepatan/kuota internet kernel (evaluasi akan tetap benar
tanpa ini, cuma lebih lambat) — lihat `models/kaggle_cache.py`. Dicek langsung
2026-08-20: **belum ada satupun dari 5 model final** (Rex-Omni, LocateAnything,
InternVL2-2B — dan YOLO-World versi resmi) yang tersedia siap pakai di Kaggle
Models, jadi tiap model memang harus diinisiasi sendiri via kode dulu (lihat
`docs/riset/pemilihan-model.md` §1.1 untuk detail per model,
kecuali Qwen2.5-VL yang punya model resmi dari akun QwenLM).

### 4. Fase B (kuantisasi GGUF) — orkestrator `run_fase_b_matrix.py`

32 skenario (B1–B32): model pemenang × 6 level kuantisasi × 4 task, runtime **llama.cpp**
via adapter `models/rex_omni_gguf.py` (llama-server; prompt parity HF). Registry
`scenario_registry.jsonl` per output-dir: skip `done`, `--only`, `--force-retry`,
`--resume-incomplete`; fair-share `--time-budget-hours` (default 11,5 j/sesi).

```bash
# dry-run lokal (tanpa llama-server, adapter dipatch) — WAJIB dulu
python3 scripts/eval/run_fase_b_matrix.py --dry-run

# di Kaggle (env via wrapper scripts/kaggle/fase-b-gpu/fase_b_run.py):
#   GGUF_DATASET    dataset berisi *.gguf + mmproj (mis. dimaspashaakrilian/vlm-edge-gguf-rex)
#   RESULT_DATASET  dataset tujuan hasil (default dimaspashaakrilian/vlm-eval-results)
#   CHOSEN_QUANT_LEVEL  setelah B1–B24 done → membuka B25–B32 (resolusi & +mmprojQ8)
#   ONLY_IDS="B1 B13"   jalankan skenario tertentu saja
python3 scripts/eval/run_fase_b_matrix.py \
  --kaggle-dataset "$RESULT_DATASET" --n-samples 500 --n-ocr 200 --resize 640x640
```

Hasil: `results/fase_b/fase_b_{level}_{dataset}_{task}[_res640][_mmprojq8].jsonl` —
`level` memakai **ejaan file GGUF** (`q4_km`, bukan `q4_k_m` di scenario_matrix; dipetakan
otomatis). RAM Puncak per skenario → `fase_b_resource.jsonl`. Galeri: `python3
scripts/analysis/visualisasi_fase_b.py --results-dir scripts/eval/results/fase_b`.
Checkpoint: restore sekali di awal + sync **whole-dir** (`sync_dir_to_kaggle`) tiap
`--checkpoint-every` (10) sampel dan tiap akhir skenario — **jangan** memakai
`kaggle_checkpoint.py` per-file untuk run multi-skenario (menghapus file skenario lain).
Mekanisme lengkap: `docs/riset/desain-penelitian.md` §12.2. Status: kode siap + dry-run
lolos (2026-10-16); **belum dieksekusi di Kaggle** (ditahan instruksi user).

### 5. Kalibrasi/evaluasi sungguhan — HANYA di Kaggle

Sudah dieksekusi live: **Fase 0** kalibrasi Rex-Omni (2026-09-08/10), **Fase A**
(2026-09-15–17), **A-fix** (2026-10-08/09) — semua via kernel di `scripts/kaggle/`
(lihat README di sana). Lokal tetap tidak bisa (RAM tidak cukup utk Rex-Omni-3B, lihat
`docs/panduan/jetson-nano.md`).

## Menambah model/task/dataset baru

1. **Model baru**: buat `models/<nama>.py`, implementasikan `ModelAdapter`
   (lihat `models/base.py` & contoh `models/rex_omni.py`), daftarkan di
   `run_eval.py::build_model()`.
2. **Dataset baru**: buat `datasets/<nama>.py`, implementasikan fungsi
   `load_samples(n_samples) -> Iterator[SampleRef]` (lihat `datasets/base.py` &
   contoh `datasets/coco_detection.py`), daftarkan di `run_eval.py::build_dataset()`.
3. **Task baru** (Pointing/Visual Prompting/OCR): tambah method baru di
   `ModelAdapter` (mis. `predict_pointing`), dan format ground-truth/matching baru
   di `metrics.py` kalau formatnya beda dari box (mis. pointing = titik, bukan box
   — perlu fungsi jarak/matching sendiri, bukan IoU).

## Kaitan dengan dokumen lain

| Dokumen | Isi terkait |
|---|---|
| `docs/riset/desain-penelitian.md` | Desain lengkap: model/task, hipotesis, protokol checkpoint, kalibrasi; §12.2 = Fase B |
| `scripts/analysis/visualisasi_fase_b.py` | Galeri kolom per level kuantisasi (render/matching identik Fase A) |
| `scripts/kaggle/` | Kernel Kaggle: `eval-calibration` (Fase 0), `fase-a`/`fase-a-fix`, `fase-b-gpu` (eval B, ditahan), `fase-b-convert` (konversi GGUF) |
| `.agent/HANDOFF.md` | Log kapan harness & kode Fase B dibuat/dites (2026-08-20; 2026-10-16) |
