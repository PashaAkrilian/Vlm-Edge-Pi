# Hasil lanjutan di Jetson Nano B01: untuned, tuned, lowres 448×448, repeat

Dikerjakan 8–13 November 2026 dengan kit `skrip/` (`suite_lanjutan.sh`, branch `origin/afix/validitas-fase-a`, folder `deliverable/kapita_selekta/skrip/`). Semua run memakai mode daya 5 W, inferensi CPU (llama.cpp tanpa CUDA), dan 110 gambar COCO val2017 yang sama (`subset_ids.txt`, seed 42).

## Ringkasan

| Konfigurasi | Gambar valid | TP | FP | FN | Precision | Recall | F1 | Median latensi |
|---|---|---|---|---|---|---|---|---|
| **Untuned Q4_K_M** (+ mmproj Q8_0) | 110 | 476 | 171 | 235 | 0,736 | 0,670 | **0,701** | 806 s |
| **Tuned Q4_K_M** (+ mmproj Q8_0), rerun | 110 | 462 | 181 | 249 | 0,719 | 0,650 | **0,682** | 788 s |
| **Tuned, lowres 448×448** | 109 (1 excluded) | 443 | 167 | 263 | 0,726 | 0,627 | **0,673** | 470 s |
| **Tuned, repeat** (r1, r2, r3) | 12 × 3 | 45 | 4 | 20 | 0,918 | 0,692 | **0,789** | — |

Angka F1 di atas adalah mikro (TP, FP, FN dijumlahkan dari seluruh gambar). Repeat hanya 12 gambar, jadi tidak sebanding langsung dengan 110 gambar.

## Perbandingan berpasangan (analisis resmi `analisis_lanjutan.py`)

Hasil lengkap ada di `analisis_out.txt` dan `data/lanjutan_hasil.json`.

**Untuned vs tuned (110 gambar):**
- Selisih F1 mikro (tuned − untuned): −0,019, CI 95% [−0,043; +0,006].
- Selisih F1 per gambar: rata-rata −0,002, CI 95% [−0,024; +0,025]. Lebih baik di tuned: 20 gambar. Lebih baik di untuned: 31. Sama: 59. Uji tanda p = 0,161.
- Kesimpulan: tidak ada perbedaan akurasi yang signifikan. Tuning tidak menaikkan akurasi deteksi person di perangkat.
- Latensi median: 781 s (tuned rerun) vs 803 s (untuned), dihitung ulang dari `*_per_sample.jsonl`. Rasio median per gambar 1,02. (Kolom "Median latensi" di tabel atas = nilai `summary.json` yang ditulis di Jetson, 788/806 s; tidak persis sama dengan median dari data per gambar. Naskah memakai 781/803 s.)

**Tuned penuh vs lowres 448×448 (109 gambar):**
- Selisih F1 mikro: −0,013 (0,686 → 0,673), CI 95% [−0,040; +0,014].
- Selisih F1 per gambar: rata-rata −0,015, CI 95% [−0,032; +0,002]. Lebih baik di lowres: 17 gambar. Lebih buruk: 29. Sama: 63. Uji tanda p = 0,104.
- Latensi median: 470 s vs 788 s. Rasio median per gambar 0,63, yaitu sekitar 37% lebih cepat.
- Kesimpulan: lowres memangkas latensi median sekitar 37%, dengan penurunan F1 yang tidak signifikan pada sampel ini.

**Regresi latensi terhadap jumlah token** (hanya indikasi, R² rendah):
- Untuned: 2,79 s per token prompt, 9,24 s per token keluaran, intersep −481 s, R² = 0,45. *(Koreksi 2026-11-14: sebelumnya tertulis "Tuned"; `analisis_lanjutan.py` menghitung regresi ini dari run untuned.)*
- Tuned rerun (dihitung terpisah): 1,23 s per token prompt, 10,5 s per token keluaran, intersep +76 s, R² = 0,44.
- Lowres: 2,95 s per token prompt, 5,40 s per token keluaran, R² = 0,23.
- Median token prompt: 390 (tuned dan untuned), 279 (lowres). Median token keluaran: 25 (untuned, lowres), 30 (tuned rerun).
- Koefisien tidak stabil antar-run dan intersep negatif pada dua run: regresi ini deskriptif, tidak memisahkan prefill dari decoding.

## Repeat (determinisme dan variansi latensi)

- Keluaran teks dan kotak prediksi identik di tiga run untuk **12/12 gambar**.
- Koefisien variasi latensi per gambar: median **29,2%**, maksimum **60,1%**. Rasio maksimum/minimum median: 1,79.
- Catatan: laporan sebelumnya menyebut 24%. Angka 29,2% dari analisis resmi yang dipakai di sini.

## Keluaran degenerat dan batas token (fase guard)

Tiga gambar dengan 13 orang menghasilkan 331–356 kotak per run. Dengan batas 600 token:

| image_id | Latensi (600 token) | Kotak prediksi | F1 (600 token) | Latensi (run 4096) | F1 (run 4096) |
|---|---|---|---|---|---|
| 261097 | 1083 s | 119 | 0,000 | 2297 s | 0,000 |
| 331280 | 1161 s | 119 | 0,015 | 7718 s | 0,005 |
| 427997 | 3161 s | 119 | 0,000 | 7866 s | 0,000 |

Batas 600 token memotong latensi keluaran degenerat (dari 2–8 ribu detik menjadi 1–3 ribu detik), tetapi gambar tetap tidak terdeteksi dengan benar. Batas token tidak menyelesaikan masalah keluaran degenerat. Penyebab latensi tinggi pada gambar ramai belum dipisahkan dari waktu prefill.

## Timeout, restart, dan excluded

- **Run untuned:** 4 gambar timeout pada percobaan pertama (1800 s), server di-restart otomatis, dan semuanya pulih pada percobaan kedua (`314251`, `239274`, `427256`, `381639`). Tidak ada yang `excluded`.
- **Run lowres:** gambar `1761` timeout dua kali dan dicatat sebagai `excluded`. Gambar ini tidak masuk metrik, sehingga lowres dihitung dari 109 gambar.
- **Run tuned rerun:** 1 gambar (`272148`) timeout pada percobaan pertama dan pulih pada percobaan kedua. *(Koreksi 2026-11-14: sebelumnya tertulis "tidak ada timeout"; kolom `attempts` = 2.)*
- **Pola yang berulang:** server macet setelah klien meninggalkan request. Auto-restart di `eval_person_jetson.py` menanganinya.

## Memori, suhu, dan GPU

Catatan: puncak RSS tidak stabil antar-run (artefak tuned yang sama: 2815 MB pada rerun, 3142 MB pada lowres), jadi selisih untuned − tuned (175 MB) bukan ukuran biaya memori model. Median swap-out per gambar: untuned 0,73 GB, tuned rerun 0,40 GB, lowres 0,11 GB.

| Metrik | Untuned | Tuned |
|---|---|---|
| Puncak RSS server | 2990 MB | 2815 MB |
| RAM tersedia minimum | 1411 MB | 2244 MB |
| Suhu maksimum | 50 °C | 50 °C |
| Penggunaan GPU (GR3D) | tidak tercatat di run | tidak tercatat di run |

- Inferensi berjalan di CPU. Pengukuran `tegrastats` saat fase lowres: GR3D 0%, CPU 90–99% di 4 core.
- Model untuned Q4_K_M + mmproj Q8_0 ≈ 2,95 GB, sedikit di atas batas RAM 2,8 GB yang dicatat sebelumnya. Puncak RSS 2990 MB mengonfirmasi tekanan memori ini.
- Model tuned Q4_K_M + mmproj Q8_0 ≈ 2,78 GB.

## Hal yang tidak dijalankan

- **`yolo`** (detektor khusus tugas) dihapus dari rencana atas permintaan. `yolov8n.onnx` tidak pernah diekspor.
- **Visualisasi** ada di Jetson (`~/lanjutan/<run>/vis/`, 110 JPG per run). Tidak disertakan di repo karena berisi foto COCO. Gambar bisa diunduh ulang dari `http://images.cocodataset.org/val2017/<file_name>`, dengan nama berkas di `data/*_per_sample.jsonl`.

## Berkas di folder ini

| Berkas | Isi |
|---|---|
| `analisis_out.txt` | Keluaran `analisis_lanjutan.py`: tabel perbandingan berpasangan, regresi latensi, dan tabel guard |
| `catatan_gpu_suhu.md` | Catatan GPU, suhu, dan RAM untuk untuned vs tuned |
| `data/untuned_q4km_per_sample.jsonl` dan `_summary.json` | Hasil per gambar dan ringkasan run untuned, 110 gambar |
| `data/tuned_rerun_per_sample.jsonl` dan `_summary.json` | Hasil per gambar dan ringkasan run tuned rerun, 110 gambar |
| `data/lowres448_per_sample.jsonl` dan `_summary.json` | Hasil per gambar dan ringkasan run lowres 448×448, 110 gambar (1 excluded) |
| `data/repeat_r1..r3_per_sample.jsonl` dan `_summary.json` | Hasil tiga run repeat, 12 gambar masing-masing |
| `data/guard_per_sample.jsonl` dan `_summary.json` | Hasil run guard, 3 gambar degenerat |
| `data/lanjutan_hasil.json` | Hasil analisis dalam format JSON |

## Cara mereproduksi

Di Jetson, dari folder `skrip/`:

```
bash suite_lanjutan.sh preflight
bash suite_lanjutan.sh untuned
bash suite_lanjutan.sh tuned
bash suite_lanjutan.sh lowres
bash suite_lanjutan.sh repeat
python3 analisis_lanjutan.py --root ~/lanjutan --ref ~/eval_jetson_4096/per_sample.jsonl
```

Prasyarat: `~/deploy/gguf-untuned-q4km/model-q4_km.gguf`, `~/deploy/gguf-tuned-person/`, `~/eval_jetson_4096/images/`, `~/coco/annotations/`, dan `~/llama.cpp/build/bin/llama-server`. Setiap fase melewati gambar yang sudah punya hasil, jadi aman dijalankan ulang setelah mati listrik atau reboot.
