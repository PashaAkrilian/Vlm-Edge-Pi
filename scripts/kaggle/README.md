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

## Dua akun Kaggle (ditambahkan 2026-10-08)

Aturan user: eksekusi GPU **berat** diprioritaskan di **akun 2** agar kuota GPU **akun 1** hemat. Kuota dihitung per akun (30 j GPU & 20 j TPU/pekan, reset Sabtu 00:00 UTC).

- **Status: akun 2 TIDAK dikonfigurasi** — seluruh konfigurasinya dihapus atas permintaan user (2026-10-08) untuk dikonfigurasi ulang. Tidak ada `~/.kaggle-akun2`, tidak ada dataset/kernel akun 2 yang dibuat proyek ini
  (lima kernel lama user di akun itu, proyek lain, tidak disentuh).
- **Konfigurasi ulang akun 2:** buat folder `~/.kaggle-akun2` (chmod 700) berisi `kaggle.json` (chmod 600; Kaggle > Settings > API). Nama pengguna dibaca dari berkas itu (tidak ditanam di kode). Pilih akun dengan
  `KAGGLE_CONFIG_DIR="$HOME/.kaggle-akun2"`; tanpa variabel itu CLI memakai akun 1 (`~/.kaggle/kaggle.json`). Jangan menaruh `kaggle.json` di folder proyek.
  Kernel membaca kredensial dari dataset privat `<akun>/vlm-edge-pi-credentials` (kunci: `GITHUB_TOKEN`, `KAGGLE_USERNAME`, `KAGGLE_KEY`) — dibuat sekali per akun; **jangan** tulis nilainya ke chat/log.
- Peluncur A-fix (perbaikan validitas Fase A + BDD100K): `python3 scripts/kaggle/fase-a-fix/launch.py quota|probe|diag|main|status|logs|output --akun N` — membaca kuota akun yang terkonfigurasi, menolak push bila sisa GPU < 1 j,
  menyaring token dari semua keluaran, dan berhenti dengan petunjuk bila akun belum dikonfigurasi. Hasil disinkron ke `<akun>/vlm-edge-pi-afix-g0|g1`.
- **Syarat GPU & internet:** akun harus sudah **verifikasi telepon**. Akun yang belum verifikasi diam-diam TIDAK mendapat GPU dan internet (DNS gagal) walau metadata menyatakan `enable_gpu`/`enable_internet`. Uji dulu dengan
  `launch.py probe --akun N` (<1 menit). Nomor untuk akun kedua kemungkinan harus berbeda dari akun 1 (laporan forum: nomor ganda → akun diblokir); jangan memakai nomor akun 1.
- Kernel script TIDAK boleh mencetak perintah yang memuat token (traceback `CalledProcessError` membawa perintah penuh) dan TIDAK boleh `glob` rekursif di `/kaggle/input`.
