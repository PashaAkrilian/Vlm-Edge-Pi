# Kompresi dan Implementasi Model Vision-Language untuk Deteksi dan Pelacakan Objek pada NVIDIA Jetson Nano B01

> Judul kerja (working title) — dapat berubah seiring perkembangan riset.

## Ringkasan

Proyek skripsi ini meneliti **kompresi model Vision-Language Model (VLM)** untuk tugas
*grounding*/deteksi objek berbasis bahasa, agar model tersebut dapat dijalankan secara
efisien pada perangkat edge, yaitu **NVIDIA Jetson Nano B01 (4 GB)** dengan kamera CSI IMX219.

> ⚠️ **Perubahan target hardware (2026-08-24)**: rencana awal proyek ini memakai
> Raspberry Pi 5, lalu diganti ke Jetson Nano B01 (perangkat sudah dibeli). Seluruh
> dokumen aktif sudah disesuaikan; rujukan Pi yang masih tersisa hanya ada di berkas
> riwayat (`.agent/HANDOFF.md`, `.agent/PROGRESS.md`) dan panduan lama
> (`docs/arsip-era-pi/panduan-raspberry-pi.md`) yang sengaja dipertahankan sebagai jejak keputusan.
>
> Nama dataset Kaggle (`vlm-edge-pi-*`) **tetap memakai "pi"** dan TIDAK diganti —
> itu identifier infrastruktur yang menyimpan seluruh data Fase 0 & A; menggantinya
> akan memutus rantai checkpoint/resume dan membuat data lama tidak bisa ditarik.

**Model acuan utama:** [Rex-Omni-3B](https://github.com/IDEA-Research) (IDEA-Research).

Model ini dipilih sebagai pembanding utama karena paper **LocateAnything (NVIDIA, 2026)**
— yang menjadi inspirasi awal riset — belum merilis bobot (weights) modelnya secara
publik per saat riset ini dimulai. Rex-Omni-3B dipakai sebagai model VLM grounding yang
bobotnya tersedia dan dapat diuji secara langsung.

**Tujuan utama:**
- Mengompres model VLM grounding (kuantisasi, pruning, distilasi, atau kombinasinya)
  agar dapat berjalan di Jetson Nano B01 (4 GB LPDDR4 *shared* CPU+GPU).
- Mengukur trade-off antara **akurasi**, **kecepatan inferensi**, dan **ukuran model**
  hasil kompresi.
- Menghasilkan data empiris yang layak dipakai sebagai bahan penulisan skripsi.

## Peta Direktori

> Direstrukturisasi 2026-09-26. **Mulai dari [`.agent/STATUS.md`](.agent/STATUS.md)** —
> satu halaman berisi "sudah sampai mana" + peta berkas.

```
.agent/              Konteks & status proyek (dipisah dari materi riset)
  STATUS.md          ⭐ BACA DULUAN — progres, keputusan berlaku, langkah berikutnya
  MEMORY.md          Fakta tetap & aturan proyek
  PROGRESS.md        Checklist fase
  HANDOFF.md         Jurnal sesi & kronologi debugging

docs/
  riset/             Materi ilmiah inti (dipakai metopen DAN skripsi)
    desain-penelitian.md      RQ, hipotesis, 5 fase, 82 skenario, struktur tabel
    skema-evaluasi.md         Definisi metrik & format data
    kandidat-model-jetson.md  Ukuran GGUF nyata: model mana yang muat di 4 GB
    pemilihan-model.md        Alasan pemilihan model & teknik kompresi
    pilihan-judul.md          Keputusan judul
    riset-uav-jetson-nano.md  Preseden Jetson sbg companion computer UAV
  panduan/
    jetson-nano.md     Panduan operasional perangkat target
  arsip-era-pi/        Dokumen sebelum pindah ke Jetson — jejak keputusan, JANGAN dirujuk

deliverable/
  metopen/           Proposal metodologi penelitian (LaTeX + Word) — siap kumpul
  skripsi/           Kelanjutannya (belum dimulai)

article/             44 paper, dikelompokkan per peran (lihat article/README.md)
  1-model-diuji/  2-kompresi/  3-edge-benchmark/  4-uav/  5-survei/  6-scopus-sitasi/

scripts/             Harness evaluasi, orkestrator Kaggle, analisis
hardware/            Datasheet resmi NVIDIA Jetson Nano B01
reference/           Contoh proposal skripsi sbg acuan format
data/ notebooks/     Data lokal & eksplorasi
```

## Alur Kerja (Workflow)

Riset ini dijalankan bertahap untuk meminimalkan risiko salah beli hardware dan
memastikan setiap tahap tervalidasi sebelum lanjut ke tahap berikutnya:

1. **Kaggle** — kompresi model dan evaluasi akurasi menggunakan GPU gratis (T4/P100).
2. **Simulasi batas RAM lokal** — menguji logika pipeline dan batas memori secara lokal
   (tanpa GPU khusus) sebelum menyentuh perangkat fisik.
3. **Deploy & uji di Jetson Nano B01 + kamera IMX219** — pengujian akhir di hardware target
   untuk pengambilan data skripsi (akurasi real-world, latensi, konsumsi resource).

Lihat [`.agent/PROGRESS.md`](.agent/PROGRESS.md) untuk rincian fase-fase riset secara lengkap.

## Struktur Folder

```
skripsi-vlm-edge-pi/
├── README.md        # Dokumen ini — overview proyek
├── .agent/HANDOFF.md        # Log serah terima konteks antar sesi/tool AI (kronologis)
├── .agent/PROGRESS.md        # Checklist fase-fase riset & status terkini
├── .agent/MEMORY.md        # Ringkasan fakta/konteks penting yang wajib diingat AI assistant
├── artikel/        # Kumpulan paper/referensi (PDF) + index-nya
│   └── README.md
├── notebooks/        # Notebook eksperimen (Kaggle/Jupyter): kompresi & evaluasi model
├── scripts/        # Script Python pendukung: preprocessing, benchmark, deploy, dll.
├── data/        # Dataset, hasil evaluasi, log benchmark (hindari commit file besar)
└── docs/        # Dokumen pendukung: catatan literatur, desain sistem, draf skripsi
```

## Untuk Instance Claude/OpenCode Berikutnya

Jika kamu adalah AI assistant yang melanjutkan proyek ini di sesi baru:

1. **Baca [`.agent/MEMORY.md`](.agent/MEMORY.md) terlebih dahulu** — berisi fakta-fakta penting
   (model acuan, target hardware, budget, batasan scope) yang harus selalu diingat
   agar tidak mengulang riset yang sudah selesai atau mengambil keputusan yang
   bertentangan dengan keputusan sebelumnya.
2. **Baca [`.agent/HANDOFF.md`](.agent/HANDOFF.md)** — log kronologis (terbaru di paling atas) yang
   menjelaskan apa yang sudah dikerjakan, keputusan penting yang diambil, dan apa yang
   perlu dilanjutkan di sesi berikutnya.
3. **Cek [`.agent/PROGRESS.md`](.agent/PROGRESS.md)** — untuk melihat fase riset yang sedang berjalan
   dan checklist yang sudah/belum selesai.
4. Setelah sesi kerja selesai, **tambahkan entri baru di `.agent/HANDOFF.md`** (di paling atas,
   mengikuti template yang sudah ada) dan **update `.agent/PROGRESS.md`** jika ada progres baru.

## Status

Fase A–C, evaluasi di Jetson Nano B01 (300 gambar COCO person), dan run lanjutan Jetson (untuned, resolusi 448, pengulangan; 110 gambar, Nov 2026) sudah selesai dan masuk naskah; naskah untuk special issue VP-NAV (*Image and Vision Computing*) ada di `deliverable/kapita_selekta/artikel_smds/`. Status terkini dan tabel langkah berikutnya: [`.agent/STATUS.md`](.agent/STATUS.md); checklist fase: [`.agent/PROGRESS.md`](.agent/PROGRESS.md).
