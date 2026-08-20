# Memory — Konteks Penting Proyek

File ini berisi fakta dan keputusan inti yang **wajib selalu diingat** oleh AI assistant
manapun (Claude Code, OpenCode, atau lainnya) yang melanjutkan proyek ini. Baca file ini
di awal setiap sesi kerja, sebelum membaca `HANDOFF.md`.

## Model & Riset

- **Model acuan utama: Rex-Omni-3B** (IDEA-Research) — **bukan** LocateAnything.
  Alasan awal: paper LocateAnything (NVIDIA, 2026) belum merilis bobot model (weights)
  secara publik per riset awal, sehingga tidak bisa diuji/dikompresi secara langsung.
  LocateAnything tetap dijadikan referensi pembanding di studi literatur, tapi
  eksperimen praktis berpusat pada Rex-Omni-3B.
  > **⚠️ Update 2026-08-20 (Claude Code):** Saat scraping paper di `artikel/`, ditemukan
  > bahwa bobot `nvidia/LocateAnything-3B` **ternyata sudah dirilis publik di Hugging Face
  > sejak 26 Mei 2026** (lisensi NVIDIA non-commercial research), sehingga premis "belum
  > publik" di atas **sudah tidak berlaku** per hari ini. Keputusan tetap memakai Rex-Omni-3B
  > **belum diubah** — ini hanya catatan bahwa asumsi awal perlu ditinjau ulang di Fase 1
  > (studi literatur & penetapan model final). Lihat `artikel/README.md` baris #2.
- Fokus tugas: **grounding / deteksi objek berbasis bahasa** (bukan VLM general-purpose
  seperti captioning atau VQA).

## Target Hardware

- **Raspberry Pi 5**, dengan opsi RAM **4GB atau 8GB** — belum diputuskan final,
  masih tahap riset kelayakan (trade-off akurasi vs kecepatan vs ukuran model akan
  menentukan varian RAM mana yang cukup).
- **Raspberry Pi belum dibeli.** Pembelian baru dilakukan setelah kelayakan
  tervalidasi lewat simulasi lokal (lihat constraint di bawah).
- Budget hardware sudah diriset: **total sekitar Rp 8,4 juta**
  (Raspberry Pi 5 8GB + Camera Module 3 + aksesori pendukung).

## Scope Proyek

- Scope skripsi: **deteksi & pelacakan (tracking) objek saja.**
- **Belum** mencakup kontrol motor/robot fisik — integrasi ke robot adalah
  pengembangan masa depan (future work), di luar cakupan skripsi ini.

## Resource Komputasi untuk Eksperimen

- GPU untuk eksperimen kompresi & evaluasi: **Kaggle** (gratis, tersedia T4/P100).
- **Tidak** membeli GPU sendiri untuk keperluan eksperimen.

## Constraint Penting

- **Wajib diuji dulu secara lokal/simulasi** (simulasi batas RAM, uji logika pipeline)
  **sebelum** membeli Raspberry Pi fisik — tujuannya menghindari salah beli spek
  (misal: ternyata butuh 8GB padahal sudah terlanjur beli 4GB, atau sebaliknya
  boros budget kalau ternyata 4GB sudah cukup).

## Asal-usul Proyek

- Riset ini bermula dari percakapan eksplorasi dengan Claude.ai (chat) yang membahas
  kelayakan kompresi VLM grounding untuk edge device. Lihat entri pertama di
  `HANDOFF.md` untuk konteks lengkap.

## Cara Pakai File Ini

- Update file ini **hanya** jika ada keputusan/fakta baru yang sifatnya jangka panjang
  (bukan detail teknis sesi tertentu — itu tempatnya di `HANDOFF.md`).
- Jangan hapus fakta lama tanpa alasan kuat; kalau keputusan berubah, catat perubahannya
  beserta alasannya, jangan cuma menimpa diam-diam.
