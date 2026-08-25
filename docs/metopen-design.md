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
parameter) membuatnya sulit dijalankan pada perangkat *edge* seperti *Raspberry Pi 5*
yang memiliki keterbatasan RAM (8 GB) dan daya komputasi CPU ARM.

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

### 2.1 Set Model (5 model, diperlakukan setara)

Semua model diperlakukan **sama rata** pada protokol evaluasi — kecuali klasifikasi
*deployable Pi*:

| Model | Ukuran | Deployable Pi 5 | Peran dalam penelitian |
|---|---|---|---|
| **Rex-Omni-3B** | 3B | ✅ GGUF | Kandidat utama (grounding-specialized, next-point-prediction) |
| **Qwen2.5-VL-3B-Instruct** | 3B | ✅ GGUF | Pembanding: apakah fine-tune grounding khusus benar-benar perlu? |
| **YOLO-World S** | ~13–71M | ✅ ringan | Pembanding cost-of-language (detector cepat, bahasa terbatas) |
| **LocateAnything-3B** | 3B | ❌ (riset saja) | Pembanding akurasi; tidak masuk Pi karena arsitektur Parallel Box Decoding sulit dikonversi ke GGUF |
| **InternVL2-2B** | 2B | ✅ GGUF | Pembanding batas bawah ukuran VLM |

> **Kebijakan kesetaraan**: seluruh model diuji dengan **protokol, dataset, sampel, dan
> metrik yang identik** pada keempat task. Model yang secara arsitektur tidak mampu
> menghasilkan output untuk suatu task dicatat sebagai **temuan *task coverage*** (bukan
> dikeluarkan dari evaluasi) — prinsip ini mengikuti rekomendasi survei evaluasi model
> edge (arXiv:2502.07855, 2601.14277).

### 2.2 Set Task (4 task; keypointing di-drop)

| Task | Deskripsi | Dataset (Rex-Omni-EvalData resmi) |
|---|---|---|
| **Detection** | Deteksi & lokalisasi objek dari nama kategori | COCO `val2017`, LVIS, RefCOCOg |
| **Pointing** | Prediksi titik lokasi objek dari deskripsi | COCO point_eval, VisDrone |
| **Visual Prompting** | Deteksi objek sejenis dari contoh visual (box) | COCO visual_prompt_eval, Dense200 |
| **OCR** | Deteksi/recognisi teks dalam gambar | DocLayNet, TotalText, M6Doc |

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

1. **RQ1** — Di antara 5 model yang diteliti, model mana yang paling seimbang
   (*Pareto*: akurasi × latensi × ukuran × RAM) untuk tugas *grounding* multi-task di
   perangkat edge?
2. **RQ2** — Apakah model *grounding-specialized* (Rex-Omni-3B) mengungguli VLM
   general-purpose (Qwen2.5-VL-3B) secara signifikan untuk membenarkan penggunaannya?
3. **RQ3** — Berapa besar *cost-of-language* VLM 3B (Rex-Omni / Qwen2.5-VL) dibandingkan
   detector ringan open-vocabulary (YOLO-World S)?
4. **RQ4** — Pada level kuantisasi GGUF (Q8_0, Q5_K_M, Q4_K_M, Q4_K_S, Q4_0) mana
   degradasi akurasi masih dapat diterima relatif terhadap baseline FP16, dan **task mana
   yang paling sensitif** terhadap kompresi?
5. **RQ5** — Bagaimana interaksi antara *fine-tuning* QLoRA dengan kuantisasi GGUF
   (desain 2×2) pada model pemenang (per task)?
6. **RQ6** — Apakah VLM berukuran <3B (InternVL2-2B) sudah cukup untuk tugas grounding
   di perangkat edge, atau 3B masih diperlukan?

## 4. Tujuan Penelitian

1. Mengevaluasi kelima model pada keempat task dengan protokol identik dan membangun
   matriks akurasi + *task coverage* (menjawab RQ1).
2. Membandingkan akurasi Rex-Omni-3B terhadap Qwen2.5-VL-3B dan YOLO-World S pada
   task yang didukung (menjawab RQ2, RQ3).
3. Mengukur dan menguji secara statistik degradasi akurasi 5 level kuantisasi GGUF
   terhadap baseline FP16, per task, untuk mengidentifikasi sensitivitas task
   (menjawab RQ4).
4. Melakukan studi interaksi 2×2 (Tuning vs Kuantisasi) pada model pemenang untuk
   mengukur efisiensi recovery akurasi (menjawab RQ5).
5. Membandingkan kinerja InternVL2-2B untuk menentukan kebutuhan ukuran minimum
   (menjawab RQ6).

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
- **H0₆**: Tidak ada interaksi signifikan antara status *fine-tuning* (Tuned vs Untuned)
  dengan tingkat kompresi (FP16 vs GGUF Q4_K_M) terhadap akurasi model pemenang.

H1 adalah negasi dari masing-masing H0. Pengujian menggunakan **Wilcoxon signed-rank**
(non-parametrik, data berpasangan) dengan konfirmasi normalitas (Shapiro-Wilk) untuk
menentukan apakah **paired t-test** dapat digunakan sebagai alternatif. Koreksi
**Holm-Bonferroni** diterapkan karena terdapat beberapa perbandingan simultan.

## 6. Variabel Penelitian

| Jenis | Variabel | Definisi Operasional | Satuan |
|---|---|---|---|
| **Bebas** | Model | 5 model (Rex-Omni, Qwen2.5-VL, YOLO-World, LocateAnything, InternVL2-2B) | — |
| **Bebas** | Task | Detection, Pointing, Visual Prompting, OCR | — |
| **Bebas** | Level kuantisasi GGUF | FP16 (kontrol), Q8_0, Q5_K_M, Q4_K_M, Q4_K_S, Q4_0 | — |
| **Terikat** | Akurasi | F1@IoU0.5, Acc@0.5, mAP | 0–1 / persen |
| **Terikat** | Latensi inferensi | Warmup (5 run) + median dari 5 run pengukuran berikutnya | detik / ms |
| **Terikat** | RAM puncak | Memori maksimum selama inferensi (sampling per 50ms) | GB |
| **Terikat** | Ukuran model | Ukuran file (GGUF / checkpoint) | GB |
| **Kontrol** | Sampel gambar | Dataset & subset identik untuk semua varian | — |
| **Kontrol** | Seed & prompt | Seed generator tetap, prompt template tetap | — |
| **Kontrol** | Resolusi gambar | Ukuran input gambar disamakan | piksel |
| **Kontrol** | Param decoding | temperature = 0.0 (deterministik) | — |

## 7. Populasi, Sampel, dan Sampling Disjoint (Bebas Bias)

**Populasi**: COCO `val2017` (5.000), RefCOCOg val (2.573), LVIS `v1_val` (19.809),
VisDrone, Dense200, DocLayNet, TotalText, M6Doc.

**Teknik Sampling Disjoint**: Untuk menghindari bias seleksi (*double-dipping*), sampel
yang ditarik untuk Fase A (Seleksi) harus **disjoint** (tidak beririsan) dengan sampel
untuk Fase B (Kompresi).

| Fase | Ukuran sampel per task per dataset | Status Irisan |
|---|---|---|
| **Fase A (seleksi model)** | **300 gambar** (Subset A) | Independen |
| **Fase B (kompresi pemenang)** | Detection/Pointing/VP: **500 gambar** (Subset B); OCR: **200 gambar** (Subset C) | Independen |
| **Fase C (tuning)** | 300 gambar | Independen |

**Justifikasi Ukuran Sampel (Power Analysis)**:
Berdasarkan pendekatan statistik analitik untuk uji non-parametrik Wilcoxon signed-rank,
dengan mengasumsikan tingkat kesalahan tipe I $\alpha = 0.05$, kekuatan statistik
(*statistical power*) $1 - \beta = 0.80$, dan ukuran efek (*effect size*) sedang (dz = 0.15):

$$N \ge \frac{(Z_{1-\alpha/2} + Z_{1-\beta})^2}{d_z^2} \times 1.05 \approx 365 \text{ gambar}$$

Penetapan sampel $N = 500$ pada Fase B (Kompresi) menjamin reliabilitas statistik di atas
persyaratan minimum 365, sedangkan $N = 300$ pada Fase A cukup untuk uji penyaringan awal
dengan ukuran efek yang diasumsikan sedikit lebih besar.

## 8. Teknik Pengumpulan Data & Protokol Checkpoint/Resume

### 8.1 Protokol Kalibrasi (Sanity Check)
Sebelum evaluasi subset dijalankan, pipeline evaluasi harus melalui tahap **kalibrasi**:
menjalankan model Rex-Omni-3B FP16 pada dataset COCO penuh dan memverifikasi bahwa
akurasi yang diperoleh mereproduksi angka pada paper resmi dengan batas toleransi selisih
$\le 0.5\%$. Langkah ini menjamin validitas *eval-harness* sebelum ditarik subset-nya.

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
ARM Cortex-A76 Pi 5):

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
5. **Analisis Pareto Frontier**: Kurva trade-off akurasi vs latensi. Aturan keputusan
   Pareto optimal menggunakan fungsi utilitas ternormalisasi:

$$U(x) = w_1 \bar{A} - w_2 \bar{L} - w_3 \bar{S}$$

   Di mana $A$ = akurasi, $L$ = latensi, $S$ = ukuran, dan $w$ adalah bobot kepentingan (default: $w_1 = 0.5, w_2 = 0.3, w_3 = 0.2$).
6. **Analisis Interaksi 2×2 (Fase C)**: Menggunakan uji ANOVA dua arah pengukuran berulang
   (Two-Way Repeated Measures ANOVA) jika normalitas terpenuhi, untuk menguji apakah ada
   efek interaksi antara status fine-tuning dan kuantisasi.

## 10. Rencana Kerja & Contingency Plan (Milestone Mandiri)

Sebagai mitigasi risiko keterbatasan waktu atau kuota komputasi Kaggle, penelitian ini
dirancang memiliki **Milestone Mandiri**: jika kuota GPU habis sebelum Fase C selesai,
**Fase A dan Fase B sudah cukup berdiri sendiri sebagai satu skripsi komparasi kompresi
yang defensibel**.

```
[Milestone 1 — Selesai 30%] Fase A (Seleksi Model)
   ├─ Output: Matriks Akurasi 5 Model × 4 Task + Pareto Frontier Seleksi
   └─ Risiko: Jika gagal, coret model non-deploy (LocateAnything) dari Fase A
[Milestone 2 — Selesai 70%] Fase B (Kompresi Pemenang)
   ├─ Output: Analisis sensitivitas kuantisasi GGUF 5 level × 4 task + Uji Statistik
   └─ Risiko: Jika gagal GGUF, beralih ke Plan B (GPTQ/NF4 di HF Transformers)
[Milestone 3 — Selesai 100%] Fase C-D (Tuning QLoRA & Bundle Deploy)
   └─ Output: Model ter-tune, analisis interaksi 2x2, dan deploy-bundle Pi
```

## 11. Limitasi, Validitas, dan Plan B (GGUF Fallback)

1. **Plan B Kuantisasi GGUF**: Jika konversi GGUF untuk Rex-Omni mengalami kegagalan teknis
   akibat decoding logika *next-point* yang tidak ramah parser `llama.cpp` C++ (atau
   mismatch vision-encoder), maka **penelitian beralih otomatis ke Plan B**: melakukan
   kompresi kuantisasi menggunakan ekosistem Hugging Face Transformers native
   (format GPTQ / AWQ / bitsandbytes NF4/INT8). Metodologi dan uji statistik tetap
   identik, hanya infrastruktur runtime yang bergeser.
2. **Generalisasi terbatas**: hasil diukur pada subset disjoint dataset dan 5 model.
3. **Deployment fisik tidak dieksekusi**; Jetson Nano B01 (dibeli 2026-08-24, menggantikan
   rencana Pi 5 — lihat `docs/panduan-jetson-nano.md`) = *future work*. Perhitungan daya
   menggunakan model teoretis (Watt-Hour). RAM target 4GB shared menjadi konteks penting:
   level kuantisasi yang layak deploy ditentukan dari `ram_peak_mb` hasil Fase B.
4. **Keypointing tidak diteliti** karena tidak tersedia data evaluasi resmi.

## 12. Referensi Kunci

- Rex-Omni: Detect Anything via Next Point Prediction (arXiv:2510.12798)
- LocateAnything: Fast and High-Quality Vision-Language Grounding (arXiv:2605.27365)
- Qwen2.5-VL Technical Report (arXiv:2502.13923)
- Which Quantization Should I Use? A Unified Evaluation of llama.cpp Quantization
  (arXiv:2601.14277) — landasan metodologi evaluasi kuantisasi
- Rethinking Small VLM Quantization: From Component-Wise Analysis to Hardware-Aware
  Edge Deployment (arXiv:2607.08029)
- Vision-Language Models for Edge Networks: A Comprehensive Survey (arXiv:2502.07855)

Lihat daftar lengkap 29 paper di `artikel/README.md` (termasuk #29, landasan metodologi
evaluasi kuantisasi di atas, ditambahkan 2026-08-20).