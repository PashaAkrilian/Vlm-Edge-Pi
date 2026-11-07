# Memory — Konteks Penting Proyek

File ini berisi fakta dan keputusan inti yang **wajib selalu diingat** oleh AI assistant
manapun (Claude Code, OpenCode, atau lainnya) yang melanjutkan proyek ini. Baca file ini
di awal setiap sesi kerja, sebelum membaca `.agent/HANDOFF.md`.

## Model & Riset

- **Model acuan utama: Rex-Omni-3B** (IDEA-Research) — **bukan** LocateAnything.
  Alasan awal: paper LocateAnything (NVIDIA, 2026) belum merilis bobot model (weights)
  secara publik per riset awal, sehingga tidak bisa diuji/dikompresi secara langsung.
  LocateAnything tetap dijadikan referensi pembanding di studi literatur, tapi
  eksperimen praktis berpusat pada Rex-Omni-3B.
  > **⚠️ Update 2026-08-20 (Claude Code / OpenCode):** Bobot `nvidia/LocateAnything-3B`
  > **ternyata sudah dirilis publik di Hugging Face sejak Mei 2026**. Namun, keputusan tetap
  > menggunakan **Rex-Omni-3B** sebagai model utama karena arsitekturnya (Qwen2.5-VL) sudah
  > didukung native secara luas oleh format **GGUF (llama.cpp)** untuk CPU ARM, sedangkan
  > Parallel Box Decoding milik LocateAnything sangat sulit dikonversi ke GGUF.
  > **⚠️ Update 2026-09-11/12 (Fase A live di Kaggle)**: keputusan di atas terbukti
  > benar dari sisi praktis juga, bukan cuma teoretis — LocateAnything-3B mengalami
  > **3 bug fundamental berbeda** saat dites live (ImportError decord/lmdb;
  > NotImplementedError attn_implementation submodule tidak mewarisi setting induk;
  > **over-generation runaway** ~340 box/kategori krn `generate()` custom model ini
  > TIDAK PUNYA mekanisme repetition_penalty/anti-repetisi sama sekali, diverifikasi
  > ke source resmi `modeling_locateanything.py`). Dilepas dari Fase A sbg limitasi
  > terdokumentasi (bukan dikejar terus) — lihat `.agent/HANDOFF.md` 2026-09-11/12.
- Fokus tugas: **grounding / deteksi objek berbasis bahasa** (bukan VLM general-purpose
  seperti captioning atau VQA).
- **Format Target Akhir**: Model hasil tuning (QLoRA) akan dikonversi ke **GGUF Q4_K_M**
  untuk berjalan di CPU *(aslinya Raspberry Pi 5; perangkat uji kini **Jetson Nano B01**
  — lihat §Target Hardware)*.
- **KEPUTUSAN 2026-10-20 (hasil Fase B)**: Level kuantisasi terpilih = **Q4_K_M**
  (Tabel B2: tak ada beda signifikan vs FP16 di 4 tugas setelah BH-FDR; terdekat Visual
  Prompting p-adj 0,0709). mmproj Q8_0 setara FP16 (Tabel B1c, Δ −0,39..+0,50 pp) →
  opsi deploy total 2,95 GB (FP16 3,44 GB; masih > R 2,8 GB — Q3_K_M/Q2_K belum dikonversi).
  Peringkat Skor Kapabilitas QC (Tabel B3): Q8_0 > Q5_K_M > Q4_0 > Q4_K_M > Q4_K_S
  (semua dalam ±2,4% dari FP16; selisih antarlevel ≤2,1 GB tidak signifikan).
- **KEPUTUSAN 2026-10-20 (lokasi Fase C)**: training QLoRA + evaluasi interaksi 2×2
  di **Kaggle GPU (T4/P100 16 GB)**, BUKAN Jetson (4 GB shared, Maxwell cc 5.3,
  bitsandbytes NF4 x86/CUDA-only); Jetson hanya validasi bundle deploy (Fase D).
  Uji asap QLoRA LULUS 2026-09-30; pelatihan penuh 1 epoch ≈73,9 j GPU
  (14,7 rb langkah) → K1 (data deteksi vs campuran) & K2 (urutan/skala) belum
  diputuskan user; jangan jalankan mode `full` tanpa keputusan itu.
- **Klarifikasi presisi (2026-10-16, diverifikasi ke source — tanya user)**: Fase A
  memakai **bf16 via HF Transformers** (YOLO fp32) — belum ada GGUF; baseline Fase B =
  **GGUF F16 via llama.cpp** (`scripts/gguf/convert.py` QUANT_LEVELS `"fp16"` → `"F16"`),
  BUKAN float32 dan bukan runtime Fase A. "FP16 presisi penuh" pada bagan = tahap
  kuantisasi (Fase B onwards); cast bf16→f16 bukan kompresi tambahan; kesetaraan
  HF↔llama.cpp **diukur** lewat uji paritas. Jalur resmi Fase B: `run_fase_b_matrix.py`
  + adapter `models/rex_omni_gguf.py` + kernel `fase-b-gpu/` (PUSH ditahan sampai user
  izinkan); **jangan** pakai `scripts/gguf/run_fase_b.py` lama. Detail: PDF
  `riset_fase A_14 October.pdf` §2.1–2.2, desain-penelitian.md §12.2, HANDOFF 2026-10-16.
- **⚠️ Definisi metrik F1@IoU0.5 (update 2026-09-10)**: `scripts/eval/metrics.py::aggregate_f1`
  pakai **macro-average PER KATEGORI** (P/R dihitung per kategori COCO dulu, baru
  dirata-rata TANPA bobot lintas kategori), BUKAN micro-average (pool TP/FP/FN global).
  Ini WAJIB konsisten dengan protokol resmi paper Rex-Omni §5.1 (arXiv:2510.12798) —
  jangan diubah balik ke micro tanpa alasan kuat, karena itu bikin kalibrasi §8.1 gagal
  toleransi lagi (micro F1=0.6142 vs paper 0.720, gap 10.58 poin; macro F1=0.6859, gap
  3.41 poin; FINAL v15 max_tokens=4096, F1=0.6816, gap **3.84 poin — MASIH ❌**, lihat
  poin Tabel 0 di bawah). Angka resmi Rex-Omni COCO val2017: **F1@IoU0.5=72.0%,
  Precision=76.3%, Recall=68.1%** (Tabel 2, `article/1-model-diuji/Rex-Omni.pdf` hlm.14, model final
  SFT+GRPO — bukan varian Rex-Omni-SFT).
- **⚠️ Tabel 0 (§12.0 desain-penelitian.md) SUDAH TERISI (2026-09-10), status ❌ FINAL**:
  gap 3.84 poin, SEMUA avenue teknis yang bisa diverifikasi sudah dicek satu-satu ke
  source resmi GitHub Rex-Omni (prompting, threshold, agregasi metrik, generation
  config, NMS/post-processing) — tidak ditemukan lagi bug konkret di harness. Sisa gap
  paling mungkin: ketidaklengkapan anotasi GT COCO utk kategori padat/berulang
  (terverifikasi VISUAL, lihat .agent/HANDOFF.md) + kecenderungan over-generation model +
  kemungkinan perbedaan environment/library tak terreplikasi. **Dikembalikan ke user
  utk keputusan final** (terima sbg limitasi terdokumentasi vs investigasi lanjutan) —
  BELUM diputuskan sepihak. JANGAN lanjut ke Fase A dgn asumsi kalibrasi "pasti benar"
  sebelum user memutuskan.
- **Checkpoint Kaggle dataset kalibrasi Fase 0**: pakai
  `dimaspashaakrilian/vlm-edge-pi-checkpoints-maxtok4096` (AKTIF, hasil FINAL v15 ada
  di sini). Riwayat slug lama (JANGAN dipakai resume lagi, cuma arsip):
  `vlm-edge-pi-checkpoints` (run pertama, tanpa pred_boxes, F1=0.6142 micro),
  `vlm-edge-pi-checkpoints-boxlog` (v14, max_tokens=2048, F1=0.6859 macro).
- **⚠️ Generation config `RexOmniWrapper` (koreksi 2026-09-10, DIUJI EMPIRIS)**:
  `max_tokens=4096` dipertahankan (BUKAN 2048) karena itu default RESMI — TAPI
  terbukti EMPIRIS (v14 vs v15, TP/FN persis identik) **truncation 2048 TIDAK PERNAH
  memotong deteksi benar** — token ekstra di 4096 cuma menghasilkan LEBIH BANYAK FP
  jenis "hallucination" (gap malah melebar 3.41→3.84 poin). Dipertahankan di 4096 tetap
  krn itu yang metodologis benar (cocok default resmi), BUKAN krn menutup gap — hindari
  godaan mengembalikan ke 2048 demi angka lebih bagus (*post-hoc tuning* tidak
  defensibel). `top_p`/`top_k`/`repetition_penalty` ditulis eksplisit (0.8/1/1.05, sama
  dgn default resmi `RexOmniWrapper`) TAPI **secara fungsional inert** saat
  `temperature=0.0` (wrapper set `do_sample=(temperature>0)`, jadi HF `generate()`
  pakai greedy & mengabaikan top_p/top_k total -- SEBUAH klaim SEBELUMNYA di sesi ini
  bahwa `repetition_penalty` "hilang/default 1.0" ternyata SALAH, sudah dikoreksi:
  repetition_penalty tetap berlaku di greedy decoding dan sudah default 1.05 dari
  RexOmniWrapper sendiri walau tidak di-override).

## Target Hardware

> ⚠️ **PERUBAHAN KEPUTUSAN 2026-08-24**: Target deploy berubah dari **Raspberry Pi 5 8GB**
> menjadi **NVIDIA Jetson Nano B01 Basic Kit (4GB)** — keputusan user, dibeli langsung
> (second/buka-dus, ~Rp 2–2,5 jt, termasuk adaptor + casing) TANPA menunggu validasi
> Fase A+B. Analisis risiko lengkap + solusi: `docs/panduan/jetson-nano.md`.
>
> Implikasi yang WAJIB diingat:
> - **RAM 4GB shared CPU+GPU**: Rex-Omni-3B Q4_K_M (~3.3GB + OS ~1GB) tidak muat.
>   Fallback: Q2_K + mmproj dikuant (~2GB), atau pemenang Fase A yang lebih kecil
>   (InternVL2-2B ~1.6GB / YOLO-World S). `ram_peak_mb` dari Fase B = angka penentu.
> - **JetPack 4.6.x** (Ubuntu 18.04, Python 3.6): jalur HF Transformers MATI di Nano;
>   jalur deploy = **GGUF/llama.cpp** (sudah sesuai desain proyek).
> - **Kamera GANTI**: IMX708 (Pi Cam v3) TIDAK didukung Nano → pakai **IMX219**
>   (didukung resmi JetPack, lebih murah).
> - Komparasi model tetap 100% di Kaggle (Fase 0–C); kode tidak berubah.
> - Judul skripsi di `docs/riset/pilihan-judul.md` tidak menyebut Pi → tetap valid.

### Riwayat keputusan lama (2026-08-20, sudah DIGANTI):

- ~~**Raspberry Pi 5 8GB — FINAL**~~ → diganti Jetson Nano B01 (lihat atas).
  Panduan lama `docs/arsip-era-pi/panduan-raspberry-pi.md` ditandai usang tapi dipertahankan
  sebagai referensi (§6 benchmark SD card masih relevan — microSD sama-sama dipakai).
- ~~Camera Module 3 STANDARD (IMX708)~~ → diganti IMX219 (kompatibilitas Jetson).
- ~~Motor/Servo HAT~~ → di Jetson pakai GPIO/PWM header langsung atau board servo I2C
  (PCA9685) — keputusan detail menyusul saat Fase D.
- **Storage tetap valid**: SanDisk Extreme 64GB A2 ×2 (Nano dev kit juga boot dari microSD).

## Scope Proyek

> ⚠️ **Diperbaiki 2026-08-20 (Claude Code)** — versi sebelumnya di sini kontradiksi dengan
> keputusan "Fokus TA & Metode Penelitian" di bawah (yang eksplisit: **TANPA hardware sama
> sekali**). Versi ini menyelaraskan keduanya. Kalau ternyata maksudmu memang mau eksekusi
> fisik sungguhan, tolong revisi bagian ini secara sadar (jangan biarkan ambigu).

- **Scope eksekusi/evaluasi skripsi: koding & evaluasi model saja (deteksi + pelacakan),
  TANPA eksekusi hardware fisik selama masa skripsi/metopen.** Target deploy
  **Jetson Nano B01** sudah DIBELI (2026-08-24) dan menjadi *future work* eksekusi fisik
  (lihat "Target Hardware" di atas).
- **Arsitektur & kode kontrol fisik tetap DIRANCANG** (bukan dieksekusi) sebagai kontribusi
  desain: sistem **Active Pan-Tilt Object Tracking Camera Head** (Robotic Head) berbasis
  **Modular Keyframe Pipeline** —
  - VLM (Rex-Omni-3B GGUF) hanya dipanggil di **Keyframe** (inisialisasi/re-deteksi objek).
  - Pelacakan antar frame (30 FPS) pakai **OpenCV Tracker (ByteTrack/CSRT)** + opsional
    segmentasi lokal **MobileSAM**.
  - Kontrol closed-loop **PID** ke **Motor/Servo HAT** (Pan-Tilt) — kode/desain disiapkan
    agar siap dikirim ke Pi kapan pun, tapi **tidak dijalankan di hardware fisik** untuk
    kebutuhan skripsi ini.

## Resource Komputasi untuk Eksperimen

- GPU untuk eksperimen kompresi & evaluasi: **Kaggle** (gratis, tersedia T4/P100).
- **Tidak** membeli GPU sendiri untuk keperluan eksperimen.
- **⚠️ [KEPUTUSAN 2026-09-07] GPU T4 SAJA — JANGAN pakai TPU** untuk eksekusi Kaggle
  mendatang, sampai ada arahan lain dari user. ~~Ini menggantikan rencana fallback TPU
  di entri `.agent/HANDOFF.md` 2026-08-24/2026-09-02~~ (fallback TPU itu masih tercatat di
  `scripts/kaggle/eval-calibration/kernel-metadata.resume-tpu.json` — file itu TIDAK
  dihapus, tapi JANGAN dipakai/di-push tanpa konfirmasi eksplisit user berikutnya).
  Kalau kuota GPU T4 habis, **tanya user dulu** sebelum beralih ke TPU — jangan
  otomatis switch seperti rencana lama.
  - **✅ [ARAHAN BARU user 2026-10-01 — menggantikan larangan TPU di atas, BERSYARAT]**: "kalau kuota GPU Kaggle tidak
    cukup, switch ke TPU Kaggle". Artinya: bila kuota GPU habis, BOLEH pindah ke TPU (kuota terpisah, ±30 jam/minggu
    menurut `scripts/kaggle/README.md`; cek angka aktual di UI Kaggle) TANPA bertanya lagi — tetapi hanya untuk pekerjaan
    yang secara teknis bisa jalan di TPU. Batasan terdokumentasi: (1) QLoRA memakai bitsandbytes NF4 yang CUDA-only → tidak
    bisa di TPU apa adanya (butuh jalur bf16-LoRA + torch_xla dgn bentuk input tetap); (2) jalur TPU evaluasi eksperimental
    & belum pernah sukses (kernel `rex-omni-baseline-tpu` lama ERROR; `generate()` XLA rawan lambat/gagal, README §Catatan
    TPU); (3) hasil TPU tak sepadan dgn baseline T4 (lingkungan beda) → evaluasi perbandingan tetap di GPU. Lakukan uji
    asap TPU kecil sebelum mengandalkannya; bila gagal, catat sbg temuan & tunggu reset kuota/kurangi cakupan.
  - **⚠️ [TEMUAN 2026-09-08]**: "GPU T4 saja" cuma soal T4-vs-TPU (`enable_gpu`
    vs `enable_tpu` di `kernel-metadata.json`) — **Kaggle tetap otomatis alokasi
    GPU model APAPUN dari pool yang tersedia saat itu** (T4 ATAU **P100** ATAU
    lainnya), tidak bisa kita pilih spesifik modelnya walau `enable_gpu: true`.
    Run pertama yang sukses (2026-09-08) dapat **Tesla P100**, bukan T4. Karena
    itu `torch`/`torchvision`/`Pillow` di `run_resume.py::install_deps()`
    **wajib tetap pin versi yang kompatibel ke KEDUA arsitektur** (P100 sm_60
    DAN T4 sm_75) -- lihat komentar di kode & `.agent/HANDOFF.md` 2026-09-08 untuk versi
    persis (`torch==2.7.1`, `torchvision==0.22.1`, `Pillow==10.4.0`). **JANGAN
    hapus/ubah pin ini tanpa alasan kuat + tes ulang** -- sudah makan 4 run GPU
    gagal (~1 jam total) untuk sampai ke kombinasi yang benar.
- **⚠️ [KEPUTUSAN 2026-09-07] Kredensial Kaggle kernel (GITHUB_TOKEN, KAGGLE_USERNAME,
  KAGGLE_KEY) via Kaggle Dataset privat `dimaspashaakrilian/vlm-edge-pi-credentials`,
  BUKAN Kaggle Secrets** — Secret yang di-attach interaktif lewat UI **terbukti tidak
  terbawa** saat kernel di-push via CLI (`kaggle kernels push`), bug Kaggle
  terdokumentasi (https://www.kaggle.com/product-feedback/467871), diverifikasi
  langsung sesi ini (gagal identik 3x push berturut-turut walau Secrets sudah
  di-toggle ON + Save Version di UI). Semua kernel proyek ini ke depan (Fase A/B/C,
  yang akan push berulang lewat CLI) HARUS pakai jalur Dataset ini, bukan Secrets —
  lihat `get_credential()` di `scripts/kaggle/eval-calibration/run_resume.py` untuk
  pola yang harus ditiru di kernel/orchestrator baru.
- **GitHub remote**: `https://github.com/PashaAkrilian/Vlm-Edge-Pi.git` (privat).
  Kredensial Kaggle (`~/.kaggle/kaggle.json`) & GitHub PAT (untuk clone dari dalam
  kernel) TIDAK PERNAH ditaruh di dalam folder proyek — lihat `.gitignore`.
- **⚠️ [TEMUAN 2026-10-20] Unduhan whole-archive dataset privat yang BARU dibuat bisa
  404 `DownloadDataset`** (kernel maupun lokal) walau status dataset `ready`; download
  per-file (`-f`) normal. Wrapper Fase B memakai `GGUF_FILES` (unduh per file + retry 3×60 s).
- **⚠️ [TEMUAN 2026-10-20] Fair-share `run_fase_b_matrix.py` membagi budget dgn SEMUA
  skenario non-done** (bukan hanya `--only`) → registry kosong + `--only B25..B32` = 0,2 j/
  skenario (terpotong). Workaround tanpa commit: unggah `scenario_registry.jsonl` berisi
  `done` untuk skenario lama ke dataset hasil sebelum run (n_pending turun).
- **[DEFINISI METRIK, dipastikan 2026-10-20]** R/P/F1 tabel Fase B = **macro-average per
  kategori** (`metrics.py::aggregate_f1`: TP/FP/FN dijumlah per kategori → P/R per kategori
  → rata-rata tanpa bobot → F1 harmonic); latensi = median `latency_s` per sampel.

## ⚠️ Catatan Lingkungan Kerja (ditambahkan 2026-09-07)

- Folder proyek sempat kehilangan `.git`/`.venv`/`.gitignore` saat user merapikan
  struktur folder (flatten direktori nested) di luar sesi Claude Code — riwayat git
  berhasil dipulihkan dari remote GitHub karena commit terakhir sudah ter-push
  sebelumnya. **Kalau ini terulang**: cek `git status`/`ls -la .git` dulu di awal
  sesi; kalau `.git` hilang tapi remote masih ada, `gh repo clone` ke folder
  sementara lalu transplant folder `.git`-nya (JANGAN clone langsung ke folder
  proyek yang sudah berisi file — akan gagal/menimpa).
- Nama folder paper referensi berganti dari `artikel/` (Indonesia) ke `article/`
  (Inggris) di luar sesi Claude Code juga — belum direkonsiliasi ke semua dokumen,
  lihat `article/README.md` untuk detail. Jangan asumsikan nama folder ini tetap
  sama tanpa dicek ulang tiap sesi baru.
- `~/.kaggle/kaggle.json` sudah terpasang & bekerja di mesin/environment kerja
  sesi 2026-09-07 ini — tapi environment sebelumnya (2026-09-02 dan lebih lama)
  memakai mesin berbeda tanpa kredensial ini. **Selalu verifikasi ulang** status
  autentikasi Kaggle (`kaggle kernels list --mine`) tiap sesi baru, jangan asumsi
  dari catatan sesi lama.
- **⚠️⚠️ [PENTING, 2026-09-08] `git clone` di dalam kernel Kaggle (`clone_repo()`
  di `run_resume.py`) SELALU ambil branch `main`, TIDAK PERNAH branch kerja
  manapun.** Kerja sesi-sesi ini sering di branch fitur (mis.
  `docs/kaggle-eksekusi-log-20260902`) — commit+push ke branch itu SAJA
  **TIDAK CUKUP**, kernel tetap clone kode lama dari `main`. **Wajib** setelah
  commit fix apapun yang dipakai kernel Kaggle: `git push origin HEAD:main`
  (fast-forward, aman selama `main` masih ancestor — cek dengan
  `git merge-base --is-ancestor origin/main HEAD`) SEBELUM push kernel.
  Kesalahan ini menyebabkan 2 run GPU terbuang (masing-masing 10-15 menit)
  sesi 2026-09-08 karena fix dikira sudah aktif padahal cuma ada di branch
  kerja. **Cek selalu**: `git log origin/main --oneline -3` harus menunjukkan
  commit terbaru sebelum push kernel manapun.
- **⚠️ Jebakan Kaggle terbukti 2026-10-17 (eksekusi Fase B; semua dari insiden
  run 4 jam buta + 5× push):**
  1. **`kaggle kernels push` hanya mengirim code_file** — file lain di staging
     TIDAK sampai (terbukti: subdirektori `scripts/` MAUPUN `scripts.zip`
     top-level absen di kernel). Repo GitHub kini **PRIVATE** → klone anonim
     di kernel mati. Solusi: kode divendor sbg **base64 di dalam code_file**
     (`scripts/kaggle/fase-b-gpu/push-vendored.sh`); cadangan klone dgn
     `GITHUB_TOKEN` dari dataset credentials via **GIT_ASKPASS** (token tak
     boleh masuk URL/log git).
  2. **`kaggle datasets create` utk dataset yang SUDAH ADA = exit 0** — pesan
     "title already in use" dicetak TAPI rc=0, jadi `create || version` tak
     pernah sampai ke `version` → operasi kecil (heartbeat) **senyap gagal
     selamanya**. Pola benar: **`datasets version` dulu**, `create` cadangan.
  3. **Log kernel tak bisa dibaca selama RUNNING** (stream API butuh
     web-session; API-key → 403/500; `kernels logs` selalu kosong; RPC
     `GetKernelSessionLog` v1 = halaman HTML). Observasi selama run =
     **dataset heartbeat terpisah** `<akun>/fase-b-hb-heartbeat` (stage per
     tahap setup & per skenario).
  4. Push gagal aneh ("Expecting value") bila metadata `kernel_type: notebook`
     + `code_file .py` → wajib **`kernel_type: script`**.
  5. **Antrean GPU bisa macet**: entry QUEUED ~100 menit itu rusak; antrean
     sehat ~2 menit. Aturan resmi user: **QUEUED >10 menit = cancel + push
     ulang** — otomatis di `scripts/kaggle/fase-b-gpu/watch_eval.sh`.
   6. Berhentiin sesi: CLI tak punya cancel → **`kaggle kernels delete`**
      (juga bebaskan kuota; log hilang — dump `kernels logs` dulu bila status
      sudah terminal, jangan di-delete saat ERROR sebelum log dibaca).
   7. **⚠️ Build llama.cpp default = CPU-ONLY** — cmake TIDAK auto-detect CUDA
      (flag `-DGGML_CUDA=ON` harus eksplisit) → llama-server di T4 jalan
      ~1 tok/s (24 skenario × 500 sampel mustahil; insiden run B1-B24 17 Okt
      tak pernah ketahuan karena semua request sudah 400). Image Kaggle T4
      LENGKAP: nvcc 12.8 di `/usr/local/cuda`, T4 sm_75 15,3 GB (diprobe).
      `ensure_llama_cpp(cuda=True)` kini wajib utk eval + **fail-fast** bila
      nvcc absen (mati di setup ~5 menit > bakar 11 jam CPU). Arsitektur
      default `LLAMA_CUDA_ARCH=75`. **Rintisan lanjutan (rerun #2): image punya
      nvcc tapi `stubs/libcuda.so` KOSONG & libcuda asli hanya di
      `/usr/local/nvidia/lib64` (di luar pencarian FindCUDAToolkit) → configure
      gagal `CUDA::cuda_driver target not found` → set cache
      `-DCUDA_cuda_driver_LIBRARY=<libcuda.so>` eksplisit (helper
      `_cuda_driver_lib()`). cmake image = pip 3.31.x.
   8. **llama-server (skema strict, ggml-org d89651a7) MENOLAK `repeat_last_n:
      -1`** → hard limit `0..INT32_MAX` → `invalid_argument` → **HTTP 400 utk
      SEMUA request** (9000 prediksi Fase B = `load_error`, F1=0). Fix: kirim
      = ukuran konteks (8192). Pelajaran umum: **baca body `HTTPError`** —
      urllib tak menyertakannya, `post_json` adapter kini menyorot body di
      pesan galat (tanpa itu diagnosis mustahil dari log saja).
   9. **Gaya mount `/kaggle/input/...` berubah antar era** (slug polos vs
      `/kaggle/input/datasets/<owner>/<slug>` vs `<owner>-<slug>`); loader
      dataset wajib kandidat multi-gaya + **glob scan** (insiden: 6 skenario
      OCR gagal total padahal dataset ter-attach — kandidat cuma owner LAMA
      `dimaspashaakrilian`, dataset pindah ke `nxtirfan`).
   10. **Inspeksi image kernel MURAH via probe**: `kaggle kernels push` utk
       script kernel mini (30 baris: nvcc/GPU/torch) auto-QUEUED → status →
       logs; ~3 menit, beberapa detik GPU. Pakai utk hal tak pasti (toolkit,
       versi driver) SEBELUM bakar run 11 jam.
   11. **Verifikasi payload/BB lokal dulu sebelum run Kaggle**: bangun
       llama.cpp pin `LLAMA_CPP_REF` (cmake ~5 menit) + unduh 1 model kecil +
       mmproj dari dataset GGUF (kaggle datasets download -f) → server lokal
       reproduksi bug 400 + buktikan fix 200 & isi jawaban; ~15 menit, kuota
       nol. `heartbeat.py` juga sudah ikut pola `version`-dulu (bug sama dgn
       wrapper: `create || version` = senyap, insiden run B1-B24).
   12. **`TimeBudget(flush_margin_minutes=15)` = jebakan utk budget PER-SKENARIO**
       (run #2: semua skenario stop ≈12 mnt, n=138–175/500 padahal budget 0,45 h).
       Margin 15 mnt dirancang utk run utuh 11,5 h; pada fair-share 0,45 h efeknya
       kebalik (`has_time` mati begitu sisa <15 mnt). Fix: margin proporsional
       `min(15, max(2, budget_jam*6))` menit (run_eval.py).
   13. **Dataset bisa dikemas DOBEL-DIR** (`nxtirfan/vlm-edge-ocr-totaltext`:
       gambar di `totaltext/totaltext/imgNNN.jpg`, anotasi merujuk
       `totaltext/imgNNN.jpg`) → jangan percaya path literal; resolver wajib
       fallback index nama-file (`_resolve_image` + `rglob`). Error FileNotFound
       dari iterasi generator dataset terjadi DI LUAR try per-sampel run_eval →
       bila tak ditangani, unload terlewat (server bocor).
   14. **"done" PALSU**: skenario yg semua sampelnya `load_error` (server mati
       massal) TETAP ter-mark `done` dgn F1=0 (insiden B13–B15 run #2). Guard
       wajib: streak gagal beruntun (`EVAL_MAX_CONSEC_FAIL`, default 30) →
       raise `FATAL_SAMPLE_STREAK` SETELAH unload+flush; matrix TIDAK mark_done +
       HAPUS file hasil (krn resume per-sampel akan menganggap semua id selesai).
       Ciri curiga: `n`=target penuh tapi F1=0 dan record penuh `load_error`.
   15. **llama-server bisa SIGABRT saat load/decode** (`clip_init` saat load;
       `pre_decode`/`iterate` saat decode pertama) dgn klaim resource TAPI tanpa
       satu pun angka memori di log → wajib: (a) auto-restart (maks
       `LLAMA_SERVER_MAX_RESTART`, restart transien saat load sering sembuh —
       VRAM proses lama belum lepas); (b) `hw_diag()` (nvidia-smi/meminfo/disk)
       DITEMPEL di setiap pesan raise; (c) log APPEND + tail besar
       (80 baris/8000 char — tail 12/900 cuma menyisakan backtrace, pesan asli
       hilang). Diagnosis beda env (GPU) vs file rusak: muat model yg sama di
       llama.cpp lokal (CPU) — file GGUF sehat terbukti load+decode OK.
   16. **Reboot lokal tidak menghentikan run Kaggle** (cloud-side); yg hilang =
       watcher + `/tmp/fase-b-watch.log` + state. Pemulihan: `rm -f
       /tmp/fase-b-watch.state` lalu relaunch `setsid nohup watch_eval.sh
       <slug> <push-vendored.sh> </dev/null >>/tmp/fase-b-watch.log 2>&1 &`
       (KAGGLE_CONFIG_DIR akun2). Bukti kesehatan = baris `watcher mulai` +
       hb terbaru. Pastikan hanya SATU proses watcher (`pgrep -af watch_eval`).

## Constraint Penting

- **Wajib diuji dulu secara lokal/simulasi** (simulasi batas RAM, uji logika pipeline)
  **sebelum** membeli Raspberry Pi fisik — tujuannya menghindari salah beli spek
  (misal: ternyata butuh 8GB padahal sudah terlanjur beli 4GB, atau sebaliknya
  boros budget kalau ternyata 4GB sudah cukup).

## Keputusan Fokus TA & Metode Penelitian (2026-08-20)

- **TA fokus 100% pada koding & evaluasi model — TANPA hardware sama sekali.**
  Raspberry Pi 5 ditetapkan sebagai **future work** (arsitektur kode disiapkan agar
  bundle GGUF + setup siap "dikirim" ke environment Pi, tanpa dieksekusi sekarang).
- **Output matkul Metode Penelitian**: hanya desain/metode (bukan proposal penuh, bukan
  eksekusi) — disusun di `docs/riset/desain-penelitian.md`.
- **Uji statistik WAJIB** masuk metode: Wilcoxon signed-rank / paired t-test antar level
  kuantisasi, koreksi Holm-Bonferroni, effect size, CI bootstrap. Ini yang membedakan
  "komparasi" dari "penelitian".
- **Seluruh dokumen proyek ditulis dalam Bahasa Indonesia** (istilah teknis lazim
  berbahasa Inggris tetap asli).

### Keputusan Final Set & Task (revisi 2026-08-20, OpenCode)

- **Komparasi MULTI-MODEL (5 model), bukan 1 model**: Rex-Omni-3B, Qwen2.5-VL-3B-Instruct,
  YOLO-World S, LocateAnything-3B (riset saja — tidak deployable Pi), InternVL2-2B.
  Semua model diperlakukan **setara pada protokol evaluasi** kecuali klasifikasi
  *deployable Pi*; LocateAnything tidak masuk Pi karena arsitektur Parallel Box Decoding
  sulit dikonversi ke GGUF.
- **Komparasi MULTI-TASK (4 task)**: Detection, Pointing, Visual Prompting, OCR.
  **Keypointing DI-DROP** (tidak ada data eval resmi di Rex-Omni-EvalData).
  Kebijakan *task coverage*: model yang tidak mampu menghasilkan output pada suatu task
  dicatat sebagai temuan, bukan dikecualikan.
- **Alur 5 fase** (Fase D ditambahkan 2026-09-10, lihat `desain-penelitian.md` §12.5 & RQ7):
  A) seleksi 5 model (subset 300/task/dataset) → pemenang Pareto;
  B) kompresi pemenang (6 level GGUF × multi-task; 500 gambar/task, OCR 200);
  C) tuning QLoRA pemenang (resume per epoch) → bandingkan sebelum/sesudah;
  D) uji ketahanan konfigurasi deploy final terhadap 4 jenis degradasi citra
  (motion_blur/gaussian_noise/low_light/jpeg_compression × mild/severe, 9 skenario
  D1-D9, N=300) + bundle siap deploy ke Jetson Nano. Fase D BUKAN gerbang wajib
  (beda dari Fase 0 Kalibrasi) — kalau kuota GPU habis di Fase C, skripsi tetap
  defensibel tanpa Fase D.
- **Checkpoint/resume WAJIB di setiap run Kaggle**: hasil per-gambar ditulis
  *append-only* ke JSONL + manifest progres, di-upload berkala ke **Kaggle Dataset
  privat** (setiap ~25 sampel), dan saat resume kernel melewati sample_id yang sudah
  selesai — tidak ada inferensi ulang. Training QLoRA pakai `resume_from_checkpoint`.
- **Dataset**: format JSONL resmi `Mountchicken/Rex-Omni-EvalData` (mirror HF) agar
  sebanding dengan paper resmi. Detection: COCO/LVIS/RefCOCOg; Pointing: COCO point_eval/
  VisDrone; Visual Prompting: COCO visual_prompt_eval/Dense200; OCR: DocLayNet/TotalText/
  M6Doc.
- **Novelty tanpa hardware**: (1) evaluasi unified kuantisasi GGUF lintas task untuk VLM
  grounding (bukan teks-only LLM — memperluas arXiv:2601.14277), (2) seleksi multi-model
  + multi-task seragam dengan *task coverage*, (3) analisis sensitivitas task terhadap
  kompresi, (4) Pareto frontier akurasi × latensi × ukuran × RAM.

### Peningkatan Ketat Metodologi (revisi metopen 2026-08-20, OpenCode)

- **Kalibrasi harness wajib (sanity check)**: pipeline evaluasi harus mereproduksi angka
  paper resmi Rex-Omni pada COCO penuh (toleransi selisih ≤0.5%) SEBELUM subset dipakai.
- **Sampling disjoint**: subset Fase A (seleksi, 300 img) ≠ Fase B (kompresi, 500 img) ≠
  Fase C (tuning, 300 img) — mencegah bias seleksi/double-dipping.
- **Analisis daya a priori** *(dikoreksi 2026-09-30)*: N ≥ ((z₁₋α/₂+z₁₋β)/d_z)² × π/3
  (faktor π/3≈1,047 = 1/ARE Wilcoxon; Hodges & Lehmann 1956; Noether 1987; Cohen 1988;
  Faul dkk. 2007 G*Power). **N=300 (Fase A) → efek terkecil terdeteksi d_z = 0,166**
  (α 0,05, daya 0,80), di bawah efek "kecil" Cohen (0,2); melampaui preseden 200/domain
  Abdelkader 2026. N=500 (Fase B) krn d_z=0,15 butuh ≥365. ⚠️ Catatan lama menyebut
  d_z=0,15 "sedang" — KELIRU (Cohen: 0,2 kecil · 0,5 sedang · 0,8 besar). Efek teramati
  terkecil Fase A d_z=0,309. Detail: desain-penelitian.md §7.
- **Koreksi FDR Benjamini-Hochberg** ditambahkan (bukan hanya Holm) karena perbandingan
  simultan banyak (5 model × 4 task × 6 level).
- **Desain interaksi 2×2 (Fase C)**: FP16-untuned, FP16-tuned, Q4-untuned, Q4-tuned —
  mengisolasi degradasi ganda QLoRA(NF4) + GGUF(Q4); analisis pakai Two-Way RM-ANOVA.
- **Fairness protokol**: prompt = instruksi semantik sama + chat template native tiap
  model; parsing output dinormalisasi ke `[ymin,xmin,ymax,xmax]` pada rentang [0,1000];
  kegagalan parse (IoU=0) dicatat; resolusi native tiap model + kontrol 640x640.
- **Plan B GGUF**: jika konversi GGUF Rex-Omni gagal (decoding next-point vs parser
  llama.cpp), beralih ke kompresi via HF Transformers (GPTQ/AWQ/NF4) — metodologi &
  uji statistik tetap identik.
- **Estimasi daya teoretis**: pengganti pengukuran hardware riil, berbasis FLOPS ×
  efisiensi target deploy (Jetson Nano: Cortex-A57 + GPU Maxwell 128-core, envelope
  5–10W — update 2026-08-24 dari semula ARM A76 Pi 5), dicatat sebagai limitasi.
- **Milestone mandiri**: Fase A+B sudah cukup berdiri sendiri sebagai skripsi komparasi
  kompresi yang defensibel jika kuota/waktu menipis (contingency plan).
- **Latensi/RAM**: warmup 5 run + median dari 5 pengukuran; RAM di-sample per 50ms.

## Asal-usul Proyek

- Riset ini bermula dari percakapan eksplorasi dengan Claude.ai (chat) yang membahas
  kelayakan kompresi VLM grounding untuk edge device. Lihat entri pertama di
  `.agent/HANDOFF.md` untuk konteks lengkap.

## Cara Pakai File Ini

- Update file ini **hanya** jika ada keputusan/fakta baru yang sifatnya jangka panjang
  (bukan detail teknis sesi tertentu — itu tempatnya di `.agent/HANDOFF.md`).
- Jangan hapus fakta lama tanpa alasan kuat; kalau keputusan berubah, catat perubahannya
  beserta alasannya, jangan cuma menimpa diam-diam.

## Index Dokumen Teknis

| Dokumen | Isi | Untuk Siapa |
|---|---|---|
| `docs/arsip-era-pi/Architecture.md` | Arsitektur teknis: layer, data flow, dependency, failure modes | Developer / AI scaffold |
| `docs/arsip-era-pi/Design.md` | Alasan di balik setiap keputusan desain | Reviewer / dosen / developer |
| `docs/arsip-era-pi/PRD.md` | Requirements, user stories, success criteria, milestones | Mahasiswa / reviewer |
| `docs/arsip-era-pi/Rules.md` | Aturan coding, evaluasi, deployment, anti-patterns | Semua contributor |
| `docs/riset/skema-evaluasi.md` | Skema JSONL, manifest, bundle, input/output, parsing | Developer / AI scaffold |
| `docs/riset/desain-penelitian.md` | Desain & metodologi penelitian (matkul Metopen) | Dosen matopen |
| `docs/arsip-era-pi/panduan-raspberry-pi.md` | Panduan lengkap Pi 5 (hardware, setup, SD card) | Semua yang pakai Pi |
| `docs/riset/pemilihan-model.md` | Analisis kandidat model & teknik kompresi | Referensi riset |

## Fakta tambahan 2026-11-07 (naskah kapita_selekta / evaluasi Jetson) — durable

- Naskah VP-NAV = `deliverable/kapita_selekta/artikel_smds/main.tex` (EN, dikirim) + `main_id.tex`; semua angka naskah dibangkitkan dari `deliverable/kapita_selekta/data/reanalisis_person.json` oleh `skrip/reanalisis_person.py` (mereproduksi angka resmi lebih dulu). Jangan mengetik angka tangan.
- Evaluasi Jetson: 3 keluaran "degenerat" = putaran pengulangan (duplikat persis); generasi dibatasi KONTEKS 2.048 token, bukan `max_tokens` 4096 (2048 - token visual - 5 x kotak = 48-52); latensi 7.866 s = artefak percobaan ulang (bersih maks 2.297 s);
  latensi bersih naik dgn kerumunan (median 659 s untuk 1 orang -> ~1.280 s untuk >=10 orang; regresi 573 s + 57 s/kotak, R2 0,46); klaim "biaya tetap mendominasi" pernah muncul dari titik pengungkit dan DIBUANG.
- COCO val2017: maks 14 anotasi orang/gambar (termasuk crowd); 28/300 gambar sampel punya wilayah crowd; kelompok "13 orang" bersifat terbuka (>=13).
- Q4_K_M = jangkar tuning sejak desain 2026-09-26 (bukan hasil aturan optimasi); semua level 4-bit untuned > 2,8 GB; "tidak signifikan" != ekuivalen; CI/TOST kuantisasi butuh data Fase B per-sampel (hanya di Kaggle).
- Tabel 1 naskah = varian V5 A-fix (Qwen jamak + InternVL3 FP32 satu ubin 448); Rex-Omni memimpin 21/21 bobot λ x 6 varian. YOLO-World τ tetap 0,05.
- `scripts/eval/results/*` di-gitignore (data mentah tidak ada di remote). Kit Jetson lanjutan: `deliverable/kapita_selekta/skrip/README_LANJUTAN.md` (belum diuji di perangkat).
- Perlu sinkron: `deliverable/metopen/latex/main.tex` menyebut 868 s/gambar (rata-rata termasuk percobaan ulang; median 716 s, satu-percobaan 712 s).

## Fakta tambahan 2026-11-07 (sesi lanjutan: Fase B/C di laptop) — durable

- Data per-sampel Fase B/C ada di Kaggle (bukan di repo): `nxtirfan/vlm-eval-results-faseb` (level), `alverlfarfaraway/vlm-eval-results-faseb` (kontrol B25–B32), `nxtirfan/vlm-eval-results-fasec` (C1–C4); salinan lokal `scripts/eval/results/fase_b|fase_b_ctrl|fase_c` (gitignore). Akun: `akun_kaggle/kaggle.json` = nxtirfan, `kaggle1_*` = dimaspashaakrilian, `kaggle2_*` = alverlfarfaraway.
- Pembanding tuned vs untuned yang SETARA = B29–B32 (Q4_K_M + mmproj Q8_0), bukan B13–B16 (mmproj FP16). Hasil GPU: tuned LEBIH RENDAH (deteksi -2,1 poin, p terkoreksi < 0,001; person -3,0 [-7,4; +0,4]); protokol GPU = prompt multi-kategori; gerbang merge gagal.
- Kuantisasi (CI bootstrap, F1 makro): Q4_K_M OCR -1,4 [-2,4; -0,4]; margin ekuivalensi TOST terkecil Q4_K_M = 2,3 poin. `skrip/analisis_fase_bc.py` memverifikasi identitas 20/20 dgn angka terbit; p Wilcoxon B2 14/16 dalam 0,002.
- Naskah memuat 45 pustaka (OpenAlex+Crossref; BUKAN tinjauan sistematis). Laptop (5,3 GB RAM) tak mampu menjalankan GGUF 2,8 GB: baseline untuned harus di Jetson.
