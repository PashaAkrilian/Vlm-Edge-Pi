# Hasil mentah evaluasi model tuned person di Jetson Nano B01

Berkas data mentah dari evaluasi di perangkat. Ringkasan dan interpretasi ada di `../laporan/hasil-evaluasi-jetson-b01.md`.

| Berkas | Isi |
|---|---|
| `per_sample_4096.jsonl` | Hasil akhir per gambar (300 baris), `max_tokens=4096`, termasuk koordinat box prediksi dan GT |
| `summary_4096.json` | Ringkasan run akhir, semua 300 gambar |
| `reanalisis_person.json` | Keluaran `../skrip/reanalisis_person.py` (analisis pasca-hoc: CI bootstrap, sapuan IoU, penyaringan keluaran, crowd-ignore, rasio prediksi/GT, regresi latensi) |
| `coco_meta_300.json` | Ukuran gambar dan wilayah crowd (piksel) 300 gambar; diturunkan sekali dari rekaman Fase 0 (di luar git) dan diverifikasi terhadap GT non-crowd |
| `per_sample_4096_sebelum_penyelamatan.jsonl` (tidak ada di folder ini) | Kondisi sebelum penyelamatan, 297 gambar valid + 3 excluded |
| `summary_4096_sebelum_penyelamatan.json` | Ringkasan sebelum penyelamatan (n=297, 3 excluded) |
| `per_sample_1024_catatan.jsonl` | Catatan run awal `max_tokens=1024`, 18 gambar valid (tidak dicampur dengan run 4096) |

Gambar sumber (COCO val2017) dan visualisasi prediksi tidak disertakan karena ukurannya besar dan berisi foto dari COCO. Gambar bisa diunduh ulang dari `http://images.cocodataset.org/val2017/<file_name>`, dengan ID dan nama berkas tercantum di `per_sample_4096.jsonl`.

Seed sampel: 42. Prompt dan parser: Rex-Omni resmi. IoU ≥ 0,5.
