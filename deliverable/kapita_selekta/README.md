# Kapita Selekta: Uji Model Q4_K_M Tuned (person) di COCO

Uji model Q4_K_M hasil tuning QLoRA kategori *person* pada subset COCO val2017 (300 gambar yang memuat orang), dijalankan di Jetson Nano B01 (CPU, mode daya 5 W).

## Isi
- `artikel_smds/`: naskah untuk special issue VP-NAV (*Image and Vision Computing*): `main.tex` (EN, yang dikirim), `main_id.tex` (ID), `SMDSBib.bib`, `figs/`; versi sebelum revisi 2026-11-07 di `versi_sebelum_revisi_2026-11-07/`. Build terbaru `main.pdf` / `main_id.pdf` (latexmk -pdf; revisi 2026-11-14: hasil lanjutan Jetson, ORCID, humanizer). `Artikel_SMDS_EN.pdf` / `_ID.pdf` = build lama (kedaluwarsa).
- `data/reanalisis_person.json`: keluaran analisis pasca-hoc (CI bootstrap, sapuan IoU, penyaringan keluaran, crowd-ignore, latensi); `data/coco_meta_300.json`: ukuran gambar dan wilayah crowd (analisis berjalan dari berkas ini saja).
- `skrip/reanalisis_person.py`: analisis pasca-hoc; `skrip/README_LANJUTAN.md` + `suite_lanjutan.sh`: kit run lanjutan di Jetson (untuned, tuned rerun, guard, lowres, repeat) — SELESAI 8–13 Nov 2026 (yolo dibatalkan); hasil di `docs/riset/hasil-jetson-lanjutan/`, sudah masuk naskah EN/ID (revisi 2026-11-14).
- `laporan/riset_1 Nov.pdf`: laporan lengkap (setup, protokol, angka, contoh prediksi, keterbatasan). Sumber: `laporan/riset_1 Nov.tex`.
- `laporan/hasil-evaluasi-jetson-b01.md`: catatan hasil versi markdown.
- `laporan/riset_1_Nov_figs/`: lima contoh prediksi (ground truth hijau, prediksi merah).
- `data/summary_4096.json`: angka ringkasan (precision, recall, F1, latensi, memori).
- `data/per_sample_4096.jsonl`: hasil per gambar (300 baris).
- `data/SHA256SUMS.txt`: checksum model GGUF yang diuji.
- `skrip/`: skrip evaluasi dan visualisasi yang dipakai di Jetson.

## Angka utama
| Metrik | Semua 300 gambar | Tanpa 3 gambar degenerat |
|---|---|---|
| F1 | 0,476 | 0,683 |

Pasca-hoc (bukan protokol): membuang duplikat persis menaikkan F1 semua gambar ke 0,667 tanpa kehilangan true positive; CI 95% F1 semua gambar 0,34–0,68, tanpa 3 gambar 0,63–0,73. Latensi median 716 s; maks 7.866 s adalah artefak percobaan ulang.

Run lanjutan (110 gambar): untuned F1 0,701 vs tuned 0,682 (selisih −0,019, CI 95% [−0,043; +0,006], tidak signifikan); 448×448 memangkas latensi median 788 → 470 s; keluaran deterministik. Gerbang merge gagal (kesepakatan F1 0,9579). Lihat laporan untuk detailnya. Status dan langkah berikutnya: `../../.agent/STATUS.md`.
