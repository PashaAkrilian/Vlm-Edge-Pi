# Kit lanjutan di Jetson Nano (untuk menutup celah naskah)

Folder ini berdiri sendiri: salin seluruh isinya ke Jetson (`scp -r skrip jetson@IP:~/kapita_skrip`), lalu jalankan dari sana.
Semua fase bisa dihentikan dan dilanjutkan; hasil per gambar ditulis satu baris per gambar.

## Yang ditutup tiap fase

| Fase | Pertanyaan reviewer | Biaya (estimasi dari latensi run 4096) | Hasil |
|---|---|---|---|
| `untuned` | Apakah F1 di perangkat berasal dari fine-tuning? (celah klaim kausal) | ~28 jam (110 gambar) | `untuned_q4km/` |
| `guard` | Apakah batas token memotong ekor latensi pada keluaran putaran-pengulangan? | 1–2 jam (3 gambar) | `guard/` |
| `lowres` | Seberapa turun latensi/akurasi bila token visual dikurangi (448x448)? | ~20 jam (110 gambar) | `lowres448/` |
| `tuned` | (opsional) tuned dijalankan ulang pada 110 gambar yang sama: pembanding satu sesi + uji determinisme vs run 4096 | ~28 jam | `tuned_rerun/` |
| `repeat` | Berapa variansi latensi antar-run, dan apakah keluaran deterministik? | ~9 jam (12 gambar x 3) | `repeat_r1..3/` |
| `yolo` | Berapa akurasi/latensi detektor khusus tugas pada perangkat yang sama? | menit | `yolo_*/` |

Subset 110 gambar (daya 80% untuk selisih ~3 poin F1; kuota per kelompok 24/24/24/18/20 untuk 1 | 2–4 | 5–9 | 10–12 | >=13 orang; 40 gambar pertama di `subset_ids.txt` = uji awal yang bisa dijalankan dulu), dipilih tetap
dengan seed 42 dari gambar bersih yang diproses satu percobaan (`pilih_subset.py`; ubah `--per-bucket` lalu salin ulang `*_ids.txt` untuk subset lebih kecil/besar).
Baseline tuned untuk subset dipakai ulang dari run 4096 (`../data/per_sample_4096.jsonl`), tanpa mengulang.

## Urutan

```
tmux new -s lanjutan                       # sesi SSH putus tidak boleh mematikan run
bash suite_lanjutan.sh preflight           # HARUS lulus (mode 5 W, berkas, gambar tersimpan, python)
bash suite_lanjutan.sh yolo                # cepat: memverifikasi seluruh jalur kerja sebelum jam-jaman
bash suite_lanjutan.sh untuned             # 40 pertama = uji awal; lanjutkan sampai 110. Lalu guard, lowres, repeat, tuned (opsional) atau: all
bash suite_lanjutan.sh status
```
Variabel yang mungkin perlu ditimpa: `UNTUNED_MODEL`, `YOLO_ONNX`, `IMG_CACHE`, `PY` (mis. `.venv/bin/python`); daftar lengkap di kepala `suite_lanjutan.sh`.

## Konteks hasil GPU (2026-11-07)

Fase C di GPU menunjukkan artefak tuned LEBIH RENDAH daripada Q4_K_M untuned yang setara (deteksi -2,1 poin; person -3,0 [-7,4; +0,4]; `../data/analisis_fase_bc.json`), dengan prompt multi-kategori. Fase `untuned` di Jetson menguji apakah itu juga berlaku pada protokol perangkat ("Detect person.") dan apakah model untuned (2,95 GB) muat di Nano.

## Batas tafsir (tulis di naskah)

- Subset berpasangan hanya memuat gambar bersih yang diproses satu percobaan: perbandingan tuned vs untuned **tidak** berbicara tentang mode kegagalan putaran-pengulangan
  (itu hanya diuji oleh fase `guard`, 3 gambar).
- GGUF tuned dan untuned juga berbeda pada pengemasan kepala keluaran bertaut (ukuran file model bahasa 1,93 vs 2,10 GB), jadi selisihnya bukan tuning murni
  meskipun pengaturan inferensi identik.
- Latensi lebih bergantung pada ukuran kerumunan daripada dugaan awal (median 659 s untuk 1 orang vs ~1.280 s untuk >=10 orang pada gambar bersih satu-percobaan),
  tetapi mekanismenya belum terisolasi: kolom `prompt_tokens` dan `completion_tokens` yang kini dicatat memungkinkan `analisis_lanjutan.py` memisahkan biaya prefill dari decoding.

## Setelah selesai (di PC)

```
rsync -a jetson@IP:~/lanjutan/ ~/hasil_jetson_lanjutan/
python3 analisis_lanjutan.py --root ~/hasil_jetson_lanjutan     # tabel markdown + lanjutan_hasil.json
```
Pemetaan ke naskah: `untuned` -> Metodologi/Hasil + Diskusi (satu-satunya yang dapat mengubah kalimat "tidak mengklaim efek tuning", terbatas pada subset 110 gambar);
`guard`/`lowres` -> Hasil latensi + Diskusi; `repeat` -> keterbatasan "setiap gambar diproses sekali"; `yolo` -> satu baris acuan di Diskusi.

## Yang SUDAH diuji (di PC) dan yang BELUM

Sudah: `eval_person_jetson.py` dengan `--ids-file/--image-cache/--max-pixels/--extra-json` dan kolom baru (server tiruan: urutan ID, ukuran gambar terkirim,
payload, ringkasan); `eval_yolo_person.py --selftest` (dekode v8/v5, NMS, peta-balik letterbox pada 3 rasio aspek); `analisis_lanjutan.py --selftest`;
`pilih_subset.py` deterministik; sintaks `suite_lanjutan.sh`.

Belum (butuh perangkat, jangan dianggap terbukti):
1. `llama-server` pada commit `d89651a7b` mengabaikan atau menerima `repeat_penalty` lewat `--extra-json`; fase `guard` hanya memakai `--max-tokens`, dan `--extra-json` tersedia untuk uji manual.
   Bila dipakai, periksa `completion_tokens` pada gambar 261097 sebagai bukti efeknya (parameter yang diabaikan diam-diam tampak seperti "tidak ada efek").
2. Model untuned Q4_K_M ada di perangkat dan `mmproj-q8_0.gguf` yang sama sah dipakai untuk keduanya (adapter hanya di model bahasa). Cek `sha256sum` bila ada dua berkas mmproj.
3. Q4_K_M untuned + mmproj Q8_0 = 2,95 GB > 2,8 GB: server bisa kehabisan RAM. Itu temuan (catat dari `llama-server.log`), bukan kegagalan kit.
4. `cv2` dengan modul `dnn` tersedia di python Jetson (fase `yolo`); bila tidak, `pip install opencv-python-headless` atau pakai python sistem.
5. ONNX YOLO: ekspor di PC (`yolo export model=yolov8n.pt format=onnx imgsz=640 opset=12`), salin ke Jetson; tidak diunduh oleh kit ini.
