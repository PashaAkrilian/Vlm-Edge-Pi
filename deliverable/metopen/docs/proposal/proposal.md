> **Catatan status (2026-11-01):** dokumen ini adalah proposal awal dan dipertahankan sebagai catatan historis. Keputusan terbaru: Fase C hanya 4 skenario `q4_k_m_tuned` (C1–C4), total 86 skenario, tanpa ANOVA 2×2; lihat `docs/riset/desain-penelitian.md` §12.3.2.

---
lang: id-ID
bibliography: ../latex/referensi.bib
csl: apa.csl
link-citations: true
---

![](../latex/unnes_logo.png){width=3.2cm}

## ANALISIS DEGRADASI AKURASI KUANTISASI GGUF PADA MODEL *VISION-LANGUAGE GROUNDING* LINTAS-TUGAS: SEBUAH STUDI EKSPERIMENTAL BERBASIS *PARETO FRONTIER* DAN UJI STATISTIK NON-PARAMETRIK

*(Draf Kerangka Awal — Kelanjutan Riset Skripsi yang Sedang Berjalan)*

**Tugas Individu**\
diajukan untuk memenuhi tugas mata kuliah **Metodologi Penelitian Statistika dan Sains Data**

disusun oleh:

> **Dimas Pasha Akrilian**\
> NIM: __________________ *(lengkapi sebelum dikumpulkan)*

**PROGRAM STUDI STATISTIKA DAN SAINS DATA**\
**FAKULTAS MATEMATIKA DAN ILMU PENGETAHUAN ALAM**\
**UNIVERSITAS NEGERI SEMARANG**\
**SEMARANG, 2026**

\newpage

```{=openxml}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```

## Catatan Posisi Draf Ini

Draf ini menuliskan secara formal metodologi penelitian dari proyek skripsi *Kompresi Model Vision-Language untuk Deployment Edge* yang **sedang berjalan** sejak Agustus 2026 (bukan riset baru yang dirancang dari nol untuk tugas ini). Desain lengkap sudah disusun & direvisi bertahap di `docs/riset/desain-penelitian.md` (mata kuliah Metode Penelitian), dan sebagian tahapannya **sudah dieksekusi dengan hasil nyata** — bukan hipotesis semata. Tugas ini menuliskan ulang desain tersebut ke format proposal SSD yang diminta (fenomena → masalah → literatur → *research gap* → pertanyaan penelitian → metode), sekaligus melaporkan progres/hasil awal yang sudah diperoleh (Bab III §3.3) — konsisten dengan arahan tugas bahwa ini adalah "titik awal Proyek Akhir yang dikembangkan secara bertahap sepanjang perkuliahan".

## Alternatif Judul Penelitian

Tiga alternatif judul di bawah ini diturunkan langsung dari `docs/riset/pilihan-judul.md` (dokumen pemilihan judul skripsi yang sudah disusun 2026-08-24) — bukan disusun ulang dari nol untuk tugas ini. Judul pada halaman sampul adalah Alternatif 1, sesuai rekomendasi yang sudah diputuskan di dokumen tersebut.

1. **Analisis Degradasi Akurasi Kuantisasi GGUF pada Model *Vision-Language Grounding* Lintas-Tugas: Sebuah Studi Eksperimental Berbasis *Pareto Frontier*** *(judul terpilih)*
2. Pengaruh *Post-Training Quantization* (PTQ) terhadap Performa Model *Vision-Language Grounding* pada Tugas Deteksi, *Pointing*, *Visual Prompting*, dan OCR
3. Evaluasi Komparatif Multi-Model *Vision-Language Grounding* untuk Seleksi dan Kompresi Menuju *Deployment* pada Perangkat *Edge*

\newpage

```{=openxml}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```

# BAB I. PENDAHULUAN

## 1.1 Latar Belakang

Model *Vision-Language* (VLM) telah menjadi pendekatan utama untuk tugas *grounding*/deteksi objek berbasis bahasa alami — berbeda dari detektor konvensional berbasis regresi koordinat (YOLO, DETR, Grounding DINO) yang hanya mengenali kategori dari daftar kelas tetap, VLM mampu menautkan instruksi bahasa bebas kosakata ke lokasi objek dalam citra, termasuk untuk ekspresi rujukan (*referring expression*) yang kompleks. Salah satu model *state-of-the-art* terbaru, **Rex-Omni** [@RexOmni2025], memformulasikan deteksi sebagai *next point prediction* — koordinat spasial direpresentasikan sebagai token khusus terkuantisasi 0–999, dilatih lewat *data engine* multi-tugas (grounding, *referring*, *pointing*, OCR) dan proses dua tahap (*supervised fine-tuning* pada 22 juta data + *post-training* berbasis GRPO) — mencapai performa sebanding atau melampaui detektor regresi *zero-shot* pada benchmark COCO dan LVIS.

Namun, ukuran model VLM semacam itu (orde miliaran parameter) membuatnya sulit dijalankan pada perangkat *edge* berbiaya rendah. Target penelitian ini adalah **NVIDIA Jetson Nano B01**, papan komputasi tertanam dengan CPU quad-core ARM Cortex-A57, GPU Maxwell 128-core, dan RAM **4 GB *shared*** antara CPU dan GPU — jauh di bawah kebutuhan VLM 3B-parameter dalam presisi asli (FP16/BF16, umumnya ≥6 GB). Kesenjangan RAM inilah yang menuntut kompresi model, khususnya **kuantisasi**, sebelum *deployment* menjadi mungkin. Survei komprehensif teknik efisiensi VLM untuk *edge* [@VLMEdgeSurvey2025] memetakan kuantisasi, *pruning*, dan *knowledge distillation* sebagai tiga jalur kompresi utama — penelitian ini berfokus pada jalur pertama, secara spesifik kuantisasi format **GGUF** melalui `llama.cpp`, karena arsitektur dasar Rex-Omni (Qwen2.5-VL, [@Qwen25VL2025]) sudah didukung resmi oleh `llama.cpp` — jalur konversi ke CPU ARM sudah punya preseden, tidak perlu membangun *toolchain* dari nol.

Terdapat tiga pertanyaan besar yang belum terjawab secara sistematis di literatur. **Pertama**, di antara beberapa VLM *grounding* dan *open-vocabulary detector*, model mana yang paling seimbang (*trade-off* akurasi × latensi × ukuran) untuk perangkat *edge*? Kerangka evaluasi multi-objektif yang menjawab pertanyaan serupa memang sudah divalidasi secara empiris pada perangkat *edge* [@RojasCarrasco2026; @OkutanBaykara2026; @Kong2026], tetapi diterapkan pada model klasik/ringan (regresi logistik, MLP, CNN kecil) atau detektor *closed-vocabulary* (YOLO) — belum pada model *vision-language* yang justru paling menjanjikan untuk *grounding* bahasa bebas namun paling berat secara komputasi. **Kedua**, pada level kuantisasi GGUF mana degradasi akurasi masih dapat diterima, dan **tugas mana yang paling sensitif** terhadap kompresi (deteksi, *pointing*, *visual prompting*, atau OCR)? Tinjauan sistematis kuantisasi arsitektur *transformer* ringan untuk *edge* [@Maulana2026] menegaskan bahwa kuantisasi agresif dapat merusak akurasi mekanisme atensi secara signifikan — namun tinjauan itu murni sintesis literatur pada domain deteksi *vocabulary* tetap, bukan eksperimen empiris pada model *grounding* lintas-tugas. Studi evaluasi kuantisasi GGUF yang paling relevan secara metodologis, @Kurt2026, mengevaluasi `llama.cpp` secara sistematis pada LLM teks-only (Llama-3.1-8B) — **belum ada studi yang memperluas evaluasi semacam itu ke VLM *grounding* multi-tugas**. **Ketiga**, bagaimana interaksi antara *fine-tuning* QLoRA (presisi 4-bit) dengan kuantisasi GGUF (presisi tinggi) memengaruhi kualitas inferensi — apakah *tuning* sebelum kompresi bisa memulihkan akurasi yang hilang?

Ketiga kesenjangan inilah yang menjadi fokus penelitian ini. Penting dicatat, penelitian ini **bukan usulan hipotetis** — desain metodologinya sudah disusun sejak Agustus 2026 dan sebagian tahapannya sudah dieksekusi dengan hasil nyata. Kalibrasi *harness* evaluasi (Fase 0, lihat Bab III §3.3) sudah mereproduksi F1@IoU0.5 Rex-Omni pada COCO `val2017` penuh (4.952 gambar berlabel) sebesar 68,16% — mendekati angka resmi paper 72,0% dengan selisih 3,84 poin yang telah diinvestigasi tuntas dan diterima sebagai pengecualian terdokumentasi (bukan diabaikan diam-diam) — dan Fase A (seleksi 5 model × 4 tugas) sudah menghasilkan matriks akurasi awal untuk 3 dari 4 tugas, dengan Rex-Omni-3B unggul konsisten di Detection (F1=0,7282) dan *Pointing* (F1=0,7647) dibanding keempat model pembanding.

## 1.2 Identifikasi Masalah

Berdasarkan desain penelitian yang sudah disusun (`desain-penelitian.md`) dan kajian literatur (Tabel 2.1 pada Bab II), masalah konkret yang diidentifikasi adalah:

1. **Pemilihan model belum sistematis lintas-tugas.** Kelima model kandidat — Rex-Omni-3B, Qwen2.5-VL-3B-Instruct [@Qwen25VL2025], YOLO-World S [@YOLOWorld2024], LocateAnything-3B [@LocateAnything2026], dan InternVL2-2B [@InternVL15] — punya arsitektur, ukuran, dan kemampuan bahasa yang sangat berbeda (dari *referring expression* penuh sampai kosakata *offline* YOLO-World), tetapi belum dievaluasi dengan protokol, dataset, sampel, dan metrik yang identik pada keempat tugas *grounding* sekaligus.

2. **Sensitivitas kompresi per-tugas belum diketahui.** Kuantisasi GGUF (Q8_0 hingga Q4_0) terbukti menimbulkan *trade-off* akurasi-efisiensi [@Maulana2026; @SmallVLMQuant2026], tetapi belum ada studi yang mengukur apakah keempat tugas *grounding* (Detection, *Pointing*, *Visual Prompting*, OCR) terdegradasi secara **sama** atau berbeda-beda pada level kompresi yang sama — padahal formulasi metrik keempatnya berbeda (Detection/VP/OCR memakai IoU box, *Pointing* memakai kecocokan titik-dalam-*mask* tanpa IoU sama sekali, lihat §2.2).

3. **Interaksi *tuning* dan kuantisasi belum diuji.** Apakah *fine-tuning* QLoRA presisi 4-bit sebelum kuantisasi GGUF dapat memulihkan sebagian akurasi yang hilang, atau kedua sumber degradasi ini bersifat independen/aditif — belum ada bukti empiris untuk model *grounding* spesifik-tugas seperti Rex-Omni.

4. **Ketahanan terhadap kondisi citra dunia nyata belum diuji.** Seluruh evaluasi Fase 0–C memakai citra "bersih" (*clean*) dari dataset benchmark — padahal kamera *edge* nyata (mis. hasil gerakan servo *pan-tilt*, sensor cahaya rendah) menghasilkan citra terdegradasi (*motion blur*, *noise*, kompresi *lossy*). Belum diketahui seberapa tahan konfigurasi model hasil Fase A–C terhadap kondisi semacam itu.

## 1.3 Research Gap

Sintesis kajian literatur (Tabel 2.1, Bab II) menunjukkan bahwa **belum ditemukan studi yang mengevaluasi kuantisasi GGUF secara sistematis, berpasangan, dan lintas-tugas pada VLM *grounding* dengan analisis statistik formal** — literatur yang ada terbelah menjadi tiga kelompok yang belum saling bertemu:

1. Kerangka evaluasi multi-objektif (akurasi × latensi × memori × energi, analisis Pareto *front*) sudah matang secara metodologis [@Kong2026; @RojasCarrasco2026; @OkutanBaykara2026], tetapi diterapkan pada model klasik/CNN/YOLO — bukan VLM *grounding* berkemampuan bahasa penuh.
2. Evaluasi kuantisasi GGUF `llama.cpp` sudah sistematis [@Kurt2026], tetapi pada LLM teks-only, bukan model multimodal dengan *encoder* visual dan empat formulasi tugas *grounding* yang berbeda.
3. Studi VLM *open-vocabulary* pada perangkat *edge* sudah ada [@Park2025], tetapi metrik yang dilaporkan terbatas (akurasi & latensi saja), presisi yang diuji terbatas (FP16 melalui TensorRT, bukan kuantisasi bit rendah GGUF/PTQ semacam GPTQ [@GPTQ2023] atau AWQ [@AWQ2023]), dan perangkat yang digunakan (Jetson AGX Orin) bukan papan berbiaya rendah yang benar-benar terbatas sumber daya seperti Jetson Nano B01.

**Research gap** yang diidentifikasi: belum tersedia evaluasi empiris sistematis **lintas-tugas** dan **berpasangan** (setiap level kuantisasi diuji pada sampel gambar yang identik) terhadap degradasi akurasi kuantisasi GGUF pada model *vision-language grounding*, yang disertai seleksi model multi-objektif (Pareto) dan pengujian statistik formal (Wilcoxon signed-rank, koreksi Benjamini–Hochberg, uji omnibus Friedman) untuk menjawab **tugas mana yang paling sensitif** terhadap kompresi.

## 1.4 Rumusan/Pertanyaan Penelitian

Tujuh pertanyaan penelitian berikut diturunkan langsung dari `desain-penelitian.md` §3 (bukan dirumuskan ulang untuk tugas ini):

**RQ1**: Di antara 5 model yang diteliti, model mana yang paling seimbang (Pareto: akurasi × latensi × ukuran × RAM) untuk tugas *grounding* multi-tugas di perangkat *edge*?

**RQ2**: Apakah model *grounding-specialized* (Rex-Omni-3B) mengungguli VLM *general-purpose* (Qwen2.5-VL-3B) secara signifikan untuk membenarkan penggunaannya?

**RQ3**: Berapa besar *cost-of-language* VLM 3B (Rex-Omni/Qwen2.5-VL) dibandingkan detektor ringan *open-vocabulary* (YOLO-World S)?

**RQ4**: Pada level kuantisasi GGUF (Q8_0, Q5_K_M, Q4_K_M, Q4_K_S, Q4_0) mana degradasi akurasi masih dapat diterima relatif terhadap baseline FP16, dan tugas mana yang paling sensitif terhadap kompresi?

**RQ5**: Bagaimana interaksi antara *fine-tuning* QLoRA dengan kuantisasi GGUF (desain 2×2) pada model pemenang?

**RQ6**: Apakah VLM berukuran <3B (InternVL2-2B) sudah cukup untuk tugas *grounding* di perangkat *edge*, atau 3B masih diperlukan?

**RQ7**: Seberapa tahan konfigurasi *deploy* final (model pemenang, level kuantisasi & status *tuning* terpilih) terhadap kondisi citra terdegradasi yang meniru kondisi operasional kamera *edge* (*motion blur*, *noise* sensor, kompresi JPEG, pencahayaan redup)?

## 1.5 Tujuan Penelitian

Sejalan dengan ketujuh RQ di atas, tujuan penelitian ini adalah:

1. Mengevaluasi kelima model pada keempat tugas dengan protokol identik dan membangun matriks akurasi + *task coverage* (menjawab RQ1).
2. Membandingkan akurasi Rex-Omni-3B terhadap Qwen2.5-VL-3B dan YOLO-World S pada tugas yang didukung (menjawab RQ2, RQ3).
3. Mengukur dan menguji secara statistik degradasi akurasi lima level kuantisasi GGUF terhadap baseline FP16, per tugas, untuk mengidentifikasi sensitivitas tugas (menjawab RQ4).
4. Melakukan studi interaksi 2×2 (*Tuning* vs Kuantisasi) pada model pemenang untuk mengukur efisiensi *recovery* akurasi (menjawab RQ5).
5. Membandingkan kinerja InternVL2-2B untuk menentukan kebutuhan ukuran minimum model (menjawab RQ6).
6. Mengukur ketahanan akurasi konfigurasi *deploy* final terhadap empat jenis degradasi citra umum pada dua tingkat keparahan, mengacu protokol *common corruptions* [@HendrycksDietterich2019] (menjawab RQ7).

\newpage

```{=openxml}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```

# BAB II. KAJIAN TEORI

Bab ini menjabarkan landasan teori yang relevan untuk menjawab rumusan masalah pada Bab I, mencakup enam area: (1) model *vision-language grounding* yang diteliti, (2) definisi tugas & metrik, (3) kompresi model via kuantisasi GGUF, (4) evaluasi multi-objektif & Pareto *frontier*, (5) uji statistik non-parametrik untuk desain berpasangan, dan (6) ketahanan terhadap degradasi citra. Tabel 2.1 merangkum literatur kunci yang mendasari kajian ini — gabungan 5 artikel Scopus (evaluasi multi-objektif edge AI) dan literatur teknis inti proyek (arsitektur model & kuantisasi, sudah dikumpulkan sejak Fase 1 studi literatur skripsi, `article/README.md`).

**Tabel 2.1. Sintesis literatur kunci**

| Sumber | Objek/Data | Metode | Temuan utama & keterbatasan |
|---|---|---|---|
| *— Evaluasi multi-objektif edge AI (Scopus) —* | | | |
| @Kong2026 | 9 varian YOLO, 3 SoC Rockchip | Benchmark empiris (mAP, latensi, bandwidth, energi) | Latensi berkorelasi kuat dgn mAP, bukan FLOPs. *Belum mencakup VLM.* |
| @RojasCarrasco2026 | MLR/MLP/CNN kecil, 3 platform TinyML | Analisis Pareto *front* multi-objektif | Latensi–memori terkopel. *Model sangat sederhana.* |
| @Maulana2026 | 22 studi (PRISMA) | *Systematic review* kuantisasi | QAT > PTQ; atensi rentan kuantisasi agresif. *Tanpa eksperimen baru.* |
| @OkutanBaykara2026 | 8 *classifier*, data XOR | Benchmark multi-objektif | Tidak ada model universal optimal. *Data sintetis.* |
| @Park2025 | 2 detektor VLM, Jetson AGX Orin | Benchmark mIoU vs latensi (TensorRT) | *Trade-off* arsitektural nyata. *Tanpa memori/energi/kuantisasi bit-rendah.* |
| *— Fondasi teknis proyek (arXiv, lembaga riset industri) —* | | | |
| @RexOmni2025 | 3B MLLM, COCO/LVIS | *Next-point-prediction*, SFT+GRPO | Model acuan utama — koordinat token 0–999 |
| @Qwen25VL2025 | VLM 3B | *Technical report* | *Base architecture* Rex-Omni; didukung resmi `llama.cpp` |
| @LocateAnything2026 | VLM 3B, *Parallel Box Decoding* | Arsitektur non-autoregresif | Pembanding akurasi; sulit dikonversi GGUF |
| @YOLOWorld2024 | Detektor ringan (13–71M) | RepVL-PAN, *vocab offline* | Pembanding *cost-of-language* (RQ3) |
| @Kurt2026 | Llama-3.1-8B, GGUF | Evaluasi K-quant sistematis | Landasan LANGSUNG desain Fase B, diperluas ke VLM |

## 2.1 Model Vision-Language Grounding

Lima model dievaluasi dengan kebijakan kesetaraan protokol — seluruh model diuji dengan protokol, dataset, sampel, dan metrik identik pada keempat tugas; model yang secara arsitektur tidak mampu menghasilkan output untuk suatu tugas dicatat sebagai temuan *task coverage*, bukan dikeluarkan dari evaluasi [@VLMEdgeSurvey2025; @Kurt2026].

**Rex-Omni-3B** [@RexOmni2025] adalah model acuan utama — memformulasikan deteksi sebagai *next point prediction*: koordinat direpresentasikan token khusus terkuantisasi 0–999 (bukan regresi kontinu), dilatih dua tahap (SFT pada 22 juta data + *post-training* GRPO). **Qwen2.5-VL-3B-Instruct** [@Qwen25VL2025] adalah *base architecture* Rex-Omni sekaligus model pembanding berdiri sendiri — menjawab apakah *fine-tuning grounding* khusus benar-benar diperlukan dibanding VLM *general-purpose*. **YOLO-World S** [@YOLOWorld2024] adalah detektor cepat dengan kosakata di-*offline*-kan ke bobot (RepVL-PAN) — pembanding *cost-of-language*: seberapa jauh detektor tanpa pemahaman bahasa penuh bisa "meniru" kemampuan VLM. **LocateAnything-3B** [@LocateAnything2026] memakai *Parallel Box Decoding* (bukan autoregresif token-demi-token) — pembanding akurasi, tetapi arsitekturnya membuat konversi GGUF/`llama.cpp` jauh lebih sulit, sehingga ditandai tidak *GGUF-deployable* sejak awal. **InternVL2-2B** [@InternVL15] adalah pembanding batas bawah ukuran VLM (2B, bukan 3B) — menjawab RQ6.

Keempat tugas *grounding* yang dievaluasi mewakili spektrum kompleksitas berbeda: **Detection** (kotak pembatas dari nama kategori), **Pointing** (koordinat titik dari deskripsi), **Visual Prompting** (temukan *instance* sejenis dari contoh visual, bukan nama kategori — kritikal: nama kategori TIDAK pernah dikirim ke model manapun, hanya dipakai kode sebagai kunci pemetaan hasil, menjaga kesetaraan protokol), dan **OCR** (deteksi **dan** pembacaan teks). Task *keypointing* sengaja di-*drop* dari cakupan penelitian karena tidak tersedia data evaluasi resmi untuk task tersebut di `Rex-Omni-EvalData` — keterbatasan yang didokumentasikan secara eksplisit, bukan diam-diam diabaikan.

## 2.2 Definisi Tugas dan Metrik

Formula metrik divalidasi langsung ke *source code* resmi evaluasi Rex-Omni (`IDEA-Research/Rex-Omni`, `evaluation/metrics/other_metric.py`), bukan diasumsikan. Kerangka *precision*/*recall*/F1 dipakai konsisten, tetapi **aturan pencocokan berbeda menurut bentuk keluaran tiap tugas** (Tabel 2.2).

**Tabel 2.2. Aturan pencocokan per tugas**

| Tugas | Aturan pencocokan | Metrik |
|---|---|---|
| Detection | *Greedy*: tiap *ground truth* (GT) dicari prediksi ber-IoU tertinggi yang belum dipakai; *match* jika IoU ≥ 0,5 dan kategori cocok | Precision, Recall, F1@IoU0,5 |
| Visual Prompting | Sama seperti Detection (IoU box ≥ 0,5) | Precision, Recall, F1@IoU0,5 |
| OCR | Sama seperti Detection (**IoU box**, **bukan** *polygon* — terverifikasi ke anotasi eval resmi); "kategori" = string teks hasil bacaan, dinormalisasi | Precision, Recall, F1@IoU0,5 |
| Pointing | **Tidak memakai IoU sama sekali** — titik prediksi *match* jika jatuh di dalam *mask* segmentasi GT dan kategori cocok, *greedy*, tanpa ambang jarak | Precision, Recall (F1 diturunkan) |

Tidak ditemukan fungsi mAP/AP pada *source* resmi — wajar, karena keluaran VLM generatif tidak punya *confidence score* untuk disusun jadi kurva *precision-recall*; seluruh hipotesis (§1.4) karena itu dirumuskan dalam F1@IoU0,5, bukan mAP.

## 2.3 Kompresi Model: Kuantisasi GGUF

Kuantisasi mengurangi presisi numerik bobot/aktivasi model dari *floating-point* (FP16/FP32) ke representasi bit lebih rendah. **GGUF** adalah format kuantisasi `llama.cpp` yang dioptimalkan khusus untuk inferensi CPU/ARM (bukan GPU) — relevan langsung untuk target *deployment* Jetson Nano B01 yang memakai JetPack versi lama (4.6.x) sehingga jalur *runtime* Hugging Face Transformers native tidak dapat dijalankan, dan `llama.cpp` menjadi satu-satunya jalur *deployment* yang realistis. Lima level GGUF diuji: **Q8_0** (hampir *lossless*), **Q5_K_M**, **Q4_K_M** (rekomendasi umum, ~4,5 bit efektif), **Q4_K_S**, dan **Q4_0** (legacy, tanpa *k-quant*) — dibandingkan terhadap *baseline* FP16.

Evaluasi paling relevan secara metodologis, @Kurt2026, mengevaluasi seluruh keluarga kuantisasi `llama.cpp` (format *legacy* Q4_0/Q4_1/Q5_0/Q5_1/Q8_0 dan keluarga *K-quant* Q2_K–Q6_K) pada Llama-3.1-8B-Instruct, mengukur performa *downstream* (*reasoning*, *knowledge*, *instruction-following*), *perplexity*, dan *throughput* CPU. Penelitian ini **memperluas metodologi tersebut dari LLM teks-only ke VLM *grounding* multi-tugas** — perbedaan kunci: metrik keberhasilan bukan *perplexity*/*benchmark* teks, melainkan F1@IoU0,5 (atau kecocokan titik) per tugas *grounding*, dan objek yang dikuantisasi mencakup *encoder* visual, bukan cuma *decoder* bahasa.

Sebagai **Plan B** bila konversi GGUF untuk Rex-Omni gagal secara teknis (mis. akibat logika *decoding next-point* yang tidak ramah *parser* C++ `llama.cpp`, atau *mismatch encoder* visual), penelitian beralih ke ekosistem Hugging Face Transformers native memakai format **GPTQ** [@GPTQ2023] atau **AWQ** [@AWQ2023] — metodologi dan uji statistik tetap identik, hanya infrastruktur *runtime* yang bergeser.

## 2.4 Evaluasi Multi-Objektif dan Pareto Frontier

*Deployment* pada perangkat terbatas sumber daya melibatkan kriteria yang saling bersaing — akurasi, latensi, ukuran, RAM — yang jarang bisa dioptimalkan bersama [@OkutanBaykara2026]. Penelitian ini memakai fungsi utilitas ternormalisasi:

$$U(x) = w_1 \bar{A} - w_2 \bar{L} - w_3 \bar{S}$$

dengan $\bar{A}$, $\bar{L}$, $\bar{S}$ masing-masing akurasi, latensi, dan ukuran yang dinormalisasi *min-max* relatif terhadap model yang dibandingkan (0=terbaik, 1=terburuk), dan bobot *default* $w_1=0{,}5$, $w_2=0{,}3$, $w_3=0{,}2$ — konsisten dengan pendekatan *multi-criteria decision analysis* untuk pemilihan model *edge* [@RojasCarrasco2026; @OkutanBaykara2026]. Karena $U(x)$ adalah kombinasi linear berbobot-positif, model dengan $U(x)$ tertinggi otomatis selalu Pareto-optimal (sifat baku *linear scalarization*) — kolom Pareto-optimal karena itu dipakai sebagai *sanity-check*, bukan filter terpisah.

Dua syarat *eligibility* berlaku independen dari peringkat $U(x)$: (a) *task coverage* ≥ 3/4 (idealnya 4/4); (b) arsitektur *GGUF-deployable* — LocateAnything-3B otomatis tidak *eligible* walau $U(x)$-nya tinggi, karena Fase B mensyaratkan konversi GGUF. Model yang gagal salah satu syarat tetap dilaporkan penuh (menjawab RQ2/RQ3), hanya tidak dimahkotai jadi pemenang. Mengikuti preseden tiga artikel Scopus di atas — yang **tidak** memakai satu skor gabungan tunggal untuk menobatkan juara, melainkan menyajikan Pareto per-pasangan kriteria lalu tabel rekomendasi multi-baris — $U(x)$/Pareto gabungan tetap dipakai, tetapi sebagai alat pendukung satu baris rekomendasi spesifik, bukan satu-satunya bukti keputusan.

## 2.5 Uji Statistik Non-Parametrik untuk Desain Berpasangan

Karena setiap varian/level kuantisasi diuji pada **sampel gambar yang identik** (desain berpasangan), ketujuh hipotesis nol (H0₁–H0₇) diuji dengan **Wilcoxon signed-rank** (non-parametrik, data berpasangan), didahului uji normalitas **Shapiro-Wilk** untuk menentukan apakah *paired t-test* bisa dipakai sebagai alternatif. Karena terdapat beberapa perbandingan simultan (lima level kuantisasi × empat tugas), koreksi **Benjamini–Hochberg** (*false discovery rate*, FDR) diterapkan pada α=0,05.

Khusus H0₇ (sembilan kondisi berpasangan sekaligus — citra bersih + 4 jenis degradasi × 2 level keparahan, §2.6), pengujian didahului **uji omnibus Friedman** (analog non-parametrik *repeated-measures* ANOVA untuk >2 kondisi berpasangan) untuk menyaring apakah ada perbedaan signifikan secara keseluruhan, baru dilanjutkan *post-hoc* Wilcoxon per pasangan (tiap kondisi vs *baseline* bersih) dengan koreksi BH-FDR yang sama. Untuk desain interaksi 2×2 (*tuning* × kuantisasi, H0₆), dipakai **Two-Way Repeated Measures ANOVA** jika normalitas terpenuhi — efek interaksi signifikan berarti *fine-tuning* sebelum kuantisasi memulihkan sebagian akurasi yang hilang; tidak signifikan berarti kedua sumber degradasi bersifat independen/aditif.

## 2.6 Ketahanan terhadap Degradasi Citra

Protokol pengujian ketahanan (Fase D) diadaptasi dari pola *Full Factorial Design* + *Degradation Injection Module* yang sebelumnya dipakai peneliti pada proyek terpisah (*notebook* Kaggle `spatial-spectral-gmm-landcove`, klasifikasi tutupan lahan via GMM) — di sana disimulasikan kerusakan data sensor satelit (*outlier* spektral awan/bayangan) untuk menguji ketahanan algoritma *Expectation-Maximization*. Pola yang sama diadaptasi di sini dengan satu perbedaan sengaja: bukan *full factorial* silang seluruh faktor, melainkan satu faktor per skenario (jenis degradasi × level, tidak dikombinasikan silang) — demi ekonomi kuota komputasi.

Empat jenis degradasi dipilih dari 15 jenis *ImageNet-C* [@HendrycksDietterich2019] yang paling relevan dengan kondisi operasional kamera Jetson Nano dengan *mounting pan-tilt*: *motion blur* (simulasi gerakan servo re-orientasi kamera), *gaussian noise* (simulasi sensor pada cahaya rendah), *low light* (pencahayaan redup luar ruangan/malam), dan kompresi JPEG (simulasi kompresi *lossy* sebelum transmisi/penyimpanan) — masing-masing pada dua tingkat keparahan (*mild*/*severe*).

\newpage

```{=openxml}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```

# BAB III. METODE PENELITIAN

## 3.1 Data yang Diperlukan

**Model.** Kelima model diinisiasi dari Hugging Face: `IDEA-Research/Rex-Omni` (Rex-Omni-3B), `Qwen/Qwen2.5-VL-3B-Instruct`, `nvidia/LocateAnything-3B`, `OpenGVLab/InternVL2-2B`, dan `ultralytics` native (`yolov8s-worldv2.pt`) untuk YOLO-World S.

**Dataset.** Populasi: COCO `val2017` (5.000 gambar, 4.952 berlabel objek), RefCOCOg *val* (2.573), LVIS `v1_val` (19.809), ditambah VisDrone, Dense200, DocLayNet, TotalText, dan M6Doc sesuai anotasi eval resmi `Rex-Omni-EvalData` per tugas (Tabel 3.1).

**Tabel 3.1. Pemetaan tugas — dataset — eval_type resmi**

| Tugas | Deskripsi | Dataset (eval_type resmi) |
|---|---|---|
| Detection | Deteksi & lokalisasi objek dari nama kategori | COCO, LVIS, RefCOCOg (`box_eval`) |
| Pointing | Prediksi titik lokasi objek dari deskripsi | COCO, VisDrone (`point_eval`) |
| Visual Prompting | Deteksi objek sejenis dari contoh visual (box) | COCO, Dense200 (`visual_prompt_eval`) |
| OCR | Deteksi & pengenalan teks dalam gambar | TotalText, DocLayNet, M6Doc (`box_eval`, subset teks) |

**Sampling disjoint antar-fase.** Untuk menghindari bias seleksi (*double-dipping*), sampel tiap fase ditarik **disjoint** (Tabel 3.2) memakai parameter *offset* berbeda per fase — dijamin secara konstruksi kode, bukan cuma niat desain.

**Tabel 3.2. Ukuran sampel per fase (disjoint)**

| Fase | Ukuran sampel | Keterangan |
|---|---|---|
| Fase A (seleksi model) | 300 gambar/tugas | Independen dari fase lain |
| Fase B (kompresi) | 500 gambar (Det/Point/VP); 200 (OCR) | Independen |
| Fase C (tuning) | 300 gambar | Independen |
| Fase D (ketahanan) | 300 gambar, disintesis *on-the-fly* dari citra *clean* yang sama | Berpasangan per gambar (D1 vs D2–D9) |

Ukuran sampel ditentukan melalui analisis daya *a priori* untuk uji Wilcoxon signed-rank berpasangan [@Cohen1988; @Faul2007]:

$$N \geq \left(\frac{z_{1-\alpha/2}+z_{1-\beta}}{d_z}\right)^2\times\frac{\pi}{3}$$

dengan faktor π/3 ≈ 1,047 sebagai kebalikan efisiensi relatif asimtotik uji Wilcoxon terhadap uji-t berpasangan [@HodgesLehmann1956; @Noether1987]. Dengan α=0,05 dan daya 1−β=0,80, N=300 pada Fase A mampu mendeteksi efek berpasangan sekecil d_z=0,166 — di bawah ambang efek "kecil" Cohen (0,2) — sehingga memadai untuk membedakan kinerja antarmodel; ukuran ini juga melampaui preseden 200 sampel per domain pada rujukan metode komparasi [@Abdelkader2026]. Fase B memakai N=500 karena selisih antarlevel kuantisasi diperkirakan lebih kecil: untuk d_z=0,15 dibutuhkan minimal 365 sampel. Populasi berlabel: COCO val2017 4.952 gambar (3.249 untuk visual prompting), VisDrone 548, Brain Tumor 1.101, Carparts 388, HAM10000 7.470 lesi; TotalText dievaluasi seluruhnya (300 gambar).

## 3.2 Metode/Algoritma yang Digunakan

Penelitian dilaksanakan dalam **lima fase berurutan, total 74 skenario** (Tabel 3.3), dieksekusi via kernel Kaggle (*auto-detect* GPU→TPU→CPU) dengan protokol *checkpoint*/*resume* dua level: (1) level sampel — JSONL *append-only* per sampel, tahan terhadap batas waktu kernel (~12 jam); (2) level skenario — registri *append-only* (`scenario_registry.jsonl`) yang mencatat status tiap skenario, memungkinkan penambahan skenario baru belakangan tanpa mengulang yang sudah selesai.

**Tabel 3.3. Struktur lima fase penelitian**

| Fase | Kegiatan | Desain | Keluaran |
|---|---|---|---|
| 0 | Kalibrasi (1 skenario) | Rex-Omni FP16 di COCO penuh | Validasi harness vs paper (≤0,5%) |
| A | Seleksi model (20 skenario) | 5 model × 4 tugas | Matriks akurasi + pemenang Pareto |
| B | Kompresi (28 skenario) | Model pemenang × 6 level × 4 tugas | Sensitivitas kuantisasi per tugas |
| C | Tuning (16 skenario) | Desain 2×2 (tuning × kuantisasi) | Efek interaksi recovery akurasi |
| D | Ketahanan (9 skenario) | Clean + 4 jenis × 2 level degradasi | Ketahanan F1 per jenis degradasi |

**Fairness protokol**: seluruh model menerima instruksi bersemantik sama, dibungkus *chat template native* masing-masing; koordinat diparsing seragam ke format normatif `[ymin,xmin,ymax,xmax]` rentang [0,1000]; kegagalan *parsing* dicatat sebagai *failure-to-parse* (bukan dihilangkan dari perhitungan). **Analisis data** mengikuti Bab II §2.4–2.5: statistik deskriptif (*mean* ± SD, *confidence interval bootstrap* 1.000 *resample*), analisis Pareto *frontier* via $U(x)$, dan pengujian hipotesis berjenjang (Wilcoxon+BH-FDR untuk H0₁–H0₅, ANOVA dua arah untuk H0₆, Friedman+*post-hoc* Wilcoxon untuk H0₇).

**Kontinjensi (*milestone* mandiri)**: jika kuota GPU Kaggle habis sebelum Fase C/D selesai, **Fase A+B sudah cukup berdiri sendiri** sebagai satu skripsi komparasi kompresi yang *defensible* (RQ1–RQ4 terjawab penuh); Fase C & D bersifat penguat, bukan gerbang wajib.

## 3.3 Hasil Awal yang Telah Diperoleh

Berbeda dari usulan yang sepenuhnya hipotetis, dua tahap penelitian ini **sudah dieksekusi dengan hasil nyata** pada saat draf ini ditulis.

**Fase 0 (Kalibrasi).** Rex-Omni-3B FP16 dijalankan pada seluruh 4.952 gambar COCO `val2017` berlabel objek. F1@IoU0,5 *harness* mencapai **68,16%** (*precision* 68,99%, *recall* 67,36%) dibanding angka resmi paper **72,0%** — selisih 3,84 poin. Toleransi ≤0,5% yang disyaratkan desain (§8.1 `desain-penelitian.md`) **tidak terpenuhi**, tetapi investigasi menyeluruh (perbaikan agregasi *macro-average* per kategori sesuai protokol resmi paper, verifikasi parameter *generation* ke *source code* resmi, uji empiris hipotesis `max_tokens`, verifikasi visual sampel *false positive*) menunjukkan sisa gap berasal dari ketidaklengkapan anotasi GT COCO untuk kategori padat/berulang dan kecenderungan *over-generation* model pada anggaran token besar — keduanya di luar kendali *harness* evaluasi. Gap ini diterima sebagai **pengecualian terdokumentasi**, bukan diabaikan diam-diam.

**Fase A (Seleksi Model) — hasil sementara, 3 dari 4 tugas.** Tabel 3.4 menyajikan F1@IoU0,5 (Detection, Visual Prompting) dan F1 titik-dalam-*mask* (*Pointing*) pada N=300 per tugas. Tugas OCR masih berjalan pada saat draf ini ditulis (ditandai *sedang berjalan*).

**Tabel 3.4. Hasil sementara Fase A (F1, N=300/tugas)**

| Model | Detection | Pointing | Visual Prompting | OCR |
|---|---|---|---|---|
| Rex-Omni-3B | **0,7282** | **0,7647** | **0,3518** | *berjalan* |
| Qwen2.5-VL-3B | 0,6086 | 0,5166 | 0,2797 | *berjalan* |
| YOLO-World S | 0,5852 | 0,5646 | —ᵃ | —ᵃ |
| InternVL2-2B | 0,3612 | 0,3926 | ≈0ᵇ | *berjalan* |
| LocateAnything-3B | 0,0335ᶜ | 0,6404 | 0,0314ᵈ | *berjalan* |

ᵃ YOLO-World hanya menerima prompt teks (`set_classes`), tidak ada jalur box-contoh maupun pembacaan teks — temuan *task coverage* yang sah (menjawab RQ3), bukan kegagalan eksperimen.
ᵇ InternVL2-2B menghasilkan keluaran *over-generation* berupa prosa dengan skala koordinat tidak konsisten antar-sampel (rasio koordinat-maksimum terhadap dimensi gambar berkisar 0,00–10,16) — kegagalan model yang genuine, bukan bug *parser*.
ᶜ LocateAnything menunjukkan *over-generation* parah (~340 box/kategori); ᵈ demikian pula pada *Visual Prompting* (n=236, belum genap 300) — dikonfirmasi `repetition_penalty` diabaikan oleh fungsi `generate()` khusus model ini, dicatat sebagai limitasi arsitektur.

Pola awal ini konsisten dengan RQ2 dan RQ3: Rex-Omni-3B (*grounding-specialized*) unggul konsisten dibanding Qwen2.5-VL-3B (*general-purpose*) pada ketiga tugas yang sudah selesai, dan *cost-of-language* YOLO-World tampak nyata pada *Visual Prompting* (tidak mampu sama sekali) meski kompetitif pada Detection/*Pointing*. Angka-angka ini bersifat **sementara** — belum melalui uji signifikansi statistik (§2.5) dan belum genap keempat tugas — sehingga Tabel A1/A2 resmi (`desain-penelitian.md` §12.1) belum dapat diisi final. Pembaruan akan menyusul seiring kelanjutan eksekusi Fase A–D.

\newpage

```{=openxml}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```

# DAFTAR PUSTAKA

::: {#refs}
:::
