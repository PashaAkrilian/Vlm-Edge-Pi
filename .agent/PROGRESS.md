# Progress Riset

Checklist fase-fase riset skripsi. Update status checkbox (`[ ]` → `[x]`) dan isi
kolom catatan singkat di tiap fase saat ada progres baru. Jangan hapus catatan lama —
tambahkan dengan tanggal agar riwayat progres tetap terlihat.

---

- [ ] **Fase 0: Fondasi Raspberry Pi** (belajar dasar GPIO, kamera, CV dasar)

  **Catatan:**
  -

- [x] **Fase 1: Studi literatur & penetapan model final**

  **Catatan:**
  - **2026-08-20**: Studi literatur mendalam selesai (28 paper di `artikel/README.md`). Menetapkan **Rex-Omni-3B** sebagai model utama karena arsitektur dasarnya (Qwen2.5-VL) memiliki kompatibilitas penuh dengan `llama.cpp` (format GGUF Q4_K_M) untuk CPU ARM Raspberry Pi 5.
  - Ditambahkan rencana implementasi robotik fisik: **Active Pan-Tilt Object Tracking Camera Head** menggunakan Raspberry Pi + Camera Module + Servo/Motor HAT.
  - Untuk solusi latensi streaming, disepakati menggunakan arsitektur modular **"Keyframe VLM + Real-time OpenCV Tracker"** (VLM mendeteksi objek sekali, tracker melacak pada 30 FPS, opsional dikombinasikan dengan MobileSAM untuk segmentasi lokal).

- [ ] **Fase 2: Kompresi & evaluasi akurasi di Kaggle**

  **Catatan:**
  - **2026-10-19/20 (OpenCode) — FASE B TUNTAS 32/32 (N penuh)**: chosen quant **Q4_K_M**
    (B2: BH-FDR tak ada yang signifikan vs FP16; terdekat VP p-adj 0,0709). B25–B32 di
    akun3 (2 sesi: sesi 1 budget per-skenario 0,2 j → 7 partial; fix registry B1–B24 `done`
    + wrapper `GGUF_FILES` per-file (whole-archive dataset 404) → sesi 2 top-up penuh).
    Tabel B1b/B1c/B2 terisi + **Tabel B3** (Skor Kapabilitas QC + peringkat level,
    permintaan user 20 Okt: Q8_0 100,46 > Q5_K_M 100,18 > Q4_0 98,88 > Q4_K_M 98,72 >
    Q4_K_S 97,62; FP16 = 100, semua Δ ≤2,4%), `riset_fase B_19 October.pdf` final 4 hlm. res640: F1
    +0,20..+1,53 pp semua task; mmproj Q8_0 netral (2,95 GB vs 3,44 GB).
    Detail `.agent/HANDOFF.md` 2026-10-19/20.
  - **2026-10-20 (OpenCode) — Tabel B3 + rencana Fase C**: Skor Kapabilitas QC
    lintas 4 tugas → peringkat Q8_0 > Q5_K_M > Q4_0 > Q4_K_M > Q4_K_S (semua Δ
    ≤2,4% vs FP16; PDF 4 hlm). Fase C = Kaggle (bukan Jetson); smoke QLoRA
    LULUS 2026-09-30, tapi penuh 1 epoch ≈73,9 j GPU → K1/K2 menunggu keputusan
    user; kernel fase-c-train masih akun 1 → pindah akun dulu.
  - **2026-10-18 sesi 2 (OpenCode) — run #2 selesai hasil CAMPURAN → 6 fix → run #3 jalan**:
    Valid 9 skenario (B1–B11; det 0,72–0,74 / point 0,79–0,80 / vp 0,41–0,43) tapi **n<500**
    (bug margin `flush_margin=15 mnt` pada budget per-skenario — fix proporsional); **B13–B15
    q4_k_m "done" PALSU** (server SIGABRT di decode → semua load_error → guard
    `EVAL_MAX_CONSEC_FAIL`→`FATAL_SAMPLE_STREAK`); **OCR B4/B8/B12/B16 gagal** (dataset
    dikemas dobel-dir `totaltext/totaltext/` → resolver index `_resolve_image`); **B17–B24
    crash-load `clip_init`** (auto-restart + `hw_diag` + tail log besar utk diagnosis run #3).
    Commit `3660d48` di-push + vendor → **kernel v4 RUNNING 04:23Z**: B1–B13 lewat bersih,
    **B4 OCR ✅ fix terbukti**, B14 berjalan ±09:30Z (masih jalan saat cek 09:50Z); budget habis ±15:30Z → run #4 mop-up →
    chosen-quant → B25–B32 (akun3) → stats/pareto → tabel B. Detail `.agent/HANDOFF.md` 2026-10-18 Sesi 2.
  - **2026-10-17 (OpenCode) — EKSEKUSI Fase B DIMULAI (akun `nxtirfan`)**: konversi
    GGUF **level penuh TUNTAS & terverifikasi** (8 file: fp16/q8_0/q5_km/q4_km/
    q4_ks/q4_0 + 2 mmproj di `nxtirfan/vlm-edge-gguf-rex`). Run eval pertama jalan
    4 jam buta (log Kaggle hanya terbaca pasca-run) → dihapus; **5× push menghasilkan
    4 perbaikan fundamental**: repo GitHub PRIVATE (klone anonim mati), `kernels push`
    hanya kirim code_file (→ vendor **base64** di code_file + GITHUB_TOKEN via
    GIT_ASKPASS), `datasets create` pada dataset ada = **exit 0 no-op** (→ hb
    `version`-dulu), `kernel_type: script`. Sistem pantau baru `watch_eval.sh`
    (aturan user: **QUEUED >10 mnt auto-cancel + push ulang**). **Kernel eval v7
    (B1–B24, N default §7 500/200) berjalan — menunggu hasil sinkron ke
    `nxtirfan/vlm-eval-results-faseb`**; lalu chosen quant → B25–B32 → stats/pareto
    → tabel B. Detail `.agent/HANDOFF.md` 2026-10-17.
  - **2026-09-13 (Claude Code) — Task Pointing diimplementasikan (5 model) + fix bug
    orkestrasi budget waktu**: `metrics.py` (point_in_polygon/point_in_mask/
    match_points, TANPA pycocotools/shapely), `datasets/coco_pointing.py` (baru,
    reuse anotasi COCO field `segmentation`), `predict_pointing()` di base.py + 5
    adapter (Rex-Omni & LocateAnything verbatim source/README resmi; InternVL2/
    Qwen2.5-VL BELUM diverifikasi live; YOLO-World pakai titik-tengah-box). Bug
    orkestrasi (1 skenario lambat "memakan" budget skenario lain) DIPERBAIKI:
    fair-share + cap 2.5 jam/skenario (`run_fase_a.py`). 10/20 skenario Fase A kini
    jalan (Detection+Pointing), 10 sisanya (VP/OCR) msh `not_implemented`. LocateAnything
    dicoba lagi atas permintaan user (retry Detection dgn max_new_tokens=512 yg
    belum pernah diuji live). Kernel v7 di-push. Detail `.agent/HANDOFF.md` 2026-09-13.
  - **🎉 2026-09-11/12 (Claude Code) — Fase A Detection FINAL: 4/5 model, LocateAnything
    dilepas sbg limitasi**: Setelah 6 push kernel (v1-v6) lintas 2 hari, hasil final
    (N=300, COCO Detection): **Rex-Omni F1=0.7282** (tertinggi) > Qwen2.5-VL F1=0.6086
    > YOLO-World F1=0.5852 > InternVL2 F1=0.3612. Urutan ini konsisten kualitatif dgn
    ekspektasi desain-penelitian.md. **LocateAnything dilepas** setelah 3 bug fundamental
    berbeda ditemukan (import decord/lmdb; attn_implementation submodule; over-generation
    runaway ~340 box/kategori TANPA fix bersih tersedia — diverifikasi ke source resmi,
    `repetition_penalty` tidak dipakai model ini sama sekali) — dicatat sbg limitasi
    arsitektur (konsisten §2.1: sudah ditandai tidak GGUF-deployable). **InternVL2**
    sempat F1=0.0000 2x krn prompt salah + bug parser (format asli `label[[x,y,x,y]]`
    tanpa tag, beda dari dokumentasi umum `<ref>/<box>`) — setelah diperbaiki DAN
    ketemu bug orkestrasi terpisah (1 skenario lambat "memakan" budget skenario lain
    dlm 1 budget waktu bersama, dicatat sbg TODO struktural), retry final dgn budget
    penuh sukses. Detail lengkap `.agent/HANDOFF.md` 2026-09-11/12. **Belum bisa isi Tabel
    A1/A2 resmi** — baru 1/4 task (Detection), Pointing/VP/OCR (0/5 model) blm mulai.
  - **2026-09-10 (Claude Code) — Fase A kernel v1 COMPLETE: 3/5 model sukses, hasil
    pertama**: Rex-Omni F1=0.7282, Qwen2.5-VL F1=0.6086, YOLO-World F1=0.5852
    (N=300, COCO Detection). LocateAnything gagal (`decord`/`lmdb` hilang, sudah
    difix) & InternVL2 F1=0.0000 (prompt salah total — bukan performa asli, sudah
    ditulis ulang ke format resmi via WebSearch, belum diverifikasi live). Isolasi
    kegagalan per-skenario TERBUKTI bekerja (2 model gagal tidak menghentikan yang
    lain). Dikembalikan ke user: retry sekarang atau tunggu. Detail `.agent/HANDOFF.md`
    update #5.
  - **2026-09-10 (Claude Code) — Fase A DIBUKA + `run_fase_a.py` pertama kali
    dibangun**: User konfirmasi terima kalibrasi dgn pengecualian terdokumentasi
    (§8.1 direvisi), Fase A resmi mulai. `run_fase_a.py` (orchestrator, TODO lama)
    dibangun + `scenario_registry.py` (implementasi kode §12.4, sebelumnya cuma
    dokumen). 2 prasyarat ditemukan+diperbaiki: penamaan model 3 skema berbeda
    (diselaraskan ke `MODEL_REGISTRY`), sampling disjoint §7 belum ada mekanisme
    kode (ditambah param `offset`, disjoint terjamin *by construction*). Cakupan
    versi ini: HANYA Detection (5/20 skenario) — 15 sisanya (Pointing/VP/OCR)
    `not_implemented` (gap engineering, bukan temuan ilmiah). Teruji lokal 2×
    (dry-run, resume-nya benar). **Belum dipush ke Kaggle** — 4/5 adapter belum
    pernah divalidasi live, dikembalikan ke user (push sekarang vs validasi
    1-per-1 dulu). Detail di `.agent/HANDOFF.md` update #4.
  - **2026-09-10 (Claude Code) — Kalibrasi Fase 0 FINAL: Tabel 0 terisi, status ❌
    (F1=68.16% vs paper 72.0%, gap 3.84 poin)**: Kernel v15 (`max_tokens=4096`, config
    generation match resmi) selesai — TP/FN persis identik dgn v14, seluruh +6143 FP
    baru 100% "hallucination" (token ekstra cuma nambah box spurious, BUKAN memulihkan
    deteksi terlewat — recall 0% berubah). `max_tokens` tetap 4096 (metodologis benar)
    walau angkanya sedikit lebih jauh dari target ketimbang 2048. **Semua avenue teknis
    terverifikasi sudah dicek** (prompting, threshold, agregasi, generation config,
    NMS/post-processing) ke source resmi GitHub — tidak ada lagi bug konkret ditemukan.
    Sisa gap kemungkinan besar dari ketidaklengkapan anotasi GT COCO (terverifikasi
    visual) + over-generation model. **Dikembalikan ke user utk keputusan final**
    (terima sbg limitasi vs investigasi lanjutan) — Tabel 0 §12.0 desain-penelitian.md
    sekarang terisi lengkap dgn kronologi. Detail di `.agent/HANDOFF.md` update #3.
  - **2026-09-10 (Claude Code) — Fase D (Ketahanan Degradasi Citra) BARU ditambahkan**:
    Atas permintaan user (adaptasi pola *Full Factorial Design + Degradation Injection*
    dari notebook Kaggle terpisah miliknya, `spatial-spectral-gmm-landcove`), ditambahkan
    fase ke-5 (RQ7, H0₇, §12.5): 9 skenario (D1 *clean* + 4 jenis degradasi ×
    mild/severe — motion_blur, gaussian_noise, low_light, jpeg_compression, param
    mengacu ImageNet-C) menguji ketahanan konfigurasi deploy final. Total skenario
    65→**74**. Kode baru & teruji lokal: `scenario_matrix.py` (generator semua matriks
    skenario A/B/C/D), `degradation.py` (implementasi 4 fungsi degradasi, diverifikasi
    visual + test otomatis PASS). **Belum ada orchestrator `run_fase_d.py`** — baru bisa
    dieksekusi setelah Fase B/C selesai. Detail di `.agent/HANDOFF.md` 2026-09-10 update #2.
  - **2026-09-10 (Claude Code) — Angka resmi paper ditemukan, gap kalibrasi 10.58→3.41
    poin**: TODO kritis dari sesi sebelumnya (bandingkan F1 harness ke angka resmi
    Rex-Omni, §8.1 toleransi ≤0.5%) dikerjakan. Angka resmi: **F1@IoU0.5=72.0%**
    (Tabel 2, `article/1-model-diuji/Rex-Omni.pdf` hlm.14). Ditemukan bug metodologi nyata:
    `metrics.py::aggregate_f1` micro-average, padahal paper pakai **macro-average
    per kategori** — setelah fix, gap turun ke 3.41 poin (masih ❌ toleransi). Sisa
    gap didominasi precision rendah (bukan recall) — sedang diinvestigasi lewat
    logging box mentah + `analyze_precision_gap.py` (baru). **Kernel v14 sedang
    jalan di Kaggle** (checkpoint dataset baru `-boxlog`), ~6 jam. Detail lengkap
    di `.agent/HANDOFF.md` 2026-09-10. Tabel 0 (§12.0) MASIH ❌, belum boleh lanjut Fase A.
  - **2026-08-20**: Desain & metode penelitian (output matkul Metode Penelitian) disusun
    & direvisi besar di `docs/riset/desain-penelitian.md` — fokus **koding & evaluasi model tanpa
    hardware**; Raspberry Pi ditetapkan sebagai *future work*.
  - **Rencana akhir**: komparasi **5 model** (Rex-Omni, Qwen2.5-VL-3B, YOLO-World S,
    LocateAnything-3B, InternVL2-2B) × **4 task** (Detection, Pointing, Visual Prompting,
    OCR; keypointing di-drop) × kuantisasi GGUF (FP16, Q8_0, Q5_K_M, Q4_K_M, Q4_K_S,
    Q4_0) pada pemenang.
  - **Protokol checkpoint/resume** setiap run Kaggle: JSONL append-only + manifest +
    upload berkala ke Kaggle Dataset privat; resume melewati sample yang sudah selesai.
  - **Peningkatan metodologi metopen** (revisi 2026-08-20): kalibrasi harness (reproduksi
    angka paper Rex-Omni, toleransi ≤0.5%), sampling disjoint antar fase, power analysis
    tertulis (N≥365, dipakai 500), koreksi FDR Benjamini-Hochberg, desain interaksi 2×2
    (tuning × kuantisasi) di Fase C, fairness protokol (prompt native + parsing seragam),
    Plan B GGUF (fallback ke GPTQ/NF4 via HF Transformers), estimasi daya teoretis, dan
    milestone mandiri Fase A+B (contingency).
  - Eksekusi Kaggle masih menunggu slot TPU/kuota GPU; kodingan (`scripts/`) belum dibuat
    (sesuai permintaan user — dokumen dulu, kode kemudian).
  - **2026-08-20 (Claude Code)**: Kodingan eval harness **sudah dibuat** (`scripts/eval/`)
    — checkpoint/resume, metrics F1@0.5, adapter Rex-Omni + mock, loader COCO + sintetis.
    **21 test lokal PASS** (`scripts/eval/test_harness_local.py`, tanpa GPU). Kernel
    Kaggle kalibrasi (`scripts/kaggle/eval-calibration/`) sudah ditulis lengkap tapi
    **sengaja belum dipush** — user mau bertahap. Baru model Rex-Omni + task Detection;
    model/task lain menyusul.
  - **🎉 2026-09-09 (Claude Code) — KALIBRASI FASE 0 RESMI SELESAI (harness)**:
    Kernel v13 jalan **6.2 jam**, proses **4952/4952** gambar COCO val2017
    berlabel (dari 5000 total, 48 gambar tanpa anotasi objek — bukan bug,
    terverifikasi ke file anotasi resmi). **F1@IoU0.5 = 0.6142** (precision
    0.5809, recall 0.6517), **0 gagal**. Hasil tersimpan
    `scripts/eval/results/fase0-kalibrasi-rex-omni-fp16-coco-full-20260908.jsonl`.
    Angka ini konsisten dengan test subset 500-sampel sehari sebelumnya
    (F1=0.6334) — saling menguatkan. **⚠️ Kalibrasi BELUM 100% dianggap
    "lolos"** — TODO §8.1 (bandingkan ke angka resmi paper Rex-Omni,
    toleransi ≤0.5%) **masih belum dikerjakan sama sekali**, perlu dicari
    angka F1/mAP resmi COCO dari paper/repo Rex-Omni dulu. Fix bonus:
    checkpoint upload sekarang benar-benar jalan (496× upload sukses
    sepanjang run, sebelumnya selalu gagal).
  - **🎉 2026-09-08 (Claude Code) — ANGKA EMPIRIS PERTAMA berhasil didapat**:
    Setelah kredensial Kaggle beres (dataset `vlm-edge-pi-credentials`
    menggantikan Secrets yang terbukti bug saat CLI push — lihat
    `.agent/HANDOFF.md`) dan **5 bug nyata** ditemukan+diperbaiki berurutan (path
    mount dataset Kaggle beda konvensi, `git clone` kernel selalu ambil
    branch `main` bukan branch kerja, Pillow ke-install 2× versi beda →
    gagal load semua gambar, PyTorch 2.8+ hapus dukungan GPU P100 yang
    Kaggle alokasikan, torch/torchvision versi tidak berpasangan, upload
    checkpoint tidak pernah kirim `dataset-metadata.json`) — kernel
    `eval-resume-anti-timeout-gpu` versi 12 **SELESAI SUKSES**:
    **Rex-Omni-3B FP16, 500 sampel acak COCO val2017 Detection, F1@IoU0.5 =
    0.6334 (precision 0.617, recall 0.651), 0/500 gagal**. Hasil tersimpan
    `scripts/eval/results/fase0-rex-omni-fp16-coco-500sample-20260908.jsonl`
    (lokal saja, di-gitignore). **⚠️ INI BUKAN kalibrasi Fase 0 resmi** —
    `desain-penelitian.md` §8.1 mensyaratkan COCO val2017 **penuh** (5000
    gambar) dibanding angka resmi paper (toleransi ≤0.5%), TODO perbandingan
    ke angka paper juga belum diimplementasikan. Tapi ini pembuktian nyata
    pertama bahwa **seluruh pipeline (auth→clone→install→load model→load
    data→inferensi→metrik→simpan) benar-benar bisa jalan end-to-end di
    Kaggle GPU**. Detail kronologi debugging lengkap di `.agent/HANDOFF.md`.
  - **2026-09-07 (Claude Code) — Penyempurnaan metodologi besar (belum eksekusi)**:
    Metrik Pointing/OCR divalidasi ke source resmi GitHub Rex-Omni (hasilnya beda dari
    asumsi awal — lihat `desain-penelitian.md` §12). Didesain **65 skenario eksplisit**
    bernomor (A1-A20, B1-B28, C1-C16) + formula normalisasi U(x) + 2 syarat eligibility
    pemenang + protokol checkpoint 2-level (`scenario_registry.jsonl`, skema di
    `Schema.md` §2.2, **belum diimplementasi di kode**). `run_fase_a.py` (orchestrator
    Fase A) masih belum ada. Detail lengkap di `.agent/HANDOFF.md`.
  - **2026-09-02 (Claude Code) — Eksekusi pertama ke Kaggle, GAGAL di prasyarat**:
    Dataset checkpoint privat `dimaspashaakrilian/vlm-edge-pi-checkpoints` dibuat
    (sebelumnya belum ada). Kernel `eval-resume-anti-timeout-gpu` (Fase 0 kalibrasi,
    Rex-Omni FP16, 500 sampel COCO detection, varian anti-timeout `run_resume.py`)
    **dipush ke GPU** — status **ERROR dalam 3 detik**, BUKAN karena kuota GPU habis,
    tapi karena Kaggle Secret `GITHUB_TOKEN` belum diset di kernel ini → `git clone`
    repo privat gagal (`could not read Username for 'https://github.com'`). Kuota GPU
    nyaris tidak terpakai (gagal sebelum load model). **Blocker**: Kaggle Secrets cuma
    bisa diset lewat Kaggle web UI (Kernel editor → Add-ons → Secrets), tidak lewat
    API/CLI — perlu aksi manual user sekali (`GITHUB_TOKEN` wajib, `KAGGLE_USERNAME`+
    `KAGGLE_KEY` direkomendasikan) sebelum run berikutnya. Lihat `.agent/HANDOFF.md` untuk
    detail & langkah selanjutnya.

- [ ] **Fase 3: Uji logika pipeline di lokal**

  **Catatan:**
  -

- [ ] **Fase 4: Simulasi batas resource Pi**

  **Catatan:**
  -

- [ ] **Fase 5: Beli & setup Raspberry Pi**

  **Catatan:**
  - **2026-08-20**: Target FINAL ditetapkan: **Raspberry Pi 5 8GB** (bukan mini PC).
    Panduan lengkap (spesifikasi, anggaran ±Rp 4 jt, 8 langkah setup, ekspektasi performa,
    checklist pembelian) ada di `docs/arsip-era-pi/panduan-raspberry-pi.md`. Pembelian menunggu
    validasi Fase A+B di Kaggle.
  - **2026-08-20**: Storage FINAL = **SanDisk Extreme 64GB A2 ×2** (utama + cadangan).
    Datasheet + benchmark nyata Pi 5 + alasan (kelas A2, limit slot ±100MB/s, High
    Endurance lebih lambat) di `docs/arsip-era-pi/panduan-raspberry-pi.md` §6. Anggaran total
    disesuaikan menjadi ±Rp 3,7–4,0 jt.
  - **⚠️ 2026-08-24 — TARGET DIGANTI**: Raspberry Pi 5 → **NVIDIA Jetson Nano B01 Basic
    Kit 4GB**, dan DIBELI LANGSUNG oleh user (second/buka-dus, ±Rp 2–2,5 jt, termasuk
    adaptor + casing) tanpa menunggu validasi Fase A+B. Spek diverifikasi resmi dari
    developer.nvidia.com; analisis risiko 7 poin + solusi + checklist beli tambahan
    (kamera IMX219 — BUKAN IMX708, fan, microSD) ada di **`docs/panduan/jetson-nano.md`**.
    Panduan Pi lama ditandai usang. Implikasi RAM 4GB shared tercatat di .agent/MEMORY.md.
    Fase ini kini = "Beli & setup Jetson Nano".

- [ ] **Fase 6: Deploy model & integrasi kamera**

  **Catatan:**
  - **2026-11-07:** deploy di Jetson B01 TERCAPAI (llama.cpp d89651a7b CPU; Q4_K_M tuned + mmproj Q8_0 = 2,78 GB; node ROS 2 diuji dgn frame sintetis). Kamera fisik belum diuji (reboot berulang, dugaan catu daya). Evaluasi 300 gambar COCO person SELESAI: F1 0,476 (semua) / 0,683 (tanpa 3 gambar degenerat), median 716 s, RSS puncak 3,05 GB, 50 °C. Kit lanjutan (untuned, guard, lowres, repeat, yolo) siap di `deliverable/kapita_selekta/skrip/`, belum dijalankan.

- [ ] **Fase 7: Pengujian & pengambilan data skripsi**

  **Catatan:**
  - **2026-11-07:** analisis pasca-hoc atas evaluasi Jetson (bootstrap CI, sapuan IoU, penyaringan keluaran, crowd-ignore) selesai dan masuk naskah `deliverable/kapita_selekta/` (target special issue VP-NAV). Baseline untuned di perangkat BELUM ada (fase `untuned` kit lanjutan: 110 gambar, ~28 j; 40 pertama = uji awal ~10 j).

- [ ] **Fase 8: Penulisan skripsi**

  **Catatan:**
  -

---

_Terakhir diupdate: 2026-11-07 (evaluasi Jetson 300 gambar selesai; naskah kapita_selekta direvisi; lihat STATUS/HANDOFF). Sebelumnya 2026-10-20 (FASE B TUNTAS 32/32 — tabel B1/B1b/B1c/B2 + PDF final; Fase 2 tahap A+B selesai)._
