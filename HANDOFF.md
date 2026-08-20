# Log Serah Terima Konteks (Handoff Log)

Log ini bersifat **kronologis, entri terbaru di paling atas**. Setiap sesi kerja
(baik dengan Claude Code, OpenCode, atau tool AI lainnya) wajib menambahkan entri baru
di paling atas file ini sebelum sesi diakhiri, agar sesi berikutnya punya konteks penuh
tanpa harus menebak-nebak.

## 2026-08-20 (penutup sesi, pindah ke OpenCode) - [Tool: Claude Code]
### Yang dikerjakan sesi ini:
- Ringkasan penuh ada di 2 entri di bawah ("lanjutan" dan "lanjutan #2") — sesi ini
  ditutup karena **user pindah tool ke OpenCode**. Semua sudah di-commit & push
  (commit terakhir: `e8cb67e`), tidak ada perubahan pending.
- Yang sudah selesai hari ini (urutan kronologis mundur di bawah): struktur proyek awal
  → 27+ paper riset di `artikel/` → scaffold kernel Kaggle (`scripts/kaggle/`) dengan
  auto-detect GPU/TPU/CPU + 2 bugfix nyata dari live-testing di Kaggle TPU → riset
  mendalam pemilihan model & teknik kompresi (`docs/pemilihan-model-dan-teknik-kompresi.md`).

### Keputusan penting yang diambil:
- Tidak ada keputusan baru di entri ini — murni penutup/handoff. Semua keputusan
  penting ada di `MEMORY.md` (jangan lewatkan, terutama catatan update soal bobot
  LocateAnything yang ternyata sudah publik).

### Untuk sesi berikutnya (OpenCode):
1. **Baca `MEMORY.md` dulu, lalu `docs/pemilihan-model-dan-teknik-kompresi.md`** —
   berisi rekomendasi konkret arah Fase 2 (kenapa Rex-Omni, teknik kompresi apa,
   urutan eksperimen apa).
2. **Cek status kuota Kaggle**: TPU kernel `scripts/kaggle/rex-omni-baseline`
   terakhir gagal push karena `Maximum batch TPU session count of 1 reached` — ini
   BUKAN bug, itu karena user sedang jalankan notebook TPU lain secara manual di
   Kaggle. Cek dulu ke user apakah notebook itu sudah selesai sebelum retry push
   (`./scripts/kaggle/push.sh tpu scripts/kaggle/rex-omni-baseline`). Kuota GPU
   mingguan juga masih habis per sesi ini (reset otomatis, waktu pastinya belum
   diketahui).
3. Script `rex_omni_baseline.py` sudah melalui 2 bugfix nyata (pip interpreter
   mismatch, `attn_implementation` butuh flash-attn → di-set ke `"sdpa"`) tapi
   **belum pernah berhasil selesai end-to-end** — begitu kuota GPU/TPU longgar,
   ini yang harus dicoba duluan. Kalau berhasil, catat angka baseline (load time,
   memori, latensi) ke `PROGRESS.md` Fase 2.
4. Kredensial `~/.kaggle/kaggle.json` sudah terpasang di mesin ini (permission 600) —
   OpenCode tidak perlu minta ulang, tinggal pastikan `kaggle kernels list --mine`
   jalan untuk konfirmasi.
5. `kaggle.json` **JANGAN PERNAH** ditaruh di dalam folder proyek — sudah ada
   proteksi `.gitignore` tapi tetap hati-hati.
---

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

## 2026-08-20 (lanjutan #2, sore) - [Tool: Claude Code]
### Yang dikerjakan sesi ini:
- User memberi kredensial `kaggle.json` (dipindah aman ke `~/.kaggle/kaggle.json`,
  permission 600; salinan di folder proyek dihapus; `.gitignore` ditambah proteksi
  `kaggle.json` & `**/kaggle.json`).
- Dibuat scaffold kernel Kaggle pertama: `scripts/kaggle/rex-omni-baseline/` — script
  baseline load Rex-Omni-3B + 1x inferensi, dengan **auto-detect accelerator
  GPU → TPU → CPU** (device-agnostic) sesuai permintaan user (fleksibel kalau kuota
  GPU habis, coba TPU — kuotanya terpisah di Kaggle).
- Dibuat `scripts/kaggle/push.sh` (helper switch GPU/TPU via
  `kernel-metadata.gpu.json` / `kernel-metadata.tpu.json`) dan
  `scripts/kaggle/README.md` (dokumentasi workflow).
- **3 percobaan run nyata di Kaggle TPU** (bukan cuma ditulis, benar-benar dijalankan
  & dicek log-nya):
  1. **v1 GAGAL** — `ModuleNotFoundError: No module named 'rex_omni'`. Root cause:
     script pakai `pip install` polos, ternyata di image Kaggle ini ke-install ke
     Python yang beda dari yang menjalankan script. **Bukan masalah TPU.**
     Fix: ganti ke `{sys.executable} -m pip install` + fallback `sys.path.insert`.
  2. **v2 GAGAL** — install sudah benar (masuk interpreter yang tepat, model
     files sempat ke-download ~68s), tapi gagal di
     `Qwen2_5_VLForConditionalGeneration.from_pretrained(...)`:
     `ImportError: ... flash_attn seems to be not installed`. Root cause: wrapper
     Rex-Omni default minta `attn_implementation="flash_attention_2"`, sengaja tidak
     kita install (CUDA-only, berat). **Juga bukan masalah TPU.**
     Fix: cek source `rex_omni/wrapper.py` — parameter `attn_implementation`
     ternyata overridable via kwargs → set eksplisit ke `"sdpa"`.
  3. **v3 belum sempat jalan** — push kedua ke TPU ditolak berkali-kali (10x retry,
     ~5 menit) dengan `Kernel push error: Maximum batch TPU session count of 1
     reached.`, padahal kernel sebelumnya sudah berstatus ERROR (terminal, bukan
     RUNNING). Sesi berikutnya perlu coba push ulang (mungkin butuh jeda lebih lama
     dari 5 menit) atau cek dashboard Kaggle langsung untuk sesi TPU yang mungkin
     nyangkut.
- Perbaikan tambahan di script: clone repo Rex-Omni ke `/tmp/Rex-Omni` (bukan
  `/kaggle/working`) supaya `kaggle kernels output` tidak ikut narik ratusan file
  repo tiap kali ambil log (sebelumnya bikin download log jadi lambat/timeout).

### Keputusan penting yang diambil:
- **TPU untuk Rex-Omni belum terbukti gagal maupun berhasil** — dua kegagalan yang
  terjadi sejauh ini adalah bug packaging generik (interpreter mismatch, dependency
  attention), sama sekali BUKAN bukti "TPU tidak kompatibel". Jangan simpulkan TPU
  gagal sampai run v3 (dengan kedua fix di atas) benar-benar tercoba.
- Kuota TPU session Kaggle ternyata punya perilaku pembatasan yang lebih rewel
  dari GPU (limit "1 batch session" yang tidak langsung lepas walau kernel
  sebelumnya sudah ERROR) — catat ini sebagai kendala platform, bukan kendala kode.

### Untuk sesi berikutnya:
- **Prioritas pertama**: push ulang `scripts/kaggle/rex-omni-baseline` ke TPU
  (`./scripts/kaggle/push.sh tpu scripts/kaggle/rex-omni-baseline`) begitu slot
  session TPU longgar, ATAU tunggu kuota GPU mingguan reset dan coba jalur GPU
  (`./scripts/kaggle/push.sh gpu ...`) sebagai jalur yang lebih standar/teruji.
- Kalau run berhasil (baik GPU atau TPU): catat angka baseline (load time, memori,
  latensi inferensi) ke tabel di `PROGRESS.md` Fase 2, lalu lanjut ke eksperimen
  kompresi pertama (kandidat: GPTQ atau AWQ, lihat `artikel/README.md` #17–18).
- Kalau TPU tetap gagal lagi SETELAH kedua fix di atas (bukan gara-gara limit
  session), baru itu jadi bukti valid untuk mencatat "Rex-Omni tidak bisa jalan di
  TPU tanpa modifikasi lebih lanjut" di `MEMORY.md`.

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
