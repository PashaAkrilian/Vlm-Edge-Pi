# STATUS — Sudah Sampai Mana

> **Baca ini pertama.** Satu halaman, ringkas, selalu diperbarui. Detail ada di berkas
> yang dirujuk. Terakhir diperbarui: **2026-09-26**.

## Pertanyaan inti penelitian

Model VLM *grounding* mana, pada level kompresi mana, yang **masih muat dan layak
dijalankan** di NVIDIA Jetson Nano B01 (4 GB RAM *shared*) — diukur lewat akurasi ×
latensi × ukuran × RAM, dengan RAM sebagai **kendala keras** (bukan sekadar bobot).

## Progres eksekusi

| Fase | Skenario | Status | Hasil ringkas |
|---|---|---|---|
| **0 — Kalibrasi** | 1 | ✅ **Selesai** | F1 68,16% vs paper 72,0% (selisih 3,84 poin, diinvestigasi tuntas & diterima sbg pengecualian terdokumentasi) |
| **A — Seleksi model** | 24 | 🟡 **20/24 selesai** | Rex-Omni-3B menang keempat tugas: **0,7282** / 0,7647 / 0,3518 / 0,5694 |
| **B — Kompresi** | 32 | ⬜ Belum jalan | Termasuk B29–B32 (uji kuantisasi `mmproj`, BARU) |
| **C — Tuning QLoRA** | 16 | ⬜ Belum jalan | Desain 2×2 (tuned/untuned × FP16/Q4_K_M) |
| **D — Ketahanan** | 9 | ⬜ Belum jalan | 4 jenis degradasi × 2 level |
| | **82 total** | **21/82 (26%)** | |

## Yang HARUS dikerjakan berikutnya (berurutan)

1. **Jalankan A21–A24** — InternVL3-2B, adapter sudah siap tapi **belum pernah dites
   live**. Kalau `pred_boxes` kosong massal sementara `parse_failures`=0, berarti format
   keluarannya beda dari InternVL2 → perbaiki `_parse_internvl_boxes()`.
   Lihat `scripts/eval/models/internvl3.py`.
2. **Genapkan A11 (n=236) & A15 (n=150) ke N=300** — melanggar protokol kesetaraan
   sendiri; jalankan `run_fase_a.py --only A11,A15`.
3. **Fase B** — kontribusi inti penelitian. Belum jalan = RQ4 belum terjawab.

## Keputusan penting yang sedang berlaku

- **6 model** (bukan 5): Rex-Omni-3B, Qwen2.5-VL-3B, YOLO-World S, InternVL2-2B,
  InternVL3-2B, + LocateAnything-3B (**dipensiunkan**, data lama tetap dipakai sebagai
  limitasi terdokumentasi — tidak GGUF-deployable).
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
