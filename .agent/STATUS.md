# STATUS — Sudah Sampai Mana

> **Baca ini pertama.** Satu halaman, ringkas, selalu diperbarui. Detail ada di berkas
> yang dirujuk. Terakhir diperbarui: **2026-09-27**.

## Pertanyaan inti penelitian

Model VLM *grounding* mana, pada level kompresi mana, yang **masih muat dan layak
dijalankan** di NVIDIA Jetson Nano B01 (4 GB RAM *shared*) — diukur lewat akurasi ×
latensi × ukuran × RAM, dengan RAM sebagai **kendala keras** (bukan sekadar bobot).

## Progres eksekusi

| Fase | Skenario | Status | Hasil ringkas |
|---|---|---|---|
| **0 — Kalibrasi** | 1 | ✅ **Selesai** | F1 68,16% vs paper 72,0% (selisih 3,84 poin, diinvestigasi tuntas & diterima sbg pengecualian terdokumentasi) |
| **A — Seleksi model (tugas, COCO)** | 24 | ✅ **24/24** | **Pemenang sementara Rex-Omni-3B**, QC 0,6671 [0,650–0,676]; peringkat 1 di 100% bootstrap & 21/21 bobot |
| **A — Lintas domain (Tabel A3)** | 16 | 🟡 **Berjalan** (Colab, versi dipin = Kaggle) | A25–A40: Brain Tumor, HAM10000, Carparts, VisDrone × 4 model |
| **B — Kompresi** | 32 | ⬜ Belum jalan | Termasuk B29–B32 (uji kuantisasi `mmproj`) |
| **C — Tuning QLoRA** | 16 | ⬜ Belum jalan | Desain 2×2 (tuned/untuned × FP16/Q4_K_M) |
| **D — Ketahanan** | 9 | ⬜ Belum jalan | 4 jenis degradasi × 2 level |
| | **98 total** | **25/98** | |

## Yang HARUS dikerjakan berikutnya (berurutan)

1. **Tuntaskan A25–A40** (lintas domain) → jalankan ulang
   `python scripts/analysis/fase_a_komparasi.py --markdown ...` → Tabel A3 terisi,
   keputusan gabungan ½(QC tugas + QC domain) final. **Jangan** jalankan orkestrator
   Kaggle utk A25–A40 bersamaan dgn Colab (keduanya sync ke dataset yang sama).
2. ~~Ambang YOLO-World~~ ✅ selesai (dump dijalankan di Colab, reproduksi A17/A18
   persis): RQ3 = ΔF1 deteksi 0,096 [0,055–0,123], pointing 0,167 [0,126–0,203].
   Kernel Kaggle `fase-a-pelengkap` v2 yang masih antre = replikasi silang (boleh dibiarkan).
3. **Fase B** — kontribusi inti penelitian. Belum jalan = RQ4 belum terjawab.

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
| Proposal metopen (LaTeX, siap kumpul) | `deliverable/metopen/latex/main.pdf` |
| Riwayat keputusan & kronologi debugging | `.agent/HANDOFF.md` |
| Fakta tetap & aturan proyek | `.agent/MEMORY.md` |
| Checklist fase | `.agent/PROGRESS.md` |
| Artikel referensi (dikategorikan) | `article/README.md` |
