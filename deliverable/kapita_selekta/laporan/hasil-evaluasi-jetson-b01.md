# Hasil Evaluasi Model Tuned Person di Jetson Nano B01

Dokumen ini mencatat hasil evaluasi model Q4_K_M tuned (person) yang dijalankan **langsung di perangkat Jetson Nano B01** (CPU, llama.cpp `d89651a7b`). Protokol lengkap ada di `scripts/jetson/README.md`, dan keputusan teknisnya di `.agent/HANDOFF.md` entri 2026-10-28 dan 2026-10-29.

## Setup

| Item | Nilai |
|---|---|
| Perangkat | Jetson Nano B01, 4 GB, Ubuntu 20.04.6, L4T R32 rev 7.2 |
| Mode daya | 5 W |
| Model | `model-q4_km.gguf` (1.929.901.440 B) + `mmproj-q8_0.gguf` (847.768.736 B) |
| Server | `llama-server` (commit `d89651a7b`), CPU, `-c 2048 -t 4 --cache-type-k q8_0 --special -np 1` |
| Data | COCO val2017, subset 300 gambar yang memuat orang (`category_id=1`, non-crowd), seed 42 |
| Prompt | `Detect person. Output the bounding box coordinates in [x0, y0, x1, y1] format.` (Rex-Omni) |
| Parser | `parser.py` resmi Rex-Omni, dimuat tanpa torch |
| Pencocokan | IoU ≥ 0,5, pencocokan serakah |
| `max_tokens` | 4096 (sama dengan `MAX_TOKENS` adapter resmi) |
| Timeout | 1800 s, lalu restart server dan coba sekali lagi. Gambar yang tetap gagal dicatat sebagai `excluded` lalu diselamatkan dengan timeout 5400 s |

## Hasil

Semua 300 gambar sudah punya hasil (tidak ada `excluded` setelah penyelamatan).

| Metrik | Semua 300 gambar | Tanpa 3 gambar degenerat (n=297) |
|---|---|---|
| Precision | 0,373 | 0,689 |
| Recall | 0,658 | 0,678 |
| F1 | 0,476 | 0,683 |
| TP / FP / FN | 842 / 1418 / 438 | 841 / 379 / 400 |
| Latensi rata-rata | 868 s | 817 s |
| Latensi maksimum | 7866 s | 2713 s |

Kedua angka ditampilkan karena belum ada keputusan mana yang dijadikan angka utama. Angka tanpa tiga gambar degenerat menggambarkan performa pada gambar yang keluarannya normal. Angka semua 300 gambar menggambarkan keseluruhan run, termasuk kegagalan.

## Gambar degenerat

| ID gambar | Prediksi | GT | Latensi | Keterangan |
|---|---|---|---|---|
| 331280 | 353 | 13 | 7718 s | timeout dua kali, lalu diselamatkan |
| 261097 | 356 | 13 | 2297 s | timeout dua kali, lalu diselamatkan |
| 427997 | 331 | 13 | 7866 s | timeout dua kali, lalu diselamatkan |

Ketiganya gambar dengan 13 orang teranotasi. Analisis 2026-11-07 menunjukkan keluaran ini adalah putaran pengulangan: hanya 5, 7, dan 13 kotak berbeda dari 353, 356, dan 331 prediksi, dan tidak ada yang berakhir dengan `<|im_end|>` (297 keluaran lain semuanya berakhir). Generasi berhenti di batas konteks 2.048 token, bukan `max_tokens` 4096 (2048 − token visual − 5 × kotak = 48–52 pada ketiganya). Ini temuan tentang mode kegagalan decoding, bukan semata batas model pada kerumunan.

Gambar lain yang pernah timeout dan berhasil di percobaan kedua: `279927`, `304404`, `410496`, `65798`, `160772`. Gambar-gambar itu tidak termasuk degenerat.

## Catatan run sebelumnya (1024 token)

Run pertama dengan `max_tokens=1024` hanya menyelesaikan 18 gambar valid. Hasilnya disimpan di `~/eval_jetson/` sebagai catatan dan **tidak** dicampur dengan run 4096.

## Keterbatasan

- Latensi diukur di CPU Jetson dengan mode daya 5 W. Angkanya tidak bisa dibandingkan langsung dengan GPU.
- Checksum model belum bisa dicocokkan dengan sumbernya, karena dataset Kaggle tidak menyertakan `SHA256SUMS.txt`.
- Hasil ini belum melalui gerbang ekuivalensi merge Fase C yang sudah dicatat di `.agent/HANDOFF.md`.
- Semua gambar sample sudah tersimpan di perangkat, jadi evaluasi bisa dijalankan tanpa internet.

## Lokasi berkas mentah (di perangkat, di luar repo)

- Ringkasan: `~/eval_jetson_4096/summary.json` (berisi angka semua 300 gambar)
- Per gambar: `~/eval_jetson_4096/per_sample.jsonl`
- Visualisasi: `~/eval_jetson_4096/vis/` dan `index.md`
- Cadangan sebelum penyelamatan: `~/eval_jetson_4096/summary.before_rescue.json`

## Analisis pasca-hoc (2026-11-07; bukan protokol, angka resmi tidak berubah)

Sumber: `../data/reanalisis_person.json` (dibangkitkan `../skrip/reanalisis_person.py`; mereproduksi 842/1.418/438 sebelum menghitung hal baru).

| Penilaian / penyaring | F1 semua 300 (CI 95%) | F1 tanpa 3 |
|---|---|---|
| Protokol yang dilaporkan | 0,476 (0,340–0,683) | 0,683 (0,631–0,733) |
| Duplikat persis dibuang | 0,667 (0,614–0,718), tanpa kehilangan TP | 0,683 |
| NMS IoU 0,7 / batas 20 kotak | 0,670 / 0,670 | 0,684 / 0,697 |
| Crowd-ignore ala COCO | 0,614 (0,463–0,744) | 0,716 |

- 28 dari 300 gambar punya wilayah `iscrowd` (26 dari 30 gambar "13 orang"); kelompok "13 orang" bersifat terbuka (>=13): COCO val2017 maksimal 14 anotasi orang per gambar termasuk crowd.
- Sapuan IoU (tanpa 3): F1 0,683 @0,5; 0,506 @0,75; 0,267 @0,9; rata-rata 0,5–0,95 = 0,483.
- Latensi: 7 gambar mencatat percobaan yang dibuang (maks 7.866 s = artefak prosedur penyelamatan). Gambar bersih satu-percobaan (n = 292): median 659 s untuk 1 orang, 713 s (2–4), 855 s (5–9), ~1.280 s (>=10 orang); regresi 573 s + 57 s per kotak (R² 0,46). Mekanisme belum terisolasi (loop 1-percobaan: <= 6,5 s/kotak).
- Rasio kotak prediksi/anotasi memisahkan keluaran sehat dari degenerat: F1 per gambar 0,846 (<= 1×, n = 265) turun ke 0,002 (> 10×, n = 3).
