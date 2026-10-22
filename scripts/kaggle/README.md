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
| `eval-calibration/` | Fase 0: kalibrasi prompt/max-new-tokens Rex-Omni (sudah live 2026-09-08/10). |
| `fase-a/` | Orkestrator Fase A awal (A1–A12; sudah live 2026-09-15–17). |
| `fase-a-fix/` | Perbaikan validitas Fase A + BDD100K (F13–F26; live 2026-10-08/09). Peluncur: `python3 scripts/kaggle/fase-a-fix/launch.py ...` |
| `fase-a-pelengkap/`, `fase-t/`, `fase-c-train/`, `tune-train/`, `footprint/`, `cache-models/` | Fase A2c/A2d, Fase C train, tuning, footprint, cache model (lihat folder masing-masing). |
| `fase-b-convert/` | Konversi bobot pemenang → GGUF + mmproj (`scripts/gguf/convert.py`). **Level penuh SUDAH dijalankan 2026-10-17 di akun 2** (8 file terverifikasi di `nxtirfan/vlm-edge-gguf-rex`). ⚠️ Bila repo tetap private, klone GitHub di kernel akan gagal — jalur konversi perlu pola vendor seperti `fase-b-gpu` bila diulang. |
| `fase-b-gpu/` | **Jalur resmi evaluasi Fase B** (`run_fase_b_matrix.py`; unduh `GGUF_DATASET` → eval → sync `RESULT_DATASET`). **Dieksekusi 2026-10-17 di akun 2** — push JANGAN pakai `push.sh` biasa, pakai `push-vendored.sh` (lihat bawah). |
| `fase-b-cpu/` | Stub penunjuk (evaluasi CPU/GGUF lama disingkirkan audit 2026-10-16; lihat `fase-b-gpu`). |

### Push & observasi fase-b-gpu (baru 2026-10-17)

Empat pelajaran dari run 17 Okt (insiden kernel 4 jam buta + 5× push; ringkas di `.agent/MEMORY.md`):

```bash
# Push: KODE DIVENDOR base64 ke code_file (repo GitHub PRIVATE + `kaggle kernels push`
# HANYA mengirim code_file -- staging scripts/ & scripts.zip terpisah tak sampai)
KAGGLE_CONFIG_DIR="$HOME/.kaggle-akun2" ./scripts/kaggle/fase-b-gpu/push-vendored.sh

# Sistem pantau (aturan resmi): QUEUED >10 mnt -> auto cancel + push ulang;
# RUNNING -> snapshot hb; ERROR/COMPLETE -> dump log lalu berhenti
KAGGLE_CONFIG_DIR="$HOME/.kaggle-akun2" nohup ./scripts/kaggle/fase-b-gpu/watch_eval.sh \
    nxtirfan/fase-b-gguf-eval ./scripts/kaggle/fase-b-gpu/push-vendored.sh \
    >>/tmp/fase-b-watch.log 2>&1 &

# Observasi manual SAAT run (log Kaggle baru terisi setelah selesai!)
kaggle datasets download -d nxtirfan/fase-b-hb-heartbeat -p /tmp/hb -q && cat /tmp/hb/heartbeat.json
```

- `kernel_metadata` fase-b-gpu & fase-b-cpu wajib `kernel_type: "script"` (notebook + `code_file .py` = push gagal aneh).
- **hb: `datasets version` DULU, `create` cadangan** — `create` utk dataset yg sudah ada = exit 0 ("title already in use" dicetak tapi rc=0) jadi pola `create || version` tak pernah menulis apa pun.
- GITHUB_TOKEN dari mount `vlm-edge-pi-credentials` dipakai utk klone fallback via GIT_ASKPASS (token tak masuk URL/log).
- Timeout per tahap di wrapper: clone 600 / pip 900 / cmake 600 / build 3600 / download 3600 s → `TIMEOUT:<tahap>` + ERROR agar log pasca-run jelas.


## Dua akun Kaggle (ditambahkan 2026-10-08; diperbarui 2026-10-16)

Aturan user: eksekusi GPU **berat** diprioritaskan di **akun 2/3** agar kuota GPU **akun 1** hemat. Kuota dihitung per akun (30 j GPU & 20 j TPU/pekan, reset **2026-10-24 00:00 UTC** berikutnya).

- **Status (dibaca 2026-10-17):** `nxtirfan` SISA **~23,5 j** GPU (terpakai ~6,2 j: konversi + dua percobaan run eval); `alverlfarfaraway` sisa ~17,6 j tapi **ada sesi `rsna-knee-*` milik proyek lain yang berjalan** — jangan disentuh sampai selesai; `dimaspashaakrilian` DILARANG run baru (download OK). Bacaan lama 16 Okt: nxtirfan 10,55 j; alverlfarfaraway 0,00 (sebelum reset).
- **Konfigurasi ulang akun 2:** buat folder `~/.kaggle-akun2` (chmod 700) berisi `kaggle.json` (chmod 600; Kaggle > Settings > API). Nama pengguna dibaca dari berkas itu (tidak ditanam di kode). Pilih akun dengan
  `KAGGLE_CONFIG_DIR="$HOME/.kaggle-akun2"`; tanpa variabel itu CLI memakai akun 1 (`~/.kaggle/kaggle.json`). Jangan menaruh `kaggle.json` di folder proyek.
  Kernel membaca kredensial dari dataset privat `<akun>/vlm-edge-pi-credentials` (kunci: `GITHUB_TOKEN`, `KAGGLE_USERNAME`, `KAGGLE_KEY`) — dibuat sekali per akun; **jangan** tulis nilainya ke chat/log.
- Peluncur A-fix (perbaikan validitas Fase A + BDD100K): `python3 scripts/kaggle/fase-a-fix/launch.py quota|probe|diag|main|status|logs|output --akun N` — membaca kuota akun yang terkonfigurasi, menolak push bila sisa GPU < 1 j,
  menyaring token dari semua keluaran, dan berhenti dengan petunjuk bila akun belum dikonfigurasi. Hasil disinkron ke `<akun>/vlm-edge-pi-afix-g0|g1`.
- **Syarat GPU & internet:** akun harus sudah **verifikasi telepon**. Akun yang belum verifikasi diam-diam TIDAK mendapat GPU dan internet (DNS gagal) walau metadata menyatakan `enable_gpu`/`enable_internet`. Uji dulu dengan
  `launch.py probe --akun N` (<1 menit). Nomor untuk akun kedua kemungkinan harus berbeda dari akun 1 (laporan forum: nomor ganda → akun diblokir); jangan memakai nomor akun 1.
- Kernel script TIDAK boleh mencetak perintah yang memuat token (traceback `CalledProcessError` membawa perintah penuh) dan TIDAK boleh `glob` rekursif di `/kaggle/input`.
