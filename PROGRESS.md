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
  - **2026-08-20**: Desain & metode penelitian (output matkul Metode Penelitian) disusun
    & direvisi besar di `docs/metopen-design.md` — fokus **koding & evaluasi model tanpa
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
  - **2026-09-07 (Claude Code) — Penyempurnaan metodologi besar (belum eksekusi)**:
    Metrik Pointing/OCR divalidasi ke source resmi GitHub Rex-Omni (hasilnya beda dari
    asumsi awal — lihat `metopen-design.md` §12). Didesain **65 skenario eksplisit**
    bernomor (A1-A20, B1-B28, C1-C16) + formula normalisasi U(x) + 2 syarat eligibility
    pemenang + protokol checkpoint 2-level (`scenario_registry.jsonl`, skema di
    `Schema.md` §2.2, **belum diimplementasi di kode**). `run_fase_a.py` (orchestrator
    Fase A) masih belum ada. Detail lengkap di `HANDOFF.md`.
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
    `KAGGLE_KEY` direkomendasikan) sebelum run berikutnya. Lihat `HANDOFF.md` untuk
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
    checklist pembelian) ada di `docs/panduan-raspberry-pi.md`. Pembelian menunggu
    validasi Fase A+B di Kaggle.
  - **2026-08-20**: Storage FINAL = **SanDisk Extreme 64GB A2 ×2** (utama + cadangan).
    Datasheet + benchmark nyata Pi 5 + alasan (kelas A2, limit slot ±100MB/s, High
    Endurance lebih lambat) di `docs/panduan-raspberry-pi.md` §6. Anggaran total
    disesuaikan menjadi ±Rp 3,7–4,0 jt.
  - **⚠️ 2026-08-24 — TARGET DIGANTI**: Raspberry Pi 5 → **NVIDIA Jetson Nano B01 Basic
    Kit 4GB**, dan DIBELI LANGSUNG oleh user (second/buka-dus, ±Rp 2–2,5 jt, termasuk
    adaptor + casing) tanpa menunggu validasi Fase A+B. Spek diverifikasi resmi dari
    developer.nvidia.com; analisis risiko 7 poin + solusi + checklist beli tambahan
    (kamera IMX219 — BUKAN IMX708, fan, microSD) ada di **`docs/panduan-jetson-nano.md`**.
    Panduan Pi lama ditandai usang. Implikasi RAM 4GB shared tercatat di MEMORY.md.
    Fase ini kini = "Beli & setup Jetson Nano".

- [ ] **Fase 6: Deploy model & integrasi kamera**

  **Catatan:**
  -

- [ ] **Fase 7: Pengujian & pengambilan data skripsi**

  **Catatan:**
  -

- [ ] **Fase 8: Penulisan skripsi**

  **Catatan:**
  -

---

_Terakhir diupdate: 2026-08-20 (inisialisasi struktur proyek, semua fase masih 0%)._
