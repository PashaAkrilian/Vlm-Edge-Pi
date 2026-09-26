# Workflow Kaggle: Tulis Script Lokal, Jalankan di Kaggle

Prinsip kerja Fase 2 (lihat `.agent/PROGRESS.md`): **kode ditulis & di-review di lokal**
(bisa lewat git, gampang di-diff), **eksekusi berat (load model, kompresi, evaluasi)
jalan di GPU/TPU gratis Kaggle**, bukan di laptop lokal.

## Setup (sekali saja per mesin)

1. Kredensial Kaggle API (`kaggle.json`) sudah ditaruh di `~/.kaggle/kaggle.json`
   (permission 600) — **jangan pernah** taruh `kaggle.json` di dalam folder proyek ini,
   karena bisa ke-commit ke git tanpa sengaja. `.gitignore` sudah menolak file bernama
   `kaggle.json` di mana pun sebagai pengaman tambahan.
2. Cek autentikasi jalan: `kaggle kernels list --mine`

## Struktur satu "kernel" (unit kerja di Kaggle)

Setiap eksperimen = satu folder di `scripts/kaggle/<nama-eksperimen>/` berisi:
- `<nama_script>.py` — kode Python yang akan dijalankan di Kaggle.
- `kernel-metadata.gpu.json` / `kernel-metadata.tpu.json` — konfigurasi accelerator.
  Dua varian ini disediakan karena **kuota GPU dan TPU di Kaggle terpisah** (masing-masing
  ~30 jam/minggu, reset mingguan) — kalau kuota GPU habis, kernel yang SAMA (kode Python
  tidak berubah) bisa langsung dipush ulang dengan accelerator TPU.
  Script Python-nya didesain **auto-detect device** (GPU → TPU → CPU) supaya satu kode
  jalan di ketiganya tanpa modifikasi manual.

## Cara pakai

```bash
# Push & jalankan pakai GPU
./scripts/kaggle/push.sh gpu scripts/kaggle/rex-omni-baseline

# Kalau kena limit kuota GPU, push & jalankan pakai TPU (kuota terpisah)
./scripts/kaggle/push.sh tpu scripts/kaggle/rex-omni-baseline

# Cek status (RUNNING / COMPLETE / ERROR)
kaggle kernels status dimaspashaakrilian/rex-omni-baseline-gpu   # atau -tpu

# Ambil log & file output setelah selesai
kaggle kernels output dimaspashaakrilian/rex-omni-baseline-gpu -p ./hasil/
```

## ⚠️ Catatan penting soal TPU

Rex-Omni **tidak resmi didukung untuk TPU/XLA** oleh repo aslinya (IDEA-Research hanya
menyebut CUDA/CPU). Jalur TPU di script ini bersifat **eksperimental** — secara teknis
mungkin bisa jalan karena wrapper-nya memakai `device_map` standar HuggingFace, tapi
`.generate()` di TPU rawan lambat/gagal di run pertama akibat graph-recompilation XLA.
Kalau TPU gagal, itu temuan yang **valid untuk dicatat** (bukan berarti script salah) —
lihat hasil percobaan pertama di `.agent/HANDOFF.md`.

## Kernel yang sudah ada

| Folder | Tujuan |
|---|---|
| `rex-omni-baseline/` | Load Rex-Omni-3B & jalankan 1x inferensi deteksi, catat waktu load + memori + latensi sebagai baseline sebelum kompresi dimulai. |
