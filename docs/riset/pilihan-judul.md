# Pilihan Judul Skripsi (Metode Penelitian)

_Ditulis 2026-08-24. Cakupan: evaluasi & kompresi model saja (tanpa deployment fisik ke
perangkat target). Catatan: target hardware sejak 2026-08-24 adalah **Jetson Nano B01**,
bukan Raspberry Pi seperti rencana awal._

---

## Pilihan Judul

### 1. Judul Komparatif (Paling Kuat)
> **"Evaluasi Komparatif Kuantisasi Post-Training pada Model Vision-Language Grounding: Studi Kasus Rex-Omni-3B dan Qwen2.5-VL-3B"**

- **Kelebihan**: Langsung menyebut model spesifik, jelas metodologinya (PTQ), dan domain-nya (VLM grounding).
- **Kapan pakai**: Jika fokus utama skripsi adalah perbandingan head-to-head dua model besar.

### 2. Judul Eksperimental + Pareto (Paling Teknis)
> **"Analisis Degradasi Akurasi Kuantisasi GGUF pada Model Vision-Language Grounding Lintas-Tugas: Sebuah Studi Eksperimental Berbasis Pareto Frontier"**

- **Kelebihan**: Menyebut teknik kompresi spesifik (GGUF), pendekatan analisis (Pareto Frontier), dan cakupan multi-task. Terdengar lebih ilmiah dan metodologis.
- **Kapan pakai**: Jika fokus utama adalah analisis trade-off akurasi vs kompresi lintas task.

### 3. Judul Pengaruh + Multi-Task (Paling Lengkap)
> **"Pengaruh Kuantisasi Post-Training Quantization (PTQ) terhadap Performa Model Vision-Language Grounding pada Tugas Deteksi, Pointing, Visual Prompting, dan OCR"**

- **Kelebihan**: Paling deskriptif — pembaca langsung tahu semua task yang diteliti. Cocok untuk dosen yang suka judul eksplisit.
- **Kapan pakai**: Jika ingin menonjolkan cakupan lintas-task sebagai kontribusi utama.

---

## Rekomendasi

**Judul 2** adalah yang paling kuat untuk Metopen karena:
- Menyebut teknik spesifik (GGUF) → menunjukkan kedalaman teknis.
- Menyebut "Pareto Frontier" → menunjukkan rigor metodologis.
- "Lintas-Tugas" → menunjukkan cakupan luas tanpa perlu menyebut semua task di judul.
- "Studi Eksperimental" → format judul yang umum dan diakui di akademik Indonesia.

---

## Pipeline Penelitian (4 Fase)

```
┌─────────────────────────────────────────────────────────────────┐
│                    FASE 0: KALIBRASI                            │
│  Rex-Omni-3B FP16 → COCO val2017 penuh                        │
│  Tujuan: reproduksi angka paper ≤ 0.5%                        │
│  Output: validasi eval-harness sebelum subset                  │
└──────────────────────┬──────────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────────┐
│                    FASE A: SELEKSI MODEL                        │
│  5 model × 4 task × 300 gambar (Subset A, disjoint)           │
│                                                                 │
│  Model:  Rex-Omni-3B | Qwen2.5-VL-3B | YOLO-World S           │
│          LocateAnything-3B | InternVL2-2B                      │
│  Task:   Detection | Pointing | Visual Prompting | OCR         │
│                                                                 │
│  Analisis:                                                      │
│   • Matriks akurasi (F1@IoU0.5) + task coverage               │
│   • Pareto Frontier (akurasi × latensi × ukuran × RAM)        │
│   • Uji Wilcoxon signed-rank + Holm-Bonferroni                 │
│                                                                 │
│  Output: 1 model pemenang tunggal (bukan per task)              │
└──────────────────────┬──────────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────────┐
│                    FASE B: KOMPRESI                              │
│  Model pemenang × 5 level GGUF × 4 task × 500 gambar          │
│  (Subset B/C, disjoint dari Fase A)                             │
│                                                                 │
│  Level:  FP16 (baseline) | Q8_0 | Q5_K_M | Q4_K_M | Q4_K_S    │
│                                                                 │
│  Analisis:                                                      │
│   • Degradasi akurasi per level per task                       │
│   • Sensitivitas task terhadap kuantisasi                      │
│   • Latensi + RAM puncak per level                             │
│   • Wilcoxon signed-rank + Benjamini-Hochberg (FDR)            │
│   • Effect size (matched rank-biserial)                        │
│                                                                 │
│  Output: level kuantisasi optimal per task                      │
└──────────────────────┬──────────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────────┐
│                    FASE C: INTERAKSI 2×2                         │
│  Model pemenang × {Untuned, QLoRA-Tuned} × {FP16, GGUF Q4_K_M}│
│  300 gambar (Subset C, disjoint dari A & B)                    │
│                                                                 │
│  Analisis:                                                      │
│   • Two-Way Repeated Measures ANOVA                            │
│   • Efek interaksi tuning × kuantisasi                         │
│                                                                 │
│  Output: apakah tuning sebelum kompresi mengembalikan akurasi?  │
└─────────────────────────────────────────────────────────────────┘
```

### Ringkasan Fase

| Fase | Apa yang dilakukan | Output utama |
|---|---|---|
| **0** | Kalibrasi baseline FP16 di COCO penuh | Validasi bahwa eval-harness akurat (≤0.5% dari paper) |
| **A** | Seleksi 5 model, 4 task, 300 gambar | 1 model pemenang (Pareto) |
| **B** | Kompresi 5 level GGUF, 500 gambar | Level kuantisasi optimal + analisis sensitivitas |
| **C** | Interaksi tuning × kompresi (2×2) | Apakah tuning recovery akurasi? |

**Milestone mandiri**: Fase A + B sudah cukup sebagai satu skripsi komparasi yang defensibel. Fase C adalah bonus jika kuota Kaggle masih ada.
