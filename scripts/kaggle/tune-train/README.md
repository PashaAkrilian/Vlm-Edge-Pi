# Tuning seimbang (K5) — kernel latih & evaluasi hasil tuning

Keputusan user 2026-10-01: model dilatih dengan **data & anggaran yang sama** supaya perbandingan antar-model
seimbang. Gelombang 1 = Rex-Omni + Qwen2.5-VL (QLoRA) + YOLO-World; InternVL3 menyusul (perlu perbaikan
*dynamic tiling* 448 dulu). Pemenang Fase A (Rex-Omni, aturan pra-registrasi) **tidak berubah**; hasil tuning =
analisis kedua "adaptabilitas".

## Alur
```
build_tune_dataset.py (LOKAL) ──> dataset Kaggle `vlm-edge-tune-data` (manifest.jsonl + images.pack + audit.json)
        │
        ▼
tune-train kernel  (smoke → laporan biaya → user setuju → full per model)  ──> dataset ckpt/smoke per model
        │
        ▼
fase-t kernel      (smoke → full)   ──> dataset `vlm-edge-pi-fase-t` (skenario T1..T15)
        │
        ▼
scripts/analysis/fase_t_komparasi.py  (before/after berpasangan, QC domain tuned)
```

## 1. Dataset latih (lokal, sekali)
```bash
python scripts/tuning/build_tune_dataset.py --out ~/.cache/vlm-edge/tune-data --n 800 --max-box 100
# butuh: numpy, Pillow, ijson (anotasi COCO ramping); mesin 5 GB RAM -> JANGAN json.load instances_train2017.json
```
Menyaring kebocoran thd 300 sampel eval (id, stem Carparts, lesi HAM, pemindaian Brain Tumor, korelasi thumbnail,
dHash 256-bit) lalu mengaudit ulang dari berkas jadi; keluar kode 1 bila ada kebocoran. Unggah:
```bash
cd ~/.cache/vlm-edge/tune-data && tar -cf images.pack images && mkdir -p /tmp/up && cp manifest.jsonl images.pack audit.json build_report.json /tmp/up/
# dataset-metadata.json: {"id": "dimaspashaakrilian/vlm-edge-tune-data", "title": "vlm-edge-tune-data", "licenses": [{"name": "other"}]}
kaggle datasets create -p /tmp/up
```
(Kaggle meratakan folder → gambar dibungkus `images.pack`; kernel mengekstraknya & memeriksa jumlah = manifes.)

## 2. Kernel latih (`tune-train/`)
Ubah `CONFIG["mode"]` (`smoke` | `full`) dan `CONFIG["model"]` (`rex` | `qwen` | `yolo`, hanya `full`) **di berkas**, lalu
`kaggle kernels push -p scripts/kaggle/tune-train` (env var tak andal lewat CLI push). `git push origin HEAD:main` DULU
(kernel meng-clone `main`). `full` VLM: jalankan ulang kernel yang sama tiap sesi sampai `complete = true`.

## 3. Kernel evaluasi hasil tuning (`fase-t/`)
Sama: ubah `CONFIG["mode"]`/`models`. Dataset hasil (`vlm-edge-pi-fase-t`, `vlm-edge-pi-fase-t-smoke`) HARUS dibuat dulu
(`kaggle datasets create` dgn satu berkas penampung) karena `sync_dir_to_kaggle` memakai `datasets version`.

## Catatan teknis penting
- Format keluaran **asli tiap model**: Rex = token `<0>..<999>` (resep resmi), Qwen = JSON `bbox_2d` piksel-absolut pada
  gambar ter-resize (`_smart_resize`). Diuji `scripts/tuning/uji_jalur_data_qwen_lokal.py`: token prompt latih == token
  prompt adaptor evaluasi (termasuk `pixel_values`) dan jawaban target terbaca parser evaluasi == GT (≤ 0,5 px).
- Adapter dipasang **tanpa merge** (PeftModel) saat evaluasi: merge ke bobot bf16 membulatkan delta LoRA yang kecil.
- TPU: QLoRA (bitsandbytes NF4) CUDA-only → tidak bisa di TPU apa adanya; lihat `.agent/MEMORY.md` §Resource Komputasi
  (arahan user 2026-10-01: boleh pindah ke TPU bila kuota GPU habis, hanya untuk pekerjaan yang bisa jalan di TPU).
- Brain Tumor: ±separuh nama berkas tak berpola pemindaian → independensi pasien latih/uji tak bisa diverifikasi penuh
  (keterbatasan, tercatat di `build_report.json`). Set eval Brain Tumor berisi irisan bersebelahan (korelasi ≤ 0,997) →
  N efektif < 300; gunakan bootstrap per-pemindaian utk CI hasil tuned.
