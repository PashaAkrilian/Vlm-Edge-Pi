# Persiapan Deploy ke Jetson Nano B01

Checklist apa yang harus siap sebelum model Fase C (Q4_K_M tuned) dan baseline Fase B dijalankan di Jetson.
Melengkapi `docs/panduan/jetson-nano.md` (spesifikasi, risiko, setup JetPack) dan `docs/riset/desain-penelitian.md` §14 butir 6 (validasi fisik terbatas).

Penanda: `[ ]` belum, `[x]` sudah. **(?)** = belum terverifikasi di perangkat ini, jangan dianggap fakta.

## 0. Cakupan (jangan melebar)

Yang diukur di Jetson: latensi per inferensi, RAM puncak, throughput, daya, suhu, batas OOM, dan paritas akurasi sampel kecil (GPU Kaggle vs CPU Nano).
Yang TIDAK dikerjakan: kamera IMX219 pada kondisi nyata, pendinginan jangka panjang, integrasi ROS penuh, performa end-to-end robot.
ROS 2 hanya dipakai untuk komunikasi kamera.

## 1. Artefak model yang harus siap (dikerjakan di Kaggle, bukan di Nano)

- [ ] Adapter final person-only: dataset `nxtirfan/vlm-edge-person-ckpt` (checkpoint-8014, `complete: True`, `adapter_model.safetensors` sekitar 120 MB).
- [ ] Merge adapter ke bobot dasar Rex-Omni: FP32, lalu turun ke FP16 sekali (`scripts/tuning/merge_adapter.py`).
- [ ] Gerbang ekuivalensi merge lulus (kesepakatan F1 >= 0,98 dan selisih F1 terhadap GT <= 0,01). Uji lama gagal (0,9492) pada jalur bf16, jalur FP32 belum diuji.
- [ ] Konversi ke GGUF F16, lalu `Q4_K_M`, dan `mmproj` Q8_0 (`scripts/kaggle/fase-c-convert/`).
- [x] Penjelasan selisih ukuran terhadap Fase B: konversi kontrol model dasar tanpa adapter (C-5) menghasilkan Q4_K_M 2.104,9 MB, sama dengan Fase B. Selisih tuned (1.929,9 MB) adalah output head `lm_head` bertaut (`tie_word_embeddings: true`) yang tidak ditulis ulang `save_pretrained`; llama.cpp memakai `token_embd`.
- [ ] Berkas pembanding untuk Nano: Q4_K_M tanpa tuning (Fase B) dan, bila muat, satu level lain untuk batas OOM.
- [ ] SHA256 tiap berkas dicatat, supaya salinan di Nano terbukti identik dengan yang dievaluasi di Kaggle.

Ukuran terukur (Fase B): LLM Q4_K_M 2,10 GB, mmproj Q8_0 0,85 GB, total 2,95 GB. Anggaran kerja Nano sekitar 2,8 GB sebelum KV-cache, jadi konfigurasi ini sudah mepet. **OOM adalah temuan yang sah, bukan kegagalan.**

## 2. Perangkat keras

- [ ] Jetson Nano B01 dengan modul **4 GB** (bukan 2 GB, bukan carrier board kosong).
- [ ] Adaptor 5 V / 4 A (barrel jack) dan jumper J48 terpasang bila memakai barrel jack.
- [ ] Fan 5 V pada konektor resmi, supaya pengukuran suhu tidak diwarnai throttle.
- [ ] microSD minimal 64 GB, kelas A2. Siapkan satu kartu cadangan.
- [ ] Koneksi LAN atau Wi-Fi untuk SSH dan transfer berkas.
- [ ] Alat ukur daya eksternal (opsional) bila ingin memvalidasi pembacaan `tegrastats`. Tanpa itu, daya dilaporkan sebagai estimasi.

## 3. Sistem operasi dan setup dasar

Mengacu `jetson-nano.md` bagian 5.

- [x] **Versi terverifikasi 2026-10-28:** L4T R32 rev 7.2 (`/etc/nv_tegra_release`), **Ubuntu 20.04.6** (bukan 18.04), Python 3.8.10, gcc 9.4, cmake 3.16.3. Tidak sesuai asumsi JetPack 4.6 / Python 3.6 di `jetson-nano.md`; dicatat sebagai koreksi.
- [ ] `sudo apt update && sudo apt full-upgrade -y`.
- [ ] Mode daya: saat ini **5 W** (`sudo nvpmodel -m 1`), sebelumnya MAXN. Diturunkan karena reboot berulang saat kamera mulai (lihat HANDOFF 2026-10-28). **Sebutkan mode daya di laporan**, karena latensi bergantung padanya.
- [ ] Mode headless: `sudo systemctl set-default multi-user.target && sudo reboot` (hemat sekitar 0,5-1 GB RAM).
- [ ] ZRAM dan swap kecil (2 GB) sebagai jaring pengaman OOM, bukan solusi utama. Catat apakah swap aktif saat tiap pengukuran.
- [ ] Ruang disk cukup untuk model (sekitar 3 GB per konfigurasi) dan log.

## 4. Toolchain llama.cpp (risiko terbesar)

Sudah diuji di perangkat 2026-10-28 (hasil di bawah).

- [x] Build `llama.cpp` pada commit yang sama dengan konversi Kaggle: **d89651a7b** (nama penuh `d89651a7b205c03c4a0b13cd0646d400dc929f79`), supaya format GGUF kompatibel. `--version` memberi `build 11402, commit d89651a7b`.
- [x] Build langsung di Nano dengan `-DGGML_NATIVE=ON`, target `llama-server` dan `llama-cli`. Dibangun dengan GNU 9.4.0 (aarch64), CPU-only. `ldd` tidak menemukan library yang hilang.
- [x] **(?) terjawab:** gcc 9 dan cmake 3.16 cukup untuk sebagian besar target, tetapi target `llama-ui-assets` butuh cmake ≥ 3.18. Diatasi dengan cmake 3.31 dari pip di `.venv` (`.venv/bin/cmake`). Tanpa sudo.
- [ ] Uji kecil dengan model teks saja: tidak dilakukan, langsung ke model Rex-Omni tuned.
- [x] Dukungan vision (mmproj) diuji: gambar sintetis dijawab benar (`Red`). Gambar COCO (644×420) menghasilkan keluaran format Rex-Omni yang diurai parser resmi; latensi ±694 s per gambar di CPU.
- [!] **Wajib flag `--special`** pada `llama-server`. Tanpa itu token `<|box_start|>` dan `<|object_ref_start|>` tidak dirender dan parser tidak bisa membaca hasil. Sudah ada di `scripts/jetson/serve_llama.sh`.

## 5. Transfer dan verifikasi berkas

- [x] Berkas diunduh langsung dari Kaggle ke Nano (bukan `scp`): `nxtirfan/vlm-edge-gguf-rex-tuned-person` → `~/deploy/gguf-tuned-person/`. CLI Kaggle OOM-kill di 4 GB, sehingga memakai `scripts/jetson/kaggle_stream_download.py`.
- [!] `sha256sum` di Nano **belum bisa dicocokkan**: dataset Kaggle tidak menyertakan `SHA256SUMS.txt`. Hash lokal ada di `~/deploy/gguf-tuned-person/SHA256SUMS.local.txt`. Perlu dihitung ulang di Kaggle untuk verifikasi silang.
- [ ] Letakkan model di microSD atau SSD bila ada. Waktu muat awal dicatat terpisah dari latensi inferensi.

## 6. Prosedur ukur (harus identik antar konfigurasi)

- [x] Satu skrip ukur untuk semua konfigurasi: `scripts/jetson/eval_person_jetson.py` (akurasi person + latensi, VmHWM server, MemAvailable minimum, suhu maksimum, mode daya). Konfigurasi lain (Fase B, Q4_K_M tanpa tuning) belum diukur di sini.
- [ ] Parameter tetap: jumlah thread (`-t 4`), ukuran konteks kecil, `--cache-type-k q8_0` (dari panduan; **(?)** pastikan didukung di build yang dipin), mode daya MAXN.
- [ ] Per konfigurasi: pemanasan 1-2 inferensi dibuang, lalu minimal 20 inferensi untuk median latensi.
- [ ] RAM puncak: `tegrastats` dicatat paralel, ambil puncak `RAM` saat inferensi.
- [ ] Suhu dan daya dari `tegrastats` (kolom suhu dan `VDD_IN`).
- [ ] Throughput: token per detik dan detik per gambar.
- [ ] Batas OOM: naikkan beban (konteks, resolusi, atau level) sampai proses dibunuh, lalu catat titiknya.
- [ ] Setiap pengukuran mencatat: konfigurasi, mode daya, status swap, suhu awal, versi JetPack, commit llama.cpp.

## 7. Uji paritas akurasi (subset 50-100 gambar)

- [x] Evaluasi person di Jetson selesai untuk 300 gambar COCO val2017 (`max_tokens` 4096). Hasil dan catatan degenerat: `docs/riset/hasil-evaluasi-model-jetson-b01.md`. Angka utama belum diputuskan: tanpa 3 gambar degenerat F1 0,683; semua 300 gambar F1 0,476.

- [ ] Pilih 50-100 gambar dari sampel yang sama dengan Fase B (COCO `val2017`, seed dan offset tercatat).
- [ ] Jalankan GGUF yang **sama** di Kaggle (GPU) dan di Nano (CPU), lalu hitung F1 dan kesepakatan kotak.
- [ ] Laporkan sebagai uji paritas terpisah, bukan sebagai akurasi utama. Akurasi utama tetap dari Kaggle.

## 8. Konfigurasi minimal yang diukur (2-3 konfigurasi)

| # | Konfigurasi | Tujuan |
|---|---|---|
| 1 | Q4_K_M (Fase B, tanpa tuning) + mmproj Q8_0 | Baseline deploy |
| 2 | Q4_K_M tuned (Fase C) + mmproj Q8_0 | Konfigurasi hasil tuning |
| 3 | Satu konfigurasi lebih besar atau lebih kecil | Menetapkan batas OOM |

## 9. Risiko dan keputusan

| Risiko | Tanda | Tindakan |
|---|---|---|
| Build llama.cpp gagal di JetPack 4.6 | Galat kompilator | Perbarui gcc/cmake atau pakai container. Jika tetap gagal, laporkan sebagai temuan |
| OOM pada 2,95 GB | Proses dibunuh saat muat | Headless, swap/ZRAM, turun ke level lebih kecil. Catat sebagai temuan |
| Latensi sangat tinggi (puluhan detik) | Perkiraan lama 30-90 detik per deteksi | Laporkan apa adanya. Arsitektur keyframe memang dirancang untuk ini |
| Throttle termal | Frekuensi turun saat uji panjang | Fan aktif dan catat suhu. Ulangi uji bila terjadi |
| GGUF tuned tidak lulus gerbang merge | Kesepakatan F1 < 0,98 | Jangan deploy sebagai pengganti. Laporkan sebagai adaptor terpisah |
| Hasil Nano berbeda dari Kaggle | Paritas rendah | Periksa versi llama.cpp dan presisi. Laporkan selisihnya |

## 10. Urutan kerja yang disarankan

1. Siapkan artefak (bagian 1) di Kaggle. Tidak butuh Nano.
2. Di Nano, kerjakan setup dasar dan **uji toolchain kecil dulu** (bagian 3 dan 4). Hasilnya menentukan apakah sisa rencana layak.
3. Transfer dan verifikasi berkas (bagian 5).
4. Ukur konfigurasi 1, lalu 2, lalu 3 (bagian 6 dan 8).
5. Uji paritas (bagian 7).
6. Masukkan hasil ke naskah Bab 4 dan catat batasnya.
