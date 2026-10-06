# STATUS — Sudah Sampai Mana

> **Baca ini pertama.** Satu halaman, ringkas, selalu diperbarui. Detail ada di berkas
> yang dirujuk. Terakhir diperbarui: **2026-10-05**.

## Pertanyaan inti penelitian

Model VLM *grounding* mana, pada level kompresi mana, yang **masih muat dan layak
dijalankan** di NVIDIA Jetson Nano B01 (4 GB RAM *shared*) — diukur lewat akurasi ×
latensi × ukuran × RAM, dengan RAM sebagai **kendala keras** (bukan sekadar bobot).

## Progres eksekusi

| Fase | Skenario | Status | Hasil ringkas |
|---|---|---|---|
| **0 — Kalibrasi** | 1 | ✅ **Selesai** | F1 68,16% vs paper 72,0% (selisih 3,84 poin, diinvestigasi tuntas & diterima sbg pengecualian terdokumentasi) |
| **A — Seleksi model (tugas, COCO)** | 24 | ✅ **24/24** | **Pemenang Rex-Omni-3B — PASTI** (aturan gabungan ½(QC tugas + QC domain) = 0,5944; Qwen 0,4525; semua sel domain tuntas). QC tugas 0,6671 [0,650–0,676]; peringkat 1 di 100% bootstrap & 21/21 bobot |
| **A — Lintas domain (Tabel A3)** | 16 | ✅ **16/16 N=300** | A40 (Qwen×VisDrone) **TUNTAS** (diverifikasi dari dataset Kaggle, 300 id unik): F1 **0,1111** → QC domain Qwen 0,4067 [0,392–0,418]. Keputusan gabungan ½(QC tugas+QC domain): Rex-Omni 0,5944 > Qwen 0,4525 > InternVL3 0,2962; **Rex-Omni menang di 21/21 titik sapuan λ**. Tabel A3 di desain, hasil-komparasi & proposal LaTeX sudah disinkronkan |
| **B — Kompresi** | 32 | ⏸ **DIJEDA atas permintaan user (2026-10-06): "jangan eksekusi Fase B dulu, finalkan Fase A"** | Perbaikan konversi sudah terbukti di Kaggle CPU: FP16 6,80 GB, Q4_K_M 2.104,9 MB, mmproj f16 1.338,4 MB / q8_0 847,8 MB, vocab terverifikasi (kernel `fase-b-gguf-convert-cpu`; sisa tahap unggah, TIDAK bisa dibatalkan via API — ID sesi tak diekspos, CLI tak punya cancel). Hambatan yang ditemukan audit (tokenizer cepat crash, mmproj tak dibuat, token koordinat CONTROL) sudah diperbaiki di kode + adaptor GGUF `rex_omni_gguf.py`; belum ada eksekusi Fase B lain |
| **C — Tuning QLoRA** | 16 | 🟡 **Uji asap LULUS** (T4, 2026-09-30) | Lanjut-latih terbukti (sesi terputus → pulih dari Kaggle → selesai), format keluaran benar. **Pelatihan penuh 1 epoch = 73,9 jam GPU (14.658 langkah × 18,14 s) — MENUNGGU KEPUTUSAN USER** |
| **D — Ketahanan** | 9 | ⬜ Belum jalan | 4 jenis degradasi × 2 level |
| | **98 total** | **41/98** (1 + 24 + 16) | |

## Temuan validitas Fase A (diperiksa ulang 2026-10-06 atas pertanyaan user "kok banyak 0,0000?"; angka tabel TIDAK diubah)

- Nol = perilaku model, BUKAN galat hitung: hanya 2 sel tepat nol (InternVL3×Brain 0/312 objek; YOLO×Brain 0 prediksi). Rex menjawab `None` 20/300, Qwen "There are none." 51/300 di Brain Tumor.
- **CACAT EVALUASI 1 — Qwen: label ketat.** `run_eval` memakai `raw["boxes"].get(cat)` (string persis); kotak berlabel lain dibuang diam-diam, tak tersimpan. Terukur COCO: 18/300 gambar kehilangan
  semua kotak (parse_failures=0). Skor Qwen (COCO/Pointing) = batas bawah. Pemenang kokoh: Qwen harus naik ≥ +0,225 di tiap sel non-OCR utk menyamai Rex.
- **CACAT EVALUASI 2 — InternVL3: keluaran rusak.** Kotak degenerate: COCO 39/300, Carparts 57/300, VisDrone 83/300 gambar; contoh `[[184, 156, 81 sắt, 1000]]`; VP/OCR tanpa kotak (255/282 dari 300).
  Praprosesing sudah dicek benar; penyebab BELUM diketahui (hipotesis: bf16 di T4, versi transformers vs kode jarak-jauh, satu ubin 448) — butuh diagnosis GPU ±20 gambar.
- Rekaman JSONL TIDAK menyimpan keluaran mentah kecuali gambar tanpa kotak → cacat 1 tak bisa dire-skor offline; rencana: simpan `raw_output` utk SEMUA sampel + catat label tak cocok.
- Rencana perbaikan (butuh GPU, kuota reset 2026-10-10): F1 Qwen Detection+Pointing COCO ulang dgn raw output (±2,5 j); F2 diagnosis InternVL3 (±0,3 j) lalu ulang A21–A24 + domain (±5 j); F3 tuned T1..T15 (±14 j).
  Skor ketat tetap hasil pra-registrasi; skor ternormalisasi sbg pembanding (aturan normalisasi generik, ditetapkan SEBELUM melihat hasil ulang). Catatan ini sudah ada di desain & proposal (Catatan validitas).

## Kuota Kaggle (API resmi, dibaca 2026-10-06 20:36 WIB; skrip `scripts/kaggle/kuota.py`)

- **GPU: terpakai 29,90 dari 30 j (SISA ±0,1 j). Reset mingguan 2026-10-10 00:00 UTC (= 07:00 WIB).** Tidak ada eksekusi GPU baru sampai reset.
- TPU: terpakai 2,83 dari 20 j (sisa ±17 j), TETAPI slot TPU batch (maks 1) dipegang kernel proyek lain milik user (`rsna-knee-kneenet-tpu-s1`, QUEUED) → push TPU kita ditolak
  ("Maximum batch TPU session count of 1 reached"). JANGAN dibatalkan (bukan milik proyek ini).
- Batas sesi: maks 2 GPU batch & 1 TPU batch bersamaan.

## Fase A — status penutupan (permintaan user 2026-10-06: "selesaikan/finalkan Fase A dulu")

- Fase A zero-shot **FINAL**: 40/40 skenario, semua tabel (A1, A1-rinci, A2a–d, A3 + baseline trivial, keputusan gabungan, sensitivitas, RQ3) di
  `docs/riset/hasil-komparasi-fase-a.md`; pemenang Rex-Omni-3B (QC tugas 0,6671; QC domain 0,5218; gabungan 0,5944; menang 21/21 titik λ).
- Sisa yang dianggap bagian Fase A: **perbandingan tuned T1..T15 (≈14 j GPU; Rex 3,4 + Qwen 10,0 + YOLO 0,2)** — adapter siap (Rex, Qwen, YOLO), kernel & analisis siap; terblokir kuota GPU
  sampai 2026-10-10. Opsi: tunggu reset (±6 j waktu dinding dgn 2 slot) | TPU (slot dipegang proyek lain; belum terbukti) | tutup Fase A tanpa tuned.

## ⏸ Menunggu keputusan user (laporan 2026-09-30)

- **K1 Data latih Fase C**: deteksi saja (skrip sekarang) vs **campuran deteksi+pointing**
  (desain §12.3 "data grounding campuran" & resep resmi Rex-Omni) — rekomendasi: campuran.
- **K2 Urutan & skala**: pelatihan penuh 73,9 jam (±2,5 minggu kuota) menunda Fase B
  (kontribusi inti). Rekomendasi: Fase B dulu; opsi 2×T4 (belum diukur).
- **K3 A40** — **SELESAI** *(sesi 2026-10-05)*: 300/300, F1 0,1111, latensi median 149 s/gbr (maks 198 s), 353 kotak degenerate
  dihitung sbg galat parse. Tidak membalik pemenang (hanya melengkapi baris Qwen di Tabel A3).
- **K4 `run_all_crossdomain.py`** (jalur paralel N=200/ALL dari sesi lain): jangan
  dijalankan; arsip/hapus menunggu user.
- **K5 Tuning seimbang semua model** (permintaan user 2026-10-01): latih tiap model (Rex-Omni, Qwen2.5-VL, InternVL3 +
  YOLO-World pembanding) dengan data & anggaran SAMA agar perbandingan tuned-vs-tuned seimbang. Terukur/proyeksi: ±4,15 jam
  GPU per model 3B (800 gbr × 5 domain; dari 18,14 s/langkah), evaluasi ulang Detection 5 domain ±29 jam (Qwen×VisDrone
  ±16 jam). ⚠️ Split Carparts BOCOR (98% stem val ada di train) → pool latih aman 1.182; Brain Tumor pool 801 (populasi
  eval = train+val); HAM10000 pool 7.170 lesi. Pemenang pra-registrasi tetap Rex-Omni; hasil tuned = analisis kedua.
  Menyatukan/menggantikan K1–K2. Rincian: memori `rencana-tuning-seimbang-semua-model`.
  **[DIPUTUSKAN user 2026-10-01 — K5 gelombang 1]**: model = Rex-Omni + Qwen2.5-VL + YOLO-World (InternVL3 menyusul); data = campuran
  5 domain, 800 gbr/domain, 1 adapter/model, 300 sampel eval + kembaran dikecualikan; eval = Detection 5 domain, VisDrone 100 gbr
  (subset 300 id yang sama). Urutan: bangun + uji lokal → uji asap GPU kecil → LAPORAN biaya terukur → eksekusi penuh dgn persetujuan.
  **[STATUS K5 2026-10-02]** UJI ASAP SELESAI & LULUS (git a301e14+). Dataset latih v2 (3.576 gbr, VisDrone ≤70 kotak, bebas
  kebocoran) di Kaggle `vlm-edge-tune-data`. Terukur di T4: Rex 30,95 s/langkah, puncak 9,5 GiB, loss 1,93; Qwen 35,8 s/langkah,
  puncak 13,44 GiB, loss 0,41; keduanya format keluaran benar di 5 domain lewat adaptor evaluasi asli (PeftModel); YOLO ±8 s/epoch.
  Latih penuh (447 langkah): Rex 3,8 j, Qwen 4,5 j, YOLO ±0,7 j ≈ 9 j. Evaluasi tuned (T1..T15): model tuned 1,5–2,4× LEBIH LAMBAT
  dari bawaan pada sampel sama (LoRA tanpa merge): Rex ≈4,9 j, Qwen ≈9 j + VisDrone-100 ≈6 j, YOLO ≈0,25 j; pasangan zero-shot
  Qwen×VisDrone kini dari A40 (tuntas). Total (revisi 2026-10-05, tanpa T16): ≈21 j GPU (≈10–13 j bila merge LoRA ekuivalen).
  Smoke evaluasi `fase-t-tuned-eval-gpu` v1: 7/7 skenario selesai, registri & sinkron Kaggle OK.
  TEMUAN: (1) unggahan adapter akhir TIDAK sampai (`kaggle datasets create` rc 0 walau gagal) → diperbaiki + diverifikasi ukuran;
  (2) Qwen mepet memori T4 → VisDrone ≤70 kotak; (3) cadangan checkpoint-terakhir di kernel evaluasi.
  **DIPUTUSKAN user 2026-10-02**: latih penuh Rex → Qwen → YOLO; Qwen×VisDrone PENUH 100 gbr (skenario C, ≈35 j total, > kuota 1
  minggu → jika kuota GPU habis boleh pindah TPU, tapi QLoRA tak bisa di TPU); uji ekuivalensi merge LoRA (±15 mnt GPU) YA.
  **SELESAI 2026-10-02 (malam)**: latih penuh Rex & Qwen: 447/447 langkah, sekali jalan (tanpa resume/OOM). Rex 28,1 s/langkah (3,5 j),
  puncak 9,53 GiB, train_loss 1,50; Qwen 31,9 s/langkah (4,0 j), puncak 13,43 GiB, train_loss 0,375. Adapter akhir TERVERIFIKASI di Kaggle
  `vlm-edge-tune-ckpt-{rex,qwen}` (qlora_state.pack ±306/317 MB, berisi adapter di akar + checkpoint-447).
  **Kuota GPU mingguan Kaggle (30 j) sempat HABIS 2026-10-02** (push YOLO & merge-check ditolak); kuota pekan baru terbuka sejak ±10-04 (A40 berjalan ±9,6 j). Sisa kuota pekan ini TIDAK diketahui pasti — cek di UI Kaggle.
  **K5 kecil SELESAI 2026-10-06**: YOLO-World latih penuh 30 epoch (0,43 j; val-internal mAP50 0,525; cek adaptor 5/5 domain; bobot di `vlm-edge-tune-ckpt-yolo`). Uji merge Rex: **TIDAK ekuivalen** (kesepakatan F1 0,949 < 0,98; ΔF1 vs GT +0,006 lolos; teks identik 19%; speedup 1,21×) → evaluasi tuned TANPA merge; uji merge Qwen DILEWATI (tak bisa mengubah keputusan: protokol harus sama utk semua model). Perlambatan LoRA terkontrol = 1,21× (T4, kernel sama); angka lama 1,5–2,4× membandingkan kernel berbeda → DIBATALKAN. Biaya evaluasi tuned T1..T15 revisi ≈14 j GPU (Rex 3,4 + Qwen 10,0 + YOLO 0,2). Kuota pekan ini terpakai: A40 ±9,6 j + K5 kecil ±1,5 j.
  TPU (arahan user): uji asap kecil → torch_xla AKTIF & guard accelerator bekerja, tetapi kernel gagal krn perintah `kaggle` tak ada di image TPU (SUDAH diperbaiki: install `kaggle`); antre ±3 j; latensi TPU BELUM terukur. QLoRA/YOLO-latih tak bisa di TPU.
- **Eksekusi GPU K5 hanya smoke kecil yang sudah disetujui; eksekusi PENUH menunggu laporan & persetujuan user.**

## Yang HARUS dikerjakan berikutnya (setelah keputusan)

1. Fase B — kontribusi inti (RQ4). Perbaiki dulu `scripts/gguf/convert.py` (mmproj FP16) sebelum B29–B32.
2. Fase C penuh sesuai K1/K2 (kernel `scripts/kaggle/fase-c-train/`, mode "full").
3. ~~A40~~ SELESAI. K5: T16 (zero-shot Qwen×VisDrone, ±5,4 j GPU) TIDAK diperlukan lagi — analisis memakai A40 lewat irisan id (T16 opt-in `--only T16`).
4. K5: baca `smoke_report.json` kernel `tuning-seimbang-train` → push kernel `fase-t` mode smoke → laporan biaya → (setuju) latih
   full per model (`CONFIG["mode"]="full"`, `CONFIG["model"]`) → evaluasi T1..T15 → `scripts/analysis/fase_t_komparasi.py`.

## Keputusan penting yang sedang berlaku

- **Metode komparasi = dua bagian (Abdelkader 2026, Sci Rep)**: skor QC = 0,6·Ā +
  0,4·1/(1+CV) lintas tugas & domain + gerbang kelayakan (cakupan ≥ 3/4, jalur GGUF).
  U(x) min-max DITINGGALKAN (rank reversal terbukti). Lihat desain-penelitian.md §9 poin 5.
- **Model di tabel komparasi**: Rex-Omni-3B, Qwen2.5-VL-3B, InternVL3-2B, YOLO-World S,
  LocateAnything-3B (gugur, tanpa GGUF). InternVL2-2B diuji, diwakili InternVL3-2B.
- **Fase A deterministik** di lingkungan yang sama (30/30 identik). Platform lain WAJIB
  pin: torch 2.7.1+cu126, transformers 4.51.3, accelerate 1.10.1, ultralytics 8.4.163.
- **Target hardware: Jetson Nano B01** (sejak 2026-08-24, perangkat sudah dibeli).
  Rencana Raspberry Pi 5 sudah dibatalkan — dokumen era Pi ada di `docs/arsip-era-pi/`.
- **RAM = kendala keras** $R_{\text{perangkat}} \approx 2{,}8$ GB, bukan suku berbobot.
- **`mmproj` jadi variabel yang diuji** (FP16 vs Q8_0), bukan lagi dikunci FP16.
- **Deployment fisik**: masih di luar cakupan metopen; direncanakan masuk skripsi.
- **Ukuran sampel N=300 (Fase A) berujuk** *(2026-09-30)*: analisis daya a priori Wilcoxon
  (Cohen 1988; Faul 2007; Hodges & Lehmann 1956; Noether 1987) → efek terkecil terdeteksi
  d_z 0,166; preseden Abdelkader 2026 = 200/domain. OCR = seluruh populasi (300). Desain §7.
- **QLoRA Fase C**: prosesor WAJIB `use_fast=False` (tokenizer fast menggeser ID 1000);
  vision tower beku dijalankan fp32 + Conv3d→linear (cuDNN T4). Checkpoint Kaggle dibungkus
  arsip `qlora_state.pack` (Kaggle meratakan folder). Lihat commit 1feac08, 394e0f1.
- **Format proposal meniru PDF2 Sabrina** *(2026-10-05)*: `main.pdf` 38 hal, 0 error/0 overfull/
  0 konten overflow (scan piksel). Tanpa halaman PERSETUJUAN PEMBIMBING & Alternatif Judul; daftar
  isi/gambar/tabel saling masuk ToC; pustaka gaya Harvard (nama family-first, "dan", tanpa kutip,
  artikel `vol(hal):awal`, prosiding "pages x–y") + DOI/URL tetap. Detail: `.agent/HANDOFF.md`
  entri 2026-10-05; rujukan gaya `reference/4111421048 Proposal Skrips - Sabrina Aziz Auliai.pdf`.

## ⚠️ Risiko terbesar yang sudah diketahui

**Pemenang Fase A kemungkinan tidak muat di perangkat.** Rex-Omni berbasis
Qwen2.5-VL-3B = 1,93 GB (Q4_K_M) + 1,34 GB (mmproj FP16) = **3,27 GB → melanggar
kendala**. Baru lolos bila mmproj ikut Q8_0 (2,77 GB, nyaris tanpa sisa). Ini **sudah
dirumuskan sebagai hasil penelitian yang sah**, bukan kegagalan — lihat
`docs/riset/kandidat-model-jetson.md`.

## Peta berkas (mau cari apa di mana)

| Butuh... | Buka |
|---|---|
| Desain penelitian lengkap (RQ, hipotesis, fase, tabel) | `docs/riset/desain-penelitian.md` |
| Definisi metrik & format data | `docs/riset/skema-evaluasi.md` |
| Ukuran GGUF & model mana yang muat di B01 | `docs/riset/kandidat-model-jetson.md` |
| Panduan operasional perangkat | `docs/panduan/jetson-nano.md` |
| Proposal metopen (LaTeX, siap kumpul) | `deliverable/metopen/latex/main.pdf` (38 hal, gaya PDF2) |
| Kumpulan tabel Bab 4 (per fase, +rujukan artikel/fase) | `deliverable/metopen/docs/Dokumen_Tabel_Bab4_Lengkap.pdf` (10 hal) |
| Riwayat keputusan & kronologi debugging | `.agent/HANDOFF.md` |
| Fakta tetap & aturan proyek | `.agent/MEMORY.md` |
| Checklist fase | `.agent/PROGRESS.md` |
| Artikel referensi (dikategorikan) | `article/README.md` |
