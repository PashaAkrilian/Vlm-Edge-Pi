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
