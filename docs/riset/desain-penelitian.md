# Desain & Metode Penelitian

> Dokumen pendukung mata kuliah **Metode Penelitian**.
> Disusun 2026-08-20, direvisi besar 2026-08-20 (revisi multi-model, multi-task,
> checkpoint/resume, fase A–D, serta peningkatan ketat metodologi metopen). Seluruh
> dokumen proyek mengikuti kebiasaan penulisan Bahasa Indonesia; istilah teknis yang
> lazim berbahasa Inggris (mAP, GGUF, Wilcoxon, dsb.) tetap ditulis asli.

---

## 1. Latar Belakang Masalah

Model *Vision-Language* (VLM) telah menjadi pendekatan utama untuk tugas *grounding* /
deteksi objek berbasis bahasa alami. Namun, ukuran model yang besar (orde miliaran
parameter) membuatnya sulit dijalankan pada perangkat *edge* seperti *NVIDIA Jetson
Nano B01* yang memiliki keterbatasan RAM (4 GB, *shared* CPU+GPU) dan daya komputasi
CPU ARM Cortex-A57.

Ada tiga pertanyaan besar yang belum terjawab secara sistematis di literatur:

1. **Pemilihan model**: di antara beberapa VLM *grounding* dan *open-vocabulary detector*,
   model mana yang paling seimbang (trade-off akurasi × latensi × ukuran) untuk
   dijalankan di perangkat edge?
2. **Kompresi**: pada level kuantisasi GGUF (melalui `llama.cpp`) mana degradasi akurasi
   masih dapat diterima, dan **task mana yang paling sensitif** terhadap kompresi
   (detection, pointing, visual prompting, atau OCR)?
3. **Efek Interaksi**: bagaimana interaksi antara fine-tuning QLoRA (dalam presisi 4-bit)
   dengan kuantisasi GGUF (pada level kompresi tinggi) terhadap kualitas inferensi?

Studi yang sudah ada umumnya mengevaluasi kuantisasi GGUF pada LLM berbasis teks
(mis. arXiv:2601.14277) atau hanya mengukur detection. **Belum ditemukan studi yang
mengevaluasi kuantisasi GGUF secara sistematis, berpasangan, dan lintas task pada VLM
grounding dengan analisis statistik**. Kesenjangan (gap) ini yang menjadi fokus penelitian.

## 2. Model & Task yang Diteliti

### 2.1 Set Model (7 model diuji, 5 dilaporkan di tabel komparasi — diperlakukan setara)

Semua model diperlakukan **sama rata** pada protokol evaluasi — kecuali klasifikasi
*deployable Jetson Nano*:

| Model | Ukuran | Deployable Jetson Nano | Peran dalam penelitian |
|---|---|---|---|
| **Rex-Omni-3B** | 3B | ✅ GGUF | Kandidat utama (grounding-specialized, next-point-prediction) |
| **Qwen2.5-VL-3B-Instruct** | 3B | ✅ GGUF | Pembanding: apakah fine-tune grounding khusus benar-benar perlu? |
| **YOLO-World S** | ~13–71M | ✅ ringan | Pembanding cost-of-language (detector cepat, bahasa terbatas) |
| **LocateAnything-3B** | 3B | ❌ (riset saja) | Pembanding akurasi; tidak masuk Jetson karena arsitektur Parallel Box Decoding tidak punya jalur konversi GGUF. **[2026-09-26] DIPENSIUNKAN dari set aktif, digantikan InternVL3-2B (A21-A24)** -- lihat scripts/eval/models/internvl3.py |
| **InternVL2-2B** | 2B | ✅ GGUF | Pembanding batas bawah ukuran VLM. **[2026-09-27] Diwakili InternVL3-2B di tabel komparasi** (keputusan user): satu keluarga, selisih Ā 0,0075 & QC 0,0019 — dua baris yang tak terbedakan hanya menggemukkan tabel. Data A13–A16 tetap utuh. |
| **InternVL3-2B** | 2B | ✅ GGUF resmi (1,46 GB) | [2026-09-26] Pengganti LocateAnything di set aktif (A21–A24); wakil kelas 2B untuk RQ6 |

> **Kebijakan kesetaraan**: seluruh model diuji dengan **protokol, dataset, sampel, dan
> metrik yang identik** pada keempat task. Model yang secara arsitektur tidak mampu
> menghasilkan output untuk suatu task dicatat sebagai **temuan *task coverage*** (bukan
> dikeluarkan dari evaluasi) — prinsip ini mengikuti rekomendasi survei evaluasi model
> edge (arXiv:2502.07855, 2601.14277).

### 2.2 Set Task (4 task; keypointing di-drop)

| Task | Deskripsi | **Dataset yang DIPAKAI Fase A** (N=300, seed 42) | Kandidat lain di Rex-Omni-EvalData (belum dipakai) |
|---|---|---|---|
| **Detection** | Deteksi & lokalisasi objek dari nama kategori | COCO `val2017` (box) | LVIS, RefCOCOg |
| **Pointing** | Prediksi titik lokasi objek dari nama kategori | COCO `val2017` (masker segmentasi, titik-dalam-masker) | VisDrone point_eval |
| **Visual Prompting** | Deteksi objek sejenis dari contoh visual (box) | COCO `val2017` (box contoh) | Dense200 |
| **OCR** | Deteksi & pembacaan teks dalam gambar | TotalText (anotasi box eval resmi Rex-Omni) | DocLayNet, M6Doc |

> ⚠️ **[Koreksi 2026-09-27]** Versi lama tabel ini mencantumkan seluruh dataset
> Rex-Omni-EvalData per tugas seolah semuanya dipakai. Diperiksa dari `sample_id` JSONL
> A1–A24: Fase A **hanya** memakai COCO `val2017` (tiga tugas) dan TotalText (OCR).
> Kolom kanan = kandidat perluasan, bukan dataset yang sudah diuji. Domain tambahan
> A25–A40 (VisDrone, Brain Tumor, Carparts, HAM10000) untuk Tabel A3 ada di §12.1.

> **Keypointing** di-drop karena **tidak tersedia data evaluasi resmi** di
> `Rex-Omni-EvalData` (tidak tercantum di `eval_others.sh` resmi Rex-Omni). Keputusan
> ini dicatat sebagai limitasi.
>
> **Verifikasi 2026-08-20 (Claude Code)**: repo mentah `Rex-Omni-EvalData` di HF memang
> berisi `ap10k.tar.gz` (data AP-10K, animal pose), sempat terlihat kontradiktif — tapi
> setelah dicek langsung ke `evaluation/README.md` repo Rex-Omni, script resmi hanya
> punya 3 eval script: `eval_coco.sh`, `eval_lvis.sh`, `eval_others.sh` (untuk
> Dense200/DocLayNet/HierText/HumanRef/IC15/M6Doc/RefCOCOg/SROIE/TotalText/VisDrone).
> AP-10K memang tidak ada di `eval_type` manapun (box/point/visual_prompt) — jadi
> keputusan drop keypointing **terkonfirmasi benar**, bukan kesalahan.

**Detail eval_type resmi (untuk referensi saat scaffold `scripts/eval/` nanti):**
- Text-prompt → box: `eval_type=box_eval` — Dense200, DocLayNet, HierText, HumanRef,
  IC15, M6Doc, RefCOCOg_test/val, SROIE, TotalText, VisDrone
- Text-prompt → point: `eval_type=point_eval` — COCO, Dense200, HumanRef, LVIS,
  RefCOCOg_test/val, VisDrone
- Visual prompt: `eval_type=visual_prompt_eval` — COCO, Dense200, FSCD_test, LVIS, VisDrone
- "OCR" di tabel atas = subset dataset teks (HierText/SROIE/TotalText/IC15/M6Doc/DocLayNet)
  yang dievaluasi lewat `box_eval`, bukan `eval_type` terpisah bernama "OCR".

### 2.3 Penyesuaian Prompt & Parsing Output (Fairness Protokol)

Mencegah bias arsitektur melalui standarisasi interaksi:
1. **Prompts**: Setiap model dikirimkan instruksi teks (prompt) yang sama secara semantik,
   namun dibungkus menggunakan *chat template* native model tersebut untuk memastikan
   kinerja optimal.
2. **Output Parsing**: Koordinat spasial dari model diparsing secara seragam ke format
   normatif `[ymin, xmin, ymax, xmax]` pada rentang `[0, 1000]`. Jika model gagal
   menghasilkan format spasial (misal output teks biasa akibat degradasi kuantisasi),
   maka dicatat sebagai *failure-to-parse* (IoU = 0).
3. **Resolusi**: Evaluasi menggunakan resolusi native tiap model (untuk mengukur kinerja
   asli model pada target hardware) ditambah evaluasi kontrol pada resolusi tetap
   `640x640` untuk membandingkan efisiensi murni.

## 3. Rumusan Masalah

1. **RQ1** — *(dirumuskan ulang 2026-09-27, mengikuti metode §9 poin 5)* Di antara
   model yang diteliti, model mana yang memiliki **kapabilitas tertinggi — akurasi dan
   konsistensi lintas 4 tugas *grounding* serta lintas 5 domain citra** — di antara model
   yang **layak dijalankan** di Jetson Nano (cakupan tugas ≥ 3/4 dan punya jalur deploy
   GGUF)?
2. **RQ2** — Apakah model *grounding-specialized* (Rex-Omni-3B) mengungguli VLM
   general-purpose (Qwen2.5-VL-3B) secara signifikan untuk membenarkan penggunaannya?
3. **RQ3** — Berapa besar *cost-of-language* VLM 3B (Rex-Omni / Qwen2.5-VL) dibandingkan
   detector ringan open-vocabulary (YOLO-World S)?
4. **RQ4** — Pada level kuantisasi GGUF (Q8_0, Q5_K_M, Q4_K_M, Q4_K_S, Q4_0) mana
   degradasi akurasi masih dapat diterima relatif terhadap baseline FP16, dan **task mana
   yang paling sensitif** terhadap kompresi?
5. **RQ5** — Seberapa besar *fine-tuning* QLoRA pada level Q4_K_M memulihkan akurasi
   yang hilang akibat kuantisasi GGUF, dibandingkan Q4_K_M tanpa *tuning* (per task)?
6. **RQ6** — Apakah VLM kelas 2B (InternVL3-2B, mewakili keluarga InternVL — lihat §2.1)
   sudah cukup untuk tugas grounding di perangkat edge, atau kelas 3B masih diperlukan?
7. **RQ7** — [BARU 2026-09-10] Seberapa tahan (*robust*) konfigurasi deploy final (model
   pemenang, level kuantisasi & status *tuning* terpilih dari Fase B/C) terhadap kondisi
   citra terdegradasi yang meniru kondisi operasional kamera edge (*motion blur* dari
   gerakan *pan-tilt*, *noise* sensor cahaya rendah, kompresi JPEG, pencahayaan redup) di
   dunia nyata?

## 4. Tujuan Penelitian

1. Mengevaluasi kelima model pada keempat task dengan protokol identik dan membangun
   matriks akurasi + *task coverage* (menjawab RQ1).
2. Membandingkan akurasi Rex-Omni-3B terhadap Qwen2.5-VL-3B dan YOLO-World S pada
   task yang didukung (menjawab RQ2, RQ3).
3. Mengukur dan menguji secara statistik degradasi akurasi 5 level kuantisasi GGUF
   terhadap baseline FP16, per task, untuk mengidentifikasi sensitivitas task
   (menjawab RQ4).
4. Membandingkan Q4_K_M hasil *tuning* QLoRA dengan Q4_K_M tanpa *tuning* pada model
   pemenang untuk mengukur pemulihan akurasi (menjawab RQ5, tanpa klaim interaksi 2×2).
5. Membandingkan kinerja InternVL2-2B untuk menentukan kebutuhan ukuran minimum
   (menjawab RQ6).
6. [BARU 2026-09-10] Mengukur ketahanan akurasi konfigurasi deploy final terhadap 4
   jenis degradasi citra umum (*motion blur*, *gaussian noise*, pencahayaan redup,
   kompresi JPEG) pada 2 tingkat keparahan (*mild*/*severe*) mengacu pada protokol
   *common corruptions* (Hendrycks & Dietterich, 2019 — lihat §13), sebagai validasi
   tambahan kesiapan *deployment* dunia nyata di luar kondisi citra bersih (*clean*)
   yang dipakai Fase 0–C (menjawab RQ7).

## 5. Hipotesis

Hipotesis diuji secara **berpasangan** (paired) karena setiap varian/level kuantisasi
diuji pada **sampel gambar yang identik**.

- **H0₁**: Tidak ada perbedaan signifikan F1@IoU0.5 antara Rex-Omni-3B dan
  Qwen2.5-VL-3B pada Detection/RefCOCOg.
- **H0₂**: Tidak ada perbedaan signifikan F1@IoU0.5 antara varian **Q8_0** dan baseline
  **FP16** pada Detection/COCO.
- **H0₃**: Tidak ada perbedaan signifikan F1@IoU0.5 antara varian **Q4_K_M** dan
  baseline **FP16** pada Detection/COCO.
- **H0₄**: Tidak ada perbedaan signifikan F1@IoU0.5 antara varian **Q4_K_M** dan
  **Q4_0** pada Detection/COCO.
- **H0₅**: Tidak ada perbedaan signifikan F1@IoU0.5 antara varian **Q4_K_M** dan
  **Q4_K_S** pada Detection/COCO.
- **H0₆′**: Untuk tiap tugas, tidak ada perbedaan signifikan F1@IoU0.5 antara
  `q4_k_m_tuned` dan `q4_k_m_untuned` (Wilcoxon berpasangan, BH-FDR m=4). Hipotesis
  interaksi 2×2 dibatalkan karena sel `fp16_tuned` tidak dijalankan.
- **H0₇**: [BARU 2026-09-10] Tidak ada perbedaan signifikan F1@IoU0.5 antara kondisi
  citra bersih (*clean*, D1) dan tiap kondisi citra terdegradasi (D2–D9: 4 jenis
  degradasi × 2 level keparahan) pada konfigurasi deploy final (model pemenang,
  level kuantisasi & status *tuning* terpilih).

H1 adalah negasi dari masing-masing H0. Pengujian menggunakan **Wilcoxon signed-rank**
(non-parametrik, data berpasangan) dengan konfirmasi normalitas (Shapiro-Wilk) untuk
menentukan apakah **paired t-test** dapat digunakan sebagai alternatif. Koreksi
**Benjamini-Hochberg (FDR)** diterapkan karena terdapat beberapa perbandingan simultan
(konsisten dengan §9 poin 2 — *catatan: baris ini sebelumnya menyebut "Holm-Bonferroni",
tidak konsisten dengan §9; diperbaiki 2026-09-10 supaya seragam*).

Khusus **H0₇** (9 kondisi berpasangan sekaligus — clean + 8 kondisi terdegradasi, lebih
banyak dari H0₂–H0₅), pengujian didahului **uji omnibus Friedman** (ekivalen
non-parametrik *repeated-measures ANOVA* untuk >2 kondisi berpasangan) untuk menyaring
apakah ada perbedaan signifikan SECARA KESELURUHAN di antara ke-9 kondisi, baru
dilanjutkan *post-hoc* Wilcoxon per pasangan (vs baseline *clean* D1) dengan koreksi
BH-FDR yang sama — lihat §9 poin 7 & §12.5 (Tabel D2).

## 6. Variabel Penelitian

| Jenis | Variabel | Definisi Operasional | Satuan |
|---|---|---|---|
| **Bebas** | Model | 6 model (Rex-Omni, Qwen2.5-VL, YOLO-World, LocateAnything, InternVL2-2B, InternVL3-2B) | — |
| **Bebas** | Task | Detection, Pointing, Visual Prompting, OCR | — |
| **Bebas** | Level kuantisasi GGUF | FP16 (kontrol), Q8_0, Q5_K_M, Q4_K_M, Q4_K_S, Q4_0 | — |
| **Bebas** | [BARU 2026-09-10] Jenis & level degradasi citra | *clean* (kontrol), motion_blur, gaussian_noise, low_light, jpeg_compression × {mild, severe} — lihat §12.5 | — |
| **Terikat** | Akurasi | F1@IoU0.5, Acc@0.5, mAP | 0–1 / persen |
| **Terikat** | Latensi inferensi | Warmup (5 run) + median dari 5 run pengukuran berikutnya | detik / ms |
| **Terikat** | RAM puncak | Memori maksimum selama inferensi (sampling per 50ms) | GB |
| **Terikat** | Ukuran model | Ukuran file (GGUF / checkpoint) | GB |
| **Kontrol** | Sampel gambar | Dataset & subset identik untuk semua varian | — |
| **Kontrol** | Seed & prompt | Seed generator tetap, prompt template tetap | — |
| **Kontrol** | Resolusi gambar | Ukuran input gambar disamakan | piksel |
| **Kontrol** | Param decoding | temperature = 0.0 (deterministik) | — |

## 7. Populasi, Sampel, dan Sampling Disjoint (Bebas Bias)

**Populasi & sampel Fase A** *(dikoreksi 2026-09-30 — daftar lama memuat RefCOCOg, LVIS,
Dense200, DocLayNet, M6Doc yang TIDAK dipakai; populasi dihitung langsung oleh loader
evaluasi, bukan diketik dari ingatan)*:

| Tugas / domain | Dataset | Populasi berlabel | Sampel | Porsi |
|---|---|---|---|---|
| Detection, Pointing | COCO `val2017` | 4.952 | 300 | 6% |
| Visual Prompting | COCO `val2017` (≥2 instans/kategori) | 3.249 | 300 | 9% |
| OCR | TotalText (anotasi eval resmi Rex-Omni) | 300 | 300 | **100%** |
| Pengawasan udara | VisDrone2019-DET val | 548 | 300 | 55% |
| Pencitraan medis | Brain-tumor (Ultralytics) | 1.101 | 300 | 27% |
| Inspeksi industri | Carparts (kategori "object" dibuang) | 388 | 300 | 77% |
| Dermatologi | HAM10000 (1 gambar per lesi) | 7.470 | 300 | 4% |

Mengevaluasi SELURUH populasi diperkirakan ±336 jam GPU (dihitung dari rata-rata latensi
terukur tiap model × populasi) dibanding ±47 jam untuk N=300 — tambahan ±289 jam (±10 minggu
kuota Kaggle) tanpa mengubah kesimpulan (lihat justifikasi di bawah).

**Teknik Sampling Disjoint**: Untuk menghindari bias seleksi (*double-dipping*), sampel
yang ditarik untuk Fase A (Seleksi) harus **disjoint** (tidak beririsan) dengan sampel
untuk Fase B (Kompresi).

| Fase | Ukuran sampel per task per dataset | Status Irisan |
|---|---|---|
| **Fase A (seleksi model)** | **300 gambar** (Subset A) | Independen |
| **Fase B (kompresi pemenang)** | Detection/Pointing/VP: **500 gambar** (Subset B); OCR: **200 gambar** (Subset C) | Independen |
| **Fase C (tuning)** | 300 gambar | Independen |
| **Fase D (ketahanan degradasi)** [BARU 2026-09-10] | **300 gambar** (Subset D, Detection/COCO) — degradasi disintesis *on-the-fly* dari gambar CLEAN yang sama (bukan dataset terpisah), jadi perbandingan D1 vs D2–D9 otomatis **berpasangan per gambar** | Independen (subset gambar sumbernya beda dari A/B/C) |

**Justifikasi Ukuran Sampel (analisis daya *a priori*)** *(ditulis ulang 2026-09-30 —
versi lama tanpa rujukan, menyebut d_z = 0,15 sebagai efek "sedang" (keliru: menurut Cohen
0,2 = kecil), dan membela N = 300 hanya dengan "efek diasumsikan sedikit lebih besar")*:

Ukuran sampel ditentukan melalui analisis daya *a priori* untuk uji Wilcoxon signed-rank
berpasangan (Cohen, 1988; Faul dkk., 2007):

$$N \ge \left(\frac{z_{1-\alpha/2} + z_{1-\beta}}{d_z}\right)^2 \times \frac{\pi}{3}$$

dengan faktor $\pi/3 \approx 1{,}047$ sebagai kebalikan efisiensi relatif asimtotik (ARE =
$3/\pi$) uji Wilcoxon signed-rank terhadap uji-t berpasangan (Hodges & Lehmann, 1956; Noether,
1987). Dengan $\alpha = 0{,}05$ dan daya $1-\beta = 0{,}80$:

| Keperluan | Nilai |
|---|---|
| **Efek terkecil yang terdeteksi dgn N = 300 (Fase A)** | **$d_z = 0{,}166$** — di bawah ambang efek "kecil" Cohen (0,2) |
| N minimum utk $d_z = 0{,}20$ (efek kecil Cohen) | 206 |
| N minimum utk $d_z = 0{,}15$ | 365 → alasan **N = 500 di Fase B** (selisih antarlevel kuantisasi diperkirakan kecil) |
| Preseden metode rujukan | Abdelkader (2026): **200 sampel per domain** — N = 300 melampauinya |

Pengecekan (bukan "daya pasca-hoc", yang sebaiknya dihindari): efek berpasangan TERKECIL yang
teramati di Fase A adalah $d_z = 0{,}309$ (Rex-Omni vs Qwen2.5-VL, *visual prompting*), median
14 perbandingan 1,01 — semuanya jauh di atas batas deteksi 0,166.

Rujukan: Cohen, J. (1988). *Statistical Power Analysis for the Behavioral Sciences* (2nd ed.).
Lawrence Erlbaum. · Hodges, J. L., & Lehmann, E. L. (1956). *Annals of Mathematical Statistics*,
27(2), 324–335. doi:10.1214/aoms/1177728261 · Noether, G. E. (1987). *JASA*, 82(398), 645–647.
doi:10.1080/01621459.1987.10478478 · Faul, F., dkk. (2007). G*Power 3. *Behavior Research
Methods*, 39(2), 175–191. doi:10.3758/BF03193146 · Abdelkader, M. (2026). *Scientific Reports*,
16, 24047. doi:10.1038/s41598-026-55179-4. Pendukung: Beleites dkk. (2013) *Analytica Chimica
Acta* 760:25–33 (ukuran set uji utk estimasi kinerja model); Card dkk. (2020) *EMNLP*
9263–9274 (daya statistik perbandingan model pada set uji). Semua DOI diverifikasi Crossref;
jurnal JASA, Behavior Research Methods, Analytica Chimica Acta, Scientific Reports terindeks
Scopus (Wikidata P1156).

## 8. Teknik Pengumpulan Data & Protokol Checkpoint/Resume

### 8.1 Protokol Kalibrasi (Sanity Check)
Sebelum evaluasi subset dijalankan, pipeline evaluasi harus melalui tahap **kalibrasi**:
menjalankan model Rex-Omni-3B FP16 pada dataset COCO penuh dan memverifikasi bahwa
akurasi yang diperoleh mereproduksi angka pada paper resmi dengan batas toleransi selisih
$\le 0.5\%$. Langkah ini menjamin validitas *eval-harness* sebelum ditarik subset-nya.

**⚠️ Pengecualian terdokumentasi (diputuskan 2026-09-10)**: Hasil kalibrasi aktual
**TIDAK memenuhi** toleransi $\le 0.5\%$ — selisih akhir **3.84 poin** (F1 harness=68.16%
vs paper=72.0%, lihat Tabel 0 §12.0 untuk angka & kronologi lengkap). Keputusan tetap
**melanjutkan ke Fase A** diambil dengan justifikasi berikut, bukan karena toleransi
diam-diam diabaikan:

1. **Investigasi menyeluruh, bukan asumsi**: gap awal 10.58 poin (micro-average keliru)
   berhasil ditutup ke 3.41 poin lewat perbaikan nyata (agregasi macro-average per
   kategori, sesuai protokol resmi paper). Sisa avenue teknis (strategi *prompting*,
   *confidence threshold*, parameter *generation* — `repetition_penalty`/`top_p`/
   `top_k`/`max_tokens`, *post-processing*/NMS) SEMUA sudah diverifikasi satu-satu
   langsung ke *source code* resmi GitHub `IDEA-Research/Rex-Omni` — tidak ditemukan
   lagi perbedaan konkret yang bisa diperbaiki di harness.
2. **Akar penyebab sisa gap teridentifikasi, di luar kendali harness**: verifikasi
   VISUAL (gambar asli COCO + kotak prediksi vs GT) menunjukkan mayoritas *false
   positive* residual adalah (a) objek asli yang memang ada tapi tidak dilabeli GT COCO
   (ketidaklengkapan anotasi utk kategori padat/berulang — chair, book, bench, dst,
   fenomena yang sudah dikenal di literatur COCO) dan (b) pola *large-box prediction*
   yang diakui eksplisit sebagai kegagalan umum MLLM oleh paper Rex-Omni sendiri §5.3.
   Keduanya bukan cacat implementasi harness.
3. **Uji empiris eksplisit dilakukan, bukan cuma diasumsikan**: hipotesis `max_tokens`
   terlalu kecil diuji langsung (re-run penuh dgn `max_tokens=4096`) — hasilnya
   membuktikan hipotesis itu SALAH (TP/FN identik, gap malah melebar), bukan dibiarkan
   sebagai kemungkinan yang tidak diuji.
4. **Perbaikan tetap dipertahankan meski merugikan angka**: `max_tokens=4096` (default
   resmi) dipertahankan walau terbukti membuat gap sedikit melebar dibanding 2048 —
   menolak godaan *post-hoc tuning* demi angka yang lebih dekat ke target.

5. **[TAMBAHAN 2026-09-13] Ukuran subset berbeda ~16×, terverifikasi dari data eval
   resmi.** Saat mengimplementasikan OCR, file anotasi eval resmi Rex-Omni ikut
   diunduh — termasuk `_annotations/box_eval/COCO.jsonl`, yang ternyata berisi
   **4.952 gambar**, sedangkan kalibrasi kita memakai **N=300** (§7). Karena metrik
   utamanya *macro-average per kategori*, kategori langka di subset 300 gambar cuma
   diwakili segelintir instance sehingga precision/recall per kategori jauh lebih
   *noisy* — dan setiap kategori itu berbobot sama dengan kategori padat. Ini
   menambah satu sumber selisih yang **struktural** (ukuran sampel), bukan cacat
   implementasi. *Catatan kejujuran*: satu hipotesis lain sempat muncul saat
   pengecekan ini — bahwa eval resmi menyertakan "kategori negatif" (kategori
   ditanyakan padahal tidak ada GT-nya, untuk menguji halusinasi) — tapi setelah
   dihitung langsung hasilnya **0 dari 14.631 kategori** yang diminta: tidak ada
   kategori negatif sama sekali, persis sama dengan protokol kita. Hipotesis itu
   dicoret, tidak dipakai sebagai justifikasi.

Kalau di masa depan ditemukan perbedaan konkret baru (mis. lewat pembaruan repo resmi
Rex-Omni atau *errata* paper), kalibrasi WAJIB diulang. Sampai saat itu, Tabel 0 dianggap
**ditutup dengan pengecualian terdokumentasi** — bukan ditutup begitu saja.

### 8.2 Protokol Checkpoint/Resume
Data dikumpulkan melalui **kernel Kaggle** (auto-detect GPU → TPU → CPU). Karena Kaggle
memiliki batas waktu run (~12 jam GPU), setiap run dirancang **resumable**:

1. Hasil ditulis **langsung** ke file JSONL *append-only* per sampel.
2. File progres (*manifest*) mencatat sample_id yang sudah selesai.
3. Checkpoint di-upload berkala ke **Kaggle Dataset privat** (setiap 25 sampel)
   lewat `kaggle datasets version -m "checkpoint <varian> <task>"`.
4. **Resume**: saat run dijalankan ulang, kernel menarik checkpoint terakhir dari
   Kaggle Dataset privat, melewati sample_id yang selesai, dan melanjutkan dari sisanya.

### 8.3 Estimasi Daya Teoretis (Tanpa Hardware)
Untuk mengimbangi tidak dieksekusinya hardware fisik, penelitian ini memasukkan
perhitungan **estimasi konsumsi daya teoretis (Watt-Hour)** berdasarkan komputasi FLOPS
model dan konstanta efisiensi target deployment: **NVIDIA Jetson Nano B01** (CPU
Cortex-A57 + GPU Maxwell 128-core, envelope 5–10W — update 2026-08-24 dari semula
ARM Cortex-A76 Raspberry Pi 5 -- rencana awal yang sudah diganti):

$$\text{Energy (Wh)} \approx \frac{\text{FLOPs/Token} \times \text{Token/detik} \times \text{W}_{\text{Nano\_TDP}}}{\text{Efisiensi teoretis}} \times \text{Latensi}$$

Perhitungan ini dicatat sebagai model teoretis pembanding dalam Bab Pembahasan skripsi.

## 9. Teknik Analisis Data

1. **Statistik deskriptif**: mean ± standar deviasi; *confidence interval* bootstrap
   (95%) dengan 1.000 resample.
2. **Koreksi FDR (False Discovery Rate)**: Menggunakan prosedur **Benjamini-Hochberg**
   untuk mengontrol FDR pada $\alpha = 0.05$ karena adanya perbandingan simultan pada
   5 level kuantisasi GGUF.
3. **Uji Normalitas**: Shapiro-Wilk untuk memutuskan antara paired t-test dan Wilcoxon.
4. **Uji Hipotesis Berpasangan**: Wilcoxon signed-rank + effect size matched rank-biserial.
5. **Aturan Keputusan Komparasi Model — metode dua bagian** *(direvisi total 2026-09-27,
   menggantikan $U(x)$ min-max; rujukan & alasan lengkap: `docs/riset/rujukan-teknik-komparasi.md`)*

   Diadopsi dari **Abdelkader (2026, *Scientific Reports* 16:24047,
   doi:10.1038/s41598-026-55179-4)** — benchmark 9 VLM di 5 domain yang memilih model
   dengan skor gabungan kapabilitas lalu memisahkan kelayakan deploy ke tabel tier.

   **Kenapa $U(x) = w_1\bar{A} - w_2\bar{L} - w_3\bar{S}$ ditinggalkan** (tiga cacat yang
   terbukti pada data Fase A sendiri, bukan dugaan):
   (a) normalisasi min-max bergantung pada HIMPUNAN model — menerapkan gerbang kelayakan
   lebih dulu saja sudah membalik peringkat (Qwen2.5-VL turun dari peringkat 3 ke 4,
   InternVL2 naik ke 2) tanpa satu pun angka ukur berubah (*rank reversal*,
   García-Cascales & Lamata 2012); (b) Ā dirata-rata hanya atas tugas yang didukung,
   sehingga YOLO-World (2/4 tugas) mendapat $U(x)$ tertinggi padahal tidak layak;
   (c) bobot 0,5/0,3/0,2 tidak punya rujukan.

   **Bagian 1 — Kapabilitas (skor QC)**, dihitung per model secara MANDIRI (menambah atau
   membuang model tidak mengubah skor model lain — terbukti saat InternVL2 dikeluarkan):

   $$\text{QC} = 0{,}6\,\bar{A} + 0{,}4\,\text{Stabilitas}, \qquad \text{Stabilitas} = \frac{1}{1+\text{CV}}, \qquad \text{CV} = \frac{s}{\bar{A}}$$

   - $\bar{A}$ dan CV dihitung lintas **4 tugas** (Tabel A2b) dan lintas **5 domain**
     (Tabel A3). Tugas yang arsitektur modelnya tidak mampu dihitung **0** (bukan
     dibuang), sehingga cakupan sempit otomatis menurunkan $\bar{A}$ dan Stabilitas.
   - Bobot 0,6/0,4 = bobot Abdelkader (2026). Pembelaan utamanya analisis sensitivitas:
     bobot akurasi $w$ disapu 0–1 (21 titik) dan pemenang dilaporkan di tiap titik.
   - **Adaptasi yang disadari**: #1 memakai Stabilitas $= 1-\text{CV}$. Di data ini
     $1-\text{CV}$ bisa **negatif** (CV > 1 untuk model yang kuat di satu tugas dan
     ~0 di tugas lain; rentang CV di #1 hanya 0,135–0,673), sehingga ambang 0,6 milik #1
     tidak bisa dipindahkan. $1/(1+\text{CV})$ monoton sama dan terbatas di (0, 1]; versi
     asli $1-\text{CV}$ tetap dilaporkan sebagai uji ketahanan.
   - CI 95% = bootstrap **bias-corrected (BC)** berpasangan, B = 1.000 (poin 1). BC dipakai
     karena F1 dirata-rata per kategori: resample kehilangan kategori langka sehingga
     distribusi bootstrap bergeser ke atas dan CI persentil biasa tidak memusat.

   **Bagian 2 — Kelayakan (gerbang, bukan skor)**:
   (a) *task coverage* ≥ 3/4; (b) ada **jalur deploy Jetson** (GGUF untuk VLM) —
   LocateAnything-3B (Parallel Box Decoding) otomatis gugur. **Tier latensi** (< 2 s
   *near-real-time*, 2–10 s *supervised*, > 10 s *batch*; batas dari pembahasan latensi
   #1) dilaporkan informasional karena latensi Fase A diukur di GPU Kaggle, bukan Jetson.

   **Aturan pemenang (pra-registrasi, ditetapkan SEBELUM data domain A25–A40 ada)**:

   $$x^{*} = \arg\max_{x \in \text{LOLOS}} \tfrac{1}{2}\big(\text{QC}_{\text{tugas}}(x) + \text{QC}_{\text{domain}}(x)\big)$$

   Selama Tabel A3 belum lengkap, keputusan sementara memakai $\text{QC}_{\text{tugas}}$.
   Bobot ½–½ ikut disapu 0–1 pada analisis sensitivitas.

   > **[Status 2026-09-30]** Tabel A3 tuntas kecuali sel Qwen2.5-VL × VisDrone (A40, ditahan).
   > Hasil aturan di atas tidak bergantung pada sel itu: F1-nya disapu 0–1 (tidak ditebak) dan
   > argmax tetap Rex-Omni-3B (0,5944 vs Qwen ≤ 0,5166), sehingga pemenang Fase A kini **pasti**,
   > bukan sementara. Rincian & sapuan λ: blok "Keputusan gabungan" di bawah Tabel A3.

   **Uji statistik pendukung** (Tabel A2d): Friedman per tugas (skor F1 per gambar,
   berpasangan) + Kendall W; post-hoc Wilcoxon signed-rank Rex-Omni vs tiap model lain,
   koreksi BH-FDR, ukuran efek matched-pairs rank-biserial **bertanda** (+ = Rex-Omni
   lebih baik). Catatan: #1 memakai Kruskal-Wallis/Mann-Whitney (uji sampel independen)
   padahal model-modelnya diuji pada sampel yang sama; desain ini berpasangan sehingga
   Friedman/Wilcoxon adalah keluarga uji yang tepat.

   **Pareto tetap dilaporkan sebagai gambar pendukung, bukan aturan keputusan**: pada
   Fase A, front Pareto (akurasi × latensi × ukuran) di antara model yang lolos berisi
   **keempatnya** — tidak ada yang mendominasi — sehingga Pareto sendirian tidak bisa
   memutuskan (Rojas-Carrasco & Guinaldo 2026; Okutan & Baykara 2026 tetap dirujuk untuk
   pembacaan trade-off).

   **Kendala perangkat tetap berlaku di Fase B**: keputusan deploy akhir adalah
   $x^{*}$ dengan syarat $\text{RAM}_{\text{puncak}}(x) \leq R_{\text{perangkat}} \approx 2{,}8$ GB
   (4 GB dikurangi OS headless ~1 GB dan cadangan KV-cache/runtime), diukur pada bobot GGUF
   di CPU — bukan RAM GPU FP16 Fase A.

   ⚠️ Catatan kejujuran yang harus dilaporkan apa adanya: berdasarkan ukuran GGUF resmi
   (diverifikasi 2026-09-26), kelas 3B berada di ambang kendala ini -- Qwen2.5-VL-3B
   (arsitektur dasar Rex-Omni) = 1,93 GB (Q4_K_M) + 1,34 GB (mmproj f16) = **3,27 GB,
   MELANGGAR kendala**; baru lolos bila mmproj ikut dikuantisasi ke Q8_0 (2,77 GB, nyaris
   tanpa sisa). Kelas 2B jauh lebih lega (InternVL3-2B: 1,46 GB). Kemungkinan "pemenang
   Fase A ternyata tidak lolos kendala perangkat" adalah **hasil penelitian yang sah**
   (menjawab RQ6 dari sisi kelayakan), bukan kegagalan eksperimen.

   **RAM Puncak di Fase A bersifat informasional saja** (FP16 di GPU, diukur satu proses
   per model — lihat Tabel A2a), BUKAN bagian dari QC dan BUKAN gerbang.
6. **Analisis Pemulihan Tuning (Fase C)**: Membandingkan F1 per sampel `q4_k_m_tuned`
   vs `q4_k_m_untuned` dengan Wilcoxon berpasangan dan BH-FDR (m=4); pembanding FP16
   bersifat deskriptif. Efek interaksi 2×2 tidak diuji karena sel `fp16_tuned` tidak ada.
7. **[BARU 2026-09-10] Analisis Ketahanan Degradasi (Fase D)**: Uji **Friedman**
   (non-parametrik, ekivalen *repeated-measures ANOVA* untuk data berpasangan >2 kondisi)
   sebagai uji omnibus di antara ke-9 kondisi (D1 *clean* + D2–D9 terdegradasi) untuk
   H0₇. Kalau omnibus signifikan ($p<0.05$), lanjut *post-hoc* **Wilcoxon signed-rank**
   per pasangan (tiap Di vs D1 *clean*) dengan koreksi **BH-FDR** yang sama (poin 2) —
   pola sama seperti H0₂–H0₅. Hasil dibaca **per jenis degradasi** (baris) × **level
   keparahan** (kolom) di Tabel D1/D2 (§12.5) untuk identifikasi jenis degradasi mana
   yang paling merusak akurasi (menjawab RQ7) — analog cara membaca sensitivitas task
   di Tabel B1/B2 (poin 4 di atas, RQ4).

## 10. Rencana Kerja & Contingency Plan (Milestone Mandiri)

Sebagai mitigasi risiko keterbatasan waktu atau kuota komputasi Kaggle, penelitian ini
dirancang memiliki **Milestone Mandiri**: jika kuota GPU habis sebelum Fase C selesai,
**Fase A dan Fase B sudah cukup berdiri sendiri sebagai satu skripsi komparasi kompresi
yang defensibel**.

```
[Milestone 0] Fase 0 — Kalibrasi (1 skenario)
   └─ Output: Tabel 0 (validasi harness ≤0.5% dari paper) — gerbang wajib
[Milestone 1 — Selesai 30%] Fase A — Seleksi Model (40 skenario: A1–A40)
   ├─ Output: Tabel A1 (4 tugas) + A3 (5 domain, A25–A40) + skor QC & gerbang
   │          kelayakan (§9 poin 5) → 1 pemenang
   └─ Risiko: Jika gagal, coret model non-deploy (LocateAnything) dari Fase A
[Milestone 2 — Selesai 65%] Fase B — Kompresi Pemenang (32 skenario: B1–B32)
   ├─ Output: Sensitivitas kuantisasi 6 level × 4 task + kontrol resolusi + Uji Statistik
   └─ Risiko: Jika gagal GGUF, beralih ke Plan B (GPTQ/NF4 di HF Transformers)
[Milestone 3 — Sedang dieksekusi] Fase C — Tuning QLoRA (4 skenario: C1–C4)
   └─ Output: Q4_K_M tuned vs untuned, uji berpasangan Wilcoxon + BH-FDR (tanpa ANOVA 2×2)
[Milestone 4 — Selesai 100%] Fase D — Ketahanan Degradasi & Bundle Deploy (9 skenario:
D1–D9) [BARU 2026-09-10]
   ├─ Output: Tabel D1/D2 (ketahanan F1 per jenis/level degradasi), deploy-bundle Jetson
   └─ Risiko: Jika gagal (mis. modul degradasi tidak representatif), tetap boleh
      dilaporkan sebagai limitasi — Fase A+B+C SUDAH cukup berdiri sendiri (lihat di
      bawah), Fase D murni penguat validitas eksternal, bukan gerbang wajib
```

**Total: 86 skenario** (1 + 40 + 32 + 4 + 9) lintas 5 fase *(Fase A 24 → 40 sejak
2026-09-27: +16 skenario domain A25–A40 untuk Tabel A3)* — lihat §12 untuk struktur
tabel & penomoran lengkap, §12.4 untuk protokol checkpoint agar skenario bisa
ditambah bertahap tanpa mengulang yang sudah selesai. **Fase D bersifat tambahan
(bukan gerbang wajib)** — beda dari Fase 0 (Kalibrasi) yang WAJIB lolos sebelum Fase A;
Milestone Mandiri di atas tetap berlaku identik: kalau kuota GPU habis di Fase C, skripsi
tetap defensibel tanpa Fase D (RQ1–RQ6 terjawab penuh, RQ7 dilaporkan "belum diuji" bukan
"gagal").

## 11. Limitasi, Validitas, dan Plan B (GGUF Fallback)

1. **Plan B Kuantisasi GGUF**: Jika konversi GGUF untuk Rex-Omni mengalami kegagalan teknis
   akibat decoding logika *next-point* yang tidak ramah parser `llama.cpp` C++ (atau
   mismatch vision-encoder), maka **penelitian beralih otomatis ke Plan B**: melakukan
   kompresi kuantisasi menggunakan ekosistem Hugging Face Transformers native
   (format GPTQ / AWQ / bitsandbytes NF4/INT8). Metodologi dan uji statistik tetap
   identik, hanya infrastruktur runtime yang bergeser.
2. **Generalisasi terbatas**: hasil diukur pada subset disjoint dataset dan 6 model.
3. **Deployment fisik tidak dieksekusi**; Jetson Nano B01 (dibeli 2026-08-24, menggantikan
   rencana Pi 5 — lihat `docs/panduan/jetson-nano.md`) = *future work*. Perhitungan daya
   menggunakan model teoretis (Watt-Hour). RAM target 4GB shared menjadi konteks penting:
   level kuantisasi yang layak deploy ditentukan dari `ram_peak_mb` hasil Fase B.
4. **Keypointing tidak diteliti** karena tidak tersedia data evaluasi resmi.

## 12. Struktur Tabel Pelaporan Hasil (Bab 4 Skripsi)

> Disusun 2026-09-07 (diskusi Claude Code). Kerangka tabel Bab 4 (Hasil dan Pembahasan),
> diturunkan langsung dari variabel (§6), hipotesis (§5), dan teknik analisis (§9) di atas.
> Dipecah **per fase** (bukan 1 tabel besar) karena bentuk metrik akurasi berbeda per task
> (lihat catatan di bawah) — menggabungkan semua ke satu tabel akan menyembunyikan
> perbedaan itu, bukan menjelaskannya.

> ✅ **2 keputusan yang sempat tertunda — SUDAH DIPUTUSKAN (2026-09-07)**:
> 1. **[RESOLVED — divalidasi ke source resmi]** Formula metrik Pointing & OCR sekarang
>    eksplisit di `Schema.md` §6.1: Detection & Visual Prompting pakai F1@IoU0.5 (box);
>    **Pointing TIDAK pakai IoU** — match kalau titik jatuh di dalam **mask segmentasi**
>    GT (bukan box), tetap hasilkan Precision/Recall/F1.
>
>    ⚠️ **KOREKSI 2026-09-13 (OCR): TERNYATA BOX, BUKAN POLYGON.** Poin di atas semula
>    menyatakan OCR pakai IoU **polygon** (`use_polygon_iou=True`, butuh `shapely`).
>    Saat OCR benar-benar diimplementasikan, data eval RESMI Rex-Omni dicek langsung:
>    repo `Mountchicken/Rex-Omni-EvalData` hanya punya `_annotations/box_eval/`,
>    `point_eval/`, `keypoint_eval/`, `visual_prompt_eval/` — **tidak ada
>    `polygon_eval/`**, dan `TotalText.jsonl` isinya box 4-angka. Jadi OCR di skripsi
>    ini memakai **F1@IoU0.5 box** yang sama persis dengan Detection, dan
>    **`shapely`/`polygon_iou()` TIDAK jadi dependency**. Dugaan "polygon" sebelumnya
>    berasal dari nama task `OCR_POLYGON` di dokumentasi model, bukan dari data
>    evaluasinya. Detail + sisa perbedaan protokol: `scripts/eval/datasets/ocr_totaltext.py`.
> 2. **[KEPUTUSAN]: 1 model pemenang tunggal** dibawa ke Fase B & C — **bukan** pemenang
>    berbeda per task. Dipilih dari **skor QC tertinggi di antara model yang LOLOS gerbang**
>    (Tabel A2b/A2c; setelah Tabel A3 lengkap: QC gabungan tugas + domain, §9 poin 5), dengan
>    syarat kelayakan: task coverage ≥ 3/4 dan punya jalur deploy GGUF. Model dengan coverage rendah (mis. YOLO-World kalau ternyata
>    cuma sanggup Detection) tetap dilaporkan lengkap di Fase A (menjawab RQ3,
>    cost-of-language) tapi **tidak eligible** jadi pemenang karena Fase B/C perlu diuji
>    di ke-4 task sekaligus. Tabel B1/B2/C1/C2 di bawah karena itu tidak perlu kolom
>    "Model" tambahan.

### 12.0 Tabel Fase 0 — Kalibrasi (1 skenario, gerbang wajib sebelum Fase A)

**Tabel 0: Validasi Harness vs Angka Resmi Paper** (§8.1) — diisi 2026-09-10, hasil
kernel v15 (konfigurasi harness final: macro-average per kategori, `max_tokens=4096`)

| Metrik | Angka Paper Resmi Rex-Omni | Angka Harness Kita | Selisih Absolut | Status (≤0.5%?) |
|---|---|---|---|---|
| F1@IoU0.5 (COCO val2017, 4952/4952 gambar berlabel) | 72.0% | 68.16% | 3.84 poin | ❌ |
| Precision@IoU0.5 | 76.3% | 68.99% | 7.31 poin | — |
| Recall@IoU0.5 | 68.1% | 67.36% | 0.74 poin | — |

**❌ — belum lolos toleransi ≤0.5%.** Kronologi debug (detail lengkap `.agent/HANDOFF.md`
2026-09-10, dua entri): dimulai dari gap 10.58 poin (F1=61.42%, agregasi micro-average
keliru) → **fix macro-average per kategori** (sesuai protokol resmi paper §5.1) menutup
ke gap 3.41 poin (F1=68.59%) → dicek konfigurasi *generation* vs source resmi GitHub
(`rex_omni/wrapper.py`): `repetition_penalty`/`top_p`/`top_k` ternyata SUDAH sesuai
default resmi (klaim sebaliknya di awal investigasi terbukti salah, dikoreksi), HANYA
`max_tokens=2048` yang beda dari default resmi 4096 → **di-fix ke 4096**, tapi hasilnya
**gap justru sedikit melebar ke 3.84 poin** (F1=68.16%) — TP & FN persis identik dgn
sebelum fix (recall tidak berubah sama sekali), seluruh tambahan *false positive*
(+6143) masuk kategori "hallucination" (`analyze_precision_gap.py`, tanpa korespondensi
spasial ke GT manapun) — token budget lebih besar cuma bikin model menghasilkan lebih
banyak box spurious, BUKAN memulihkan deteksi yang sebelumnya terpotong. **`max_tokens`
tetap dipertahankan di 4096** (bukan dikembalikan ke 2048) karena itu satu-satunya
konfigurasi yang BENAR secara metodologis (cocok default resmi) — mengembalikannya demi
angka yang lebih dekat ke target akan jadi *post-hoc tuning* yang tidak defensibel.

Verifikasi VISUAL (3 gambar asli COCO, kotak prediksi vs GT digambar manual, dicek
langsung) atas sampel "hallucination" FP: 2/3 contoh adalah objek ASLI yang memang ada di
gambar tapi tidak dilabeli GT (kategori dgn ketimpangan anotasi terkenal di COCO: chair,
book, bench, bottle, bird, orange, umbrella, knife, carrot — 78% dari total hallucination
FP terkonsentrasi di kategori-kategori ini), 1/3 contoh model menyatukan 2 GT jadi 1 box
besar ("*large-box prediction*", kegagalan MLLM yang diakui eksplisit di paper §5.3).
Semua avenue teknis yang bisa diverifikasi (strategi prompting, threshold sweep,
agregasi metrik, parameter *generation*, post-processing/NMS) sudah dicek satu-satu ke
source resmi — TIDAK ditemukan lagi perbedaan konkret yang bisa diperbaiki di harness.
Sisa gap 3.84 poin kemungkinan besar berasal dari kombinasi ketidaklengkapan anotasi GT
COCO (di luar kendali harness) + kecenderungan *over-generation* MLLM pada budget token
besar + kemungkinan perbedaan versi environment/library yang tidak bisa direplikasi
persis tanpa environment training asli penulis paper.

**✅ Status keputusan FINAL (2026-09-10)**: **❌ Diterima dengan pengecualian
terdokumentasi** — user mengonfirmasi lanjut ke Fase A setelah semua avenue investigasi
teknis di atas ditempuh (bukan diputuskan sepihak oleh AI, bukan diam-diam diabaikan).
Justifikasi lengkap ada di §8.1 ("Pengecualian terdokumentasi"). Fase A **resmi
DIBUKA** mulai 2026-09-10.

### 12.1 Tabel Fase A — Seleksi Model (40 skenario: A1–A40)

**Tabel A1: Matriks Akurasi & Task Coverage** (5 model ditampilkan × 4 task, N=300/task, §7)

<!-- TABEL-A1:MULAI (dihasilkan fase_a_komparasi.py --update-doc; jangan diedit manual) -->
| Model | Detection | Pointing | Visual Prompting | OCR | Cakupan |
|---|---|---|---|---|---|
| Rex-Omni-3B | 0,7282 [0,689–0,751] | 0,7647 [0,726–0,787] | 0,3518 [0,311–0,380] | 0,5694 [0,538–0,595] | 4/4 |
| Qwen2.5-VL-3B | 0,5995 [0,561–0,622] | 0,5395 [0,481–0,595]ᵈ | 0,2797 [0,224–0,313] | 0,1659 [0,148–0,185] | 4/4 |
| InternVL3-2B | 0,4674 [0,411–0,496] | 0,4596 [0,400–0,482] | 0,0120 [0,003–0,020] | 0,0007 [0,000–0,001] | 4/4 |
| YOLO-World S | 0,5852 [0,542–0,604] | 0,5646 [0,531–0,578] | — ᵃ | — ᵃ | 2/4 |
| LocateAnything-3B | 0,0335 [0,031–0,037] | 0,6404 [0,620–0,647] | 0,0347 [0,024–0,046] | 0,4182 [0,389–0,440] | 4/4 |
<!-- TABEL-A1:SELESAI -->

Angka = F1@IoU0,5 makro per kategori; kurung siku = **CI 95% bootstrap bias-corrected** (berpasangan, B = 1.000, §9 poin 1). ᵈ Sel Qwen×pointing = hasil A-fix N=173 (anggaran waktu habis; uji statistik A2d tetap memakai sel asli N=300; CI menyusul pada N=300 penuh). **InternVL2-2B tidak ditampilkan** — diwakili InternVL3-2B (§2.1; skor InternVL2: 0,3612 / 0,3926 / 0,0036 / 0,0000). Tabel dihasilkan `scripts/analysis/fase_a_komparasi.py`, jangan diketik manual.

**✅ [FASE A LENGKAP 2026-09-27] Seluruh 24 skenario N=300.** Kernel v12 menuntaskan
A21–A24 (InternVL3), kernel v13 menggenapkan A11 (236→300) dan A15 (150→300) lewat
`--resume-incomplete`. Dengan begitu **aturan kesetaraan §2.1 (N=300 untuk semua sel)
akhirnya terpenuhi** — sebelumnya dua sel itu melanggarnya. Dua angka berubah setelah
digenapkan: LocateAnything VP 0.0314→**0.0347**, InternVL2 VP 0.0001→**0.0036**
(keduanya tetap ≈0, kesimpulannya tidak berubah).

**✅ [DIISI 2026-09-14] Sinkron dari kernel v11 (selesai, status `COMPLETE`)** — seluruh
20 skenario A1–A20 kini `done` di `scenario_registry.jsonl`, termasuk keempat skenario OCR
(A4/A8/A12/A16) yang sebelumnya masih `not_implemented`/di-retry. Dihasilkan lewat
`python scripts/analysis/fase_a_tables.py --results-dir <hasil unduh Kaggle>` — angka di
atas SUDAH disesuaikan manual dari output mentah generator: (1) sel YOLO-World VP/OCR
ditulis `—` sesuai keputusan 2026-09-13 di bawah, BUKAN "(gagal semua, 300 error)" yang
dicetak generator (generator belum punya *special-case* rendering untuk
`TaskUnsupportedByModelError`, jadi hasil mentahnya masih perlu dibaca manual, lihat
`traceback` di JSONL `A19_yolo-world_visual_prompting.jsonl` yang mengonfirmasi
`TaskUnsupportedByModelError` — bukan bug baru); (2) A11/A15 (LocateAnything/InternVL2 VP)
tetap ditandai `n≠300` sesuai aturan di bawah, BELUM final.

ᶜ **Temuan baru OCR InternVL2-2B (F1=0,0000), diverifikasi dari `raw_output` mentah** —
BUKAN bug parser: model membaca isi teks dengan BENAR (kata-kata sesuai GT tercantum di
`raw_output`), tetapi tidak pernah memberi koordinat kotak sama sekali (`pred_boxes: []`)
atau memberi satu koordinat generik yang sama untuk semua kata (mis. `(0,0,100,50)`
berulang) — kegagalan *grounding* spasial murni, kemampuan baca teksnya utuh. Relevan
untuk RQ6 (apakah VLM <3B cukup) — jawabannya "tidak" khusus untuk OCR meski InternVL2-2B
kompetitif di Detection/Pointing.

ᵈ **[2026-09-27] Hasil InternVL3-2B (A21–A24, N=300 keempatnya) — hipotesis TIDAK
terbukti.** InternVL3 ditambahkan (menggantikan peran LocateAnything) salah satunya
untuk menguji apakah generasi berikutnya memperbaiki kegagalan *grounding* spasial
InternVL2. **Jawabannya tidak:**

| Tugas | InternVL2-2B | InternVL3-2B | Selisih |
|---|---|---|---|
| Detection | 0.3612 | **0.3684** | +0.007 (setara) |
| Pointing | 0.3926 | 0.3462 | **−0.046 (lebih buruk)** |
| Visual Prompting | 0.0001 | 0.0120 | keduanya ≈ 0 |
| **OCR** | 0.0000 | **0.0007** | **keduanya ≈ 0 — kegagalan TIDAK diperbaiki** |

Temuan yang tetap berharga untuk RQ6: kegagalan OCR pada kelas 2B **bukan cacat satu
checkpoint**, melainkan bertahan lintas generasi — memperkuat kesimpulan bahwa VLM <3B
belum memadai untuk tugas yang menuntut presisi lokasi. Keputusan mengganti
LocateAnything tetap benar karena alasannya *deployability* (InternVL3 punya jalur GGUF
resmi, 1,46 GB; LocateAnything tidak bisa dikonversi sama sekali), bukan akurasi.

✅ **Catatan reproduksibilitas A21 — TERJAWAB 2026-09-27.** A21 sempat dijalankan dua kali dengan seed & subset identik: Colab (torch 2.11+cu128) F1 = 0,2633; Kaggle (torch 2.7.1) F1 = 0,3684. Uji determinisme (`scripts/analysis/cek_determinisme.py`) mengulang 30 sampel pertama A21 di lingkungan resmi Kaggle (torch 2.7.1+cu126, transformers 4.51.3, 2× Tesla T4): **30/30 identik sampai kotak prediksinya**. Jadi Fase A **deterministik** di lingkungan yang sama; selisih Colab berasal dari **perbedaan versi pustaka**, bukan keacakan. Seluruh Tabel A1 dijalankan di lingkungan yang sama, sehingga perbandingannya setara. Uji ketahanan: memakai angka Colab pun, InternVL3 tetap peringkat terakhir dan pemenang tidak berubah (lihat bawah). Konsekuensi untuk eksekusi di platform lain: versi pustaka **wajib dipin** sama persis.

`—` pada sel = model tidak mampu menghasilkan output untuk task tsb — dicatat sebagai
temuan *task coverage* (§2.1 kebijakan kesetaraan), **bukan** dikecualikan dari tabel atau
dikosongkan tanpa keterangan (wajib ada catatan kaki alasan teknisnya). Setiap sel = 1
skenario (ID `A1`–`A20`, lihat §8.4 Protokol Checkpoint Level-Skenario).

> **✅ Keputusan user 2026-09-13 — perlakuan YOLO-World S pada Visual Prompting & OCR.**
> Dipertanyakan apakah menulis `—` untuk YOLO-World itu adil dibanding model lain yang
> dapat angka. Diperiksa dulu apa yang sebenarnya diterima tiap model pada Visual
> Prompting, dan hasilnya: **tidak satu pun model diberi tahu NAMA kategorinya.** Semua
> hanya menerima koordinat box contoh — Rex-Omni lewat jalur resmi `visual_prompt_boxes`,
> Qwen2.5-VL & InternVL2 sebagai teks koordinat, LocateAnything sebagai tag `<box>`.
> Nama kategori dipakai kode HANYA sebagai kunci untuk memetakan hasil kembali, tidak
> pernah dikirim ke model. Itulah isi jaminan "protokol identik" §2.1.
>
> YOLO-World satu-satunya jalur masukan vocabulary-nya adalah `set_classes(["nama
> kelas"])` — **teks**; ia secara arsitektur tidak bisa menerima koordinat. Memberinya
> nama kategori (cara termudah agar ia dapat angka) berarti menyerahkan **jawaban yang
> justru harus disimpulkan model lain dari contoh** — itu bukan membuat setara, melainkan
> memberi keunggulan tidak adil, dan angka yang keluar bukan mengukur visual prompting.
> Untuk OCR lebih tegas lagi: tidak ada decoder teks di arsitekturnya, jadi ia hanya bisa
> menandai lokasi, tidak bisa menghasilkan string bacaan yang jadi dasar pencocokan.
>
> **Keputusan: sel tetap `—`, Task Coverage YOLO-World 2/4.** Kesetaraan §2.1 berarti
> protokol/dataset/sampel/metrik yang identik, **bukan** "semua model wajib dapat angka".
> Ketidakmampuan itu sendiri adalah hasil yang menjawab **RQ3 (*cost-of-language*)*:
> detector prompt-teks yang cepat & ringan membayar dengan tidak bisa prompt-by-example
> maupun membaca teks. Alternatif "pipeline penyimpulan kategori" (beri vocabulary
> generik, pilih kelas yang box-nya paling overlap dengan contoh) dipertimbangkan dan
> **ditolak**: ia menerima daftar kandidat kelas yang tidak diterima model lain, jadi
> memindahkan ketidaksetaraan, bukan menghapusnya.

> ⚠️ **Kesetaraan yang WAJIB dipenuhi: N=300 untuk semua sel.** Ini bagian §2.1 yang
> paling mudah bocor tanpa disadari. Kernel v9 menghasilkan A15 (InternVL2 VP) n=150 dan
> A11 (LocateAnything VP) n=236 — bukan karena sampling, tapi karena keduanya jauh lebih
> lambat (36.3 & 23.8 detik/sampel vs 4.4 detik Rex-Omni) sehingga kena batas keras 2.5
> jam/skenario. Angka dari n≠300 **tidak boleh masuk tabel final**; generator tabel
> (`scripts/analysis/fase_a_tables.py`) menandainya `ᵇ(n=...)` dan memasukkannya ke daftar
> "BELUM SIAP FINAL". Dituntaskan lewat run khusus `--only A11,A15` supaya seluruh budget
> jadi milik skenario itu — tanpa `--only`, budget dibagi rata ke semua skenario pending
> dan skenario lambat akan berhenti di tengah lagi, berulang tanpa pernah tuntas.

> **[DIREVISI TOTAL 2026-09-27] Metode dua bagian (§9 poin 5)** — menggantikan Tabel A2a/A2b/A2c versi $U(x)$ min-max. Semua tabel di bawah dihasilkan `scripts/analysis/fase_a_komparasi.py` dari JSONL per sampel; Tabel A3 terisi otomatis begitu skenario A25–A40 tuntas.

<!-- TABEL-A1-RINCI:MULAI (dihasilkan fase_a_komparasi.py --update-doc; jangan diedit manual) -->
**Tabel A1-rinci — Format Rex-Omni per tugas** · Recall / Precision / F1 makro per kategori (×100) pada IoU 0,5, IoU 0,95, dan rata-rata IoU 0,50–0,95 (mIoU); N=300/sel, COCO (OCR: TotalText)


*Detection*

| Type | Model | Zero-Shot | Score Thresh. | R@0,5 | P@0,5 | F1@0,5 | R@0,95 | P@0,95 | F1@0,95 | R@mIoU | P@mIoU | F1@mIoU |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MLLM | Rex-Omni-3B | Ya | – | 68,7 | 77,4 | 72,8 | 18,9 | 21,1 | 20,0 | 51,9 | 58,3 | 54,9 |
| MLLM | Qwen2.5-VL-3B | UNK | – | 53,8 | 67,7 | 59,9 | 16,0 | 19,4 | 17,6 | 40,9 | 51,1 | 45,4 |
| Open-set detector | YOLO-World S | UNK | 0,05 | 67,0 | 52,0 | 58,5 | 15,2 | 12,5 | 13,7 | 51,6 | 40,3 | 45,2 |
| MLLM | InternVL3-2B | UNK | – | 37,6 | 61,8 | 46,7 | 12,1 | 19,7 | 15,0 | 29,6 | 48,2 | 36,7 |
| MLLM | LocateAnything-3B | UNK | – | 65,8 | 1,7 | 3,4 | 19,8 | 0,5 | 0,9 | 51,6 | 1,3 | 2,6 |

*Pointing*

| Type | Model | Zero-Shot | Score Thresh. | R@0,5 | P@0,5 | F1@0,5 | R@0,95 | P@0,95 | F1@0,95 | R@mIoU | P@mIoU | F1@mIoU |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MLLM | Rex-Omni-3B | Ya | – | 72,8 | 80,5 | 76,5 | —ᵇ | —ᵇ | —ᵇ | —ᵇ | —ᵇ | —ᵇ |
| MLLM | LocateAnything-3B | UNK | – | 68,7 | 60,0 | 64,0 | —ᵇ | —ᵇ | —ᵇ | —ᵇ | —ᵇ | —ᵇ |
| Open-set detector | YOLO-World S | UNK | 0,05 | 64,8 | 50,0 | 56,5 | —ᵇ | —ᵇ | —ᵇ | —ᵇ | —ᵇ | —ᵇ |
| MLLM | Qwen2.5-VL-3B | UNK | – | 45,0 | 67,4 | 54,0ᵈ | —ᵇ | —ᵇ | —ᵇ | —ᵇ | —ᵇ | —ᵇ |
| MLLM | InternVL3-2B | UNK | – | 36,7 | 61,6 | 46,0 | —ᵇ | —ᵇ | —ᵇ | —ᵇ | —ᵇ | —ᵇ |

*Visual Prompting*

| Type | Model | Zero-Shot | Score Thresh. | R@0,5 | P@0,5 | F1@0,5 | R@0,95 | P@0,95 | F1@0,95 | R@mIoU | P@mIoU | F1@mIoU |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MLLM | Rex-Omni-3B | Ya | – | 49,8 | 27,2 | 35,2 | 6,6 | 3,6 | 4,7 | 34,4 | 19,0 | 24,5 |
| MLLM | Qwen2.5-VL-3B | UNK | – | 22,8 | 36,3 | 28,0 | 3,9 | 6,6 | 4,9 | 15,6 | 24,9 | 19,2 |
| MLLM | LocateAnything-3B | UNK | – | 36,0 | 1,8 | 3,5 | 9,0 | 0,3 | 0,7 | 25,8 | 1,1 | 2,1 |
| MLLM | InternVL3-2B | UNK | – | 1,0 | 1,6 | 1,2 | 0,1 | 0,0 | 0,0 | 0,8 | 1,1 | 0,9 |
| Open-set detector | YOLO-World S | UNK | 0,05 | — ᵃ | — ᵃ | — ᵃ | — ᵃ | — ᵃ | — ᵃ | — ᵃ | — ᵃ | — ᵃ |

*OCR*

| Type | Model | Zero-Shot | Score Thresh. | R@0,5 | P@0,5 | F1@0,5 | R@0,95 | P@0,95 | F1@0,95 | R@mIoU | P@mIoU | F1@mIoU |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MLLM | Rex-Omni-3B | Ya | – | 57,1 | 56,8 | 56,9 | 2,4 | 2,4 | 2,4 | 38,7 | 38,7 | 38,7 |
| MLLM | LocateAnything-3B | UNK | – | 41,1 | 42,6 | 41,8 | 3,5 | 3,6 | 3,6 | 30,2 | 31,4 | 30,8 |
| MLLM | Qwen2.5-VL-3B | UNK | – | 15,6 | 17,7 | 16,6 | 0,7 | 0,8 | 0,7 | 9,8 | 11,0 | 10,4 |
| MLLM | InternVL3-2B | UNK | – | 0,1 | 0,1 | 0,1 | 0,0 | 0,0 | 0,0 | 0,0 | 0,0 | 0,0 |
| Open-set detector | YOLO-World S | UNK | 0,05 | — ᵃ | — ᵃ | — ᵃ | — ᵃ | — ᵃ | — ᵃ | — ᵃ | — ᵃ | — ᵃ |

Galat pembulatan kotak tersimpan (diukur ulang pada IoU 0,5): 8/16867 sel kategori-per-gambar berpindah; kolom IoU 0,5 memakai hitungan resmi.

ᵃ Arsitektur tidak mampu. ᵇ Pointing dicocokkan titik-dalam-masker, tidak berbasis IoU (Rex-Omni juga memakai metrik terpisah untuk pointing). Zero-Shot "UNK" = tidak dinyatakan oleh penulis model (konvensi Rex-Omni). Score Thresh. YOLO-World = ambang Fase A; hasil ambang validasi silang ada di tabel RQ3.
<!-- TABEL-A1-RINCI:SELESAI -->

<!-- TABEL-A2A-DST:MULAI (dihasilkan fase_a_komparasi.py --update-doc; jangan diedit manual) -->
**Tabel A2a — Profil Sumber Daya** · latensi = median per gambar [IQR], GPU Kaggle T4; memori diukur SATU PROSES PER MODEL

| Model | Latensi median (s) [IQR] | Bobot di disk (GB) | Bobot residen GPU (GB) | Puncak GPU (GB) | RSS host (GB) |
|---|---|---|---|---|---|
| Rex-Omni-3B | 3,67 [2,35–6,67] | 8,139 | 7,509 | 8,025 | 2,761 |
| Qwen2.5-VL-3B | 7,32 [4,29–13,45] | 7,521 | 7,509 | 7,992 | 3,085 |
| InternVL3-2B | 3,44 [1,75–6,92] | 4,192 | 4,179 | 4,270 | 2,319 |
| YOLO-World S | 0,48 [0,45–0,52] | 0,026 | 0,000 | 0,822 | 3,063 |
| LocateAnything-3B | 21,55 [5,56–42,47] | 7,796 | 7,765 | 8,331 | 3,080 |

Angka memori informasional: kendala keputusan RAM ≤ 2,8 GB diuji di Fase B pada bobot GGUF di CPU Jetson.


**Tabel A2b — Skor Kapabilitas QC (lintas 4 tugas)** · QC = 0,6·Ā + 0,4·Stabilitas, Stabilitas = 1/(1+CV)

| Rank | Model | Ā | SD | CV | Stabilitas | **QC** [CI 95%] | P(peringkat 1 di antara yang lolos) |
|---|---|---|---|---|---|---|---|
| 1 | Rex-Omni-3B | 0,6035 | 0,1880 | 0,312 | 0,762 | **0,6671** [0,650–0,676] | 100,0% |
| 2 | Qwen2.5-VL-3B | 0,3904 | 0,2019 | 0,517 | 0,659 | **0,4979** [0,481–0,508] | 0,0% |
| 3 | LocateAnything-3B | 0,2817 | 0,2999 | 1,065 | 0,484 | **0,3628** [0,356–0,365] | — |
| 4 | YOLO-World S | 0,2874 | 0,3320 | 1,155 | 0,464 | **0,3581** [0,352–0,361] | — |
| 5 | InternVL3-2B | 0,2349 | 0,2640 | 1,124 | 0,471 | **0,3293** [0,320–0,334] | 0,0% |

**Tabel A2c — Kelayakan & Tier Deploy**

| Model | Cakupan ≥ 3/4 | Jalur deploy Jetson | Tier latensi (GPU Kaggle) | Status |
|---|---|---|---|---|
| Rex-Omni-3B | ✅ 4/4 | ✅ GGUF (llama.cpp) | supervised (2-10 s) | **LOLOS — pemenang** |
| Qwen2.5-VL-3B | ✅ 4/4 | ✅ GGUF (llama.cpp) | supervised (2-10 s) | LOLOS |
| InternVL3-2B | ✅ 4/4 | ✅ GGUF resmi (1,46 GB) | supervised (2-10 s) | LOLOS |
| YOLO-World S | ❌ 2/4 | ✅ ringan (bukan GGUF) | near-real-time (< 2 s) | GUGUR — cakupan tugas < 3/4 |
| LocateAnything-3B | ✅ 4/4 | ❌ tidak ada | batch/offline (> 10 s) | GUGUR — tidak ada jalur deploy Jetson |

**Tabel A2d — Uji Statistik** · Friedman per tugas (skor F1 per gambar, berpasangan) + post-hoc Wilcoxon Rex-Omni vs model lain, BH-FDR

| Tugas | Friedman χ² (k, n) | p | Kendall W | Pembanding | p-adj BH | r rank-biserial | Signifikan? |
|---|---|---|---|---|---|---|---|
| Detection | 732,9 (5, 300) | 2.6e-157 | 0,611 | Qwen2.5-VL-3B | 1.5e-13 | 0,655 | ya |
| | | | | InternVL3-2B | 5.3e-31 | 0,921 | ya |
| | | | | YOLO-World S | 2.0e-26 | 0,800 | ya |
| | | | | LocateAnything-3B | 1.9e-49 | 1,000 | ya |
| Pointing | 295,7 (5, 300) | 9.3e-63 | 0,246 | Qwen2.5-VL-3B | 7.1e-22 | 0,829 | ya |
| | | | | InternVL3-2B | 1.1e-33 | 0,952 | ya |
| | | | | YOLO-World S | 4.1e-32 | 0,872 | ya |
| | | | | LocateAnything-3B | 1.4e-16 | 0,670 | ya |
| Visual Prompting | 501,2 (4, 300) | 2.6e-108 | 0,557 | Qwen2.5-VL-3B | 1.0e-07 | 0,381 | ya |
| | | | | InternVL3-2B | 3.1e-43 | 0,999 | ya |
| | | | | LocateAnything-3B | 1.3e-40 | 0,959 | ya |
| OCR | 627,3 (4, 300) | 1.2e-135 | 0,697 | Qwen2.5-VL-3B | 6.0e-38 | 0,923 | ya |
| | | | | InternVL3-2B | 9.2e-49 | 1,000 | ya |
| | | | | LocateAnything-3B | 5.2e-13 | 0,569 | ya |

r > 0 = Rex-Omni lebih baik per gambar. Kendall W = ukuran efek Friedman (0–1).


**Tabel A3 — Keandalan Lintas Domain (Detection)** · F1@IoU0,5, N=300/sel; QC dihitung lintas 5 domain

| Model | COCO (umum) | VisDrone (udara) | Brain Tumor (medis) | Carparts (industri) | HAM10000 (dermatologi) | Ā | CV | Stabilitas | **QC domain** [CI 95%] |
|---|---|---|---|---|---|---|---|---|---|
| Rex-Omni-3B | 0,7282 | 0,4043 | 0,0134 | 0,6725 | 0,4694 | 0,4576 | 0,618 | 0,618 | **0,5218** [0,491–0,539] |
| Qwen2.5-VL-3B | 0,5995 | 0,1111 | 0,0178 | 0,1878 | 0,7776 | 0,3388 | 0,977 | 0,506 | **0,4056** [0,391–0,416] |
| InternVL3-2B | 0,4674 | 0,0073 | 0,0065 | 0,0779 | 0,6581 | 0,2435 | 1,235 | 0,448 | **0,3251** [0,312–0,337] |
| YOLO-World S | 0,5852 | 0,2083 | 0,0000 | 0,0005 | 0,0708 | 0,1730 | 1,420 | 0,413 | **0,2691** [0,251–0,287] |
| *Baseline trivial* ᶜ | 0,0526 | 0,0000 | 0,0000 | 0,0035 | 0,3393 | — | — | — | — |
ᶜ Satu kotak seluruh gambar per kategori yang di-prompt, tanpa melokalisasi apa pun (GT yang menutupi ≥ 50% gambar otomatis cocok pada IoU 0,5). Lantai pembanding, bukan kandidat: F1 model di bawah baris ini tidak lebih baik daripada tebakan.


**Keputusan gabungan (aturan pra-registrasi)** · ½(QC tugas + QC domain) di antara model yang LOLOS; F1 sel domain yang belum tuntas disapu 0–1, bukan ditebak

| Rank | Model | QC tugas | QC domain | ½(tugas + domain) | Keterangan |
|---|---|---|---|---|---|
| 1 | Rex-Omni-3B | 0,6671 | 0,5218 | **0,5944** | **pemenang** |
| 2 | Qwen2.5-VL-3B | 0,4979 | 0,4056 | 0,4517 | — |
| 3 | InternVL3-2B | 0,3293 | 0,3251 | 0,3272 | — |
- Bobot pra-registrasi ½–½: pemenang = **Rex-Omni-3B**, PASTI — seluruh sel domain tuntas.
- Bobot tugas λ disapu 0–1 (langkah 0,05, 21 titik): Rex-Omni-3B pasti menang pada 21/21 titik (λ = 0,00–1,00).

**Sensitivitas & ketahanan**

- Bobot akurasi w disapu 0–1 (langkah 0,05, 21 titik): pemenang = Rex-Omni-3B; Rex-Omni menang pada 21/21 titik (w = 0,00–1,00).
- Stabilitas versi asli #1 (1 − CV): urutan = Rex-Omni-3B > Qwen2.5-VL-3B > LocateAnything-3B > YOLO-World S > InternVL3-2B.
- A21 memakai angka Colab (F1 deteksi 0,2633, bukan 0,3684): QC InternVL3 = 0,2924, urutan = Rex-Omni-3B > Qwen2.5-VL-3B > LocateAnything-3B > YOLO-World S > InternVL3-2B.
- Determinisme: 30/30 sampel A21 identik (TP/FP/FN & kotak) saat diulang di lingkungan resmi (2.7.1+cu126, transformers 4.51.3, Tesla T4, Tesla T4).
- Batas atas YOLO-World (F1 = 1,0 di kedua tugasnya): QC = 0,4856 — tetap di bawah Qwen2.5-VL (0,4979) dan Rex-Omni.

**RQ3 — Cost-of-language (Rex-Omni vs YOLO-World)**

| Tugas | F1 Rex-Omni | F1 YOLO-World (τ 0,05) | ΔF1 [CI 95%] | F1 YOLO-World (τ validasi silang) | ΔF1 (τ VS) | Rasio latensi |
|---|---|---|---|---|---|---|
| Detection | 0,7282 | 0,5852 | 0,1430 [0,105–0,174] | 0,6322 | 0,0960 [0,055–0,123] | 6,5× |
| Pointing | 0,7647 | 0,5646 | 0,2001 [0,170–0,243] | 0,5979 | 0,1668 [0,126–0,203] | 5,5× |

τ validasi silang 5-fold (dipilih tanpa melihat gambar yang dinilai): 0,15, 0,20. Pada τ 0,05 dump mereproduksi Tabel A1 persis.

Rasio ukuran bobot di disk: 313×.
<!-- TABEL-A2A-DST:SELESAI -->

**Catatan validitas Fase A (diperiksa ulang 2026-10-06; angka pada tabel TIDAK diubah)**

Pemeriksaan atas banyaknya nilai 0,0000 di Tabel A3 (data mentah per sampel, bukan ringkasan):

1. **Nol bukan galat hitung.** Metrik diuji (prediksi = GT → F1 1,0; kotak 3× luas GT → 0,0), GT digambar ulang dan benar, dan hanya **2 sel yang tepat nol**:
   InternVL3 × Brain Tumor (0 dari 312 objek terdeteksi; 287 prediksi salah) dan YOLO-World × Brain Tumor (0 prediksi; skor maksimum 0,002). Sel kecil lain
   (Rex 0,0134 / Qwen 0,0178 di Brain Tumor) berarti model membingkai seluruh otak, atau menjawab tidak ada (Qwen "There are none." 51/300; Rex `None` 20/300).
2. **Qwen2.5-VL: pencocokan label ketat membuang kotak diam-diam.** Adaptor mencocokkan label teks bebas dengan kategori lewat string persis; kotak berlabel lain
   tidak dihitung (bukan FP, tidak tersimpan). Terukur di COCO: 18/300 gambar kehilangan SEMUA kotak (parse_failures = 0 → bukan kotak degenerate); kehilangan
   parsial tak terukur dari data tersimpan. Skor Qwen (COCO, Pointing) = **batas bawah**. Tidak membalik pemenang: seluruh sel non-OCR Qwen harus naik ≥ +0,225
   (≈ +37% relatif di Detection COCO) agar skor gabungan menyamai Rex-Omni (0,5944).
3. **InternVL3: keluaran sering rusak dan konfigurasi tidak setara.** Gambar dengan kotak degenerate: COCO 39/300, Carparts 57/300, VisDrone 83/300; contoh keluaran
   `[[184, 156, 81 sắt, 1000]]` dan `[[224, 366, 777, ]` (koordinat terpotong/disisipi token asing). Visual Prompting dan OCR tidak menghasilkan kotak (255/300 dan 282/300
   gambar: model menolak atau hanya membaca teks). Praprosesing satu ubin 448×448 tanpa *dynamic tiling*. Praprosesing gambar sudah diperiksa benar (resize 448 + normalisasi
   ImageNet); penyebab koordinat rusak BELUM terdiagnosis. Baris InternVL3 = **batas bawah**; tidak mengubah urutan (InternVL3 terakhir pada QC tugas dan domain).
4. **YOLO-World**: ambang kepercayaan dikunci 0,05 (konfigurasi Fase A); sebagian nol di Carparts/HAM10000 adalah artefak ambang (τ = 0,001 pada 30 gambar HAM10000 menaikkan F1 0,17 → 0,45).

Tindak lanjut (butuh GPU; kuota habis s.d. 2026-10-10 00:00 UTC): jalankan ulang skenario Qwen berlabel kategori dengan keluaran mentah disimpan utk SEMUA sampel dan pelaporan label
yang tak cocok; diagnosis InternVL3 pada ±20 gambar sebelum menjalankan ulang. Skor ketat tetap dilaporkan sebagai hasil pra-registrasi; skor ternormalisasi sebagai pembanding.


### 12.2 Tabel Fase B — Sensitivitas Kuantisasi (32 skenario: B1–B32)

**Klarifikasi presisi baseline [2026-10-16].** "FP16 (baseline)" pada tabel di bawah =
**GGUF F16 via llama.cpp**, yaitu titik awal TAHAP KUANTISASI (Fase B onwards), **bukan**
float32 dan **bukan** runtime Fase A. Dua tahap presisi berbeda (sudah diverifikasi ke
source, dirinci di PDF `riset_fase A_14 October.pdf` §2.1–2.2): (a) Fase A memakai **bf16
via HF Transformers** (YOLO-World fp32) — belum ada GGUF; (b) Fase B mengkonversi bobot
pemenang ke **F16 GGUF** lalu membandingkan Q8_0…Q4_0 terhadapnya — jadi Δ degradasi di
tabel = murni efek kuantisasi, karena kedua sisi 16-bit. Cast bf16→fp16 saat konversi
bukan langkah kompresi; kesetaraan HF↔llama.cpp **diukur** (uji paritas), bukan diasumsikan.

**Tabel B1: Degradasi Akurasi per Level Kuantisasi** (model pemenang × 6 level × 4 task,
resolusi native, N per §7 — Det/Pointing/VP 500, OCR 200 — skenario B1–B24)

*[2026-10-16] N final **MENUNGGU keputusan user**: §7 (analisis daya) = 500/200 dan runner
`run_fase_b_matrix.py` mengikuti §7 (override `--n-samples`/`--n-ocr`), tetapi judul
template LaTeX `Tabel_Bab4_FaseB.tex` masih "N=500/300" — samakan sebelum run sungguhan.*

*[2026-10-16] Kolom diperbarui: R/P/F1 **absolut** per tugas (urutan kolom mengikuti
Tabel A1-rinci) menggantikan kolom Δ; degradasi per level dibaca terhadap baris
**FP16 (baseline)**. Selaras dengan template LaTeX `Tabel_Bab4_FaseB.tex`.*

| Level | Ukuran (GB) | Detection R | Detection P | Detection F1@IoU0.5 | Pointing R | Pointing P | Pointing F1 | Visual Prompting R | Visual Prompting P | Visual Prompting F1@IoU0.5 | OCR R | OCR P | OCR F1@IoU0.5 | Latensi (ms) | RAM Puncak (GB) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| FP16 (baseline) | | | | | | | | | | | | | | | |
| Q8_0 | | | | | | | | | | | | | | | |
| Q5_K_M | | | | | | | | | | | | | | | |
| Q4_K_M | | | | | | | | | | | | | | | |
| Q4_K_S | | | | | | | | | | | | | | | |
| Q4_0 | | | | | | | | | | | | | | | |

Pointing = F1 point-in-mask (tanpa IoU); Detection/VP/OCR = F1@IoU0,5 box
(Definisi P/R/F1 makro-per-kategori sama dengan Fase A, §8.1).

**Tabel B1b: Kontrol Resolusi 640×640** (skenario B25–B28 — HANYA di level kuantisasi
yang akhirnya dipilih untuk deploy, bukan full-factorial ke 6 level, demi hemat kuota
Kaggle — keputusan 2026-09-07)

*[2026-10-16] Kolom R/P/F1 absolut di kedua resolusi ditambahkan (Δ hanya untuk F1).*

| Task | R native | P native | F1 native | R 640×640 | P 640×640 | F1 640×640 | Δ (F1) | Latensi native (ms) | Latensi 640×640 (ms) |
|---|---|---|---|---|---|---|---|---|---|
| Detection | | | | | | | | | |
| Pointing | | | | | | | | | |
| Visual Prompting | | | | | | | | | |
| OCR | | | | | | | | | |

**Tabel B1c: Kuantisasi Encoder Visual (`mmproj`)** — BARU 2026-09-26, skenario B29–B32.
Diuji hanya pada level kuantisasi terpilih (bukan full-factorial), pola sama dgn B1b.

*[2026-10-16] Kolom R/P/F1 absolut di kedua varian mmproj ditambahkan (Δ hanya untuk F1).*

| Task | R mmproj FP16 | P mmproj FP16 | F1 mmproj FP16 | R mmproj Q8_0 | P mmproj Q8_0 | F1 mmproj Q8_0 | Δ (F1) | Ukuran total FP16 (GB) | Ukuran total Q8_0 (GB) | RAM puncak Q8_0 (GB) |
|---|---|---|---|---|---|---|---|---|---|---|
| Detection | | | | | | | | | | |
| Pointing | | | | | | | | | | |
| Visual Prompting | | | | | | | | | | |
| OCR | | | | | | | | | | |

**Kenapa tabel ini ada**: praktik umum (termasuk desain awal proyek ini, §3.7.2)
membiarkan encoder visual di FP16 dengan asumsi kuantisasinya merusak kualitas visual —
tetapi asumsi itu **hampir tidak pernah diuji secara empiris** di literatur VLM edge.
Padahal di perangkat 4 GB dampaknya menentukan: penghematan ~0,5 GB dari mmproj Q8_0
adalah selisih antara memenuhi dan melanggar kendala $R_{\text{perangkat}}$ (§9 poin 5).
Kalau Δ akurasinya kecil, temuan ini langsung berguna bagi praktisi; kalau besar, asumsi
lama terkonfirmasi dengan bukti — dua-duanya hasil yang layak dilaporkan.

Sel `ram_peak_mb` di Tabel B1 (bukan Tabel A2) adalah **angka penentu kelayakan Jetson
Nano 4GB** (§9 poin 5, `.agent/MEMORY.md` §Target Hardware) — level dengan `ram_peak_mb` ≤ ~2.8GB
dianggap aman deploy.

**Tabel B2: Hasil Uji Hipotesis** (H0₂–H0₅, Wilcoxon signed-rank + koreksi BH-FDR, §9 poin 2&4)

| Perbandingan | Task | Wilcoxon p | p-adj (BH-FDR) | Effect size (rank-biserial) | Signifikan? |
|---|---|---|---|---|---|
| Q8_0 vs FP16 (H0₂) | Detection | | | | |
| Q4_K_M vs FP16 (H0₃) | Detection | | | | |
| Q4_K_M vs Q4_0 (H0₄) | Detection | | | | |
| Q4_K_M vs Q4_K_S (H0₅) | Detection | | | | |
| *(ulangi 4 baris di atas untuk Pointing, Visual Prompting, OCR)* | | | | | |

Pola R/P/F1 (Tabel B1; degradasi = selisih terhadap baris FP16) + signifikansi
(Tabel B2) dibaca **antar kolom task** untuk menjawab
**RQ4**: task mana yang paling sensitif terhadap kompresi.

**Pelaksanaan teknis (kode, 2026-10-16 — diuji lokal dry-run, BELUM dieksekusi di Kaggle):**

- **Orkestrator**: `scripts/eval/run_fase_b_matrix.py` — 32 skenario lewat `run_eval.run()`
  + adapter `models/rex_omni_gguf.py` (llama-server; prompt parity HF; 4 tugas). Registry
  `scenario_registry.jsonl` (skip `done`, `--only`/`--force-retry`/`--resume-incomplete`,
  fair-share budget per skenario). Baris B25–B32 ber-"TBD" sampai `--chosen-quant-level`
  diisi setelah B1–B24 selesai.
- **Nama file hasil**: `fase_b_{level}_{dataset}_{task}[_res640][_mmprojq8].jsonl` — `level`
  memakai **ejaan file GGUF** (`q4_km`, bukan `q4_k_m` scenario_matrix; dipetakan otomatis).
- **RAM Puncak** (kolom B1/B1b/B1c): diukur per skenario (RSS total runner+anak termasuk
  llama-server, psutil) → `fase_b_resource.jsonl`. Angka Kaggle = pendukung; pembanding
  kelayakan tetap diukur di Jetson (§9 poin 5).
- **Kontrol resolusi B25–B28**: `run_eval --resize 640x640` (input di-resize, GT tetap
  dimensi asli, prediksi otomatis disamakan ruangnya; titik pointing & box contoh VP
  diskalakan; `record["input_size"]` dicatat). Arti "640×640" (stretch persegi vs
  letterbox) menunggu keputusan user sebelum run.
- **Checkpoint lintas sesi**: `restore_dir_from_kaggle` sekali di awal + sync **SELURUH
  folder hasil** tiap `--checkpoint-every` (10) sampel dan tiap akhir skenario
  (`--kaggle-dataset`). **JANGAN** memakai `KaggleCheckpoint` per-file untuk multi-skenario:
  `kaggle datasets version` mengganti isi dataset → file skenario lain TERHAPUS (jebakan
  yang sudah terdokumentasi di `run_fase_a.py::sync_dir_to_kaggle`).
- **Visualisasi**: `scripts/analysis/visualisasi_fase_b.py` — galeri per tugas, kolom =
  6 level + kontrol berdampingan (render/matching di-import dari `visualisasi_prediksi.py`,
  warna & aturan identik Fase A).
- **Kernel**: `scripts/kaggle/fase-b-gpu/` (ditulis ulang ke jalur resmi; env
  `GGUF_DATASET`/`RESULT_DATASET`/`CHOSEN_QUANT_LEVEL`/`ONLY_IDS`) & `fase-b-cpu/` (stub —
  konversi = `fase-b-convert/`). **Push Kaggle ditahan** atas instruksi user (2026-10-16).
- Celah terbuka terkait pelaporan: `scripts/analysis/stats.py` (parsing nama file fase_b &
  pasangan H04/H05) dan `pareto.py` (size/ram masih hardcode 0 — sumber baru:
  `fase_b_resource.jsonl`).

### 12.3 Tabel Fase C — Pemulihan Tuning pada Q4_K_M (4 skenario: C1–C4)

> **[KEPUTUSAN 2026-09-07] Cakupan tuning QLoRA**: tuning dilakukan **1× secara umum**
> (satu adapter QLoRA hasil tuning pada data grounding campuran), lalu adapter yang SAMA
> dievaluasi ke ke-4 task — **bukan** tuning terpisah per task (yang berarti 4× biaya
> training). Alasan: (a) hemat kuota Kaggle, (b) lebih menarik secara riset — menjawab
> "apakah tuning grounding umum cukup menggeneralisasi ke 4 task, atau perlu spesialisasi
> per task" sebagai temuan tambahan, bukan diasumsikan begitu saja.

> **[KEPUTUSAN USER 2026-10-22] Fase C hanya `q4_k_m_tuned`** (level terpilih Fase B). `fp16_tuned` dibuang; `fp16_untuned` dan `q4_k_m_untuned` DIPAKAI ULANG dari Fase B (sampel identik).
> Akibat: 4 skenario baru (bukan 16); ANOVA dua arah (H0₆) TIDAK dapat diuji karena sel 2×2 tidak lengkap -> diganti uji berpasangan Wilcoxon + BH-FDR; efek tuning dan efek kuantisasi tidak dapat dipisahkan
> (klaim "interaksi" tidak boleh dibuat; yang diklaim: persentase akurasi hilang yang dipulihkan tuning, RQ5). H0₆ perlu dirumuskan ulang lewat adendum. Syarat: uji ekuivalensi merge LoRA (kesepakatan F1 0,9492 < 0,98) harus lolos dulu.

**Tabel C1: Akurasi per Kondisi** (Rex-Omni-3B; R/P/F1@IoU0,5; N diseragamkan dgn Fase B)

| Kondisi | Det R | Det P | Det F1 | Point R | Point P | Point F1 | VP R | VP P | VP F1 | OCR R | OCR P | OCR F1 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| FP16 – Untuned (rujukan Fase B) | | | | | | | | | | | | |
| Q4_K_M – Untuned (Fase B) | | | | | | | | | | | | |
| Q4_K_M – Tuned (QLoRA) | | | | | | | | | | | | |
| Δ F1 (Tuned − Untuned, poin) | | | | | | | | | | | | |

**Tabel C2: Hasil Uji Hipotesis** (Wilcoxon signed-rank pada F1 per sampel + BH-FDR, keluarga per tugas)

| Perbandingan | Tugas | Wilcoxon p | p-adj (BH-FDR) | Effect size (rank-biserial) | Signifikan? |
|---|---|---|---|---|---|
| Q4_K_M Tuned vs Q4_K_M Untuned | Detection | | | | |
| Q4_K_M Tuned vs FP16 Untuned | Detection | | | | |
| *(ulangi 2 baris untuk Pointing, Visual Prompting, OCR)* | | | | | |

**Tabel C3: Pemulihan Akurasi dan Skor Kapabilitas (QC)** (RQ5)

| Tugas | F1 FP16 | F1 Q4_K_M Untuned | F1 Q4_K_M Tuned | Kehilangan kuantisasi (poin) | Pemulihan oleh tuning (poin) | Pemulihan (%) |
|---|---|---|---|---|---|---|
| Detection | | | | | | |
| Pointing | | | | | | |
| Visual Prompting | | | | | | |
| OCR | | | | | | |
| **QC (retensi F1 vs FP16, %)** | | | | | | |

**Tabel C4: Profil Sumber Daya Bundel Deploy**

| Konfigurasi | LLM (GB) | mmproj (GB) | Total (GB) | Latensi median (ms) | RAM puncak (GB) | Muat ≤ 2,8 GB? |
|---|---|---|---|---|---|---|
| Q4_K_M Untuned | | | | | | |
| Q4_K_M Tuned | | | | | | |

### 12.3.1 Adendum Fase C — **2026-10-24** (ditulis SEBELUM ada hasil `q4_k_m_tuned`; melengkapi keputusan 2026-10-22 di atas)

1. **Skenario.** Hanya `q4_k_m_tuned` × 4 tugas. Dijalankan sebagai ulangan skenario Fase B **B13–B16** (Q4_K_M, resolusi native, mmproj Q8_0) dengan GGUF hasil tuning pada **sampel, kode, N, dan runner yang sama** (500 Det/Pointing/VP, 200 OCR) → pasangan per sampel dengan Fase B (untuned Q4_K_M = B13–B16; FP16 = B1–B4).
2. **Adapter (K1/K2 diputuskan user 2026-10-24: "pakai sesuai aturan, eksekusi full").** QLoRA r=16, α=32 pada proyeksi LLM saja (vision tower tidak disentuh), data **COCO train2017 format deteksi** (K1 = deteksi saja; data campuran deteksi+pointing butuh kode baru dan TIDAK dikerjakan — keterbatasan yang dilaporkan), **1 epoch penuh = 14.658 langkah** (K2), seed 42, fp16, dilatih bertahap lintas sesi Kaggle T4 lewat dataset checkpoint. Data uji Pointing/VP/OCR tidak pernah dilatihkan → Fase C juga menguji **generalisasi tuning deteksi ke tugas lain** (temuan, bukan asumsi). Tak ada kebocoran: pelatihan memakai train2017, evaluasi val2017/TotalText.
3. **Jalur artefak.** adapter → gabung ke bobot dasar dalam **FP32** → turun ke **FP16 sekali** → GGUF F16 → Q4_K_M; mmproj Q8_0 dari model yang sama (vision tower tak berubah). Tokenizer/prosesor disalin dari model dasar (tokenisasi identik dengan Fase B). Skrip: `scripts/tuning/merge_adapter.py`, kernel `scripts/kaggle/fase-c-convert/`.
4. **Gerbang ekuivalensi merge.** Kriteria lama (§K5: kesepakatan F1 ≥ 0,98 DAN |ΔF1 vs GT| ≤ 0,01; merge ke bf16 → 0,9492, GAGAL) **tidak diubah dan tetap dilaporkan**. Karena jalur GGUF menggabung di FP32→FP16, kriteria SAMA diulang pada jalur itu (gambar latih yang sama) pada adapter AKHIR. Hasilnya menentukan bahasa klaim: lolos → "model tuned"; gagal → klaim dibatasi pada "model hasil merge FP32→FP16 yang dikuantisasi", bukan setara adapter.
5. **Hipotesis (menggantikan H0₆ ANOVA).** H0₆′: untuk tiap tugas, F1 per sampel `q4_k_m_tuned` = `q4_k_m_untuned` (Wilcoxon signed-rank berpasangan, dua sisi). Keluarga primer = 4 tugas, koreksi BH-FDR (m=4), α=0,05. Pembanding sekunder (deskriptif, keluarga BH sendiri): `q4_k_m_tuned` vs FP16. Ukuran efek rank-biserial bertanda. Pemulihan (%) = (F1_tuned − F1_Q4untuned)/(F1_FP16 − F1_Q4untuned) × 100, dilaporkan HANYA bila F1_FP16 − F1_Q4untuned > 0 (selisih Fase B per tugas kecil → persentase tak stabil; poin mutlak selalu dilaporkan).
6. **Tidak dapat diklaim:** interaksi tuning × kuantisasi (sel `fp16_tuned` tidak ada); efek tuning di FP16; generalisasi ke model lain.
7. **Biaya.** Pelatihan ±76 j GPU T4 (18,7 s/langkah terukur 2026-10-24) — lintas akun/minggu (kuota 30 j/pekan/akun); konversi CPU (tanpa kuota GPU); evaluasi B13–B16 ±3 j GPU.

#### 12.3.2 Adendum person-only — **2026-11-01** (ditulis SEBELUM C1–C4 dievaluasi)

1. **Koreksi data latih.** Pelatihan yang benar-benar selesai adalah **person-only**: 8.014/8.014 langkah (adapter `nxtirfan/vlm-edge-person-ckpt`), bukan 14.658 langkah campuran COCO seperti asumsi butir 2 di atas. Ini jalur demonstrasi yang disetujui user; bukan tuning grounding umum.
2. **Objek ukur.** C1–C4 mengukur **transfer/forgetting** adapter person-only pada COCO val2017 (80 kategori) dan TotalText, bukan klaim peningkatan grounding umum. F1 makro Detection akan didominasi kategori non-person yang tidak dilatih; karena itu C-7 wajib melaporkan **person vs non-person per kategori**, bukan hanya F1 makro.
3. **Gerbang merge.** Hasil akhir 0,9579 < 0,98 (GAGAL); ΔF1 vs GT 0,000 (lolos). Bahasa klaim dibatasi pada **"model hasil merge FP32→FP16 yang dikuantisasi Q4_K_M"**, bukan "adapter setara". Kriteria tidak diubah.
4. **Hipotesis dan cakupan.** H0₆′ tetap Wilcoxon berpasangan per tugas vs B13–B16 + BH-FDR (m=4), α=0,05; pembanding FP16 (B1–B4) deskriptif. Tidak ada klaim interaksi tuning × kuantisasi, efek tuning di FP16, atau generalisasi ke model lain. Temuan person vs non-person dilaporkan sebagai temuan eksploratif.
5. **Urutan eksekusi.** C-5 (kontrol ukuran) dan C-6 (eval C1–C4) boleh berjalan meski gerbang gagal, dengan bahasa klaim butir 3; C-7 dihitung setelah C-6; C-8 (butir ini) selesai sebelum C-6 dibuka; C-9 menjadi interpretasi person vs non-person.
6. **C-5 selesai (2026-11-01).** Konversi kontrol tanpa adapter: FP16 6.800,6 MB, Q4_K_M 2.104,9 MB, mmproj Q8_0 847,8 MB — identik dengan Fase B. Selisih model tuned (FP16 6.178,3; Q4_K_M 1.929,9) adalah **output head `lm_head` bertaut** (`tie_word_embeddings: true`) yang tidak ditulis ulang `save_pretrained`: ΔFP16 622,3 MB ≈ 151.936 × 2.048 × 2 byte; ΔQ4_K_M 175 MB. llama.cpp memakai `token_embd` sebagai output; ini keterbatasan konversi yang harus disebut, bukan penghematan arsitektur.

### 12.4 Protokol Checkpoint Level-Skenario (BARU, 2026-09-07)

> Motivasi: total **86 skenario** (1 kalibrasi + 40 A + 32 B + 4 C + 9 D — angka D
> ditambahkan 2026-09-10, lihat §12.5) tidak akan selesai dalam 1 sesi Kaggle (~12 jam),
> dan user mungkin baru menyadari perlu skenario tambahan (mis. level kuantisasi baru,
> resolusi lain) SETELAH sebagian sudah selesai. Checkpoint
> per-sample yang sudah ada (§8.2) cuma menangani crash **di dalam** 1 skenario — belum
> menangani "skip skenario yang sudah kelar, jalankan cuma yang baru/belum ada" **lintas**
> skenario. Protokol ini menambah 1 layer di atasnya, TANPA mengubah mekanisme §8.2.

**Dua level checkpoint**:
1. **Level sampel (sudah ada, §8.2)**: JSONL append-only + manifest per skenario —
   menangani resume kalau kernel timeout/crash di TENGAH 1 skenario.
2. **Level skenario (BARU)**: 1 file **registry skenario** (`scenario_registry.jsonl`,
   append-only, sama seperti pola checkpoint lain di proyek ini) mencatat per skenario:
   `scenario_id` (mis. `B7`), `status` (`done`/`in_progress`), `output_path` (JSONL
   hasilnya), dan `summary` (F1, latensi, dll — begitu selesai, jadi sumber langsung
   untuk isi Tabel A1/B1/C1, tidak perlu baca ulang semua JSONL sampel).

**Alur pakai** (orchestrator `run_fase_a.py` & `run_fase_b_matrix.py` **SUDAH**
mengimplementasikan skip-jika-selesai per 2026-10-16; `run_fase_c.py` masih perlu
dibuat mengikuti pola yang sama):
1. Sebelum memproses 1 skenario dalam loop (`for level in levels`/`for combo in combos`),
   cek `scenario_registry.jsonl`: kalau `scenario_id` sudah `status=done` → **skip**
   (tidak dijalankan ulang, hemat kuota).
2. Kalau belum ada / `status=in_progress` → jalankan (otomatis resume dari checkpoint
   level-sampel kalau ada sisa).
3. Setelah 1 skenario selesai → **append** baris baru ke registry (`status=done` +
   `summary`) — bukan menimpa file lama, konsisten dengan prinsip *append-only* proyek
   ini (§8.2).
4. **Menambah skenario baru**: user tinggal tambah entri ke `levels`/`combos` (atau nanti
   parameter resolusi) di orchestrator, jalankan ulang — skenario lama otomatis ke-skip
   (poin 1), cuma yang baru yang diproses. Tidak perlu hapus/reset apapun.
5. Registry di-restore di awal run & di-sync bersama **SELURUH folder hasil** ke Kaggle
   Dataset hasil run (`sync_dir_to_kaggle`, lihat `run_fase_a.py`/`run_fase_b_matrix.py`)
   — supaya "nambah skenario nanti" tetap jalan lintas sesi Kaggle. **Jangan** memakai
   `KaggleCheckpoint` per-file untuk run multi-skenario: `kaggle datasets version`
   mengganti isi dataset sehingga file skenario lain ikut terhapus (jebakan terdokumentasi
   2026-09-10).

**Implementasi**: skema `scenario_registry.jsonl` didefinisikan di `Schema.md` (bagian
baru); `run_fase_a.py` (Fase A/afix) dan `run_fase_b_matrix.py` (Fase B) sudah memakai
registry + restore/sync whole-dir penuh; `run_fase_c.py` masih perlu dibuat mengikuti
pola keduanya sebelum Fase C dieksekusi.

### 12.5 Tabel Fase D — Ketahanan Degradasi Citra (9 skenario: D1–D9) [BARU 2026-09-10]

> Diadaptasi dari pola *Full Factorial Design* + *Degradation Injection Module* pada
> notebook `spatial-spectral-gmm-landcove` (proyek terpisah milik user, klasifikasi
> *land cover* via GMM) — di situ disimulasikan kerusakan data sensor satelit (*outlier*
> spektral awan/bayangan, *missing value* MCAR) untuk menguji ketahanan algoritme EM.
> Pola yang sama diadaptasi di sini: `itertools.product` jenis×level degradasi →
> matriks skenario, dieksekusi *silent* dgn *auto-backup*, dianalisis statistik. BEDA
> dari sumbernya: bukan *full factorial* 4 faktor (²⁴), tapi **1 faktor per skenario**
> (jenis degradasi × level, TIDAK dikombinasi silang) — konsisten dengan keputusan
> "hemat kuota Kaggle" §12.2 (kontrol resolusi B1b, bukan *full-factorial* 6 level).

**Parameter Degradasi** (2 level per jenis, direduksi dari 5-level *ImageNet-C*
Hendrycks & Dietterich 2019 — lihat §13 — demi ekonomi kuota; jenis dipilih yang paling
relevan ke kondisi operasional kamera Jetson Nano + *pan-tilt*, bukan seluruh 15 jenis
*ImageNet-C*):

| Jenis Degradasi | Level *mild* | Level *severe* | Simulasi kondisi nyata |
|---|---|---|---|
| `motion_blur` | Kernel gerak-linear 9px, sudut acak | Kernel gerak-linear 21px, sudut acak | Gerakan servo *pan-tilt* saat re-orientasi kamera |
| `gaussian_noise` | σ = 0.05×255 (≈13) | σ = 0.15×255 (≈38) | Sensor IMX219 pada cahaya rendah |
| `low_light` | Kecerahan ×0.6 | Kecerahan ×0.3 | Pencahayaan redup luar ruangan/malam hari |
| `jpeg_compression` | Kualitas 50 | Kualitas 15 | Kompresi *lossy* sebelum transmisi/simpan lokal |

**Tabel D1: Ketahanan Akurasi per Kondisi** (konfigurasi deploy final — model pemenang ×
level kuantisasi & status *tuning* terpilih dari Fase B/C, N=300, Detection/COCO, §7)

| ID | Kondisi | Jenis | Level | F1@IoU0.5 | Δ vs *Clean* (D1) |
|---|---|---|---|---|---|
| D1 | *Clean* (baseline) | — | — | | — |
| D2 | Motion blur (mild) | motion_blur | mild | | |
| D3 | Motion blur (severe) | motion_blur | severe | | |
| D4 | Gaussian noise (mild) | gaussian_noise | mild | | |
| D5 | Gaussian noise (severe) | gaussian_noise | severe | | |
| D6 | Low light (mild) | low_light | mild | | |
| D7 | Low light (severe) | low_light | severe | | |
| D8 | JPEG compression (mild) | jpeg_compression | mild | | |
| D9 | JPEG compression (severe) | jpeg_compression | severe | | |

**Tabel D2: Hasil Uji Statistik** (H0₇, Friedman omnibus + *post-hoc* Wilcoxon vs D1, §9
poin 7)

| Uji | Statistik | p | p-adj (BH-FDR) | Signifikan? |
|---|---|---|---|---|
| Omnibus Friedman (9 kondisi) | | | — | |
| D2 vs D1 (motion_blur mild) | | | | |
| D3 vs D1 (motion_blur severe) | | | | |
| D4 vs D1 (gaussian_noise mild) | | | | |
| D5 vs D1 (gaussian_noise severe) | | | | |
| D6 vs D1 (low_light mild) | | | | |
| D7 vs D1 (low_light severe) | | | | |
| D8 vs D1 (jpeg_compression mild) | | | | |
| D9 vs D1 (jpeg_compression severe) | | | | |

Pola Δ (Tabel D1) dibaca **per jenis degradasi** (baris berpasangan mild/severe) untuk
identifikasi jenis paling merusak akurasi — menjawab **RQ7** dan memberi rekomendasi
praktis desain kamera/*mounting* (mis. kalau `motion_blur` paling merusak → prioritaskan
stabilisasi mekanis *pan-tilt* dibanding jenis mitigasi lain saat deployment fisik
Jetson Nano, §11 poin 3).

## 13. Referensi Kunci

- Rex-Omni: Detect Anything via Next Point Prediction (arXiv:2510.12798)
- LocateAnything: Fast and High-Quality Vision-Language Grounding (arXiv:2605.27365)
- Qwen2.5-VL Technical Report (arXiv:2502.13923)
- Which Quantization Should I Use? A Unified Evaluation of llama.cpp Quantization
  (arXiv:2601.14277) — landasan metodologi evaluasi kuantisasi
- Rethinking Small VLM Quantization: From Component-Wise Analysis to Hardware-Aware
  Edge Deployment (arXiv:2607.08029)
- **[BARU 2026-09-07]** Object detection on low-compute edge SoCs: a reproducible
  benchmark and deployment guidelines (*Scientific Reports*, Nature — Scopus-indexed,
  https://www.nature.com/articles/s41598-026-36862-y) — landasan metodologi benchmark
  reproducible di edge SoC; PDF tersimpan di `artikel/ObjectDetection-LowComputeEdgeSoC-Benchmark.pdf`.
- **[BARU 2026-09-07, sudah dibaca & tervalidasi]** Multi-Objective Evaluation of
  Lightweight AI Models on Low-Cost Edge Devices Using Pareto Fronts (*Applied Sciences*
  16(8):3679, MDPI — Scopus-indexed, https://doi.org/10.3390/app16083679) — landasan
  Tabel 6-nya (Pareto-efficient configurations) untuk pola Tabel A2c §12.1 di atas;
  `artikel/applsci-16-03679.pdf` (diunduh manual user, proteksi bot MDPI blokir fetch
  otomatis).
- **[BARU 2026-09-07, sudah dibaca]** Systematic Review of Quantization-Optimized
  Lightweight Transformer Architectures for Real-Time Fruit Ripeness Detection on Edge
  Devices (*Computers* 15(1):69, MDPI — Scopus-indexed,
  https://doi.org/10.3390/computers15010069) — Tabel 5 (kategori data ekstraksi:
  arsitektur/kuantisasi/metrik performa/hardware/dataset) memvalidasi field `Schema.md`
  sudah selaras standar lapangan; `artikel/computers-15-00069.pdf`.
- **[BARU 2026-09-07, sudah dibaca & tervalidasi]** Beyond Accuracy in AI: A
  Multi-Objective Benchmark of Inductive Bias, Robustness, Computational Efficiency, and
  Pareto-Optimal Trade-Off (*Applied Sciences* 16(10):4637, MDPI — Scopus-indexed,
  https://www.mdpi.com/2076-3417/16/10/4637) — Tabel 18/23-nya (rekomendasi multi-kriteria,
  bukan 1 skor gabungan) jadi landasan langsung pola Tabel A2c §12.1;
  `artikel/applsci-16-04637-v2.pdf`.
- **[Konteks metodologi, bukan ditambah ke `artikel/`]** TOPSIS/*weighted-sum* sebagai
  keluarga metode *multi-criteria decision analysis* — landasan konsep normalisasi §9
  poin 5 (dicari 2026-09-07, belum ketemu satu paper spesifik yang jadi rujukan utama;
  kalau perlu sitasi formal, cari buku/paper dasar TOPSIS Hwang & Yoon 1981).
- Vision-Language Models for Edge Networks: A Comprehensive Survey (arXiv:2502.07855)
- **[BARU 2026-09-10]** Hendrycks, D. & Dietterich, T. — Benchmarking Neural Network
  Robustness to Common Corruptions and Perturbations (ImageNet-C, arXiv:1903.12261) —
  landasan protokol jenis & level keparahan degradasi citra (*motion blur*, *gaussian
  noise*, *brightness*, kompresi JPEG) untuk Fase D §12.5; PDF belum diunduh ke
  `article/`, dicek via ringkasan web saat mendesain §12.5 — TODO unduh manual kalau
  perlu sitasi halaman spesifik.

Lihat daftar lengkap 29 paper di `artikel/README.md` (termasuk #29, landasan metodologi
evaluasi kuantisasi di atas, ditambahkan 2026-08-20).

---

## 14. Adendum rencana perluasan — **USULAN 2026-10-06** (belum berlaku sampai user menyetujui; tidak mengubah §1–§13)

Dasar: hasil Fase A final + pemeriksaan validitas, ukuran konversi Fase B yang terukur, dan kebutuhan makalah *special issue* VP-NAV
(`docs/riset/kelayakan-special-issue-vp-nav.md` §8–§10). Proposal metopen LaTeX sudah memuat rencana ini sebagai "rencana" (diperbarui 2026-10-06).

1. **Perbaikan validitas Fase A** (angka pra-registrasi tidak diubah): simpan `raw_output` semua sampel; catat label tak cocok; normalisasi label generik
   (aturan ditetapkan SEBELUM melihat hasil ulang) → laporkan skor ketat DAN ternormalisasi; diagnosis InternVL3 (±20 gambar).
2. **Analisis tambahan BDD100K** (Detection; strata cuaca × waktu): TIDAK masuk QC domain lima-domain dan TIDAK mengubah aturan keputusan pemenang; konsistensi pemenang dilaporkan.
3. **Fase B diperluas**: (a) level **Q3_K_M dan Q2_K** — alasan terukur: Q4_K_M 2.104,9 MB + mmproj Q8_0 847,8 MB = 2,95 GB > R ≈ 2,8 GB sebelum KV-cache/buffer
   (ukuran Q3/Q2 BELUM diukur); (b) ablasi komponen: mmproj (B29–B32) + presisi kepala embedding/output (`--output-tensor-type`/`--token-embedding-type`; matriks tertaut default Q6_K
   di llama.cpp d89651a kecuali Q8_0 — dikonfirmasi lewat histogram tipe tensor tiap GGUF); (c) eksploratif: imatrix task-aware (teks berformat Rex-Omni dari split latih/val, BUKAN uji) +
   presisi campuran terpandu sensitivitas (`--tensor-type-file`), dibandingkan secara **iso-memori** (Wilcoxon berpasangan + BH-FDR); (d) cek-silang Qwen2.5-VL (Q8_0, Q4_K_M) setelah perbaikan label.
4. **Fase D diperluas**: + kabut (ImageNet-C *fog*) dan oklusi sintetis; strata BDD100K; dijalankan di FP16 dan Q4_K_M tanpa menunggu Fase C.
5. **Metrik berorientasi navigasi** (dirumuskan sebelum evaluasi): *recall* objek kritis di koridor depan (BDD100K), *recall* objek kecil per bin ukuran (VisDrone), taksonomi galat
   (terlewat / salah lokasi / salah label / gagal parse / halusinasi) per level.
6. **Validasi fisik terbatas Jetson Nano B01**: 2–3 konfigurasi (+ batas OOM), latensi, RAM puncak, *throughput*, daya/suhu, subset paritas 50–100 gambar (GPU *cloud* vs CPU Nano).
   Menggantikan "deployment fisik = *future work*" (§11 poin 3) HANYA untuk bagian ini; kamera IMX219, ROS, pelacak, *end-to-end* tetap *future work*.
7. **Fase C → pengembangan lanjutan**: uji ekuivalensi merge Rex-Omni gagal kriteria (kesepakatan F1 0,9492 < 0,98) sehingga GGUF *tuned* ≠ model yang dievaluasi sebagai adaptor.
8. **BELUM ditetapkan (wajib diisi sebelum eksekusi)**: nomor skenario & total, N per sel, ukuran strata BDD, definisi koridor/kelas kritis/bin ukuran, ambang keputusan, hipotesis formal
   tambahan (mis. H0₈), daftar level akhir, dan keputusan membuka Fase B (dijeda user).
### 14.1 Protokol A-fix — **USULAN 2026-10-08** (ditulis SEBELUM menjalankan data uji; menunggu persetujuan user; tidak mengubah §1–§13)

Kode: `scripts/eval/scenario_matrix.py::generate_scenario_matrix_afix` (ID **F1–F27**; bukan bagian dari A1–A40), `scripts/eval/label_norm.py`,
`scripts/eval/datasets/bdd100k_detection.py`, opsi `save_raw`/`save_scores`/`norm_tiers`/`model_kwargs` di `run_eval.py`, peluncur `scripts/kaggle/fase-a-fix/`.
Hash commit yang menjalankan data uji dicatat di `meta_gN.json` tiap pekerja (WAJIB diisi: ______). Uji lokal: `scripts/eval/test_afix_local.py`.

1. **Sampel.** Uji = sampel SAMA dengan Fase A (seed 42, offset 0, N=300) agar skor ketat lama dan baru dibandingkan 1:1 (greedy deterministik → bila kode/konfigurasi tak berubah,
   skor ketat HARUS identik; ini uji reproduksi). Blok **dev/validasi** selalu disjoint dari uji: COCO offset 1400 (sesudah blok A=0–299, B=300–799, C=800–1099, D=1100–1399);
   Brain/HAM/Carparts/VisDrone offset 300; BDD100K offset 50 per strata.
2. **Qwen2.5-VL (F13–F17; F27 = VisDrone, mahal, opsional).** Konfigurasi, prompt, dan dekode TIDAK diubah. Yang berubah hanya penyimpanan: `raw_output` semua sampel dan kotak/titik berlabel
   di luar kategori diminta. Tiga skor per sel: **ketat** (pra-registrasi, string persis), **resmi** (`label_norm` tingkat `official` = normalisasi kategori protokol Rex-Omni: huruf kecil + hanya huruf),
   **jamak** (`official` + bentuk jamak Inggris reguler dua arah). TIDAK ada tabel sinonim/kata-kepala/pencocokan kabur (sinonim = kesalahan model yang sah). Aturan dibekukan di `label_norm.py`
   sebelum data uji A-fix dilihat; bila blok dev menunjukkan kebutuhan tingkat lain, ia ditambahkan lewat adendum bertanggal SEBELUM uji. Skor ketat = hasil pra-registrasi; **jamak = skor terkoreksi**
   (dipakai di analisis sensitivitas pemenang); **resmi** = batas bawah koreksi.
3. **InternVL3-2B (F18–F23; konfigurasi = `AFIX_INTERNVL_KWARGS`, kosong sampai diagnosis).** Diagnosis (kernel `diag`, blok dev COCO 60 gambar, faktor diuji satu per satu dari baseline bf16/1-ubin/greedy:
   fp32; beam 5; 6 ubin dinamis resmi; frasa resmi "coordinate"; 12 ubin). **Aturan pemilihan (ditetapkan sekarang, sebelum melihat hasil dev):** konfigurasi terpilih = yang `malformed_rate`-nya
   turun ≥ 50% relatif terhadap baseline; bila beberapa memenuhi → yang latensi mediannya terendah; F1 dev hanya pemutus seri (terlalu bising pada 60 gambar). Bila tidak ada yang memenuhi → konfigurasi
   Fase A dipertahankan dan laju keluaran rusak dilaporkan sebagai keterbatasan model (bukan galat adaptor). Skor lama TETAP dilaporkan; skor baru = pembanding.
4. **YOLO-World (F1–F12).** Ambang τ diturunkan ke 0,001 dengan skor kotak disimpan. τ dipilih **per domain pada blok validasi** (grid {0,001; 0,005; 0,01; 0,02; 0,05; 0,1; 0,15; 0,2; 0,3}, maksimalkan F1 makro;
   seri → τ lebih besar) lalu diterapkan ke blok uji; dilaporkan bersama F1 pada τ = 0,05 (Fase A). Ini menggantikan klaim "nol karena ambang" dengan angka terukur, bukan tebakan.
5. **BDD100K (F24–F26 + F11–F12 YOLO).** 6 strata × 50 gambar (clear/siang, clear/malam, clear/senja-fajar, hujan/siang, salju/siang, kabut/semua waktu — kabut hanya 143 gambar di seluruh dataset sehingga digabung
   lintas waktu), populasi = train+val (label: rilis resmi, dibaca streaming; seleksi 50/strata dibekukan di `scripts/eval/datasets/bdd100k_selection_frozen.json`, seed 42, + blok validasi 10/strata offset 50); gambar dari cermin Kaggle `awsaf49/bdd100k-dataset` (cermin `solesensei` tidak memuat gambar train terpilih), urutan round-robin antar strata. Protokol sama dgn domain lain (kategori ada-di-GT per gambar; "motor"→"motorcycle", "bike"→"bicycle"). **Tidak** masuk QC domain
   lima-domain dan **tidak** mengubah aturan pemenang; yang dilaporkan: F1 per strata + CI bootstrap BC (B=1000, seed 42), selisih terhadap clear/siang, konsistensi pemenang per strata. Lisensi/syarat BDD100K
   WAJIB diverifikasi di situs resmi sebelum publikasi (sumber sekunder menyebut non-komersial).
6. **Analisis sensitivitas pemenang.** Ganti sel Qwen (skor jamak) dan InternVL3 (konfigurasi terpilih) pada tabel Fase A, hitung ulang QC tugas/domain dan keputusan gabungan (21 titik λ). Dilaporkan APA ADANYA, termasuk
   bila pemenang berubah. Hipotesis nol: pemenang tetap Rex-Omni (sebelumnya Qwen perlu +0,225/sel untuk menyamai).
7. **Biaya (terukur dari latensi Fase A; BDD = ekstrapolasi):** F1–F26 ≈ 16,8 j GPU (≈ 10,2 j jam-dinding bila 2 GPU/sesi dipakai paralel); F27 +10,4 j. Setelah diagnosis: kali pengali biaya InternVL3.
8. **Keterbatasan yang sudah diketahui:** sel Qwen×VisDrone (F27) mahal; laju keluaran InternVL3 yang rusak mungkin tetap tinggi; label BDD dari cermin Kaggle sekunder; perbandingan dev→uji bergantung pada kemiripan distribusi.

## 15. Adendum 2026-11-07 — analisis PASCA-HOC naskah kapita_selekta dan protokol run lanjutan Jetson (tidak mengubah §1–§14)

**Status analisis yang sudah ada (EKSPLORATIF, tidak pra-registrasi):** setelah evaluasi Jetson 300 gambar selesai, ditambahkan atas hasil tersimpan: CI bootstrap persentil (B = 10.000, seed 42), sapuan IoU 0,5–0,9, penyaringan keluaran
(buang duplikat persis; NMS IoU 0,7/0,5 berprioritas urutan generasi; batas 20/50 kotak; semua sel dilaporkan), dan penilaian crowd-ignore ala COCO. Skrip: `deliverable/kapita_selekta/skrip/reanalisis_person.py` (mereproduksi 842/1.418/438 sebelum menghitung apa pun yang baru).
Angka protokol resmi TIDAK diubah; analisis ini wajib berlabel "pasca-hoc" di naskah.

**Protokol run lanjutan di Jetson (ditetapkan SEBELUM dijalankan; kit `deliverable/kapita_selekta/skrip/`):**
1. Subset **110 gambar** (DIPERBARUI 2026-11-07 sebelum dijalankan; semula 40, dinaikkan karena perhitungan daya: selisih ~3 poin F1 dgn SD 0,109 butuh n ~ 109; 40 gambar pertama = subset awal), kuota 24/24/24/18/20 untuk kelompok jumlah orang (1 | 2–4 | 5–9 | 10–12 | >=13), seed 42, dari gambar bersih yang diproses satu percobaan (`pilih_subset.py`; `subset_ids.txt`). Baseline tuned = hasil run 4096 pada gambar yang sama.
2. Fase `untuned` (Q4_K_M tanpa tuning, pengaturan inferensi identik), `lowres` (maks 200.704 piksel), `repeat` (12 gambar x 3), `guard` (3 gambar loop, `max_tokens` 600), `yolo` (pembanding detektor kecil).
3. Metrik utama `untuned`: selisih F1 mikro dan F1 per gambar (tuned − untuned) dgn CI bootstrap berpasangan (B = 10.000) dan uji tanda eksak; tidak ada ambang keputusan sebelumnya, sehingga hasil dilaporkan apa adanya.
4. Batas tafsir yang ditetapkan sekarang: subset tidak memuat mode kegagalan putaran-pengulangan; GGUF tuned vs untuned berbeda pada pengemasan kepala keluaran bertaut (1,93 vs 2,10 GB), jadi selisih bukan tuning murni.

**Tambahan 2026-11-07 (pasca-hoc, tidak pra-registrasi):** `deliverable/kapita_selekta/skrip/analisis_fase_bc.py` menghitung CI bootstrap berpasangan dan CI 90% (TOST; margin terkecil delta* = batas mutlak terbesar CI 90%) untuk Fase B, serta tuned vs untuned (Fase C) dengan pembanding yang SETARA: Q4_K_M + mmproj Q8_0 (B29–B32), bukan B13–B16 (mmproj FP16) seperti pada butir 1 adendum §12.3.1; selisih proyektor <= 0,5 poin (Tabel B1c). Identitas dengan angka terbit diperiksa (20/20); p Wilcoxon Tabel B2 14/16 sel dalam 0,002. Hasil: tuned lebih rendah daripada untuned di GPU (detail di HANDOFF 2026-11-07).

**Hasil run lanjutan (dijalankan 8–13 Nov 2026; dicatat 2026-11-14).** Data: `docs/riset/hasil-jetson-lanjutan/` (salinan di `deliverable/kapita_selekta/data/lanjutan/`).
- Metrik utama (sesuai butir 3): tuned − untuned F1 mikro −0,019, CI 95% [−0,043; +0,006]; F1 per gambar −0,002 [−0,024; +0,025]; uji tanda p = 0,16 (20/31/59). Tidak signifikan, bukan bukti ekuivalensi.
- `lowres` (109 gambar; 1 excluded): F1 −0,013 [−0,040; +0,014]; latensi median 788 → 470 s. `repeat`: keluaran identik 12/12, CV latensi median 29,2%. `guard`: batas 600 token memangkas latensi, F1 tetap ~0. `yolo`: DIBATALKAN atas permintaan user.
- PASCA-HOC (ditambahkan sesudah run): CI bootstrap rasio median latensi per gambar (`skrip/analisis_lanjutan_tambahan.py`): tuned/untuned 1,02 [0,97; 1,06]; lowres/tuned 0,63 [0,56; 0,69]; rerun/run utama 0,98 [0,96; 1,02].

