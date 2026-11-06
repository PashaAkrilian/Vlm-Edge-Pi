# Kelayakan menerbitkan riset ini di special issue VP-NAV (Image and Vision Computing)

> Dibuat **2026-10-06** atas permintaan user ("coba kamu pelajari apakah riset saya bisa dimasukkan ke sini …
> saya mau up artikel di situ kemungkinan"). Sumber primer dibaca lewat Chrome (tanpa CAPTCHA, tanpa kata sandi
> yang diketik asisten): halaman CFP, *Guide for Authors*, dan halaman *Open access* jurnal. Bacaan pendukung:
> 16 PDF di [`article/7-vp-nav-ivc/`](../../article/7-vp-nav-ivc/README.md).

## 0. Pembaruan 2026-11-07 (menggantikan bagian yang bertentangan di bawah)

- Halaman CFP dibaca ulang via Chrome: jendela 2026-09-01..2026-12-31, tipe "VSI: VP-NAV", Guest Editor sama; aturan tak berubah.
- **Verdict 10-06 usang**: "bukti inti belum ada (Fase B 0/32, D 0/9, Jetson 0)" tidak berlaku. A-fix, Fase B (32/32), Fase C, dan evaluasi Jetson 300 gambar sudah selesai. Naskah yang dikirim kini `deliverable/kapita_selekta/artikel_smds/main.tex` (deteksi orang, VLM 4-bit di Nano; lebih sempit daripada rencana S4: tanpa BDD100K, tanpa Fase D, tanpa tugas navigasi).
- Risiko utama tetap **kecocokan ruang lingkup** (kamera tunggal, latensi menit, tanpa navigasi closed-loop); naskah kini membingkai VLM sebagai lapisan semantik asinkron, bukan persepsi frame-rate. Peluang subjektif bagian §9 BELUM diperbarui.
- **Draf Lampiran A (email ke guest editor) usang**: menggambarkan studi multi-domain; tulis ulang untuk naskah ini sebelum dikirim (user yang mengirim).
- Langkah berikutnya (tabel): `.agent/STATUS.md` bagian "Langkah berikutnya".

## 1. Kesimpulan

**Bisa diajukan — dengan syarat. Topiknya masuk; naskahnya belum siap karena bukti inti belum ada.**

- **Topik: cocok sebagian-kuat.** CFP menyebut eksplisit *foundation models*, *real-time perception and edge computing*,
  *robust perception under challenging conditions*, dan *drones*. Riset ini menyentuh keempatnya.
- **Bukti: baru 1 dari 4 kontribusi yang bisa diklaim hari ini.** Empat kontribusi yang membentuk naskah:
  (a) perbandingan lintas-domain ber-pra-registrasi dengan audit kebocoran — **ada** (Fase A, 40/40);
  (b) profil degradasi kuantisasi GGUF per-tugas — **belum** (Fase B 0/32);
  (c) ketahanan terhadap degradasi citra — **belum** (Fase D 0/9);
  (d) validasi on-device di Jetson Nano B01 — **belum** (0 pengukuran).
- **Celah terbesar: kaitan ke navigasi.** Tiga dari lima domain evaluasi (Brain Tumor MRI, HAM10000, Carparts) tidak
  relevan dengan navigasi; tidak ada tugas navigasi hilir; kamera saja (tanpa fusi sensor/SLAM).
- **Waktu: 86 hari** (2026-10-06 → 2026-12-31). Cukup **jika** Fase B dilanjutkan segera setelah reset kuota GPU
  (2026-10-10) dan uji Jetson dimulai sekarang. Usulan gerbang keputusan: **2026-11-14** (bagian 6).
- **Biaya: tanpa APC** lewat jalur *subscription* (pilihan itu tidak memengaruhi tinjauan). Jalur open access: USD 2.470 (di luar pajak).

## 2. Fakta special issue (diverifikasi dari halaman resmi ScienceDirect, 2026-10-06)

| Butir | Nilai |
|---|---|
| Jurnal | *Image and Vision Computing* (IVC), ISSN 0262-8856; halaman jurnal: "Supports open access", **CiteScore 7,7, Impact Factor 5,0** |
| Judul / tanggal CFP | *Visual Perception enabling Autonomous Navigation (VP-NAV)* / halaman bertanggal 23 Juli 2026 |
| Jendela pengiriman | **01-Sep-2026 s.d. 31-Dec-2026** |
| Situs & jenis artikel | https://submit.elsevier.com/IMAVIS — pilih **"VSI: VP-NAV"** |
| Guest editor | Antonio Greco (Executive; U. Salerno; agreco@unisa.it), Modesto Castrillón-Santana (ULPGC), Giovanna Castellano (U. Bari), Bruno Vento (CINI) |
| Kriteria | "originality, significance, technical quality, and clarity"; diharapkan "novel methodologies, strong experimental validation, **or** insightful system-level contributions" |
| Tinjauan | *single anonymized*, ≥2 reviewer; guest editor boleh merekomendasikan, **editor jurnal memutuskan** |
| Setelah diterima | terbit online segera, masuk edisi reguler dalam hitungan minggu + dikoleksi di special issue |
| Pertanyaan kesesuaian topik | CFP: "welcome to contact the Guest Editor team" |
| Linimasa jurnal (halaman *Journal Insights*, 2026-10-06) | submit → keputusan pertama **16 hari**; submit → keputusan setelah review **88 hari**; submit → diterima **167 hari**; diterima → online 10 hari. Halaman **tidak** menampilkan *acceptance rate* |
| Pengindeks (halaman yang sama) | **Scopus, SCIE (Web of Science), SJR, SNIP**; bidang: Electrical & Electronic Eng., Computer Vision & Pattern Recognition, Signal Processing |

**Syarat naskah (Guide for Authors):** 4.500–7.500 kata (di luar referensi, caption, teks dalam gambar, isi tabel, bagian setelah
referensi) · abstrak ≤250 kata · 1–7 kata kunci · *highlights* 3–5 butir ≤85 karakter · *graphical abstract* wajib · CRediT ·
**deklarasi penggunaan AI generatif** (wajib bila AI dipakai menyusun naskah, selain cek tata bahasa) · data **Option C**
(deposit data di repositori + sitasi, atau pernyataan alasan tak bisa) · sumber `.docx`/`.tex` (PDF tidak diterima) ·
preprint boleh (SSRN gratis) · naskah tidak boleh sedang diajukan ke tempat lain; tesis/preprint sebelumnya tidak dihitung terbit.

**Biaya:** pilihan *open access* APC **USD 2.470** (tanpa pajak; angka final dipersonalisasi saat submit); pilihan *subscription* **tanpa APC**;
pilihan tidak memengaruhi tinjauan. Subscription: arsip naskah diterima baru boleh publik setelah embargo 24 bulan.

## 3. Kecocokan topik CFP ↔ riset ini

| Topik CFP | Kecocokan | Dasar penilaian |
|---|---|---|
| Learning-based perception (deep learning, **foundation models**) | **Kuat** | 5 model dibandingkan (Rex-Omni, Qwen2.5-VL, InternVL3, YOLO-World, LocateAnything); 5 domain; statistik (bootstrap, Friedman, Wilcoxon-BH); tuning K5 (QLoRA Rex/Qwen, YOLO penuh) |
| Real-time perception & **edge computing** onboard | **Sebagian** (kuat bila Fase B + Jetson selesai) | Niat sangat tepat (4 GB RAM shared). Saat ini 0 pengukuran on-device. Latensi median per gambar di GPU T4 (Tabel A2a): Rex-Omni 3,67 s, Qwen2.5-VL 7,32 s; Qwen×VisDrone 149 s → **"real-time" tidak bisa diklaim** |
| Robust perception di kondisi sulit | **Sebagian** | Fase D (4 jenis degradasi × 2 level, 9 skenario) belum jalan — **wajib dijalankan** (lihat tolok ukur IVC §4) |
| Visual perception untuk **drones**/robot | **Sebagian** | Domain VisDrone, konteks Jetson-companion (docs/riset/riset-uav-jetson-nano.md); evaluasi pada citra statis, bukan aliran video/kendaraan |
| Deteksi, klasifikasi, scene understanding untuk navigasi | **Sebagian** | 4 tugas (detection, pointing, visual prompting, OCR); tanpa pelacakan; belum ada tugas hilir navigasi |
| Data/benchmark/simulasi | **Sebagian** | Protokol benchmark + audit kebocoran (Brain: awalan-scan + korelasi thumbnail + dHash; Carparts: stem; HAM: lesi) bisa dirilis |
| Fusi multimodal sensor; SLAM; sensing terdistribusi; V2X; robot servis | **Tidak ada** | Kamera tunggal; di luar cakupan — jangan dipaksakan |

## 4. Posisi terhadap literatur dan tolok ukur IVC

**Apa yang IVC 2026 sudah terbitkan (dibaca dari PDF, 2026-10-06) — ini "bar" yang akan dibandingkan reviewer:**

| Makalah | Isi yang relevan |
|---|---|
| HBMF-YOLO (IVC 169, 105958) | 3 dataset (BDD-10k, KITTI, RTTS), cuaca buruk; **Jetson AGX Orin**, 42 FPS, kendaraan eksperimen |
| VQA-lite (IVC 170, 105962) | **Jetson Orin Nano 8 GB**: memori GPU, latensi, throughput, **daya, suhu**; tanpa kuantisasi (distilasi) |
| Survei deteksi AV + VLM/LLM (IVC 169, 105944) | IVC menerima survei VLM-untuk-persepsi-navigasi (preprint arXiv 2510.26641) |

Implikasi: riset ini harus melaporkan **latensi, RAM, throughput, dan sebaiknya daya/suhu** di perangkat nyata — satu konfigurasi
(rencana lama, tahap 8) kemungkinan **kurang**; usulkan 2–3 konfigurasi. Keunggulan: Nano B01 4 GB **lebih terbatas** daripada Orin Nano 8 GB.

**Celah literatur (terbatas pada bahan yang dibaca):**

- Ulasan OVD-UAV (*Drones* 9, 557, 2025) menyebut **eksplisit** sebagai *open issue*: PTQ/QAT untuk model deteksi vocab-terbuka "need to be investigated".
- MiniCPM-V (*Nat. Commun.* 2025) memakai Q4_K_M via llama.cpp (16–17 GB → ±5 GB) tetapi tidak menganalisis degradasi per-tugas grounding.
- Survei MLLM efisien (Jin dkk.) membahas kuantisasi luas, namun tak ditemukan pembahasan dampaknya pada grounding/deteksi.
- Dari 16 PDF, **tak satu pun** menggabungkan VLM-grounding + kuantisasi bertingkat + pengukuran perangkat edge.

**Batas bukti (jangan diklaim lebih):** ini bukan pencarian sistematis. Tiga karya terdekat **belum dibaca isinya** (paywall/tanpa abstrak):
IEEE TNSRE 2026 *Edge-Based Vision-Language Assistive System … A Quantized VLM Approach* (doi:10.1109/tnsre.2026.3696447),
IEEE IoT-J 2025 *Vision-Language Models for Edge Networks: A Comprehensive Survey* (doi:10.1109/jiot.2025.3579032), dan CEA 2025 *FruitMMBench*
(doi:10.1016/j.compag.2025.110806 — abstraknya dibaca: benchmark LVLM buah, bukan degradasi kuantisasi). **Lakukan pencarian sistematis
(Scopus/WoS: quantization AND grounding AND edge) sebelum menulis kata "pertama/novel".**

## 5. Risiko dan mitigasi

| # | Risiko | Mitigasi |
|---|---|---|
| R1 | **Kaitan navigasi lemah** (risiko penolakan "di luar cakupan") | Bingkai sebagai *onboard perception under memory budget for mobile platforms (UAV/robot)*; **tambah ≥1 domain navigasi** (mis. jalan/lalu lintas seperti BDD/KITTI di HBMF-YOLO, atau indoor); posisikan Brain/HAM/Carparts sebagai uji *out-of-distribution* atau pindah ke lampiran; **jangan** klaim navigasi *closed-loop*; kirim pertanyaan kesesuaian ke guest editor (Lampiran A) |
| R2 | **Cacat validitas Fase A** (Qwen label ketat → skor batas bawah; InternVL3 keluaran rusak) | Perbaiki sebelum submit: F1 Qwen COCO ulang dgn `raw_output` (±2,5 j GPU), F2 diagnosis InternVL3 lalu ulang (±5,3 j). Butuh GPU setelah **2026-10-10**. Reviewer akan menemukannya bila tidak |
| R3 | **Bukti inti belum ada** (Fase B 0/32, D 0/9, Jetson 0) | Jadwal §6; Fase B dijeda user — perlu keputusan lanjut |
| R4 | **Toolchain Jetson Nano B01 vs llama.cpp modern** (catatan proyek: JetPack 4.6.x "FINAL untuk Nano" = Ubuntu 18.04/Python 3.6/CUDA 10.2, rencana llama.cpp CPU-only; build llama.cpp terpin d89651a di sana **belum dibuktikan**) | Uji build llama.cpp + muat GGUF kecil di Nano **sekarang** (tidak memakai kuota GPU). 3B Q4_K_M 2,1 GB + mmproj 0,85–1,34 GB + KV di RAM 4 GB shared bisa OOM; hasil OOM = temuan (gerbang kelayakan), bukan kegagalan |
| R5 | Klaim "real-time" tak didukung data | Pakai istilah *onboard / near-real-time*; laporkan latensi apa adanya |
| R6 | Novelty belum diperiksa sistematis | Pencarian sistematis + baca 3 karya terdekat (§4) |
| R7 | Administrasi: naskah Inggris 4.500–7.500 kata, highlights, graphical abstract, CRediT, **deklarasi AI generatif**, deposit data (Option C) | Siapkan paralel dengan eksperimen; deposit kode/hasil ke Zenodo/Mendeley Data (DOI); cek lisensi tiap dataset (mis. HAM10000) sebelum redistribusi |
| R8 | Waktu 86 hari | Gerbang 14 Nov; cadangan: IVC edisi reguler / lingkup lebih sempit (satu model, 3 level) |

## 6. Jadwal usulan (bukan komitmen)

Kuota GPU reset tiap Sabtu 00:00 UTC: 12 reset sampai 31 Des (30 j/minggu). Kebutuhan terukur: F1–F3 ≈ 21,8 j; **Fase B/D belum punya estimasi terukur** (butuh uji asap).

| Minggu | Tanggal | Pekerjaan |
|---|---|---|
| 0 | 06–12 Okt | Putuskan go/no-go; kirim pertanyaan ke guest editor (user); **uji build llama.cpp di Nano (tanpa GPU)**; setelah reset 10 Okt 07:00 WIB: F1 + diagnosis InternVL3 |
| 1–4 | 13 Okt–09 Nov | Uji paritas adaptor GGUF vs keluaran HF; Fase B inti B1–B24 + kontrol B25–B32; pencarian literatur sistematis |
| 5 | 10–14 Nov | **Gerbang 14 Nov:** Fase B inti + uji Jetson selesai? Jika tidak → persempit lingkup / alihkan ke edisi reguler |
| 6–8 | 15 Nov–05 Des | Fase D; pengukuran Jetson 2–3 konfigurasi (latensi, RAM, throughput, daya); (opsional) evaluasi tuned T1–T15 ≈14 j |
| 9–11 | 06–20 Des | Analisis, naskah Inggris, gambar, highlights, graphical abstract, CRediT, deposit data, deklarasi AI; tinjauan pembimbing |
| 12 | **sebelum 20 Des** | Submit (cadangan 11 hari sebelum 31 Des) |

## 7. Yang perlu diputuskan user

1. **Go/no-go** (rekomendasi: lanjut, dengan gerbang 14 Nov).
2. **Kirim pertanyaan kesesuaian** ke guest editor (draf Lampiran A) — asisten tidak mengirim email.
3. **Lanjutkan Fase B?** (dijeda atas permintaan user 2026-10-06) — dan N per sel, level terpilih B25–B32.
4. **Tambah domain navigasi?** (menambah data & GPU; menjawab R1).
5. **Ganti kata sandi akun yang ditempel di chat** (sudah terpapar di transkrip; asisten tidak memakai/menyimpannya).
6. Cek di luar sesi ini: syarat publikasi/Scopus-kuartil yang dituntut UNNES; kesepakatan open access UNNES–Elsevier; kuartil SJR IVC (SJR memblokir bot, tidak terverifikasi).

## 8. Optimasi yang direkomendasikan (usulan 2026-10-06: "mumpung masih di fase ini, apa yang bisa dioptimalkan?")

Prinsip: tutup bukti inti dulu → tambah hal murah yang mengubah kecocokan dengan CFP → potong yang tak mendukung → pra-registrasi tambahan **sebelum** melihat hasil.
Biaya GPU di bawah adalah **ekstrapolasi** dari Tabel A2a (T4: Rex 3,67 s, Qwen 7,32 s, InternVL3 3,44 s per gambar), **bukan terukur**; wajib uji asap sebelum eksekusi penuh.

| P | Aksi | Alasan (terverifikasi) | Biaya | Bisa mulai sekarang? |
|---|---|---|---|---|
| P0 | **1. Perbaiki validitas Fase A**: simpan `raw_output` semua sampel, log label tak cocok, normalisasi label generik (skor ketat + ternormalisasi), diagnosis InternVL3 | Reviewer yang mereplikasi akan menemukan label ketat Qwen & keluaran rusak InternVL3; judul kontribusi (a) bergantung padanya; juga prasyarat BDD (label "traffic light/sign") | ±8 j GPU (setelah 10 Okt) | **Kode: ya** (CPU) |
| P0 | **2. Uji toolchain Nano sekarang** (llama.cpp CPU-only di JetPack 4.6.x, muat GGUF kecil, ukur RAM) | Catatan proyek sendiri: Rex-Omni-3B Q4_K_M + mmproj F16 ≈3,3 GB + OS 0,8–1,0 GB = mepet; proyeksi 1–3 tok/s (30–90 s/deteksi), **belum terukur** (`docs/panduan/jetson-nano.md`). Struktur makalah bergantung pada jawabannya | 0 GPU; butuh Nano di tangan user | **Skrip & panduan: ya**; eksekusi oleh user |
| P0 | **3. Fase B: uji asap dulu** (2 skenario × 20 gambar) → biaya terukur → putuskan N | Fase B = 9.600 inferensi (24 sel × 300 + 8 kontrol × 300); ×3,7 s ≈ **7–12 j GPU** (kasar) | 0,3 j (asap) | Menunggu keputusan user (Fase B dijeda) + reset kuota |
| P1 | **4. Tambah domain navigasi nyata: BDD100K** per strata (siang/malam × cerah/hujan/kabut/salju), zero-shot | BDD100K punya atribut `weather` & `timeofday` per gambar + 10 kelas deteksi + atribut *occluded/truncated*; dipakai juga oleh HBMF-YOLO (IVC) → sebanding. Lisensi CC BY-NC-SA 4.0 (sumber sekunder — **cek situs resmi**); mirror Kaggle ±8,2 GB (berkas label dikonfirmasi saat membuat loader). Menjawab R1 + "poor lighting, adverse weather, occlusions" dengan data **nyata**. Brain/HAM/Carparts tetap (biaya 0) tapi dipindah ke bagian uji *out-of-distribution* | ±1–3 j GPU + loader (~90 baris, pola `visdrone_detection.py`) | Loader & adendum pra-registrasi: ya |
| P1 | **5. Perluas Fase D** agar sesuai CFP: tambah kabut/haze + oklusi (kini hanya blur/noise/low-light/JPEG pada COCO); jalankan di BDD/VisDrone; **FP16 dan Q4_K_M paralel** (jangan menunggu Fase B/C) | §12.5 hanya Detection/COCO dan tanpa cuaca | ±3–7 j GPU | Kode degradasi: ya |
| P1 | **6. Ablasi "apa yang patah lebih dulu"**: mmproj (B29–B32, sudah ada) + **presisi kepala embedding/output** | Rex-Omni `tie_word_embeddings=True` (matriks 151.936×2.048 = embedding **dan** output; token koordinat `<0>…<999>` tinggal di sana). Di llama.cpp terpin (d89651a, `llama-quant.cpp:490-512`) tensor itu **default Q6_K di semua level kecuali Q8_0** → label "Q4_K_M/Q4_0" menyembunyikan kepala 6-bit. Laporkan histogram tipe tensor tiap GGUF + 2 varian (`--output-tensor-type`/`--token-embedding-type` q4_k vs f16; flag terverifikasi ada). Hasil nol pun informatif | ±2–3 j GPU | Ekstensi `convert.py`: ya |
| P1 | **7. Metrik berorientasi navigasi** (pra-registrasi; dihitung dari keluaran tersimpan, tanpa inferensi baru): recall objek kritis di koridor depan (BDD), recall objek kecil per bin ukuran (VisDrone), F1 per kondisi + Δ berpasangan, taksonomi galat (terlewat / salah lokasi / salah label / gagal parse / halusinasi) per level | Mengubah "tabel F1" menjadi "wawasan"; kriteria IVC: *insightful system-level contributions* | ±0 GPU | Setelah P0-1 |
| P1 | **8. Bukti on-device multi-metrik**: 2–3 konfigurasi (+ batas OOM), latensi, RAM puncak, throughput, daya & suhu (`tegrastats`), subset paritas 50–100 gambar (akurasi GPU vs CPU Nano), model prediksi RAM (bobot+mmproj+KV+buffer) vs terukur | Tolok ukur IVC 2026 (Orin Nano 8 GB: memori/latensi/throughput/daya/suhu). Akurasi diambil dari GPU Kaggle (GGUF sama), latensi/RAM dari Nano → hemat waktu Nano | jam Nano, 0 GPU | Skrip: ya |
| P2 | **9. Generalitas kuantisasi**: Qwen2.5-VL Q8_0 & Q4_K_M pada Detection COCO+BDD (setelah perbaikan label) | Tanpa ini temuan hanya berlaku untuk satu keluarga model (Rex) | ±2–3 j GPU | Setelah P0-1 |
| P2 | **10. Administrasi paralel**: adendum pra-registrasi bertanggal (hash commit) sebelum menjalankan domain/metrik baru; deposit Zenodo (Option C); naskah Inggris ditulis sambil eksperimen; deklarasi AI | Kredibilitas pra-registrasi proyek ini; syarat IVC | 0 | Ya |
| P3 | **11. Tunda/potong**: Fase C 2×2 (tuning × kuantisasi) → *future work*; tuned FP16 (T1–T15 ≈14 j) jadi ablasi opsional; InternVL3 gelombang 2 hanya diagnosis (0,3 j) | Uji merge gagal kriteria (0,9492 < 0,98) → GGUF tuned ≠ model yang dievaluasi sebagai adapter; Fase C tak mendukung narasi navigasi | hemat ±14–20 j | — |
| P3 | **12. Jangan tambah model baru** (pra-registrasi Fase A) kecuali uji Nano membuktikan tak ada konfigurasi Rex-3B yang muat; baru pertimbangkan model <2 B lewat adendum | Menjaga integritas pra-registrasi & jadwal | — | — |
| P1+ | **13. Kontribusi METODE (pengungkit terbesar di luar bukti)**: (M1) **imatrix task-aware** — `llama-imatrix` dengan teks berformat Rex-Omni (prompt + keluaran ber-token koordinat, `--parse-special`) dari split latih/val (BUKAN data uji) vs imatrix teks umum vs tanpa imatrix, di level rendah-bit yang muat 4 GB (Q2_K/Q3_K_M); (M2) **presisi campuran terpandu sensitivitas** — ukur ΔF1 per kelompok tensor (attn q/k/v/o, ffn up/gate/down, embd/output; blok awal/tengah/akhir) pada ±100 gambar val, lalu `--tensor-type-file` yang meminimalkan kehilangan di bawah batas RAM. Klaim yang diuji: **akurasi pada anggaran memori yang sama** (kurva Pareto F1 vs ukuran/RAM) vs level seragam | IVC: "proposes new … methodology **or** addresses the application"; mengubah bentuk dari "benchmark" ke "benchmark + metode + validasi sistem" dan menjawab keberatan "tidak ada hal baru". Alat terverifikasi di llama.cpp terpin: `tools/imatrix` (`--parse-special`), `llama-quantize --imatrix/--tensor-type-file/--output-tensor-type/--token-embedding-type`. Imatrix teks-saja mengabaikan token gambar → heuristik, efeknya HARUS diukur; hasil nol dilaporkan | ±3–6 j GPU + 2–4 hari kerja (ekstrapolasi) | Skrip kalibrasi/sapuan: ya (CPU lokal skala kecil); evaluasi butuh Fase B dibuka |
| P0 | **14. Tambah level bit-rendah Q3_K_M & Q2_K ke Fase B** (temuan 2026-10-06 saat merevisi proposal) | Ukuran TERUKUR: Q4_K_M 2.104,9 MB + mmproj Q8_0 847,8 MB = **2,95 GB > R ≈ 2,8 GB** sebelum KV-cache/buffer (dgn mmproj F16: 3,44 GB). Level yang lebih besar otomatis lebih jauh; Q4_K_S/Q4_0 hanya sedikit lebih kecil (belum diukur). Tanpa level bit-rendah, himpunan yang lolos gerbang RAM bisa **kosong** → optimasi berkendala (§2.2.5 proposal) tak punya solusi. Ukuran Q3/Q2 BELUM diukur (konversi CPU murah) | +8 skenario (2 level × 4 tugas) ≈ +2–3 j GPU; konversi ≈ menit di kernel CPU | Konversi: ya (kernel CPU, tanpa kuota GPU) |

**Perkiraan total GPU** (A-fix 8 + BDD 2 + B 10 + D 5 + ablasi 2,5 + Qwen-kuantisasi 2,5 + metode #13 3–6) ≈ **33–36 j ≈ 1,2 minggu kuota** (30 j/minggu; bisa 2× meleset → ±2,5 minggu); **+14 j bila tuned T1–T15 dijalankan**. **Kuota bukan jalur kritis.** Jalur kritis: uji Nano (waktu manusia + perangkat), keputusan membuka Fase B, dan penulisan naskah Inggris.

**Pertimbangan hardware:** satu titik data tambahan di Jetson Orin Nano 8 GB (jika ada akses lab) akan membuat bagian edge sebanding langsung dengan VQA-lite (IVC 170); tidak direkomendasikan membeli khusus untuk ini.

## 9. Estimasi peluang diterima (penilaian SUBJEKTIF, 2026-10-06 — bukan statistik)

Tidak ada *acceptance rate* resmi di halaman jurnal; angka di bawah adalah penilaian saya, rentang lebar (±10 poin), untuk membantu memutuskan apakah usaha ini sepadan.

**Dasar penalaran.** Peluang akhir = P(lolos penyaringan editor) × P(diterima | direview, termasuk revisi).
- Linimasa resmi memberi petunjuk tentang penyaringan: rata-rata/median **16 hari** ke keputusan pertama padahal naskah yang direview butuh **88 hari** → sebagian besar submisi diputuskan editor **tanpa review**
  (jika 16 hari = median, ≥50% ditolak di meja; jika rata-rata, secara aritmetika mendekati ~90% — persentase pastinya tidak dipublikasikan). Hambatan utama = **kecocokan ruang lingkup + kelengkapan bukti**.
- P(diterima | direview) saya asumsikan 40–60% (167 hari ke penerimaan menyiratkan biasanya ≥1 putaran revisi).

| Skenario | P(lolos penyaringan) | P(diterima \| review) | **Peluang akhir (kasar)** |
|---|---|---|---|
| **Minimal**: Fase A diperbaiki + Fase B saja (tanpa Nano, BDD, Fase D diperluas; narasi navigasi lemah) | ±30–40% | ±40% | **±10–15%** |
| **Rencana §8 tuntas** (P0+P1), naskah kuat, guest editor menjawab positif | ±60–70% | ±50–55% | **±30–40%** |
| **Terbaik**: di atas + 2 titik hardware (mis. + Orin Nano), ablasi memberi temuan jelas, naskah sangat rapi | ±70–75% | ±55–60% | **±40–50%** |

**Pengungkit terbesar (urut):** (1) jawaban guest editor atas pertanyaan kesesuaian — jika "di luar cakupan", peluang di SI ini turun ke <10%, alihkan ke edisi reguler/jurnal lain; (2) bukti on-device nyata
(tanpa itu klaim *edge* kosong); (3) domain navigasi nyata (BDD100K) + kondisi sulit; (4) kejernihan kontribusi (jangan "hanya benchmark": ablasi komponen + wawasan); (5) kualitas bahasa Inggris & kepatuhan format.
**Implikasi waktu:** median 167 hari ke penerimaan → kirim 20 Des 2026 ≈ diterima ±Juni 2027 (bukan jaminan).

**Plafon & "100%" (pertanyaan user 2026-10-06 "apa yang bisa saya tingkatkan agar diterima 100 persen"):** tidak ada jaminan 100% di jurnal mana pun — pemilihan reviewer, keputusan editor, dan kualitas submisi lain di luar kendali.
Plafon realistis satu kali kirim ke SI ini ≈ **50–60%** (subjektif) bila semua pengungkit terpenuhi. Pengungkit tambahan di luar §8 (taksiran subjektif): kontribusi metode (§8 #13) **+5–10 poin**; ko-penulis/pembimbing berpengalaman publikasi Elsevier + *mock review*
internal 2 orang + *cover letter* yang memetakan naskah ke topik CFP **+±5 poin**; konfirmasi guest editor lebih awal (menghindari skenario <10%); kirim lebih awal (±pertengahan–akhir Nov bila bukti inti selesai) agar ada waktu mengalihkan bila ditolak di meja (~16 hari).
Cara mendekati kepastian bukan 100% di satu jurnal, melainkan **strategi bertingkat**: SI ini (target) → jurnal Scopus cadangan (belum diriset) + preprint SSRN (diizinkan IVC); peluang terbit di *suatu* jurnal Scopus bila pekerjaan tuntas dan ditulis baik tinggi (kasar 75–90%, asumsi, bukan data).

## 10. Peran empat fase: skripsi vs makalah SI, dan strategi bergerbang (pertanyaan user 2026-10-06)

Desain skripsi sendiri (`desain-penelitian.md` §10 *Milestone Mandiri*): **Fase A + B sudah cukup berdiri sendiri**; C dan D = perluasan ("Fase D murni penguat validitas eksternal, bukan gerbang wajib").
Makalah SI punya kebutuhan berbeda (CFP menuntut edge, kondisi sulit, navigasi). Strategi: **makalah = subset terkuat; skripsi boleh melanjutkan sisanya setelah makalah dikirim.**

| Fase | Skripsi (desain sendiri) | Makalah SI | Sisa pekerjaan | GPU (ekstrapolasi) |
|---|---|---|---|---|
| **A** zero-shot | Wajib (selesai 40/40, **cacat validitas**) | **Wajib**: perbaiki + tambah BDD100K | F1/F2; loader BDD; metrik navigasi | ≈8 + 1–3 j |
| **B** kuantisasi | Wajib (inti, Milestone 2) | **Wajib** + metode (#13) + ablasi kepala/mmproj + cek-silang Qwen | paritas GGUF↔HF, orkestrator B1–B32, N, level B25–B32 | ≈10 + 2,5 + 3–6 + 2,5 j |
| **C** tuning × kuantisasi 2×2 | Opsional (Milestone 3) | **Tidak perlu → future work** (merge 0,9492 < 0,98) | — (pelatihan K5 sudah ada) | 0 |
| tuned T1–T15 (ekor Fase A, permintaan user 2026-10-01) | Diminta user (perbandingan seimbang) | Analisis sekunder | evaluasi saja; jalankan saat slot GPU senggang | ≈14 j (opsional) |
| **D** ketahanan | Penguat, bukan gerbang | **Perlu** (CFP: kondisi sulit) — diperluas (kabut, oklusi, BDD/VisDrone; FP16 & Q4_K_M paralel) | modul degradasi + skenario | ≈3–7 j |
| Validasi fisik Nano (di luar 4 fase) | ***future work*** (§11.3) | **Wajib** untuk klaim *edge* | build llama.cpp, 2–3 konfigurasi, daya/suhu, paritas | 0 GPU |

**Ketidakselarasan dokumen yang harus dibereskan bila Nano masuk makalah:** `desain-penelitian.md` §11.3 menyatakan "Deployment fisik tidak dieksekusi (future work)" sedangkan `rencana-eksekusi.md` tahap 8 memuat "Validasi fisik: 1 konfigurasi". Perlu adendum pra-registrasi bertanggal + sinkronisasi proposal metopen (LaTeX) **setelah** user memutuskan.

**Opsi strategi (rekomendasi: S4):**
- **S1 Penuh**: A(fix) + B + metode + D(diperluas) + BDD + Nano → peluang tertinggi (§9), beban terberat.
- **S2 Ramping**: A(fix) + B + BDD + Nano; tanpa metode/D diperluas → peluang lebih rendah (±20–30%), paling aman jadwal.
- **S3 Skripsi dulu**: A + B untuk skripsi, makalah belakangan ke edisi reguler/jurnal lain → tanpa tekanan 31 Des.
- **S4 Bergerbang (rekomendasi)**: kerjakan S1 berurutan nilai-per-biaya; **gerbang 14 Nov** → bila B + Nano belum tuntas turun ke S2/S3. Selaras dengan Milestone Mandiri (setiap fase berdiri sendiri).

## Lampiran A — draf pertanyaan kesesuaian (Inggris; dikirim user dari emailnya sendiri)

> **Subject:** Scope inquiry for VP-NAV special issue (Image and Vision Computing)
>
> Dear Prof. Greco and the guest editor team,
>
> I am preparing a manuscript for the VP-NAV special issue and would appreciate your view on whether it fits the scope before I submit.
> The study is an empirical, system-level evaluation of vision-language grounding models (e.g., Rex-Omni, Qwen2.5-VL, YOLO-World) for onboard perception
> under a hard 4 GB shared-memory budget. It compares models across tasks (detection, pointing, visual prompting, OCR) and domains (including aerial imagery),
> and measures task-wise accuracy degradation under GGUF quantization, with on-device validation on an NVIDIA Jetson Nano. It does not include closed-loop navigation or sensor fusion.
> Would such a study be considered appropriate for the special issue? I plan to submit before 20 December 2026.
>
> Kind regards,
> [Nama, afiliasi]

(Gunakan hanya klaim yang sudah benar saat dikirim; "on-device validation" dan "quantization" masih rencana per 2026-10-06.)

## Lampiran B — sumber dan keterbatasan

- Dibaca langsung 2026-10-06: halaman CFP, `…/publish/guide-for-authors`, `…/publish/open-access-options` (ScienceDirect via Chrome), 16 PDF (abstrak + kutipan terpilih; **bukan** pembacaan penuh).
- Awalnya fakta jendela pengiriman dari agregator myhuiban; kini terkonfirmasi oleh halaman resmi.
- **Tidak terverifikasi:** kuartil SJR IVC (pengindeksan Scopus + SCIE **terverifikasi** dari halaman Journal Insights); *acceptance rate* resmi (tidak ditampilkan); kompatibilitas JetPack/llama.cpp di Nano B01; kesepakatan OA UNNES; isi tiga karya terdekat (§4).
- Daftar kandidat awal (±149 judul, 6 topik) berasal dari OpenAlex dan tidak disimpan di repo (volatil).
