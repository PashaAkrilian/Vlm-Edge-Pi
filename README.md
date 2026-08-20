# Kompresi dan Implementasi Model Vision-Language untuk Deteksi dan Pelacakan Objek pada Raspberry Pi

> Judul kerja (working title) — dapat berubah seiring perkembangan riset.

## Ringkasan

Proyek skripsi ini meneliti **kompresi model Vision-Language Model (VLM)** untuk tugas
*grounding*/deteksi objek berbasis bahasa, agar model tersebut dapat dijalankan secara
efisien pada perangkat edge, yaitu **Raspberry Pi 5** dengan Camera Module.

**Model acuan utama:** [Rex-Omni-3B](https://github.com/IDEA-Research) (IDEA-Research).

Model ini dipilih sebagai pembanding utama karena paper **LocateAnything (NVIDIA, 2026)**
— yang menjadi inspirasi awal riset — belum merilis bobot (weights) modelnya secara
publik per saat riset ini dimulai. Rex-Omni-3B dipakai sebagai model VLM grounding yang
bobotnya tersedia dan dapat diuji secara langsung.

**Tujuan utama:**
- Mengompres model VLM grounding (kuantisasi, pruning, distilasi, atau kombinasinya)
  agar dapat berjalan di Raspberry Pi 5 (varian RAM 4GB atau 8GB).
- Mengukur trade-off antara **akurasi**, **kecepatan inferensi**, dan **ukuran model**
  hasil kompresi.
- Menghasilkan data empiris yang layak dipakai sebagai bahan penulisan skripsi.

## Alur Kerja (Workflow)

Riset ini dijalankan bertahap untuk meminimalkan risiko salah beli hardware dan
memastikan setiap tahap tervalidasi sebelum lanjut ke tahap berikutnya:

1. **Kaggle** — kompresi model dan evaluasi akurasi menggunakan GPU gratis (T4/P100).
2. **Simulasi batas RAM lokal** — menguji logika pipeline dan batas memori secara lokal
   (tanpa GPU khusus) sebelum menyentuh perangkat fisik.
3. **Deploy & uji di Raspberry Pi + Camera Module** — pengujian akhir di hardware target
   untuk pengambilan data skripsi (akurasi real-world, latensi, konsumsi resource).

Lihat [`PROGRESS.md`](PROGRESS.md) untuk rincian fase-fase riset secara lengkap.

## Struktur Folder

```
skripsi-vlm-edge-pi/
├── README.md        # Dokumen ini — overview proyek
├── HANDOFF.md        # Log serah terima konteks antar sesi/tool AI (kronologis)
├── PROGRESS.md        # Checklist fase-fase riset & status terkini
├── MEMORY.md        # Ringkasan fakta/konteks penting yang wajib diingat AI assistant
├── artikel/        # Kumpulan paper/referensi (PDF) + index-nya
│   └── README.md
├── notebooks/        # Notebook eksperimen (Kaggle/Jupyter): kompresi & evaluasi model
├── scripts/        # Script Python pendukung: preprocessing, benchmark, deploy, dll.
├── data/        # Dataset, hasil evaluasi, log benchmark (hindari commit file besar)
└── docs/        # Dokumen pendukung: catatan literatur, desain sistem, draf skripsi
```

## Untuk Instance Claude/OpenCode Berikutnya

Jika kamu adalah AI assistant yang melanjutkan proyek ini di sesi baru:

1. **Baca [`MEMORY.md`](MEMORY.md) terlebih dahulu** — berisi fakta-fakta penting
   (model acuan, target hardware, budget, batasan scope) yang harus selalu diingat
   agar tidak mengulang riset yang sudah selesai atau mengambil keputusan yang
   bertentangan dengan keputusan sebelumnya.
2. **Baca [`HANDOFF.md`](HANDOFF.md)** — log kronologis (terbaru di paling atas) yang
   menjelaskan apa yang sudah dikerjakan, keputusan penting yang diambil, dan apa yang
   perlu dilanjutkan di sesi berikutnya.
3. **Cek [`PROGRESS.md`](PROGRESS.md)** — untuk melihat fase riset yang sedang berjalan
   dan checklist yang sudah/belum selesai.
4. Setelah sesi kerja selesai, **tambahkan entri baru di `HANDOFF.md`** (di paling atas,
   mengikuti template yang sudah ada) dan **update `PROGRESS.md`** jika ada progres baru.

## Status

Proyek baru dimulai — lihat `PROGRESS.md` untuk status fase terkini.
