**Tabel A1 — Hasil per Tugas (COCO)** · F1@IoU0,5 makro per kategori [CI 95% bootstrap], N=300/sel

| Model | Detection | Pointing | Visual Prompting | OCR | Cakupan |
|---|---|---|---|---|---|
| Rex-Omni-3B | 0,7282 [0,689–0,751] | 0,7647 [0,726–0,787] | 0,3518 [0,311–0,380] | 0,5694 [0,538–0,595] | 4/4 |
| Qwen2.5-VL-3B | 0,6086 [0,560–0,641] | 0,5166 [0,469–0,551] | 0,2797 [0,224–0,313] | 0,1659 [0,148–0,185] | 4/4 |
| InternVL3-2B | 0,3684 [0,324–0,405] | 0,3462 [0,295–0,374] | 0,0120 [0,003–0,020] | 0,0007 [0,000–0,001] | 4/4 |
| YOLO-World S | 0,5852 [0,542–0,604] | 0,5646 [0,531–0,578] | — ᵃ | — ᵃ | 2/4 |
| LocateAnything-3B | 0,0335 [0,031–0,037] | 0,6404 [0,620–0,647] | 0,0347 [0,024–0,046] | 0,4182 [0,389–0,440] | 4/4 |

ᵃ Arsitektur tidak mampu (bukan kegagalan implementasi) — dihitung 0 di Ā Tabel A2b.


**Tabel A1-rinci — Format Rex-Omni per tugas** · Recall / Precision / F1 makro per kategori (×100) pada IoU 0,5, IoU 0,95, dan rata-rata IoU 0,50–0,95 (mIoU); N=300/sel, COCO (OCR: TotalText)


*Detection*

| Type | Model | Zero-Shot | Score Thresh. | R@0,5 | P@0,5 | F1@0,5 | R@0,95 | P@0,95 | F1@0,95 | R@mIoU | P@mIoU | F1@mIoU |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Open-set detector | YOLO-World S | UNK | 0,05 | 67,0 | 52,0 | 58,5 | 15,2 | 12,5 | 13,7 | 51,6 | 40,3 | 45,2 |
| MLLM | Rex-Omni-3B | Ya | – | 68,7 | 77,4 | 72,8 | 18,9 | 21,1 | 20,0 | 51,9 | 58,3 | 54,9 |
| MLLM | Qwen2.5-VL-3B | UNK | – | 50,2 | 77,4 | 60,9 | 15,9 | 22,4 | 18,6 | 38,7 | 58,8 | 46,7 |
| MLLM | InternVL3-2B | UNK | – | 29,1 | 50,0 | 36,8 | 6,8 | 11,2 | 8,4 | 21,7 | 36,8 | 27,3 |
| MLLM | LocateAnything-3B | UNK | – | 65,8 | 1,7 | 3,4 | 19,8 | 0,5 | 0,9 | 51,6 | 1,3 | 2,6 |

*Pointing*

| Type | Model | Zero-Shot | Score Thresh. | R@0,5 | P@0,5 | F1@0,5 | R@0,95 | P@0,95 | F1@0,95 | R@mIoU | P@mIoU | F1@mIoU |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Open-set detector | YOLO-World S | UNK | 0,05 | 64,8 | 50,0 | 56,5 | —ᵇ | —ᵇ | —ᵇ | —ᵇ | —ᵇ | —ᵇ |
| MLLM | Rex-Omni-3B | Ya | – | 72,8 | 80,5 | 76,5 | —ᵇ | —ᵇ | —ᵇ | —ᵇ | —ᵇ | —ᵇ |
| MLLM | Qwen2.5-VL-3B | UNK | – | 41,1 | 69,5 | 51,7 | —ᵇ | —ᵇ | —ᵇ | —ᵇ | —ᵇ | —ᵇ |
| MLLM | InternVL3-2B | UNK | – | 26,9 | 48,7 | 34,6 | —ᵇ | —ᵇ | —ᵇ | —ᵇ | —ᵇ | —ᵇ |
| MLLM | LocateAnything-3B | UNK | – | 68,7 | 60,0 | 64,0 | —ᵇ | —ᵇ | —ᵇ | —ᵇ | —ᵇ | —ᵇ |

*Visual Prompting*

| Type | Model | Zero-Shot | Score Thresh. | R@0,5 | P@0,5 | F1@0,5 | R@0,95 | P@0,95 | F1@0,95 | R@mIoU | P@mIoU | F1@mIoU |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Open-set detector | YOLO-World S | UNK | 0,05 | — ᵃ | — ᵃ | — ᵃ | — ᵃ | — ᵃ | — ᵃ | — ᵃ | — ᵃ | — ᵃ |
| MLLM | Rex-Omni-3B | Ya | – | 49,8 | 27,2 | 35,2 | 6,6 | 3,6 | 4,7 | 34,4 | 19,0 | 24,5 |
| MLLM | Qwen2.5-VL-3B | UNK | – | 22,8 | 36,3 | 28,0 | 3,9 | 6,6 | 4,9 | 15,6 | 24,9 | 19,2 |
| MLLM | InternVL3-2B | UNK | – | 1,0 | 1,6 | 1,2 | 0,1 | 0,0 | 0,0 | 0,8 | 1,1 | 0,9 |
| MLLM | LocateAnything-3B | UNK | – | 36,0 | 1,8 | 3,5 | 9,0 | 0,3 | 0,7 | 25,8 | 1,1 | 2,1 |

*OCR*

| Type | Model | Zero-Shot | Score Thresh. | R@0,5 | P@0,5 | F1@0,5 | R@0,95 | P@0,95 | F1@0,95 | R@mIoU | P@mIoU | F1@mIoU |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Open-set detector | YOLO-World S | UNK | 0,05 | — ᵃ | — ᵃ | — ᵃ | — ᵃ | — ᵃ | — ᵃ | — ᵃ | — ᵃ | — ᵃ |
| MLLM | Rex-Omni-3B | Ya | – | 57,1 | 56,8 | 56,9 | 2,4 | 2,4 | 2,4 | 38,7 | 38,7 | 38,7 |
| MLLM | Qwen2.5-VL-3B | UNK | – | 15,6 | 17,7 | 16,6 | 0,7 | 0,8 | 0,7 | 9,8 | 11,0 | 10,4 |
| MLLM | InternVL3-2B | UNK | – | 0,1 | 0,1 | 0,1 | 0,0 | 0,0 | 0,0 | 0,0 | 0,0 | 0,0 |
| MLLM | LocateAnything-3B | UNK | – | 41,1 | 42,6 | 41,8 | 3,5 | 3,6 | 3,6 | 30,2 | 31,4 | 30,8 |

Galat pembulatan kotak tersimpan (diukur ulang pada IoU 0,5): 6/16867 sel kategori-per-gambar berpindah; kolom IoU 0,5 memakai hitungan resmi.

ᵃ Arsitektur tidak mampu. ᵇ Pointing dicocokkan titik-dalam-masker, tidak berbasis IoU (Rex-Omni juga memakai metrik terpisah untuk pointing). Zero-Shot "UNK" = tidak dinyatakan oleh penulis model (konvensi Rex-Omni). Score Thresh. YOLO-World = ambang Fase A; hasil ambang validasi silang ada di tabel RQ3.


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

| Model | Ā | SD | CV | Stabilitas | **QC** [CI 95%] | P(peringkat 1 di antara yang lolos) |
|---|---|---|---|---|---|---|
| Rex-Omni-3B | 0,6035 | 0,1880 | 0,312 | 0,762 | **0,6671** [0,650–0,676] | 100,0% |
| Qwen2.5-VL-3B | 0,3927 | 0,2051 | 0,522 | 0,657 | **0,4984** [0,481–0,508] | 0,0% |
| LocateAnything-3B | 0,2817 | 0,2999 | 1,065 | 0,484 | **0,3628** [0,356–0,365] | — |
| YOLO-World S | 0,2874 | 0,3320 | 1,155 | 0,464 | **0,3581** [0,352–0,361] | — |
| InternVL3-2B | 0,1818 | 0,2029 | 1,116 | 0,473 | **0,2981** [0,289–0,305] | 0,0% |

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
| Detection | 723,2 (5, 300) | 3.2e-155 | 0,603 | Qwen2.5-VL-3B | 5.0e-13 | 0,639 | ya |
| | | | | InternVL3-2B | 8.5e-40 | 0,975 | ya |
| | | | | YOLO-World S | 2.0e-26 | 0,800 | ya |
| | | | | LocateAnything-3B | 1.9e-49 | 1,000 | ya |
| Pointing | 423,4 (5, 300) | 2.5e-90 | 0,353 | Qwen2.5-VL-3B | 7.1e-22 | 0,829 | ya |
| | | | | InternVL3-2B | 1.5e-41 | 0,978 | ya |
| | | | | YOLO-World S | 3.6e-32 | 0,872 | ya |
| | | | | LocateAnything-3B | 1.4e-16 | 0,670 | ya |
| Visual Prompting | 501,2 (4, 300) | 2.6e-108 | 0,557 | Qwen2.5-VL-3B | 1.0e-07 | 0,381 | ya |
| | | | | InternVL3-2B | 3.1e-43 | 0,999 | ya |
| | | | | LocateAnything-3B | 1.1e-40 | 0,959 | ya |
| OCR | 627,3 (4, 300) | 1.2e-135 | 0,697 | Qwen2.5-VL-3B | 4.3e-38 | 0,923 | ya |
| | | | | InternVL3-2B | 9.2e-49 | 1,000 | ya |
| | | | | LocateAnything-3B | 5.2e-13 | 0,569 | ya |

r > 0 = Rex-Omni lebih baik per gambar. Kendall W = ukuran efek Friedman (0–1).


**Tabel A3 — Keandalan Lintas Domain (Detection)** · F1@IoU0,5, N=300/sel; QC dihitung lintas 5 domain

| Model | COCO (umum) | VisDrone (udara) | Brain Tumor (medis) | Carparts (industri) | HAM10000 (dermatologi) | Ā | CV | Stabilitas | **QC domain** [CI 95%] |
|---|---|---|---|---|---|---|---|---|---|
| Rex-Omni-3B | 0,7282 | 0,4043 | 0,0134 | 0,6725 | 0,4694 | 0,4576 | 0,618 | 0,618 | **0,5218** [0,491–0,539] |
| Qwen2.5-VL-3B | 0,6086 | ( ) | 0,0178 | 0,1878 | 0,7776 | ( ) | ( ) | ( ) | ( ) |
| InternVL3-2B | 0,3684 | 0,0049 | 0,0000 | 0,0505 | 0,5795 | 0,2007 | 1,301 | 0,435 | **0,2942** [0,283–0,304] |
| YOLO-World S | 0,5852 | 0,2083 | 0,0000 | 0,0005 | 0,0708 | 0,1730 | 1,420 | 0,413 | **0,2691** [0,251–0,287] |
| *Baseline trivial* ᶜ | 0,0526 | 0,0000 | 0,0000 | 0,0035 | 0,3393 | — | — | — | — |

`( )` = skenario A25–A40 belum tuntas (VisDrone (udara)). COCO = hasil Fase A (A1/A5/A17/A21).

ᶜ Satu kotak seluruh gambar per kategori yang di-prompt, tanpa melokalisasi apa pun (GT yang menutupi ≥ 50% gambar otomatis cocok pada IoU 0,5). Lantai pembanding, bukan kandidat: F1 model di bawah baris ini tidak lebih baik daripada tebakan.


**Keputusan gabungan (aturan pra-registrasi)** · ½(QC tugas + QC domain) di antara model yang LOLOS; F1 sel domain yang belum tuntas disapu 0–1, bukan ditebak

| Model | QC tugas | QC domain | ½(tugas + domain) | Keterangan |
|---|---|---|---|---|
| Rex-Omni-3B | 0,6671 | 0,5218 | **0,5944** | **pemenang** |
| Qwen2.5-VL-3B | 0,4984 | 0,3802–0,5347 ᵈ | 0,4393–0,5166 | belum tuntas: VisDrone (udara) |
| InternVL3-2B | 0,2981 | 0,2942 | 0,2962 | — |

ᵈ Selang QC domain untuk F1 sel yang belum tuntas berapa pun (0–1).

- Bobot pra-registrasi ½–½: pemenang = **Rex-Omni-3B**, PASTI — tidak bergantung pada sel yang belum tuntas.
- Bobot tugas λ disapu 0–1 (langkah 0,05, 21 titik): Rex-Omni-3B pasti menang pada 19/21 titik (λ = 0,10–1,00).
- λ = 0,00: Qwen2.5-VL-3B baru dapat menyamai/menyalip bila F1 VisDrone-nya ≥ 0,857 (F1 VisDrone tertinggi yang terukur: 0,4043).
- λ = 0,05: Qwen2.5-VL-3B baru dapat menyamai/menyalip bila F1 VisDrone-nya ≥ 0,954 (F1 VisDrone tertinggi yang terukur: 0,4043).

**Sensitivitas & ketahanan**

- Bobot akurasi w disapu 0–1 (langkah 0,05, 21 titik): pemenang = Rex-Omni-3B; Rex-Omni menang pada 21/21 titik (w = 0,00–1,00).
- Stabilitas versi asli #1 (1 − CV): urutan = Rex-Omni-3B > Qwen2.5-VL-3B > LocateAnything-3B > YOLO-World S > InternVL3-2B.
- A21 memakai angka Colab (F1 deteksi 0,2633, bukan 0,3684): QC InternVL3 = 0,2812, urutan = Rex-Omni-3B > Qwen2.5-VL-3B > LocateAnything-3B > YOLO-World S > InternVL3-2B.
- Determinisme: 30/30 sampel A21 identik (TP/FP/FN & kotak) saat diulang di lingkungan resmi (2.7.1+cu126, transformers 4.51.3, Tesla T4, Tesla T4).
- Batas atas YOLO-World (F1 = 1,0 di kedua tugasnya): QC = 0,4856 — tetap di bawah Qwen2.5-VL (0,4984) dan Rex-Omni.

**RQ3 — Cost-of-language (Rex-Omni vs YOLO-World)**

| Tugas | F1 Rex-Omni | F1 YOLO-World (τ 0,05) | ΔF1 [CI 95%] | F1 YOLO-World (τ validasi silang) | ΔF1 (τ VS) | Rasio latensi |
|---|---|---|---|---|---|---|
| Detection | 0,7282 | 0,5852 | 0,1430 [0,105–0,174] | 0,6322 | 0,0960 [0,055–0,123] | 6,5× |
| Pointing | 0,7647 | 0,5646 | 0,2001 [0,170–0,243] | 0,5979 | 0,1668 [0,126–0,203] | 5,5× |

τ validasi silang 5-fold (dipilih tanpa melihat gambar yang dinilai): 0,15, 0,20. Pada τ 0,05 dump mereproduksi Tabel A1 persis.

Rasio ukuran bobot di disk: 313×.
