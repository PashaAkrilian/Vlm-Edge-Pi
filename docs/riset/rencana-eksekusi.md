# Rencana Eksekusi & Skema ke Depan

> **Status historis (diperbarui 2026-11-01):** dokumen ini disusun 2026-09-26.
> Eksekusi terkini: Fase B selesai 32/32; Fase C tinggal C-5 (kontrol ukuran, akun 3)
> dan C-6 (eval Q4_K_M tuned, akun 2); Fase A selesai 40/40. Angka kuota di bawah
> adalah snapshot lama, bukan status sekarang. Status terkini: `.agent/STATUS.md`.

> Disusun 2026-09-26. Menjawab: *apa yang dijalankan berikutnya, di accelerator apa,
> dengan urutan bagaimana, dan apa syarat lolos tiap tahap.* Status terkini selalu ada
> di [`.agent/STATUS.md`](../../.agent/STATUS.md).

## 0. Prasyarat yang WAJIB dipenuhi sebelum eksekusi apa pun

Kernel Kaggle **tidak membaca kode dari mesin lokal** — ia `git clone --depth 1` dari
branch **`main`** repo privat GitHub. Konsekuensinya mutlak:

```
commit  →  git push origin HEAD:main  →  baru push/jalankan kernel
```

Kalau langkah tengah dilewat, kernel menjalankan **kode lama** tanpa error apa pun —
misalnya A21–A24 dilaporkan `not_implemented` karena adapter InternVL3 belum ada di
`main`. Ini kegagalan senyap yang sudah pernah terjadi di proyek ini.

## 1. Urutan eksekusi

| # | Tahap | Skenario | Accelerator | Syarat lolos |
|---|---|---|---|---|
| 1 | **Smoke test TPU** | A21 saja, sampel dibatasi | TPU | Guard accelerator lolos (`tpu`, bukan `cpu`), ≥1 sampel menghasilkan `pred_boxes` |
| 2 | **InternVL3 penuh** | A21–A24 | TPU | 4 skenario `done`, N=300 masing-masing |
| 3 | **Genapkan yang tertinggal** | A11 (n=236), A15 (n=150) | GPU | N=300 keduanya — protokol kesetaraan §2.1 |
| 3b | **Ukur ukuran model & RAM puncak** ⚠️ | 6 model | GPU | `size_gb` & `ram_peak_gb` terisi utk keenam model |
| 3c | **Tetapkan pemenang Fase A** ✅ | — | (analisis) | Metode dua bagian (desain §9 poin 5): QC tugas → **Rex-Omni-3B** (sementara) |
| 3d | **Keandalan lintas domain** 🟡 | A25–A40 | Colab T4 (versi dipin) | 16 skenario N=300 → Tabel A3 → keputusan ½(QC tugas + QC domain) |
| 4 | **Fase B inti** | B1–B24 | GPU/TPU | 6 level × 4 tugas, R/P/F1 absolut per level (Δ dibaca vs baris FP16) |
| 5 | **Kontrol Fase B** | B25–B32 | GPU/TPU | Kontrol resolusi + uji kuantisasi `mmproj` |
| 6 | **Fase C** | C1–C4 | GPU (QLoRA butuh CUDA) | Q4_K_M tuned vs untuned; Wilcoxon + BH-FDR (tanpa ANOVA 2×2) |
| 7 | **Fase D** | D1–D9 | GPU/TPU | Ketahanan 4 jenis × 2 level degradasi |
| 8 | **Validasi fisik** | 1 konfigurasi | **Jetson Nano B01** | Latensi & RAM nyata vs prediksi |

**✅ Kode Fase B SIAP (2026-10-16) — eksekusi DITAHAN atas instruksi user ("jangan run Kaggle").**
- Jalur resmi: `scripts/kaggle/fase-b-convert/` (konversi — CONFIG kernel masih smoke
  `q4_km`, naikkan ke level penuh sebelum run) → `scripts/eval/run_fase_b_matrix.py` via
  kernel `scripts/kaggle/fase-b-gpu/` (ditulis ulang 2026-10-16). **JANGAN** memakai
  `scripts/gguf/run_fase_b.py` lama (llama-cpp-python, Detection-saja — disingkirkan audit;
  `fase-b-cpu/` kini stub penunjuk).
- Urutan run: (1) B1–B24 dulu; (2) isi `--chosen-quant-level` → B25–B32 otomatis terbuka;
  (3) isi tabel via analisis — `scripts/analysis/{stats,pareto}.py` masih punya celah
  (parsing nama file fase_b, pasangan H04/H05, sumber RAM = `fase_b_resource.jsonl`).
- Push dari akun yang benar: ubah `id` di `kernel-metadata.gpu.json` + env `RESULT_DATASET`
  bila bukan akun 1; dataset GGUF (`GGUF_DATASET`) harus bisa diakses akun tsb.
- Menunggu **3 keputusan user** sebelum run (lihat `.agent/STATUS.md` baris Fase B):
  N final (§7 500/200 vs judul LaTeX "500/300"), arti "640×640" (stretch vs letterbox),
  pemetaan akun run (kuota 2026-10-16: `nxtirfan` sisa 10,55 j; `alverlfarfaraway` sisa 0
  sampai reset 2026-10-17 00:00 UTC).

**⚠️ Catatan tahap 3b — celah yang baru ditemukan 2026-09-27.** Tahap ini sebelumnya
TIDAK ADA di rencana mana pun, padahal ia **menghalangi seluruh sisa penelitian**:
Tabel A2b butuh kolom **Ukuran (S)** dan **RAM Puncak** untuk menghitung
$U(x) = w_1\bar{A} - w_2\bar{L} - w_3\bar{S}$, sementara JSONL Fase A **tidak pernah
merekam keduanya** (hanya latensi & hasil pencocokan per sampel). Akibatnya pemenang
Fase A tidak bisa ditetapkan secara formal → Fase B tidak bisa dimulai, meski keempat
skenario A21–A24 sukses. Alat: `scripts/analysis/measure_model_footprint.py`.

**Catatan tahap 6**: QLoRA memakai `bitsandbytes` yang **CUDA-only** — tahap ini
**tidak bisa** dijalankan di TPU. Kalau kuota GPU masih habis saat tiba di sini,
Fase C harus menunggu, bukan dipaksakan.

## 2. Jalur TPU — apa yang sudah disiapkan & apa risikonya

**Sudah disiapkan (2026-09-26):**
- `kernel-metadata.fase-a-tpu.json` (`enable_tpu: true`, `enable_gpu: false`)
- `install_deps()` jadi **TPU-aware**: di mesin TPU, `torch`/`torchvision` bawaan
  **tidak ditimpa**, dan `bitsandbytes`/`llama-cpp-python` (CUDA-only) dilewati
- `assert_accelerator_as_requested()`: kernel **mati keras dalam ~1 menit** kalau
  TPU diminta tapi yang terdeteksi CPU

**Kenapa guard itu ada** — kegagalan paling mahal di jalur TPU bukan error, tapi
*senyap*: pin `torch==2.7.1` (obat bug GPU P100) memutus pasangan ABI dengan
`torch_xla` bawaan image TPU → `import torch_xla` gagal → `detect_accelerator()`
jatuh ke CPU → kernel "sukses" setelah menghabiskan 11 jam tanpa hasil berarti.

**Risiko yang BELUM terbukti aman** (harus dijawab oleh smoke test tahap 1):
1. Adapter memakai `trust_remote_code=True` — kode modeling kustom InternVL ditulis
   untuk CUDA; belum pernah diverifikasi jalan di XLA.
2. Generasi autoregresif di XLA rawan rekompilasi grafik tiap langkah → bisa jauh
   lebih lambat dari GPU meski "berhasil".
3. Terakhir kali TPU dipakai proyek ini: **2026-08-20**, saat harness baru punya 1
   tugas & 1 model. Semua penambahan sejak itu (4 tugas, 6 model, parser baru)
   belum pernah menyentuh TPU.

➡️ **Karena itu tahap 1 dibatasi sampelnya**: kalau gagal, yang hilang menit, bukan jam.

## 3. Kriteria berhenti (kapan harus stop & lapor, bukan lanjut)

Hentikan eksekusi dan periksa dulu bila salah satu terjadi:
- Guard accelerator gagal → torch/torch_xla rusak, jangan diulang tanpa perbaikan
- `pred_boxes` kosong massal **sementara `parse_failures` = 0** → format keluaran
  model berbeda dari asumsi parser (pola kegagalan InternVL2 kernel v1 dulu)
- Latensi per sampel >3× angka GPU untuk model yang sama → XLA rekompilasi;
  lanjut berarti membuang kuota
- Skenario berhenti sebelum N=300 → hasilnya **tidak boleh** masuk tabel final (§2.1)

## 4. Setelah semua fase selesai

1. Isi Tabel A1/A2, B1/B1b/B1c/B2, C1/C2, D1/D2 di
   [`desain-penelitian.md`](desain-penelitian.md) §12 — pakai generator, jangan ketik manual.
2. Terapkan aturan keputusan berkendala (§9 poin 5): $\max U(x)$ dengan
   $\mathrm{RAM}_{\text{puncak}} \leq 2{,}8$ GB.
3. Bawa hasilnya ke naskah skripsi (`deliverable/skripsi/`) sebagai Bab IV.
4. Validasi fisik (tahap 8) menutup limitasi terbesar — lihat §11 limitasi.

## 5. Jalur cadangan: Google Colab (via `colab` CLI)

Dipakai saat kuota/antrean Kaggle menghalangi. CLI-nya **nyata dan headless**
(`google-colab-cli`, terpasang di `~/.local/bin/colab`) — bukan sekadar buka notebook
di browser: `colab new/exec/run/upload/stop` semuanya jalan dari terminal.

### Ketersediaan akselerator (diuji 2026-09-26)

| Opsi | Hasil | Catatan |
|---|---|---|
| `--tpu v6e1` | ❌ ditolak | Akun tidak punya kuota/*entitlement* TPU |
| `--tpu v5e1` | ❌ *ReadTimeout* | Gagal; VM tidak bocor |
| **`--gpu T4`** | ✅ **berhasil** | torch 2.11+cu128, Tesla T4 |

➡️ Untuk proyek ini T4 **lebih aman daripada TPU**: semua adapter ditulis untuk CUDA;
jalur XLA belum pernah teruji dengan harness saat ini.

### Perbedaan lingkungan yang WAJIB ditangani

| Hal | Kaggle | Colab |
|---|---|---|
| Data COCO | ter-*mount* otomatis di `/kaggle/input/...` | **harus diunduh** (~1 GB); path lewat env `COCO_ROOT` |
| `torch` | dipin `2.7.1` (wajib utk P100/sm_60) | **bawaan 2.11+cu128 — JANGAN ditimpa** |
| `torchvision==0.22.1` | wajib (pasangan torch 2.7.1) | **merusak** — pin sekarang Kaggle-only (`os.path.exists("/kaggle")`) |

### Pola eksekusi yang benar (pelajaran mahal 2026-09-26)

`colab exec` bersifat **sinkron**, dan klien timeout pada job panjang — padahal kernel
di VM tetap jalan, sehingga `exec` berikutnya **mengantre di belakang sel yang macet**
dan ikut menggantung. Gejalanya menyesatkan: `colab status` melaporkan `IDLE`.

✅ **Pola yang benar** untuk job berjam-jam:
1. Luncurkan **detached** di VM: tulis skrip lalu `subprocess.Popen(..., start_new_session=True)`
   dengan keluaran diarahkan ke berkas log (`/content/run.log`).
2. Polling log lewat `exec` pendek — tidak pernah memblokir.
3. Kalau kernel terlanjur macet: `colab restart-kernel -s <nama>`.

⚠️ **Sesi Colab itu berbayar (compute units) dan tidak berhenti sendiri.** Selalu
`colab stop -s <nama>` setelah selesai. Kredensial (`~/.kaggle/kaggle.json`) bertahan di
disk VM, tetapi **env var seperti `GITHUB_TOKEN` hilang** setelah restart-kernel — kirim ulang.

### ✅ Kesetaraan lingkungan Colab = Kaggle (TERBUKTI 2026-09-27)

Dengan versi **dipin persis** — `torch==2.7.1 torchvision==0.22.1` (index cu126),
`transformers==4.51.3 accelerate==1.10.1 ultralytics==8.4.163` — Colab 1× T4
mereproduksi Kaggle 2× T4 **30/30 identik sampai kotak prediksi** (A21 InternVL3) dan
F1 YOLO-World A17/A18 persis. Tanpa pin, Colab (torch 2.11) memberi A21 F1 0,2633 vs
0,3684 — jadi pin itu WAJIB, bukan opsional. Skrip setup: pin di atas + COCO val2017 ke
`/content/coco2017` + HAM10000 (`kmader` + `tschandl`) ke `/content/ham10000`.

**Jebakan operasional yang sudah terjadi (jangan diulang):**
- `colab upload ... /root/.kaggle/kaggle.json` → **500 error** (folder belum ada). Unggah
  ke `/content/` lalu `mkdir -p /root/.kaggle && mv` di dalam VM.
- Token GitHub dikirim sbg BERKAS lalu dihapus setelah clone; URL remote dibersihkan →
  `git pull` di VM **gagal** (repo privat). Clone ulang kalau butuh kode baru.
- stdout Python ke berkas ter-*buffer* → log tampak macet. Pakai `PYTHONUNBUFFERED=1`,
  atau cek bukti langsung: jumlah baris JSONL & `nvidia-smi`.
- ultralytics menjalankan *AutoUpdate* (memasang `clip`) saat `set_classes` — terverifikasi
  tidak menggeser versi torch/transformers.

### Hasil tetap satu rantai

Apa pun jalurnya, hasil di-*sync* ke Kaggle Dataset yang sama
(`dimaspashaakrilian/vlm-edge-pi-fase-a`), sehingga registry skenario tetap satu sumber
kebenaran dan skenario yang sudah `done` otomatis ter-*skip*.
