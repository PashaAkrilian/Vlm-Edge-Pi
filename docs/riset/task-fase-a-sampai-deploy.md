# Daftar Task: Fase 0, A, B, C, D, dan Deploy Jetson

Status per 2026-10-28. Sumber status: `.agent/STATUS.md`, hasil pemeriksaan Kaggle, dan `scripts/eval/scenario_matrix.py` (A 40, B 32, C 4, D 9; paket A-fix F1-F27 terpisah).
Legenda: `[x]` selesai, `[~]` berjalan atau sebagian, `[ ]` belum. **Pelaksana**: K = Claude (kode/kernel), U = user (perangkat atau keputusan), N = dikerjakan di Jetson.

## Fase 0: Kalibrasi harness

- [x] F0-1 Jalankan Rex-Omni-3B FP16 pada COCO `val2017` penuh (4.952 gambar).
- [x] F0-2 Catat hasil: F1@IoU0,5 68,16% vs paper 72,0% (selisih 3,84 poin; toleransi 0,5% tidak terpenuhi, dicatat sebagai pengecualian).

## Fase A: Seleksi model (A1-A40) dan paket A-fix (F1-F27)

- [x] A-1 40 skenario selesai (6 model x 4 tugas, 4 model x 4 domain).
- [x] A-2 Gerbang kelayakan dan skor QC: pemenang Rex-Omni-3B (QC 0,6671).
- [x] A-3 Paket A-fix F1-F26 selesai (adaptor label Qwen2.5-VL, fp32 InternVL3-2B, BDD100K).
- [ ] A-4 F27 (Qwen2.5-VL pada VisDrone) ditunda karena biaya tinggi. **Putuskan: dikerjakan atau dicatat sebagai batas.** (U)
- [x] A-5 Tabel final dan catatan validitas di dokumen riset Fase A.

## Fase B: Kompresi GGUF (B1-B32)

- [x] B-1 B1-B24: 6 level x 4 tugas pada resolusi asli.
- [x] B-2 B25-B28: kontrol resolusi 640x640 pada Q4_K_M.
- [x] B-3 B29-B32: mmproj Q8_0 pada Q4_K_M (netral, total 2,95 GB).
- [x] B-4 Uji statistik (Wilcoxon + BH-FDR): tidak ada beda signifikan; level terpilih Q4_K_M (QC 98,72%).
- [ ] B-5 Level bit-rendah Q3_K_M dan Q2_K tidak ada dalam matriks. **Putuskan: tidak diuji (catat sebagai batas) atau ditambahkan.** (U)
- [ ] B-6 Ablasi presisi tensor embedding/output dan imatrix: tercantum di desain sebagai eksploratif, belum dikerjakan. (U memutuskan)

## Fase C: Tuning QLoRA, hanya Q4_K_M tuned (C1-C4)

Keputusan 2026-10-22: hanya `q4_k_m_tuned`; FP16 dan Q4_K_M tanpa tuning diambil dari Fase B; uji Wilcoxon + BH-FDR (tanpa ANOVA 2x2).
Catatan: pelatihan yang berjalan dibatasi pada kategori `person` (jalur demonstrasi).

- [x] C-1 Pelatihan QLoRA person-only selesai: 8014/8014 langkah, adapter akhir ada (`nxtirfan/vlm-edge-person-ckpt`).
- [ ] C-2 Merge adapter ke bobot dasar (FP32 lalu FP16). Terukur sekitar 2 menit pada kernel CPU. (K)
- [ ] C-3 Gerbang ekuivalensi merge: kesepakatan F1 >= 0,98 dan selisih F1 terhadap GT <= 0,01. Sekitar 15 menit GPU. (K)
- [ ] C-4 Konversi GGUF: F16, Q4_K_M, dan mmproj Q8_0. Seluruh pipeline pada dry run sekitar 15 menit CPU. (K)
- [ ] C-5 Selidiki selisih ukuran (dry run 1,93 GB vs Fase B 2,10 GB) lewat konversi kontrol tanpa adapter. (K)
- [ ] C-6 Evaluasi C1-C4: ulang B13-B16 dengan GGUF tuned. Sekitar 3 jam GPU. (K)
- [ ] C-7 Tabel C1-C3 (`scripts/analysis/fase_c_tabel.py`): R/P/F1, Wilcoxon berpasangan, pemulihan. (K)
- [ ] C-8 Adendum person-only di `desain-penelitian.md` §12.3.1, sebelum evaluasi dibuka. (K)
- [ ] C-9 Interpretasi: tuning pada person saja bisa menggeser kategori lain. Rencanakan laporan per kategori (person vs lainnya) agar klaim tidak melebar. (K)

## Fase D: Ketahanan degradasi (D1-D9)

Belum dijalankan. D1 bersih, D2-D9 empat jenis degradasi x dua tingkat (motion blur, gaussian noise, low light, JPEG; mild/severe).

- [ ] D-1 Tetapkan konfigurasi yang diuji (Q4_K_M tanpa tuning, Q4_K_M tuned bila lolos gerbang). (U)
- [ ] D-2 Jalankan D1-D9 pada sampel 300 gambar yang sama (disintesis on-the-fly, seed tetap). (K)
- [ ] D-3 Analisis Friedman + post-hoc Wilcoxon (BH-FDR) per jenis degradasi. (K)
- [ ] D-4 Tabel dan ringkasan ketahanan untuk Bab 4. (K)

## Deploy Jetson Nano B01 (validasi fisik terbatas)

Detail langkah di `docs/panduan/persiapan-deploy-jetson.md`.

- [ ] J-1 Verifikasi perangkat: modul 4 GB, adaptor 5V/4A, fan, microSD >= 64 GB. (U, N)
- [ ] J-2 Flash JetPack 4.6.x, MAXN, headless, ZRAM/swap. (U, N)
- [ ] J-3 **Uji toolchain pertama**: build llama.cpp pada commit d89651a7b2 dan jalankan satu GGUF kecil. Hasil ini menentukan kelayakan sisa rencana. (U, N)
- [ ] J-4 Muat Rex-Omni Q4_K_M + mmproj Q8_0 dan jalankan satu gambar. (U, N)
- [ ] J-5 Tulis skrip ukur satu set (`scripts/jetson/`): latensi, RAM puncak, throughput, `tegrastats` daya dan suhu. (K)
- [ ] J-6 Ukur 2-3 konfigurasi, termasuk batas OOM. (U, N)
- [ ] J-7 Uji paritas 50-100 gambar: GGUF sama di Kaggle (GPU) dan Nano (CPU). (K, N)
- [ ] J-8 Catat versi JetPack, commit llama.cpp, mode daya, status swap pada setiap pengukuran. (U, N)
- [ ] J-9 Masukkan hasil ke Bab 4 beserta batasnya (tanpa kamera nyata, tanpa ROS penuh, daya sebagai estimasi bila tanpa alat ukur). (K)

## Urutan kerja yang disarankan

1. Fase C: C-2 sampai C-5 dulu (murah, sekitar 15 menit CPU ditambah 15 menit GPU). Ini membuka keputusan deploy.
2. J-1 sampai J-3 bisa dimulai sekarang, paralel dengan C, karena tidak memakai kuota GPU.
3. C-6 sampai C-9 setelah gerbang merge lulus.
4. D-1 sampai D-4 dan J-4 sampai J-9 setelah konfigurasi final ditetapkan.
5. Perbarui naskah Bab 4 dan `.agent/STATUS.md` pada setiap selesai satu blok.
