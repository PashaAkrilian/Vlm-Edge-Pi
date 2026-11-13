# STATUS — Sudah Sampai Mana

> **Baca ini pertama.** Satu halaman, ringkas, selalu diperbarui. Detail ada di berkas
> yang dirujuk. Terakhir diperbarui: **2026-11-14 (kit lanjutan Jetson selesai & masuk naskah EN/ID; proposal metopen disinkronkan; lihat HANDOFF 2026-11-14). Sebelumnya 2026-11-07 (naskah kapita_selekta untuk VP-NAV direvisi; evaluasi Jetson 300 gambar SELESAI; tabel langkah berikutnya di bawah; lihat HANDOFF 2026-11-07). Sebelumnya 2026-10-28 12:33 WIB (deploy Jetson: llama.cpp + model tuned person + ROS 2 terpasang; evaluasi 300 gambar berjalan sejak 12:29, belum ada angka; kamera fisik & catu daya menunggu user; lihat HANDOFF 2026-10-28). Sebelumnya 2026-10-25 12:15 WIB (akun 2 TIDAK dipush lagi atas instruksi user; akun 3 person-only RUNNING; penulisan metopen dimulai). Sebelumnya 2026-10-25 11:01 WIB (dua jalur Fase C berjalan: COCO penuh di akun 2 [sesi 2, dari checkpoint-1994]; person-only di akun 3 [analisis tambahan/demo, dari nol]). Sebelumnya 2026-10-24. Sebelumnya 2026-10-22 (keputusan Fase C: hanya q4_k_m_tuned; tabel C1–C4 kosong di desain §12.3). Sebelumnya 2026-10-20 (FASE B TUNTAS 32/32 + Tabel B3 skor QC; rencana Fase C = Kaggle, bukan Jetson). Riwayat sesi sebelumnya, 2026-10-18 sesi 2 (OpenCode): run #2 COMPLETE hasil CAMPURAN — 9 skenario valid tapi n<500, B13–B15 `done` PALSU krn crash server q4_k_m, 4 OCR `FileNotFoundError` dataset dobel-dir, B17–B24 crash-load `clip_init`; akar & 6 fix terimplementasi (commit `3660d48`: margin time-budget proporsional, resolver gambar OCR, auto-restart server + `hw_diag` + tail log besar, guard `FATAL_SAMPLE_STREAK`, hygiene pkill `llama-server`, `--resume-incomplete` default ON) → **kernel v4 RUNNING sejak 04:23Z 18 Okt — B1–B13 lewat bersih, B4 OCR ✅ fix terbukti, B14 jalan ±09:45Z** — lihat HANDOFF 2026-10-18 Sesi 2)**..

## ⭐ Langkah berikutnya — diperbarui 2026-11-14

**Ringkas 2026-11-14:** semua eksperimen SELESAI (A-fix, B, C, Jetson 300 gambar, kit lanjutan Jetson). Naskah EN/ID sudah memuat hasil lanjutan (konten lengkap), TETAPI belum siap submit: tersisa #1 (jawaban user), #2 (email guest editor), #8 (sisa literatur), #9 (port `elsarticle` + highlights + graphical abstract + CRediT + deklarasi AI), #10 (deposit data/DOI), #11–#13. ORCID ketiga penulis terisi, placeholder Ucapan Terima Kasih/Pendanaan dihapus, humanizer EN+ID selesai, semua commit di-push ke `main` (11-14). Keputusan judul ("Parameter-Efficient") masih menunggu user; kini tuning terbukti tidak menambah akurasi di GPU maupun perangkat.

---
Tabel di bawah (versi 2026-11-07, baris #3–#6 diperbarui 11-14):

Naskah yang dikirim ke VP-NAV kini = `deliverable/kapita_selekta/artikel_smds/main.tex` (deteksi orang, VLM 4-bit di Jetson Nano B01), **bukan** rencana S4 multi-fase di bagian Publikasi bawah. A-fix, Fase B (32/32), Fase C, dan evaluasi Jetson 300 gambar SUDAH selesai; revisi 2026-11-07 (Penelitian Terkait, analisis pasca-hoc, koreksi klaim, kit Jetson) dicatat di `HANDOFF.md` (entri teratas). Sisa waktu per 11-07: 54 hari ke 12-31, target submit <= 12-20, gerbang 11-14 = hasil `untuned` sudah ada?

| # | Langkah | Siapa | Bergantung pada | Target | Hasil / efek ke naskah |
|---|---|---|---|---|---|
| 1 | Jawab 5 pertanyaan terbuka: naskah diajukan di tempat lain? ko-penulis setuju + ORCID/email? open access (USD 2.470) atau subscription? lokasi GGUF untuned di Jetson? izin tarik output Fase B (Kaggle) dan unduh `yolov8n.pt` | Anda | - | 11-08 | membuka #3, #7, #9, #10 |
| 2 | Kirim email kesesuaian ke guest editor (Prof. A. Greco, agreco@unisa.it); draf baru ditulis Claude (draf Lampiran A di `docs/riset/kelayakan-special-issue-vp-nav.md` usang) | Claude draf, Anda kirim | #1 | kirim <= 11-10; balasan 1-2 minggu | balasan menentukan IVC vs jurnal cadangan |
| 3 | ✅ SELESAI 8-13 Nov: kit disalin ke Jetson, preflight lulus; `yolo` DIBATALKAN atas permintaan user | Anda | — | selesai | — |
| 4 | ✅ SELESAI: `untuned` 110 gambar (F1 0,701 vs tuned 0,682; Δ −0,019 [−0,043; +0,006]) + `guard` | Anda | — | selesai | klaim "tidak ada manfaat tuning" kini didukung GPU + perangkat |
| 5 | ✅ SELESAI: `tuned` rerun (identik 110/110 dgn run 4096), `lowres` 448 (470 s vs 788 s, F1 n.s.), `repeat` (12/12 identik, CV latensi 29%) | Anda | — | selesai | latensi vs token, variansi, determinisme |
| 6 | ✅ SELESAI 2026-11-14: angka direproduksi dari data (output identik), naskah EN+ID direvisi (subbab Metode + Hasil baru, Tabel 9, abstrak 238 kata, Diskusi/Keterbatasan/Kesimpulan/Lampiran data); proposal metopen disinkronkan (868 s → median 712 s + hasil lanjutan) | Claude | — | selesai | — |
| 7 | ✅ SELESAI 2026-11-07: tarik output Fase B/C dari Kaggle, CI bootstrap + TOST kuantisasi, dan tuned vs untuned di GPU (tuned lebih rendah) — `skrip/analisis_fase_bc.py` | Claude | — | selesai | Tabel 2 ber-CI (margin 2,3 poin untuk Q4_K_M); subbab tuned vs untuned |
| 8 | SEBAGIAN 2026-11-07: 45 pustaka (OpenAlex + Crossref, BUKAN sistematis; TNSRE dibaca abstrak, survei IoT-J dicari kata). Sisa: pencarian Scopus/WoS via login institusi + baca penuh TNSRE | Claude + Anda (akses institusi) | login UNNES | 11-25 | Related Work final; klaim "tanpa prioritas" diverifikasi |
| 9 | Port ke `elsarticle`; highlights (3-5 butir <= 85 karakter); graphical abstract; CRediT; competing interests; deklarasi AI generatif; pernyataan pendanaan (bagian Ucapan Terima Kasih/Pendanaan placeholder DIHAPUS 11-14 atas permintaan user; Elsevier tetap meminta pernyataan pendanaan); email penulis (ORCID ketiga penulis SUDAH diisi 11-14) | Claude | #1 | 11-30 | naskah memenuhi panduan IVC |
| 10 | Deposit data Option C (Zenodo/Mendeley Data): JSON per gambar, `coco_meta_300.json`, skrip, checksum GGUF, lalu DOI | Anda (akun) + Claude (paket) | akun Zenodo | 12-05 | DOI masuk pernyataan data |
| 11 | Mock review (`academic-paper-reviewer`) + pass bahasa — SEBAGIAN 2026-11-14: humanizer 2 pass, lalu parafrase penuh EN+ID via `/academic-paper` (angka/sitasi diverifikasi identik) + Tabel 10 pemilihan konfigurasi; mock review belum | Claude | #6-#9 | 12-10 | daftar perbaikan terakhir |
| 12 | Tinjauan ko-penulis/pembimbing | Anda + ko-penulis | #11 | 12-15 | persetujuan semua penulis (wajib sebelum submit) |
| 13 | Cover letter; submit di submit.elsevier.com/IMAVIS, tipe artikel "VSI: VP-NAV" | Anda | #12 | <= 12-20 (batas 12-31) | selesai |
| - | Cadangan: bila #2 menjawab "di luar cakupan" atau #4 gagal (OOM / GGUF tak ada) | Claude + Anda | #2, #4 | keputusan 11-24 | jurnal Scopus edge-AI lain (Claude riset 3-5 kandidat) atau naskah tanpa baseline untuned |
| - | Sinkron proposal metopen: `latex/main.tex` menyebut "868 s/gambar" (rata-rata termasuk percobaan ulang); angka bersih satu-percobaan: median 712 s, rata-rata 792 s | Claude (setelah izin) | - | kapan saja | konsistensi proposal dan naskah |

Fakta yang mengubah klaim (terverifikasi dari data 2026-11-07; rincian di `HANDOFF.md`): tiga keluaran degenerat = putaran pengulangan (5/7/13 kotak unik); buang duplikat persis -> F1 0,476 -> 0,667 tanpa kehilangan TP;
generasi dibatasi konteks 2.048 token (bukan `max_tokens` 4096); "13 orang" = kelompok terbuka >=13 (COCO maks 14 anotasi/gambar; 28/300 gambar punya wilayah crowd); latensi maks 7.866 s = artefak percobaan ulang;
latensi bersih naik dgn kerumunan (median 659 s untuk 1 orang -> ~1.280 s untuk >=10 orang), mekanisme belum terisolasi; Q4_K_M = jangkar sejak desain 2026-09-26, bukan hasil optimasi; Rex-Omni memimpin 21/21 bobot x 6 varian A-fix.
TEMUAN BARU 2026-11-07 (GPU, pembanding persis B29-B32): artefak tuned LEBIH RENDAH daripada Q4_K_M untuned (deteksi -2,1 poin, p terkoreksi < 0,001; person -3,0 [-7,4; +0,4]); kuantisasi Q4_K_M: OCR -1,4 [-2,4; -0,4], margin ekuivalensi 2,3 poin. Keputusan menunggu user: judul (memuat "Parameter-Efficient") dan bingkai klaim.

## Lanjutan di Jetson Nano B01 (2026-11-13) — SEMUA FASE KIT SELESAI

Detail dan angka lengkap: `docs/riset/hasil-jetson-lanjutan/README.md`. Kit: `deliverable/kapita_selekta/skrip/` (branch `origin/afix/validitas-fase-a`).

| Fase | Status | Hasil (F1 mikro, 110 gambar kecuali disebut) | Median latensi |
|---|---|---|---|
| Untuned Q4_K_M | ✅ Selesai | 0,701 (P 0,736 · R 0,670) | 806 s |
| Tuned Q4_K_M, rerun | ✅ Selesai | 0,682 (P 0,719 · R 0,650); keluaran identik dengan run 4096 di 110/110 | 788 s |
| Tuned, lowres 448×448 | ✅ Selesai (1 excluded: `1761`) | 0,673 (109 gambar) | 470 s |
| Tuned, repeat (12 × 3) | ✅ Selesai | keluaran identik 12/12; variansi latensi median 29,2% | — |
| Guard (3 gambar degenerat) | ✅ Selesai | F1 0,005 | — |
| Yolo | ❌ Dihapus dari rencana atas permintaan user | — | — |

Temuan utama:
- **Tuning tidak menaikkan akurasi di perangkat.** Selisih F1 tuned − untuned −0,019, CI 95% [−0,043; +0,006]. Tidak signifikan.
- **Lowres 448×448** memangkas latensi median sekitar 37% dengan penurunan F1 yang tidak signifikan (selisih −0,013, CI 95% [−0,040; +0,014]).
- **Batas 600 token** memotong latensi keluaran degenerat, tetapi tidak memperbaiki deteksi pada gambar ramai.
- **Memori:** untuned + mmproj ≈ 2,95 GB, puncak RSS 2990 MB, di atas batas 2,8 GB. Tuned puncak RSS 2815 MB.
- **Timeout:** 4 gambar pada untuned pulih lewat auto-restart. 1 gambar lowres (`1761`) excluded setelah dua timeout.
- **Reboot Jetson** tiga kali selama run; rantai otomatis tidak aktif setelah reboot. Run diulang manual dengan `suite_lanjutan.sh`, dan setiap fase melewati gambar yang sudah punya hasil.

Analisis dan revisi naskah EN dan ID: ✅ SELESAI 2026-11-14 (lihat tabel langkah #6). Visualisasi ada di Jetson (`~/lanjutan/<run>/vis/`), tidak di-push karena berisi foto COCO.

## Deploy di Jetson Nano B01 (2026-10-28)

| Bagian | Status |
|---|---|
| llama.cpp `d89651a7b` (CPU) | ✅ dibangun, `llama-server` berjalan |
| Model tuned person Q4_K_M + mmproj Q8_0 | ✅ diunduh & magic OK; checksum sumber belum ada |
| ROS 2 Foxy | ✅ terpasang; `cv_bridge` gagal → konversi numpy |
| Node VLM ROS 2 (`/image_raw` → `/vlm/result`) | ✅ diuji dengan frame sintetis |
| Kamera IMX219 (CSI kedua, 8-0010) | ⚠️ terdeteksi driver; uji fisik belum; reboot berulang saat kamera mulai (dugaan catu daya) |
| Evaluasi 300 gambar COCO person | ✅ SELESAI (diperbarui 2026-11-07): F1 0,476 (semua) / 0,683 (tanpa 3 gambar degenerat); median 716 s; RSS puncak server 3.053 MB; memori tersedia min 680 MB; 50 °C; analisis pasca-hoc di HANDOFF 2026-11-07 |
| Run 1024 (18 gambar) | 📦 Disimpan sebagai catatan di `~/eval_jetson/`, tidak dilanjutkan |
| Kesiapan tanpa internet | ✅ 300 gambar, anotasi, model, server, parser semua lokal |
| Auto-restart server saat timeout | ✅ Ada di `eval_person_jetson.py` |
| Deteksi satu gambar (`detect_person.py`) | ✅ Diuji pada foto WhatsApp: 1 person |
| GUI web deteksi (`gui_detect.py`) | 🟡 Dikompilasi, belum diuji dengan model |
| Reboot tak terjelaskan | ⚠️ Terjadi 15:28 (1 Nov); server harus dinyalakan ulang |

Detail dan langkah berikutnya: `.agent/HANDOFF.md` entri 2026-10-28.

## Pertanyaan inti penelitian

Model VLM *grounding* mana, pada level kompresi mana, yang **masih muat dan layak
dijalankan** di NVIDIA Jetson Nano B01 (4 GB RAM *shared*) — diukur lewat akurasi ×
latensi × ukuran × RAM, dengan RAM sebagai **kendala keras** (bukan sekadar bobot).

## Progres eksekusi

| Fase | Skenario | Status | Hasil ringkas |
|---|---|---|---|
| **0 — Kalibrasi** | 1 | ✅ **Selesai** | F1 68,16% vs paper 72,0% (selisih 3,84 poin, diinvestigasi tuntas & diterima sbg pengecualian terdokumentasi) |
| **A — Seleksi model (tugas, COCO)** | 26 A-fix | ✅ **A-fix TUNTAS (F13–F26)** | **Pemenang Rex-Omni-3B — PASTI** (gabungan ½(QC tugas+QC domain) = 0,5944; Qwen 0,4517; IVL 0,3272). Angka final: Qwen det 0,5995ᶜ pt 0,5395ᵈ; IVL det 0,4674ᶜ pt 0,4596ᶜ; QC tugas Rex 0,6671 / Qwen 0,4979 / IVL 0,3293; QC domain 0,5218/0,4056/0,3251. A2d ulang: det χ²=732,9 W=0,611; pt χ²=295,7 W=0,246. F1–F12 (YOLO τ=0,001) sengaja TIDAK di-registry; F17 (N=173) ditulis manual dgn footnote d. Tersinkron: `hasil-komparasi-fase-a.md`, marker `desain-penelitian.md`, `Dokumen_Tabel_Bab4_Lengkap.tex`, `Tabel_Bab4_FaseA.tex` |
| **A — Lintas domain (Tabel A3)** | 16 | ✅ **16/16 N=300** | A40 (Qwen×VisDrone) **TUNTAS** (diverifikasi dari dataset Kaggle, 300 id unik): F1 **0,1111** → QC domain Qwen 0,4067 [0,392–0,418]. Keputusan gabungan ½(QC tugas+QC domain): Rex-Omni 0,5944 > Qwen 0,4525 > InternVL3 0,2962; **Rex-Omni menang di 21/21 titik sapuan λ**. Tabel A3 di desain, hasil-komparasi & proposal LaTeX sudah disinkronkan |
| **B — Kompresi** | 32 | ✅ **TUNTAS 32/32 (N penuh, 2026-10-20)** | Chosen quant **Q4_K_M** (Tabel B2: tak ada beda signifikan vs FP16 setelah BH-FDR; terdekat VP p-adj 0,0709). Hasil: res640 F1 +0,20..+1,53 pp (semua task; latensi naik, OCR justru turun 2.183→1.700 ms); mmproj Q8_0 netral (−0,39..+0,50 pp) → total 2,95 GB vs 3,44 GB. Tabel B1/B1b/B1c/B2 + PDF `riset_fase B_19 October.pdf` final. Detail: HANDOFF 2026-10-19/20. | Perbaikan konversi sudah terbukti di Kaggle CPU: FP16 6,80 GB, Q4_K_M 2.104,9 MB, mmproj f16 1.338,4 MB / q8_0 847,8 MB, vocab terverifikasi (kernel `fase-b-gguf-convert-cpu`; sisa tahap unggah, TIDAK bisa dibatalkan via API — ID sesi tak diekspos, CLI tak punya cancel). Hambatan yang ditemukan audit (tokenizer cepat crash, mmproj tak dibuat, token koordinat CONTROL) sudah diperbaiki di kode + adaptor GGUF `rex_omni_gguf.py`; belum ada eksekusi Fase B lain. **AUDIT 2026-10-16 + KODE SIAP (belum run, TANPA push Kaggle):** orkestrator baru `scripts/eval/run_fase_b_matrix.py` (32 skenario, resume/registry/`--only`/`--force-retry`, sync whole-dir anti-hapus, RAM Puncak per skenario → `fase_b_resource.jsonl`, mapping ejaan q4_k_m↔q4_km), `run_eval --resize` (B25–B28, ruang koordinat GT-asli vs input terjaga), galeri `scripts/analysis/visualisasi_fase_b.py` (6 level + kontrol berdampingan), wrapper `fase-b-gpu` ditulis ulang ke jalur resmi & `fase-b-cpu` jadi stub; harness lokal SEMUA PASS. Sisa keputusan sebelum run: N final (§7 500/200 vs judul "500/300"), arti "640×640" (square vs letterbox), pemetaan akun 2/3 (alverlfarfaraway sisa 0 sampai reset 17 Okt) | Gap lain tercatat di laporan audit sesi (stats.py parsing nama & H04/H05, pareto size/ram hardcode 0, kernel fase-b-convert masih smoke `q4_km`) — **EKSEKUSI 2026-10-17 (akun `nxtirfan`):** konversi level penuh **TUNTAS** (8 file terverifikasi di `nxtirfan/vlm-edge-gguf-rex`); run eval #1 4 jam tanpa log/hasil -> dihapus; 4 akar masalah diperbaiki (repo PRIVATE → vendor base64 di code_file + GITHUB_TOKEN askpass; `datasets create` rc=0 → hb `version`-dulu; `kernel_type: script`; timeout fail-fast per tahap); **kernel eval v7 (15:25 UTC) berjalan + sistem pantau `watch_eval.sh` (QUEUED >10 mnt auto-cancel+repush) — tinggal menunggu sinkron B1–B24 ke `nxtirfan/vlm-eval-results-faseb`** (lihat HANDOFF 2026-10-17) — **UPDATE 18 Okt: run v7 selesai tapi GAGAL GLOBAL (semua prediksi 400; 6 OCR path) → 5 fix (repeat_last_n=8192, build `-DGGML_CUDA=ON` sm_75 + fail-fast nvcc, path OCR multi-gaya+glob, hb `version`-dulu di heartbeat.py, `FORCE_RETRY_IDS`) → smoke lokal LULUS → rerun #2** (lihat HANDOFF 2026-10-18) — **UPDATE 18 Okt sesi 2: run #2 selesai hasil CAMPURAN (9 valid n<500; B13–B15 done-palsu; OCR dobel-dir; B17–B24 crash clip_init) → 6 fix `3660d48` → kernel v4 RUNNING: B1–B13 lewat bersih, B4 OCR ✅, B14 jalan ±09:45Z** (lihat HANDOFF 2026-10-18 Sesi 2) |
| **C — Tuning QLoRA** | 4 baru (q4_k_m_tuned × 4 tugas; sebelumnya 16) | 🟡 **KEPUTUSAN USER 2026-10-22: hanya `q4_k_m_tuned`** (untuned FP16/Q4_K_M dipakai ulang dari Fase B; ANOVA 2×2 diganti Wilcoxon+BH-FDR; H0₆ perlu adendum; merge LoRA 0,9492<0,98 harus lolos dulu; estimasi GPU ±3–5 j rencana K5 / ±75 j rencana penuh, K1/K2 belum diputuskan) — sebelumnya 🟡 **Uji asap LULUS** (T4, 2026-09-30) | Lanjut-latih terbukti (sesi terputus → pulih dari Kaggle → selesai), format keluaran benar. **Pelatihan penuh 1 epoch = 73,9 jam GPU (14.658 langkah × 18,14 s) — MENUNGGU KEPUTUSAN USER** |
| **D — Ketahanan** | 9 | ⬜ Belum jalan | 4 jenis degradasi × 2 level |
| | **98 total** | **49/98** (1 + 32 + 16) | ✅ Fase B tuntas |

## Temuan validitas Fase A (diperiksa ulang 2026-10-06 atas pertanyaan user "kok banyak 0,0000?"; angka tabel TIDAK diubah)

- Nol = perilaku model, BUKAN galat hitung: hanya 2 sel tepat nol (InternVL3×Brain 0/312 objek; YOLO×Brain 0 prediksi). Rex menjawab `None` 20/300, Qwen "There are none." 51/300 di Brain Tumor.
- **CACAT EVALUASI 1 — Qwen: label ketat.** `run_eval` memakai `raw["boxes"].get(cat)` (string persis); kotak berlabel lain dibuang diam-diam, tak tersimpan. Terukur COCO: 18/300 gambar kehilangan
  semua kotak (parse_failures=0). Skor Qwen (COCO/Pointing) = batas bawah. Pemenang kokoh: Qwen harus naik ≥ +0,225 di tiap sel non-OCR utk menyamai Rex.
- **CACAT EVALUASI 2 — InternVL3: keluaran rusak.** Kotak degenerate: COCO 39/300, Carparts 57/300, VisDrone 83/300 gambar; contoh `[[184, 156, 81 sắt, 1000]]`; VP/OCR tanpa kotak (255/282 dari 300).
  Praprosesing sudah dicek benar; penyebab BELUM diketahui (kandidat: bf16 di T4, satu ubin 448, dekode greedy [evaluasi resmi InternVL: 6 ubin + beam 5], frasa prompt) — diuji satu per satu di kernel `diag` A-fix (60 gambar dev, 7 konfigurasi); belum dijalankan.
- Rekaman JSONL TIDAK menyimpan keluaran mentah kecuali gambar tanpa kotak → cacat 1 tak bisa dire-skor offline; rencana: simpan `raw_output` utk SEMUA sampel + catat label tak cocok.
- Rencana perbaikan = **A-fix** (skenario F1–F27, blok di bawah; biaya terukur dari latensi tersimpan: Qwen ulang 7,2 j [+10,4 j VisDrone opsional], diagnosis InternVL3 ±1 j lalu ulang ±3,6 j × pengali, YOLO ambang-rendah 0,6 j, BDD100K ±5,4 j [ekstrapolasi]);
  tuned T1..T15 (±14 j) tetap analisis sekunder. Skor ketat tetap hasil pra-registrasi; skor ternormalisasi (tingkat `resmi` & `jamak`, `label_norm.py`) = pembanding; aturan dibekukan SEBELUM data uji A-fix dilihat. Protokol: `desain-penelitian.md` §14.1 (USULAN).

## Kuota Kaggle (API resmi, dibaca ulang **2026-10-20** via `KAGGLE_CONFIG_DIR=<folder-akun> python3 scripts/kaggle/kuota.py` dgn Python pipx `/home/pasha/.local/share/pipx/venvs/kaggle/bin/python` — python sistem tak punya modul `kaggle`; reset mingguan berikutnya **2026-10-24 00:00 UTC**)

- **Akun 1 (`dimaspashaakrilian`, `~/.kaggle`): GPU 18,03/30 j (sisa 11,97); TPU 20/20.**
  Tidak ada kernel proyek ini yang berjalan. Kuota dipakai bersama proyek lain user (kernel `rsna-knee-*` dan `csiro-*` ada di akun yang sama) → selalu baca API sebelum merencanakan. **DILARANG run baru** (aturan user; download OK).
- **Akun 2a (`nxtirfan`, `~/.kaggle-akun2`): GPU 26,04/30 j (sisa 3,96; dibaca 2026-10-20 16:55 WIB); TPU 20/20.** Akun eksekusi utama B1–B24 (tuntas). Tidak ada kernel berjalan.
- **Akun 2b (`alverlfarfaraway`, `~/.kaggle-acct2` = `~/.kaggle-akun3`): GPU 28,35/30 j (sisa 1,65; dibaca 2026-10-20 16:55 WIB); TPU 20/20.** B25–B32 selesai di akun ini (2 sesi kernel, tuntas 2026-10-20 09:10Z). Sisa 1,65 j → cek/ajukan dulu sebelum run GPU baru; reset 24 Okt 00:00Z.
- **Colab (`colab usage`/`colab sessions`, 2026-10-09): saldo 0,00 compute unit, laju 1,07/jam, 1 sesi aktif `[rsna]` (T4) milik proyek LAIN user — JANGAN disentuh/dihentikan.** Tak ada jatah jam gratis yang bisa dibaca
  (umumnya sesi ≤ ±12 j, jatah harian dinamis — BUKAN data akun). Hanya layak utk uji pendek, dan memakai Colab selagi sesi `[rsna]` aktif bisa mengganggu proyek itu → tanya user dulu. `colab run --gpu T4 x.py` / `colab stop` — WAJIB stop sesi yang kita buat.
- TPU: per bacaan 2026-10-16 semua akun 20/20 penuh. Slot TPU batch (maks 1) pernah dipegang kernel proyek lain milik user (`rsna-knee-kneenet-tpu-s1`) → push TPU kita bisa ditolak ("Maximum batch TPU session count of 1 reached"). JANGAN dibatalkan. (Riwayat: 2026-10-09 akun 1 TPU sisa 14,49 j — sudah ter-reset.)
- Batas sesi: maks 2 GPU batch & 1 TPU batch bersamaan.

## Perbaikan validitas Fase A ("A-fix") & akun Kaggle ke-2 — status 2026-10-13 (eksekusi & dokumen TUNTAS)

- **A-fix SELESAI 2026-10-09**: 14 skenario F13–F26 tuntas di akun 2 (F1–F12 YOLO τ=0,001 dibatalkan; F27 opsional tidak dijalankan). Data mentah dipulihkan 2026-10-13 dari Kaggle (`/tmp/afix-redl/`); registry merged permanen: `scripts/eval/results/fase_a_afix/` (A1–A40 + overlay F13–F26; F17 & F1–F12 tidak di registry — muat `yolo_cv` & filter N_FULL).
- **Regenerasi mesin** (`fase_a_komparasi.py --results-dir scripts/eval/results/fase_a_afix`) memproduksi seluruh tabel final; reproduksi V5 terverifikasi. Patch manual: sel Qwen×pointing A1 = F17 (N=173, 0,5395 [0,481–0,595]ᵈ), A2a latency & determinisme A21 dipertahankan angka resmi run fase_a asli (overlay F menimpa latency/A21 di merged dir — jangan ditulis ulang dari regenerate).
- **Tersinkron**: `docs/riset/hasil-komparasi-fase-a.md`, marker `desain-penelitian.md` (TABEL-A1, A1-RINCI, A2A-DST), `deliverable/metopen/docs/tabel-bab4/{Dokumen_Tabel_Bab4_Lengkap,Tabel_Bab4_FaseA}.tex` (A1 CI, A1-rinci det, A2b, A2d angka baru, A3 CV/Stab/CI); compile 0 error.
- **Reorg direktori (sesi sama)**: `docs/proposal/` & `docs/tabel-bab4/`; `article/` 7 folder + README (64 PDF); referensi path di-update di README/STATUS/HANDOFF/MEMORY.
- Fase B tetap DIJEDA; PAT GitHub belum dirotasi; kuota tidak dibaca ulang (reset berikutnya 2026-10-17 00:00 UTC).

- **Belum ada eksekusi GPU sejak permintaan user (2026-10-08 "running apa yang kurang di fase A")**: kuota akun 1 = 0 sampai 10-10 07:00 WIB; belum ada commit/push (HEAD `9bd78e5`; 24 berkas diubah + 11 tak terlacak: kode A-fix, dokumen, proposal, PDF). Fase B tetap DIJEDA.
- **Akun 2:** seluruh konfigurasinya DIHAPUS atas permintaan user ("saya mau konfigurasi ulang"): `~/.kaggle-akun2`, `kaggle.json` di akar proyek, dataset kredensial + 2 kernel buatan kita di akun 2 (diverifikasi lewat API), metadata statis di repo. 5 kernel lama user di akun 2 tidak disentuh.
  Aturan "GPU berat → akun 2 dulu" tetap berlaku setelah dikonfigurasi ulang; cara: `scripts/kaggle/README.md`. Temuan sebelum dihapus: akun 2 lama tak mendapat GPU/internet di kernel (pola belum verifikasi telepon); nomor untuk akun kedua kemungkinan harus BEDA dari akun 1 (laporan forum: nomor ganda → akun diblokir; jangan pakai nomor akun 1).
- **Kebocoran token GitHub** (traceback kernel → log & transkrip 2026-10-08): salinan di akun 2 sudah terhapus; token yang sama MASIH di dataset kredensial akun 1 → user disarankan merotasi PAT (belum). Pencegahan sudah dikode. Detail: HANDOFF 2026-10-08 malam.
- **Perangkat A-fix siap (3 rangkaian uji lokal lulus; belum di-commit):** matriks F1–F27 (≈16,8 j GPU, +10,4 j F27 opsional; ≈10 j dinding bila 2 GPU/sesi — belum terbukti), kernel `diag` (±1 j) & `main`, peluncur `scripts/kaggle/fase-a-fix/launch.py`,
  seleksi BDD100K beku (6 strata × 50 uji + 10/strata validasi; gambar dari `awsaf49/bdd100k-dataset`, cermin `solesensei` tak memuat gambar train), analisis `scripts/analysis/afix_analysis.py`; protokol `desain-penelitian.md` §14.1 (USULAN).
- **Urutan saat GPU tersedia:** (1) `launch.py quota` → (2) izin commit+push ke cabang baru (kernel meng-clone GitHub) → (3) `launch.py diag` → (4) pilih konfigurasi InternVL3 dgn aturan §14.1 butir 3, isi `AFIX_INTERNVL_KWARGS`/`AFIX_INTERNVL_COST_MULT`, commit →
  (5) `launch.py main` → (6) `afix_analysis.py` (sensitivity/labels/yolo-tau/bdd/taxonomy) → (7) sinkron desain, hasil-komparasi, proposal LaTeX (aturan sinkron).
- **Menunggu keputusan user:** (a) setujui protokol §14.1; (b) izin commit/push (cabang baru; `article/7-vp-nav-ivc/` ±104 MB tanya dulu); (c) rotasi PAT GitHub; (d) GPU lewat akun 1 (setelah reset) atau akun 2 (konfigurasi ulang + verifikasi telepon nomor BEDA); (e) F27 (Qwen×VisDrone +10,4 j) ikut atau tidak.
- **Belum dikerjakan sama sekali:** konversi Q3_K_M/Q2_K, skrip & uji Nano, Fase B, Fase D diperluas, pencarian literatur sistematis, naskah Inggris.

## Fase A — status penutupan (permintaan user 2026-10-06: "selesaikan/finalkan Fase A dulu")

- Fase A zero-shot **FINAL**: 40/40 skenario, semua tabel (A1, A1-rinci, A2a–d, A3 + baseline trivial, keputusan gabungan, sensitivitas, RQ3) di
  `docs/riset/hasil-komparasi-fase-a.md`; pemenang Rex-Omni-3B (QC tugas 0,6671; QC domain 0,5218; gabungan 0,5944; menang 21/21 titik λ).
- Sisa yang dianggap bagian Fase A: **perbandingan tuned T1..T15 (≈14 j GPU; Rex 3,4 + Qwen 10,0 + YOLO 0,2)** — adapter siap (Rex, Qwen, YOLO), kernel & analisis siap; terblokir kuota GPU
  sampai 2026-10-10. Opsi: tunggu reset (±6 j waktu dinding dgn 2 slot) | TPU (slot dipegang proyek lain; belum terbukti) | tutup Fase A tanpa tuned.

## Publikasi — special issue VP-NAV, *Image and Vision Computing* (dinilai 2026-10-06)

> **PEMBARUAN 2026-11-07:** verdict 10-06 di bawah ("bukti inti belum ada: Fase B 0/32, D 0/9, Jetson 0") dan jadwal GPU 10-10 USANG. Halaman CFP dibaca ulang via Chrome 11-07: jendela 2026-09-01..2026-12-31, tipe "VSI: VP-NAV", aturan tak berubah. Naskah kandidat = `deliverable/kapita_selekta/artikel_smds/main.tex`; kecocokan topik (tanpa tugas navigasi, kamera tunggal, latensi menit) tetap risiko utama. Langkah berikutnya: tabel di bagian "Langkah berikutnya" paling atas.

- Jendela kirim **2026-09-01 → 2026-12-31** (terverifikasi dari halaman resmi), jenis artikel "VSI: VP-NAV", naskah 4.500–7.500 kata, APC OA USD 2.470 / subscription tanpa APC.
  **Sisa waktu per 2026-10-09: 83 hari ke 12-31; 36 hari ke gerbang 11-14; 72 hari ke target submit 12-20.**
- Verdict: **topik cocok sebagian-kuat; bukti inti belum ada** (Fase B 0/32, D 0/9, Jetson 0); celah terbesar kaitan navigasi. Gerbang usulan **2026-11-14**; submit sebelum 2026-12-20.
  Laporan: `docs/riset/kelayakan-special-issue-vp-nav.md`; bacaan: `article/7-vp-nav-ivc/` (16 PDF). Menunggu keputusan user (go/no-go, pertanyaan ke guest editor, domain navigasi, lanjut Fase B).
- Uji build llama.cpp + muat GGUF kecil di Jetson Nano B01 **belum dilakukan** (tidak butuh kuota GPU) — risiko toolchain terbesar untuk klaim on-device.
- **Proposal metopen LaTeX direvisi 2026-10-06** (`deliverable/metopen/latex/main.tex`, 46 hal., 0 error, 0 overfull; +8 entri bib; hanya jalur LaTeX — `docs/proposal.*` & salinan bernama NIM sengaja tidak disentuh):
  kemajuan disinkronkan, kerangka navigasi + kelompok literatur ke-4, RQ4/RQ7 diperluas, Batasan (validasi fisik terbatas Nano; Fase C → lanjutan), BDD100K sbg analisis tambahan, jadwal Okt–Des (gerbang 14 Nov).
  Semua pekerjaan baru ditulis sbg **rencana**; adendum pra-registrasi formal: `desain-penelitian.md` §14 (USULAN, menunggu persetujuan user; N/ID skenario/hipotesis belum ditetapkan).
- **TEMUAN (terukur): Q4_K_M 2.104,9 MB + mmproj Q8_0 847,8 MB = 2,95 GB > R 2,8 GB** → himpunan level yang lolos gerbang RAM bisa kosong; usul tambah Q3_K_M & Q2_K ke Fase B (laporan §8 #14).
- **Estimasi peluang (laporan §9, subjektif):** minimal ±10–15%; rencana §8 tuntas ±30–40%; terbaik ±40–50%. IVC: 16 hari ke keputusan pertama / 88 hari setelah review / 167 hari ke penerimaan; Scopus + SCIE terverifikasi.
- **Usulan optimasi (laporan §8, 2026-10-06; menunggu keputusan user):** P0 perbaiki validitas Fase A + uji Nano + Fase B uji asap; P1 domain BDD100K per strata cuaca/waktu, perluas Fase D
  (kabut+oklusi), ablasi presisi kepala embedding/output + mmproj, metrik navigasi, bukti on-device multi-metrik; P3 tunda Fase C 2×2. Total GPU ekstrapolasi ≈30 j (kuota bukan jalur kritis).

### Rencana peningkatan PER FASE agar lolos submission (dicatat 2026-10-08; bagian Fase A = A-fix, eksekusinya diminta user 2026-10-08 — lihat blok A-fix; bagian lain menunggu aba-aba user; reset GPU akun 1: 10-10 07:00 WIB)

Detail: `docs/riset/kelayakan-special-issue-vp-nav.md` §8–§10. GPU = ekstrapolasi (belum terukur) → uji asap dulu.
- **A:** perbaiki validitas (simpan `raw_output` semua sampel, log label tak cocok, normalisasi generik → skor ketat+ternormalisasi; diagnosis InternVL3 lalu rerun; ±8 j) · tambah BDD100K per strata cuaca×waktu (±1–3 j) ·
  ambang YOLO hasil validasi silang di semua domain · Brain/HAM/Carparts jadi uji *out-of-distribution* (QC lima-domain TIDAK diubah).
- **B (inti):** uji paritas GGUF↔HF · **tambah Q3_K_M & Q2_K** (Q4_K_M 2.104,9 MB + mmproj Q8_0 847,8 MB = 2,95 GB > R 2,8 GB) · B1–B32 + histogram tipe tensor tiap GGUF (±10–12 j) ·
  ablasi mmproj & presisi kepala embedding/output · metode eksploratif (imatrix task-aware + presisi campuran, klaim iso-memori) · cek-silang Qwen · kurva Pareto F1 vs RAM.
- **C:** tidak perlu utk makalah → *future work* (merge 0,9492 < 0,98). Tuned T1–T15 (±14 j) = analisis sekunder saat GPU senggang.
- **D:** tambah kabut + oklusi; jalankan di BDD/VisDrone; FP16 & konfigurasi terpilih paralel (±3–7 j); low-light lebih realistis; strata malam/hujan BDD = bukti kondisi nyata.
- **Validasi Nano (0 GPU):** build llama.cpp CPU-only di JetPack 4.6.x; 2–3 konfigurasi (+batas OOM); latensi/RAM puncak/throughput/daya/suhu; paritas 50–100 gambar; JANGAN klaim "real-time".
- **Penulisan:** naskah Inggris 4.500–7.500 kata, highlights, graphical abstract, CRediT, deklarasi AI, data Option C (Zenodo), pencarian literatur sistematis, cover letter ke topik CFP, mock review, email kesesuaian ke guest editor (user yang kirim).
- **Urutan:** reset → perbaikan Fase A + uji asap Fase B → (paralel, 0 GPU: uji build Nano, konversi Q3/Q2 di kernel CPU) → gerbang 14 Nov → submit ≤ 20 Des. Peluang subjektif bila semua wajib+tinggi tuntas ±30–40%.
- **Status eksekusi (2026-10-09):** BELUM ada yang dijalankan (GPU habis; perangkat A-fix siap); Fase B tetap DIJEDA sampai user memulai. Penjelasan nol Brain Tumor (InternVL3 0/312 objek, kemungkinan karena koordinat rusak/satu ubin 448 — belum didiagnosis; YOLO tanpa prediksi, skor maks 0,002 < τ 0,05):
  perilaku model, bukan galat hitung.

## ⏸ Menunggu keputusan user (laporan 2026-09-30)

- **K1 Data latih Fase C**: deteksi saja (skrip sekarang) vs **campuran deteksi+pointing**
  (desain §12.3 "data grounding campuran" & resep resmi Rex-Omni) — rekomendasi: campuran.
- **K2 Urutan & skala**: pelatihan penuh 73,9 jam (±2,5 minggu kuota) menunda Fase B
  (kontribusi inti). Rekomendasi: Fase B dulu; opsi 2×T4 (belum diukur).
- **K3 A40** — **SELESAI** *(sesi 2026-10-05)*: 300/300, F1 0,1111, latensi median 149 s/gbr (maks 198 s), 353 kotak degenerate
  dihitung sbg galat parse. Tidak membalik pemenang (hanya melengkapi baris Qwen di Tabel A3).
- **K4 `run_all_crossdomain.py`** (jalur paralel N=200/ALL dari sesi lain): jangan
  dijalankan; arsip/hapus menunggu user.
- **K5 Tuning seimbang semua model** (permintaan user 2026-10-01): latih tiap model (Rex-Omni, Qwen2.5-VL, InternVL3 +
  YOLO-World pembanding) dengan data & anggaran SAMA agar perbandingan tuned-vs-tuned seimbang. Terukur/proyeksi: ±4,15 jam
  GPU per model 3B (800 gbr × 5 domain; dari 18,14 s/langkah), evaluasi ulang Detection 5 domain ±29 jam (Qwen×VisDrone
  ±16 jam). ⚠️ Split Carparts BOCOR (98% stem val ada di train) → pool latih aman 1.182; Brain Tumor pool 801 (populasi
  eval = train+val); HAM10000 pool 7.170 lesi. Pemenang pra-registrasi tetap Rex-Omni; hasil tuned = analisis kedua.
  Menyatukan/menggantikan K1–K2. Rincian: memori `rencana-tuning-seimbang-semua-model`.
  **[DIPUTUSKAN user 2026-10-01 — K5 gelombang 1]**: model = Rex-Omni + Qwen2.5-VL + YOLO-World (InternVL3 menyusul); data = campuran
  5 domain, 800 gbr/domain, 1 adapter/model, 300 sampel eval + kembaran dikecualikan; eval = Detection 5 domain, VisDrone 100 gbr
  (subset 300 id yang sama). Urutan: bangun + uji lokal → uji asap GPU kecil → LAPORAN biaya terukur → eksekusi penuh dgn persetujuan.
  **[STATUS K5 2026-10-02]** UJI ASAP SELESAI & LULUS (git a301e14+). Dataset latih v2 (3.576 gbr, VisDrone ≤70 kotak, bebas
  kebocoran) di Kaggle `vlm-edge-tune-data`. Terukur di T4: Rex 30,95 s/langkah, puncak 9,5 GiB, loss 1,93; Qwen 35,8 s/langkah,
  puncak 13,44 GiB, loss 0,41; keduanya format keluaran benar di 5 domain lewat adaptor evaluasi asli (PeftModel); YOLO ±8 s/epoch.
  Latih penuh (447 langkah): Rex 3,8 j, Qwen 4,5 j, YOLO ±0,7 j ≈ 9 j. Evaluasi tuned (T1..T15): model tuned 1,5–2,4× LEBIH LAMBAT
  dari bawaan pada sampel sama (LoRA tanpa merge): Rex ≈4,9 j, Qwen ≈9 j + VisDrone-100 ≈6 j, YOLO ≈0,25 j; pasangan zero-shot
  Qwen×VisDrone kini dari A40 (tuntas). Total (revisi 2026-10-05, tanpa T16): ≈21 j GPU (≈10–13 j bila merge LoRA ekuivalen).
  Smoke evaluasi `fase-t-tuned-eval-gpu` v1: 7/7 skenario selesai, registri & sinkron Kaggle OK.
  TEMUAN: (1) unggahan adapter akhir TIDAK sampai (`kaggle datasets create` rc 0 walau gagal) → diperbaiki + diverifikasi ukuran;
  (2) Qwen mepet memori T4 → VisDrone ≤70 kotak; (3) cadangan checkpoint-terakhir di kernel evaluasi.
  **DIPUTUSKAN user 2026-10-02**: latih penuh Rex → Qwen → YOLO; Qwen×VisDrone PENUH 100 gbr (skenario C, ≈35 j total, > kuota 1
  minggu → jika kuota GPU habis boleh pindah TPU, tapi QLoRA tak bisa di TPU); uji ekuivalensi merge LoRA (±15 mnt GPU) YA.
  **SELESAI 2026-10-02 (malam)**: latih penuh Rex & Qwen: 447/447 langkah, sekali jalan (tanpa resume/OOM). Rex 28,1 s/langkah (3,5 j),
  puncak 9,53 GiB, train_loss 1,50; Qwen 31,9 s/langkah (4,0 j), puncak 13,43 GiB, train_loss 0,375. Adapter akhir TERVERIFIKASI di Kaggle
  `vlm-edge-tune-ckpt-{rex,qwen}` (qlora_state.pack ±306/317 MB, berisi adapter di akar + checkpoint-447).
  **Kuota GPU mingguan Kaggle (30 j) sempat HABIS 2026-10-02** (push YOLO & merge-check ditolak); kuota pekan baru terbuka sejak ±10-04 (A40 berjalan ±9,6 j). Sisa kuota pekan ini TIDAK diketahui pasti — cek di UI Kaggle.
  **K5 kecil SELESAI 2026-10-06**: YOLO-World latih penuh 30 epoch (0,43 j; val-internal mAP50 0,525; cek adaptor 5/5 domain; bobot di `vlm-edge-tune-ckpt-yolo`). Uji merge Rex: **TIDAK ekuivalen** (kesepakatan F1 0,949 < 0,98; ΔF1 vs GT +0,006 lolos; teks identik 19%; speedup 1,21×) → evaluasi tuned TANPA merge; uji merge Qwen DILEWATI (tak bisa mengubah keputusan: protokol harus sama utk semua model). Perlambatan LoRA terkontrol = 1,21× (T4, kernel sama); angka lama 1,5–2,4× membandingkan kernel berbeda → DIBATALKAN. Biaya evaluasi tuned T1..T15 revisi ≈14 j GPU (Rex 3,4 + Qwen 10,0 + YOLO 0,2). Kuota pekan ini terpakai: A40 ±9,6 j + K5 kecil ±1,5 j.
  TPU (arahan user): uji asap kecil → torch_xla AKTIF & guard accelerator bekerja, tetapi kernel gagal krn perintah `kaggle` tak ada di image TPU (SUDAH diperbaiki: install `kaggle`); antre ±3 j; latensi TPU BELUM terukur. QLoRA/YOLO-latih tak bisa di TPU.
- **Eksekusi GPU K5 hanya smoke kecil yang sudah disetujui; eksekusi PENUH menunggu laporan & persetujuan user.**

## Yang HARUS dikerjakan berikutnya (setelah keputusan)

1. Fase B — kontribusi inti (RQ4). Perbaiki dulu `scripts/gguf/convert.py` (mmproj FP16) sebelum B29–B32.
2. Fase C penuh sesuai K1/K2 (kernel `scripts/kaggle/fase-c-train/`, mode "full").
3. ~~A40~~ SELESAI. K5: T16 (zero-shot Qwen×VisDrone, ±5,4 j GPU) TIDAK diperlukan lagi — analisis memakai A40 lewat irisan id (T16 opt-in `--only T16`).
4. K5: baca `smoke_report.json` kernel `tuning-seimbang-train` → push kernel `fase-t` mode smoke → laporan biaya → (setuju) latih
   full per model (`CONFIG["mode"]="full"`, `CONFIG["model"]`) → evaluasi T1..T15 → `scripts/analysis/fase_t_komparasi.py`.

## Keputusan penting yang sedang berlaku

- **Metode komparasi = dua bagian (Abdelkader 2026, Sci Rep)**: skor QC = 0,6·Ā +
  0,4·1/(1+CV) lintas tugas & domain + gerbang kelayakan (cakupan ≥ 3/4, jalur GGUF).
  U(x) min-max DITINGGALKAN (rank reversal terbukti). Lihat desain-penelitian.md §9 poin 5.
- **Model di tabel komparasi**: Rex-Omni-3B, Qwen2.5-VL-3B, InternVL3-2B, YOLO-World S,
  LocateAnything-3B (gugur, tanpa GGUF). InternVL2-2B diuji, diwakili InternVL3-2B.
- **Fase A deterministik** di lingkungan yang sama (30/30 identik). Platform lain WAJIB
  pin: torch 2.7.1+cu126, transformers 4.51.3, accelerate 1.10.1, ultralytics 8.4.163.
- **Target hardware: Jetson Nano B01** (sejak 2026-08-24, perangkat sudah dibeli).
  Rencana Raspberry Pi 5 sudah dibatalkan — dokumen era Pi ada di `docs/arsip-era-pi/`.
- **RAM = kendala keras** $R_{\text{perangkat}} \approx 2{,}8$ GB, bukan suku berbobot.
- **`mmproj` jadi variabel yang diuji** (FP16 vs Q8_0), bukan lagi dikunci FP16.
- **Deployment fisik**: masih di luar cakupan metopen; direncanakan masuk skripsi.
- **Ukuran sampel N=300 (Fase A) berujuk** *(2026-09-30)*: analisis daya a priori Wilcoxon
  (Cohen 1988; Faul 2007; Hodges & Lehmann 1956; Noether 1987) → efek terkecil terdeteksi
  d_z 0,166; preseden Abdelkader 2026 = 200/domain. OCR = seluruh populasi (300). Desain §7.
- **QLoRA Fase C**: prosesor WAJIB `use_fast=False` (tokenizer fast menggeser ID 1000);
  vision tower beku dijalankan fp32 + Conv3d→linear (cuDNN T4). Checkpoint Kaggle dibungkus
  arsip `qlora_state.pack` (Kaggle meratakan folder). Lihat commit 1feac08, 394e0f1.
- **Format proposal meniru PDF2 Sabrina** *(2026-10-05)*: `main.pdf` 38 hal, 0 error/0 overfull/
  0 konten overflow (scan piksel). Tanpa halaman PERSETUJUAN PEMBIMBING & Alternatif Judul; daftar
  isi/gambar/tabel saling masuk ToC; pustaka gaya Harvard (nama family-first, "dan", tanpa kutip,
  artikel `vol(hal):awal`, prosiding "pages x–y") + DOI/URL tetap. Detail: `.agent/HANDOFF.md`
  entri 2026-10-05; rujukan gaya `reference/4111421048 Proposal Skrips - Sabrina Aziz Auliai.pdf`.

## ⚠️ Risiko terbesar yang sudah diketahui

**Pemenang Fase A kemungkinan tidak muat di perangkat.** Rex-Omni berbasis
Qwen2.5-VL-3B = 1,93 GB (Q4_K_M) + 1,34 GB (mmproj FP16) = **3,27 GB → melanggar
kendala**. Baru lolos bila mmproj ikut Q8_0 (2,77 GB, nyaris tanpa sisa). Ini **sudah
dirumuskan sebagai hasil penelitian yang sah**, bukan kegagalan — lihat
`docs/riset/kandidat-model-jetson.md`.

## Peta berkas (mau cari apa di mana)

| Butuh... | Buka |
|---|---|
| Desain penelitian lengkap (RQ, hipotesis, fase, tabel) | `docs/riset/desain-penelitian.md` |
| Definisi metrik & format data | `docs/riset/skema-evaluasi.md` |
| Ukuran GGUF & model mana yang muat di B01 | `docs/riset/kandidat-model-jetson.md` |
| Panduan operasional perangkat | `docs/panduan/jetson-nano.md` |
| Proposal metopen (LaTeX, siap kumpul) | `deliverable/metopen/latex/main.pdf` (38 hal, gaya PDF2) |
| Kumpulan tabel Bab 4 (per fase, +rujukan artikel/fase) | `deliverable/metopen/docs/tabel-bab4/Dokumen_Tabel_Bab4_Lengkap.pdf` (12 hal; B1/B1b/B1c kini punya kolom R/P/F1 absolut, 2026-10-16) |
| Riwayat keputusan & kronologi debugging | `.agent/HANDOFF.md` |
| Fakta tetap & aturan proyek | `.agent/MEMORY.md` |
| Checklist fase | `.agent/PROGRESS.md` |
| Artikel referensi (dikategorikan) | `article/README.md` |

## 2026-10-12 04:30 UTC — Sesi A-fix Kaggle akun 3 SELESAI + analisis offline

### Sesi Kaggle (alverlfarfaraway/vlm-edge-pi-afix-gpu)
- Status: COMPLETE, 10.91 jam, 2× Tesla T4
- 9 skenario tuntas: F16 Qwen Carparts (N=300), F17 Qwen Pointing (N=173, flush), + 7 YOLO/Qwen dari resume akun 2
- Total merged: **26 skenario A-fix** (F1–F26) dari 3 akun

### Hasil Analisis (afix_analysis.py)
1. **Sensitivitas (V0–V5)**: Rex-Omni tetap pemenang di SEMUA varian (21/21 λ). QC gabungan: Rex 0,5944 > Qwen 0,4517 > IVL 0,3272.
2. **Labels Qwen**: skor ketat = resmi = jamak (Δ=0.0000 semua skenario). **Perbaikan label matching TIDAK mengubah skor Qwen.**
3. **YOLO τ per-domain**: COCO τ*=0,2 F1=0,6333; HAM τ*=0,001 F1=0,4313; VisDrone τ*=0,02; BDD τ*=0,1; Carparts τ*=0,001; Brain τ*=0,3 F1=0.
4. **BDD100K**: Rex-Omni unggul di SEMUA 6 strata (F1 gabungan 0,6243). Qwen 0,3578; YOLO 0,1688; IVL 0,0321.
5. **Taxonomy**: YOLO dominan halusinasi; Qwen COCO 48 gagal_parse; IVL VisDrone 21.583 terlewat (artefak resize).

### Data
- Merged: /tmp/afix-merged/ (26 F*.jsonl + registry)
- Orig Fase A: /tmp/fase-a-orig/ (A1–A40)
- Akun 2: /tmp/afix-ak2-g0/, /tmp/afix-ak2-g1/

## 2026-10-18 (sesi 2) — Fase B: hasil run #2 + paket 6 fix + run #3 berjalan

**Hasil run #2 (kernel v3, COMPLETE 00:07Z, ±2,8 j) — 12 done / 12 bermasalah:**
- **Valid 9 (n<500 krn bug margin)**: B1 fp16/det F1 0,731 n=138 · B2 pt 0,787 n=175 · B3 vp 0,425 n=86 · B5 q8_0/det 0,723 n=150 · B6 pt 0,803 n=160 · B7 vp 0,416 n=89 · B9 q5_km/det 0,737 n=138 · B10 pt 0,790 n=150 · B11 vp 0,430 n=86 (latensi ±2 s, GPU aktif ✓).
- **GARBAGE-done 3**: B13–B15 (q4_k_m) — server SIGABRT di decode pertama → 200 record `load_error` → F1=0 tapi tetap "done".
- **OCR gagal 4**: B4/B8/B12/B16 — dataset dikemas dobel-dir (`totaltext/totaltext/`), anotasi merujuk `totaltext/`.
- **Crash-load 8**: B17–B24 — server mati di `clip_init` saat load (8×, 20–24 s).

**6 fix (commit `3660d48` + push + vendor → kernel v4):** margin time-budget proporsional (`min(15, max(2, budget*6))` mnt), `_resolve_image` index fallback OCR, auto-restart server + retry-once load + `hw_diag()` + tail 80/8000 + log append, guard `EVAL_MAX_CONSEC_FAIL=30` → `FATAL_SAMPLE_STREAK` (tidak mark_done + hapus file), `_gpu_hygiene()` pkill+snapshot di matrix, `RESUME_INCOMPLETE` default ON.

**Run #3 (kernel v4, auto-run 04:23Z):** setup ±30 mnt → B1 04:56 → … → B12 tuntas, **B4 OCR 27 mnt TANPA error (fix terbukti)**, **B13 (q4_k_m force-retry) tidak menghentikan siklus**, B14 jalan sejak 09:29:44Z (cek 09:50Z: masih jalan ~20 mnt, ETA ±09:55). 0 hb GAGAL. Mesin lokal sempat reboot ±09:28Z (watcher relaunch 09:30Z, pid 5672 tunggal; run Kaggle aman). Titik uji berikutnya: B15 (vp q4_km, ±60 mnt), B16 (OCR), lalu **B17–B24 (crash load) ±11:40Z+**. Budget habis ±15:30Z → sisa di run #4; lalu chosen-quant → B25–B32 di akun3.

## 2026-10-19/20 — FASE B TUNTAS 32/32 (tabel B1/B1b/B1c/B2 final)

- Chosen quant **Q4_K_M** (B2: tanpa beda signifikan vs FP16 setelah BH-FDR; terdekat VP p-adj 0,0709).
- B1–B24 akun2 selesai penuh (run #3/#4 + top-up #5 B3 469→500; F1 B3 final 0,3676).
- B25–B32 (akun3): sesi 1 (19 Okt) terpotong budget 0,2 j/skenario (fair-share menghitung 32 skenario non-done; `--only` diabaikan) → B28 penuh, 7 partial; fix registry gabungan (B1–B24 `done` di dataset hasil) + wrapper `GGUF_FILES` (whole-archive dataset 404, per-file OK) → sesi 2 (20 Okt) top-up SEMUA N penuh.
- Hasil: res640 F1 +0,20..+1,53 pp (semua task; latensi naik kecuali OCR); mmproj Q8_0 netral (−0,39..+0,50 pp), total 2,95 GB vs FP16 3,44 GB. PDF `riset_fase B_19 October.pdf` 3 hlm terisi lengkap.
- **Tabel B3** (2026-10-20): Skor Kapabilitas QC lintas 4 tugas + peringkat level — Q8_0 (100,46) > Q5_K_M (100,18) > Q4_0 (98,88) > Q4_K_M (98,72) > Q4_K_S (97,62); FP16 = 100 (7,65 GB, di luar R 2,8 GB); PDF 4 hlm.

## 2026-10-20 sesi 2 — Tabel B3 (Skor Kapabilitas QC) + rencana lokasi Fase C

- **Tabel B3 ditambahkan** ke `riset_fase B_19 October.tex` (permintaan user): skor QC = rata-rata retensi F1/task vs FP16; peringkat **Q8_0 100,46 > Q5_K_M 100,18 > Q4_0 98,88 > Q4_K_M 98,72 > Q4_K_S 97,62** (FP16 = 100; semua Δ ≤2,4%; selisih kelas ≤2,1 GB tidak signifikan). PDF 4 hlm. Commit `98b9ea1` (+ all md + riset B tex/pdf) sudah di-push.
- **Keputusan lokasi Fase C (jawaban pertanyaan user)**: training QLoRA + evaluasi 2×2 tetap di **Kaggle T4/P100 16 GB**, BUKAN Jetson — Jetson 4 GB shared, Maxwell cc 5.3, bitsandbytes NF4 x86/CUDA-only, dan agar satu lingkungan dgn Fase A/B (pin torch 2.7.1 dll). Jetson hanya utk validasi bundle deploy (Fase D).
- **Konteks Fase C yang mengikat**: uji asap QLoRA sudah **LULUS** (2026-09-30, T4); pelatihan penuh 1 epoch diproyeksi **73,9 j GPU** (14.658 langkah × 18,14 s ≈ ±2,5 pekan kuota) → **K1 (data deteksi vs campuran deteksi+pointing) & K2 (urutan/skala)** masih menunggu keputusan user sebelum mode `full`. Kernel `fase-c-train` masih ber-id akun 1 (`dimaspashaakrilian`, DILARANG) → pindahkan ke akun2/akun3 + salin dataset ckpt/credentials; `run_fase_c.py` belum pakai registry.

## 2026-10-25 19:49 WIB — Revisi bab metopen (LaTeX), tanpa perubahan pada hasil eksperimen

- Pendahuluan: subbab 1.6 Keaslian Penelitian dihapus.
- Landasan Teori: subbab baru Perangkat Target NVIDIA Jetson Nano B01 (spesifikasi, memori bersama, kendala perangkat lunak). Subbab InternVL3-2B diberi gambar arsitektur. Subbab Mengapa Bukan mAP dan Penanganan Keluaran dihapus. Ditambahkan rumus kuantisasi, tabel ukuran terukur Fase B, rumus dan tabel hiperparameter QLoRA, rumus uji statistik (Wilcoxon z, Shapiro--Wilk, bootstrap), serta parameter degradasi dari `scripts/eval/degradation.py` dengan alasan pentingnya ketahanan.
- Metode: subbab 3.3 Lokasi dan Waktu dihapus. Teknik Pengumpulan Data ditulis ulang dengan lingkungan eksekusi, kuota, checkpoint dua level, registri skenario, format JSONL, dan pemeriksaan kualitas. Batas Cakupan Tahap Ini diuraikan: yang diukur, yang tidak, alasan, konsekuensi klaim, dan agenda lanjutan.
- Hasil: subbab Fase C dan Status Tahap yang Belum Selesai dihapus. Hasil Fase B tetap.
- Skrip baru `scripts/analysis/fig_contoh_dataset.py` membuat gambar contoh anotasi dari cache lokal.
- Catatan: spesifikasi Jetson Nano B01 di Tabel Landasan Teori berasal dari ingatan dokumentasi resmi NVIDIA dan perlu dicek ulang ke datasheet sebelum sidang.

## 2026-10-25 21:20 WIB — Lanjutan revisi bab metopen (LaTeX)

- Hasil Awal yang Telah Diperoleh dihapus dari naskah (Kalibrasi, Seleksi Model, Kompresi). Data sumbernya tetap ada di dokumen riset Fase A dan B.
- Metode: subbab 3.3 Lokasi dan Waktu, 3.3.1 Model yang Dievaluasi, dan Batas Cakupan Tahap Ini dihapus dari naskah.
- Landasan Teori: Tabel 2.2 kini tanpa kolom Jalur GGUF dan Cakupan. Gambar Qwen2.5-VL dikunci posisinya. Ditambahkan gambar contoh per tugas (Detection, Pointing, Visual Prompting, OCR) dari anotasi asli lewat `scripts/analysis/fig_contoh_tugas.py`. Gambar contoh dataset lama dihapus.
- Diagram Kerangka Berpikir diperbarui: desain 2×2 diganti tuning hanya Q4_K_M, rujukan Tabel A1–A3 dihapus, dan angka parameter YOLO-World yang tidak terverifikasi dihapus.
- Pendahuluan: sitasi Park2025, Nguyen2025SBC, RojasCarrasco2026, dan Kong2026 ditambahkan pada paragraf kesenjangan. Istilah robot diganti Mobile robot dan manipulator arm.
- Catatan: naskah `main.tex` dan gambar belum di-commit. Hanya berkas dokumentasi yang di-push.

## 2026-10-25 22:27 WIB — Fase C person-only: sesi lanjutan (akun 3)

- Sesi sebelumnya (`alverlfarfaraway/fase-c-person-train`) COMPLETE di checkpoint-1973. Pelatihan belum selesai.
- Sesi lanjutan dikirim ke akun 3 dengan slug `alverlfarfaraway/fase-c-qlora-train-person` (RUNNING). Slug ini berbeda dari id di metadata karena judul kernel menentukan slug. Mulai sekarang gunakan slug ini.
- Kernel dibangun ulang dari `origin/main` dengan patch person-only: mode full, dataset checkpoint `alverlfarfaraway/vlm-edge-person-ckpt`, kredensial `alverlfarfaraway/vlm-edge-creds-acct3`, `--only-category person`, budget 10,5 jam, dan `kaggle==2.2.4 --no-deps`. Tidak ada referensi ke akun 1 di kernel ini.
- Sisa kuota akun 3 sebelum sesi ini: 18,98 jam. Reset 31 Oktober 2026 00:00 UTC.

## 2026-10-25 23:43 WIB — Fase C person-only: sesi lanjutan gagal lalu diperbaiki (akun 3)

- Sesi lanjutan pertama (kernel `alverlfarfaraway/fase-c-qlora-train-person`, versi 3) selesai dalam ±1 menit tanpa langkah baru. Penyebabnya: kernel meng-clone branch default `main`, dan `main` belum memiliki opsi `--only-category`. Argumen itu ditolak oleh `qlora_finetune.py`.
- Versi 4 dikirim dengan clone `-b afix/validitas-fase-a`. Status: RUNNING sejak 23:41 WIB. Kuota sisa 18,91 jam sebelum sesi ini.
- Checkpoint terakhir yang terbaca tetap checkpoint-1973. Pemantauan berkala aktif (sekitar 00:41 WIB).
- Skrip kernel ada di `/tmp/fasec_person/` dan bersifat sementara. Bila folder ini hilang, bangun ulang dengan patch person-only dan clone branch afix.

## 2026-10-25 23:43 WIB — Revisi bab metopen lanjutan

- Pendahuluan: rumusan masalah dan tujuan tidak lagi memakai desain 2×2 interaksi. Jumlah model dikoreksi menjadi lima. Klaim Q3_K_M dan Q2_K sebagai level yang diuji dihapus, karena matriks Fase B hanya berisi enam level FP16 sampai Q4_0.
- Landasan Teori: kalimat yang menyatakan adaptor QLoRA sudah tersedia diperbarui karena pelatihan belum selesai.
- Teknik Analisis Data dipecah menjadi empat subbab (deskriptif, seleksi dua bagian, pengujian hipotesis berjenjang, analisis perluasan). Registri Skenario diperluas dengan struktur matriks B1 sampai B32 sesuai `scenario_matrix.py`.

## 2026-10-25 23:46 WIB — Registri skenario: generator Fase C disamakan dengan keputusan

- `scripts/eval/scenario_matrix.py`: generator Fase C sebelumnya masih 16 skenario (2×2 FP16 dan Q4_K_M, tuned dan untuk). Sekarang 4 skenario (C1–C4): Q4_K_M tuned × 4 tugas, sesuai keputusan 22 Oktober.
- `scripts/eval/test_harness_local.py`: ekspektasi Fase C diubah ke 4, total A+B+C+D ke 85 (+1 Fase 0 = 86). Tes harness lulus semua.
- Naskah: Registri Skenario sekarang berupa Tabel 3.x yang merangkum Fase 0, A, A-fix, B, C, dan D.
- Hasil generator: A 40, B 32, C 4, D 9, dan paket A-fix F1–F27 terpisah (tidak dihitung dalam total).
- Catatan: perubahan kode (`scenario_matrix.py`, `test_harness_local.py`) belum di-commit.

## 2026-10-25 23:49 WIB — Tinjauan prosa seluruh main.tex

- Tinjauan prosa selesai untuk Pendahuluan, Kajian Pustaka, Landasan Teori, Metode (pendekatan, perangkat, data, pengumpulan, analisis, registri, deployment), dan teks pengantar Kerangka Berpikir.
- Perbaikan fakta: "keenam model" menjadi "kelima model". Klaim Q3_K_M dan Q2_K dibuat sebagai rencana, bukan hasil. Angka inferensi VLM di Deployment disamakan (3–10 detik).
- Belum diverifikasi: klaim pemeriksaan kualitas data di Teknik Pengumpulan, penyebutan statsmodels di Perangkat Penelitian, dan perkiraan 0,8–1,0 GB untuk sistem operasi.
- Naskah `main.tex` dan kode `scenario_matrix.py` belum di-commit.

## 2026-10-26 12:45 WIB — Fase C person-only: akar gagal restore & sesi v5 (akun 3)

- Kegagalan v4 (25 Okt 23:50) bukan dataset kosong: unduhan arsip dataset `alverlfarfaraway/vlm-edge-person-ckpt` menghasilkan ZIP **22 byte kosong**, sedangkan `kaggle datasets download -f qlora_state.pack` memberi **181.288.960 byte** utuh.
- `scripts/tuning/qlora_finetune.py` kini mengunduh pack per berkas (retry 8× lalu gagal keras), commit `e87b9f5` di `afix/validitas-fase-a`. Diuji lokal: `checkpoint-1973`, 1.973/8.014 langkah.
- Kernel `alverlfarfaraway/fase-c-qlora-train-person` versi 5 di-push 12:31 WIB; RUNNING. Budget 10,5 jam; sisa kuota akun 3 18,75 jam (reset 31 Okt 00:00 UTC).
- Perkiraan +1.970 langkah → ±3.943/8.014. Sisa ±4.071 langkah (±21,7 jam): butuh 2 sesi 10,5 jam setelah reset, lalu sesi pendek ±45 menit.
- Log v4 memuat token GitHub di URL clone; jangan commit/share.

## 2026-10-27 08:52 WIB — Fase C person-only: v5 selesai 4.246, v6 jalan (akun 3)

- v5 COMPLETE tanpa error: restore `checkpoint-1973`, latih sampai **4246/8014** (budget 10,5 j), 16,64 s/langkah, loss terakhir 1,72; `checkpoint-4246` terunggah.
- Sisa 3.768 langkah (±17,4 j). Kuota akun 3 tersisa **8,15 j** (reset 31 Okt 00:00 UTC).
- v6 di-push 08:52 WIB, budget **7,5 j**, target +±1.620 langkah → ±5.870. Setelah reset, satu sesi 10,5 j (±2.150 langkah) cukup menyelesaikan.
- Catatan: `/tmp/fasec_person` sempat terhapus; driver dipulihkan via `kaggle kernels pull` (identik v5), budget diubah ke 7,5. Jangan andalkan `/tmp`.

## 2026-10-28 14:36 WIB — Deploy Q4_K_M tuned (person) ke Jetson disiapkan

- Pelatihan person-only selesai di akun 2 (8.014/8.014 langkah). Konversi GGUF selesai dan diunggah ke `nxtirfan/vlm-edge-gguf-rex-tuned-person`.
- Gerbang merge GAGAL: kesepakatan F1 0,9579 (ambang 0,98). Selisih F1 terhadap GT 0,000 (lolos). Dicatat sebagai catatan proyek, bukan bagian naskah.
- Keputusan user: tetap deploy GGUF tuned ke Jetson untuk demonstrasi.
- Berkas lokal di `~/deploy/gguf-tuned-person/` dengan checksum SHA256 di `SHA256SUMS.txt`.
- Evaluasi C1–C4 belum dijalankan. Tidak ada angka akurasi untuk model tuned ini.
- Detail dan langkah deploy: `docs/riset/catatan-deploy-tuned-person.md`.

## 2026-10-28 14:57 WIB — Ponytail ultra: tidak ada perubahan kode

- Belum ada perintah konkret. Opsi tertunda: deploy baseline Q4_K_M dulu, atau deploy tuned bila alamat SSH Jetson diberikan.
- Deploy ke Jetson belum dimulai: alamat SSH dan status JetPack belum diketahui.

## 2026-11-01 — Fase C dieksekusi di akun 2 & 3; adendum person-only

- **C-8 selesai:** adendum person-only ditulis di `docs/riset/desain-penelitian.md` §12.3.2 SEBELUM C-6 dibuka. Isi: pelatihan yang selesai adalah person-only 8.014 langkah (bukan 14.658 campuran COCO), C1–C4 mengukur transfer/forgetting, C-7 wajib melaporkan person vs non-person, klaim dibatasi pada "hasil merge FP32→FP16 yang dikuantisasi Q4_K_M" karena gerbang merge 0,9579 < 0,98.
- **C-6 berjalan (akun 2):** kernel `nxtirfan/fase-c-eval-tuned`, output `nxtirfan/vlm-eval-results-fasec`. Runner baru `scripts/eval/run_fase_c_matrix.py` memakai ulang `run_one_scenario` Fase B; empat skenario C1–C4 didefinisikan lokal (bukan `generate_scenario_matrix_c`, karena vendor kernel memakai `git archive HEAD` yang masih 16 skenario). Kernel memount `nxtirfan/vlm-edge-gguf-rex-tuned-person`, COCO, OCR, credentials. Versi pertama dihapus dan dipush ulang setelah bug vendor ini ditemukan; status RUNNING saat catatan ditulis.
- **C-5 selesai (akun 3):** kernel `alverlfarfaraway/fase-c-control-size` (CPU, tanpa adapter) COMPLETE. Base: FP16 6.800,6 MB, Q4_K_M 2.104,9 MB, mmproj 847,8 MB — identik Fase B. Selisih tuned (6.178,3 / 1.929,9) dijelaskan oleh `lm_head` bertaut (`tie_word_embeddings: true`) yang tidak ditulis ulang `save_pretrained`: ΔFP16 622,3 MB ≈ 151.936×2.048×2 byte, ΔQ4 175 MB. Percobaan v1 gagal karena kredensial; v2 berhasil.
- **Akun 3 tidak bisa menjalankan C-6:** dataset GGUF tuned milik `nxtirfan` privat (403) dan checkpoint akun 3 baru 5.881/8.014 langkah. Karena itu akun 3 dipakai untuk C-5 (tidak butuh adapter/GGUF tuned).
- **C-7 diperbaiki:** `scripts/analysis/fase_c_tabel.py` kini menerima berkas C (`fase_c_q4_km_tuned_*.jsonl`) maupun B, dan menambahkan Tabel C1b person vs non-person untuk C-9. Tabel belum dihitung karena C-6 masih berjalan.
- **Catatan naskah:** `main.tex` §3.7 masih menulis inferensi `llama-server` 3–10 detik, bertentangan dengan pengukuran Nano 5 W 868 s/gambar. Belum diedit di sesi ini; rekomendasi ada di `docs/riset/catatan-deploy-tuned-person.md`.
- **Dokumentasi diperbarui:** total skenario 86 (1+40+32+4+9), RQ5/H0₆′ tanpa ANOVA 2×2, `task-fase-a-sampai-deploy.md` status 2026-11-01, `rencana-eksekusi.md` diberi catatan historis, `deliverable/metopen/README.md` 98→86.

## 2026-11-02 — Naskah metopen direvisi: tidak ada klaim streaming/real-time di Nano

- **Temuan:** VLM tidak bisa streaming di Nano (868 s/gambar, 5 W, Q4_K_M tuned person). Peran Nano = batas kelayakan + validasi fisik terbatas, bukan platform aplikasi.
- **`main.tex` diubah:** Latar Belakang (klaim "robot beralih ke VLM" dilunakkan + sitasi Han2026FusionVLM, Park2025, Ahmad2026VLMEdgeRobot [baru di `referensi.bib`]; ROS dilunakkan jadi konteks), Manfaat, Batasan poin 5, diagram deployment, Tujuan 7, tabel lingkungan, Perangkat Penelitian, §3.6.4 (ditulis ulang), §3.6.5 (ROS 2 = rancangan lanjutan).
- **Belum diputuskan user:** RQ ke-8 untuk Nano (Tujuan 7 kini tanpa RQ pasangan); subbab analisis data Nano; judul tetap (dianggap masih cocok).
- **Belum dikerjakan:** ukur YOLO-World S di Nano; ukur konfigurasi Nano lain; `docs/proposal/proposal.md` TIDAK disinkronkan (isinya sudah berbeda dari main.tex untuk bagian ini).
- Q4_K_S (2,86 GB vs 2,95 GB, retensi 97,62 vs 98,72) tidak mengubah kesimpulan streaming; tuned hanya ada untuk Q4_K_M.

## 2026-11-02 (sore) — Naskah dirapikan, direktori dirapikan, audit PDF

- **`main.tex`:** subbab 3.6.5 "Peran ROS 2" DIHAPUS (tidak dipakai); prosa dirapikan di 10 tempat (penyambung "Dengan demikian" dsb.); kalimat usang "Pelatihan adaptor belum selesai" diganti: pelatihan person-only selesai 8.014 langkah, merge belum lolos gerbang (0,9579 < 0,98). Nada naskah sengaja tidak diubah banyak karena sudah teknis.
- **Audit konsistensi PDF (hanya teks, bukan tabel):** BENTROK — `proposal.pdf`, `Dokumen_Tabel_Bab4_Lengkap.pdf`, `riset_fase C_19 October.pdf` (versi `metopen/docs/dokumentasi/pdf`) dan riset A/26 Okt masih desain Fase C 2×2/ANOVA/16 skenario; `main.pdf` dan versi `kapita_selekta` Fase C sudah 4 skenario + Wilcoxon. PDF sampul 25 Okt (`2404220026_…pdf`) masih "3–10 detik"/keyframe. `kapita_selekta/.../riset_fase C_19 October.pdf` memuat "Tabel ??" (kompilasi ulang). Tiga PDF di `kapita_selekta/laporan` identik dengan salinan di `metopen/docs/dokumentasi`.
- **Rapikan direktori:** keluaran evaluasi Jetson (`per_sample*.jsonl`, `summary*.json`, `hasil_jetson/`, `vis/`, `index.md`) dipindah dari `scripts/eval/` ke `scripts/eval/results/jetson_person_tuned/`; `__pycache__` dihapus; `.gitignore` + `*.fdb_latexmk`, `*.fls`. Belum dipindah (menunggu keputusan user): PDF basi → `deliverable/arsip/`, duplikat kapita_selekta, `weights/clip/`, `notebooks/`, `data/`.
- **Fakta model untuk sidang:** 4 dari 5 model memakai LLM Qwen2.5 (Rex-Omni mewarisi encoder Qwen2.5-VL; InternVL3 = InternViT-300M + Qwen2.5-1.5B; LocateAnything = Moon-ViT + Qwen2.5); YOLO-World-S tanpa LLM. Pasangan Rex-Omni vs Qwen2.5-VL = perbandingan paling terkendali; lainnya berbeda encoder/ukuran LLM sekaligus. Belum ditulis di naskah.

## 2026-11-07 — Naskah kapita_selekta → VP-NAV; tabel langkah berikutnya; push

- Rincian lengkap (revisi naskah EN/ID, analisis pasca-hoc, kit Jetson, fakta baru, yang menunggu user) ada di `.agent/HANDOFF.md` entri 2026-11-07. Tabel langkah berikutnya: bagian "⭐ Langkah berikutnya" di atas.
- Yang tidak berubah: hasil eksperimen resmi (angka protokol 842/1.418/438). Semua analisis baru berlabel pasca-hoc dan direproduksi dari `deliverable/kapita_selekta/data/` oleh `skrip/reanalisis_person.py`.
- Catatan git: `scripts/eval/results/*` di-gitignore, jadi data mentah Fase A/B tidak ada di remote; metadata minimal untuk analisis crowd disimpan di `deliverable/kapita_selekta/data/coco_meta_300.json`.
