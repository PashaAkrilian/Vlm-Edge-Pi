# Eval Harness

Implementasi kode dari `docs/riset/desain-penelitian.md`. Dibangun **bertahap** — kelima
model final (desain-penelitian.md §2.1) sudah punya adapter, tapi baru task
**Detection** yang jalan (Pointing, Visual Prompting, OCR belum). Baru
**Rex-Omni** yang sudah divalidasi LIVE di Kaggle (3x percobaan nyata, lihat
.agent/HANDOFF.md); 4 lainnya (Qwen2.5-VL, LocateAnything, InternVL2-2B, YOLO-World)
ditulis dari riset dokumentasi resmi tapi **BELUM PERNAH DITES LIVE** — lihat
docstring tiap file `models/<nama>.py` untuk keterbatasan yang diketahui.

## Struktur

```
scripts/eval/
├── checkpoint.py       # Resumable JSONL checkpoint (desain-penelitian.md §8.2)
├── metrics.py           # Normalisasi box, IoU, matching, F1@0.5
├── run_eval.py           # CLI utama
├── test_harness_local.py # Self-test 100% lokal, tanpa GPU (JALANKAN INI DULU)
├── models/
│   ├── base.py           # Interface ModelAdapter
│   ├── mock.py           # Model palsu deterministik -- HANYA untuk test lokal
│   ├── accelerator.py    # Deteksi GPU/TPU/CPU bersama (dipakai semua adapter)
│   ├── kaggle_cache.py   # Cache model HF -> Kaggle Model privat (skip re-download)
│   ├── rex_omni.py       # ✅ Divalidasi live di Kaggle (3x, lihat .agent/HANDOFF.md)
│   ├── qwen25vl.py       # ⚠️ Belum dites live -- VLM general-purpose (pembanding RQ2)
│   ├── locate_anything.py # ⚠️ Belum dites live -- arsitektur custom, 1 call/kategori
│   ├── internvl2.py       # ⚠️ Belum dites live -- preprocessing disederhanakan
│   └── yolo_world.py      # ⚠️ Belum dites live -- via `ultralytics`, bukan Transformers
├── datasets/
│   ├── base.py           # Interface SampleRef (lazy image loading)
│   ├── synthetic.py       # Dataset palsu -- HANYA untuk test lokal
│   └── coco_detection.py  # Loader COCO val2017 -- HANYA jalan di Kaggle (butuh dataset ter-attach)
└── results/              # Output JSONL (gitignored -- hasil eksperimen, bukan kode)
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

### 4. Kalibrasi/evaluasi sungguhan (Rex-Omni + COCO) — HANYA di Kaggle

Belum bisa dijalankan di laptop lokal (RAM tidak cukup untuk Rex-Omni-3B, lihat
`docs/panduan/jetson-nano.md`). Kernel Kaggle sudah disiapkan tapi **belum
dipush** — lihat `scripts/kaggle/eval-calibration/README.md` untuk status & syarat
sebelum push.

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
| `docs/riset/desain-penelitian.md` | Desain lengkap: model/task, hipotesis, protokol checkpoint, kalibrasi |
| `scripts/kaggle/eval-calibration/` | Kernel Kaggle (belum dipush) yang menjalankan harness ini sungguhan |
| `.agent/HANDOFF.md` | Log kapan harness ini dibuat & dites (2026-08-20) |
