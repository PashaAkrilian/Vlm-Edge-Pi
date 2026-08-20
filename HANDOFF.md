# Log Serah Terima Konteks (Handoff Log)

Log ini bersifat **kronologis, entri terbaru di paling atas**. Setiap sesi kerja
(baik dengan Claude Code, OpenCode, atau tool AI lainnya) wajib menambahkan entri baru
di paling atas file ini sebelum sesi diakhiri, agar sesi berikutnya punya konteks penuh
tanpa harus menebak-nebak.

## Template Entri

```
## [Tanggal] - [Tool: Claude Code / OpenCode]
### Yang dikerjakan sesi ini:
-

### Keputusan penting yang diambil:
-

### Untuk sesi berikutnya:
-
---
```

---

## 2026-08-20 (lanjutan, sore) - [Tool: Claude Code]
### Yang dikerjakan sesi ini:
- Scraping & download 27 paper referensi total ke `artikel/` (11 paper baru di batch ini),
  fokus pendalaman: teknik kuantisasi (GPTQ, AWQ, PTQ microscaling), pruning struktural VLM
  (UPop, Structural Pruning of Large VLM), desain VLM efisien untuk mobile (MobileVLM), dan
  bukti empiris LLM/VLM berjalan langsung di Raspberry Pi 5/SBC lain (5 paper benchmark,
  termasuk LLMPi yang judulnya persis membahas throughput LLM di Raspberry Pi).
- Update index `artikel/README.md` (baris #17–27) dengan relevansi masing-masing paper ke
  fase-fase riset.
- User menyampaikan fokus kerja saat ini: **build/jalankan model di lokal dulu** (belum ke
  Kaggle/Pi) — sesi berikutnya kemungkinan lanjut ke arah ini.

### Keputusan penting yang diambil:
- PDF (total ~157MB, 27 file) **sengaja tidak dipush ke git** — sudah masuk `.gitignore`
  (`artikel/*.pdf`) sejak sesi sebelumnya. Hanya `artikel/README.md` (index/metadata) yang
  disinkronkan ke GitHub. Kalau butuh PDF di mesin lain, harus didownload ulang manual pakai
  arXiv ID yang tercatat di tabel index.

### Untuk sesi berikutnya:
- User fokus **build model di lokal terlebih dahulu** — kemungkinan butuh bantuan setup
  environment (Python, dependencies Rex-Omni/Qwen2.5-VL, transformers, dsb) atau debugging
  saat menjalankan Rex-Omni-3B secara lokal. Cek juga apakah laptop/PC lokal user sanggup
  load model 3B (RAM/VRAM) sebelum menyarankan pendekatan tertentu (full precision vs
  kuantisasi dari awal).
- Paper #17–27 di `artikel/README.md` belum dibaca detail — kalau user minta ringkasan,
  prioritaskan #17 (GPTQ), #18 (AWQ), #20 (Structural Pruning VLM), dan #27 (LLMPi) karena
  paling langsung actionable untuk Fase 2 & Fase 4.
- Update `PROGRESS.md` Fase 1 (studi literatur) — sudah ada 27 paper terkumpul, tapi
  checklist masih 0%; pertimbangkan tandai sebagian progres kalau user sudah mulai baca.
---

## 2026-08-20 - [Tool: Claude Code]
### Yang dikerjakan sesi ini:
- Inisialisasi struktur direktori proyek skripsi: `skripsi-vlm-edge-pi/` beserta
  folder `artikel/`, `notebooks/`, `scripts/`, `data/`, `docs/`.
- Membuat dokumen dasar proyek: `README.md`, `HANDOFF.md`, `PROGRESS.md`, `MEMORY.md`,
  dan `artikel/README.md` (index paper).

### Keputusan penting yang diambil:
- Titik awal riset ini adalah percakapan eksplorasi dengan Claude.ai (chat, bukan
  Claude Code) tentang kelayakan proyek: kompresi VLM grounding untuk dijalankan di
  Raspberry Pi 5. Percakapan tersebut menghasilkan arah riset awal — termasuk pemilihan
  Rex-Omni-3B sebagai model acuan karena bobot LocateAnything (NVIDIA, 2026) belum
  dirilis publik — sebelum proyek ini dipindahkan ke repo kerja terstruktur ini.
- Alur kerja riset ditetapkan tiga tahap: Kaggle (kompresi & evaluasi akurasi) →
  simulasi batas RAM lokal → deploy & uji di Raspberry Pi + Camera Module. Tujuannya
  agar keputusan pembelian hardware (Raspberry Pi) baru diambil setelah kelayakan
  tervalidasi secara simulasi, bukan coba-coba di hardware fisik.
- Lihat `MEMORY.md` untuk daftar lengkap fakta/keputusan konteks proyek yang harus
  selalu diingat di sesi-sesi berikutnya.

### Untuk sesi berikutnya:
- Mulai Fase 0 (fondasi Raspberry Pi: GPIO, kamera, CV dasar) dan/atau Fase 1 (studi
  literatur & penetapan model final) — lihat `PROGRESS.md`.
- Taruh paper LocateAnything (PDF) di `artikel/LocateAnything.pdf` dan lengkapi
  metadata lain (penulis lengkap, link) di `artikel/README.md`.
- Tambahkan paper/referensi Rex-Omni ke `artikel/README.md` setelah dibaca.
---
