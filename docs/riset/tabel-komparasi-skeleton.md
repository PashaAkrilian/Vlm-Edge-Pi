### Tabel A1 — Hasil per Tugas (COCO)
F1@IoU0,5 makro per kategori [CI 95% bootstrap], N=300/sel
| Model | Detection | Pointing | Visual Prompting | OCR | Cakupan |
|---|---|---|---|---|---|
| Rex-Omni-3B | F1 · [CI] | F1 · [CI] | F1 · [CI] | F1 · [CI] | 4/4 |
| Qwen2.5-VL-3B | F1 · [CI] | F1 · [CI] | F1 · [CI] | F1 · [CI] | 4/4 |
| InternVL3-2B | F1 · [CI] | F1 · [CI] | F1 · [CI] | F1 · [CI] | 4/4 |
| YOLO-World S | F1 · [CI] | F1 · [CI] | — ᵃ | — ᵃ | 2/4 |
| LocateAnything-3B | F1 · [CI] | F1 · [CI] | F1 · [CI] | F1 · [CI] | 4/4 |

ᵃ Arsitektur tidak mampu.


### Tabel A1-rinci — Format Rex-Omni per tugas
R / P / F1 makro per kategori (×100) pada IoU 0,5 / 0,95 / mIoU; N=300/sel, COCO (OCR: TotalText)

**Detection***
| Type | Model | Zero-Shot | Score Thresh. | R@0,5 | P@0,5 | F1@0,5 | R@0,95 | P@0,95 | F1@0,95 | R@mIoU | P@mIoU | F1@mIoU |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MLLM | Rex-Omni-3B | · | · | · | · | · | · | · | · | · | · | · |
| MLLM | Qwen2.5-VL-3B | · | · | · | · | · | · | · | · | · | · | · |
| MLLM | InternVL3-2B | · | · | · | · | · | · | · | · | · | · | · |
| Open-set detektor | YOLO-World S | · | · | · | · | · | · | · | · | · | · | · |
| MLLM | LocateAnything-3B | · | · | · | · | · | · | · | · | · | · | · |

**Pointing***
| Type | Model | Zero-Shot | Score Thresh. | R@0,5 | P@0,5 | F1@0,5 | R@0,95 | P@0,95 | F1@0,95 | R@mIoU | P@mIoU | F1@mIoU |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MLLM | Rex-Omni-3B | · | · | · | · | · | · | · | · | · | · | · |
| MLLM | Qwen2.5-VL-3B | · | · | · | · | · | · | · | · | · | · | · |
| MLLM | InternVL3-2B | · | · | · | · | · | · | · | · | · | · | · |
| Open-set detektor | YOLO-World S | · | · | · | · | · | · | · | · | · | · | · |
| MLLM | LocateAnything-3B | · | · | · | · | · | · | · | · | · | · | · |

**Visual Prompting***
| Type | Model | Zero-Shot | Score Thresh. | R@0,5 | P@0,5 | F1@0,5 | R@0,95 | P@0,95 | F1@0,95 | R@mIoU | P@mIoU | F1@mIoU |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MLLM | Rex-Omni-3B | · | · | · | · | · | · | · | · | · | · | · |
| MLLM | Qwen2.5-VL-3B | · | · | · | · | · | · | · | · | · | · | · |
| MLLM | InternVL3-2B | · | · | · | · | · | · | · | · | · | · | · |
| — | YOLO-World S | — | — | — | — | — | — | — | — | — | — | — |
| MLLM | LocateAnything-3B | · | · | · | · | · | · | · | · | · | · | · |

**OCR***
| Type | Model | Zero-Shot | Score Thresh. | R@0,5 | P@0,5 | F1@0,5 | R@0,95 | P@0,95 | F1@0,95 | R@mIoU | P@mIoU | F1@mIoU |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MLLM | Rex-Omni-3B | · | · | · | · | · | · | · | · | · | · | · |
| MLLM | Qwen2.5-VL-3B | · | · | · | · | · | · | · | · | · | · | · |
| MLLM | InternVL3-2B | · | · | · | · | · | · | · | · | · | · | · |
| — | YOLO-World S | — | — | — | — | — | — | — | — | — | — | — |
| MLLM | LocateAnything-3B | · | · | · | · | · | · | · | · | · | · | · |

ᵃ Arsitektur tidak mampu. ᵇ Pointing: titik-dalam-masker.


### Tabel A2a — Profil Sumber Daya
Latensi = median per gambar [IQR], GPU Kaggle T4
| Model | Latensi median (s) [IQR] | Bobot di disk (GB) | Bobot residen GPU (GB) | Puncak GPU (GB) | RSS host (GB) |
|---|---|---|---|---|---|
| Rex-Omni-3B | · [·–·] | · | · | · | · |
| Qwen2.5-VL-3B | · [·–·] | · | · | · | · |
| InternVL3-2B | · [·–·] | · | · | · | · |
| YOLO-World S | · [·–·] | · | · | · | · |
| LocateAnything-3B | · [·–·] | · | · | · | · |

Informasional: kendala RAM ≤ 2,8 GB diuji di Fase B.


### Tabel A2b — Skor Kapabilitas QC
QC = 0,6·Ā + 0,4·Stabilitas, Stabilitas = 1/(1+CV)
| Model | Ā | SD | CV | Stabilitas | **QC** [CI 95%] | P(peringkat 1) |
|---|---|---|---|---|---|---|
| Rex-Omni-3B | · | · | · | · | **·** [·–·] | ·% |
| Qwen2.5-VL-3B | · | · | · | · | **·** [·–·] | ·% |
| LocateAnything-3B | · | · | · | · | **·** [·–·] | — |
| YOLO-World S | · | · | · | · | **·** [·–·] | — |
| InternVL3-2B | · | · | · | · | **·** [·–·] | ·% |

### Tabel A2c — Kelayakan & Tier Deploy
| Model | Cakupan ≥ 3/4 | Jalur deploy Jetson | Tier latensi | Status |
|---|---|---|---|---|
| Rex-Omni-3B | ✅ ·/4 | ✅ GGUF (llama.cpp) | · | **LOLOS — pemenang** |
| Qwen2.5-VL-3B | ✅ ·/4 | ✅ GGUF (llama.cpp) | · | LOLOS |
| InternVL3-2B | ✅ ·/4 | ✅ GGUF resmi (1,46 GB) | · | LOLOS |
| YOLO-World S | ❌ ·/4 | ✅ ringan (bukan GGUF) | · | GUGUR |
| LocateAnything-3B | ✅ ·/4 | ❌ tidak ada | · | GUGUR |

### Tabel A2d — Uji Statistik
Friedman per tugas + post-hoc Wilcoxon Rex-Omni vs model lain, BH-FDR
| Tugas | χ² (k, n) | p | Kendall W | Pembanding | p-adj BH | r rank-biserial | Signifikan? |
|---|---|---|---|---|---|---|---|
| Detection | · (5, 300) | ·e-XX | · | Qwen2.5-VL-3B | ·e-XX | · | · |
| | | | | InternVL3-2B | ·e-XX | · | · |
| | | | | YOLO-World S | ·e-XX | · | · |
| | | | | LocateAnything-3B | ·e-XX | · | · |
| Pointing | · (5, 300) | ·e-XX | · | Qwen2.5-VL-3B | ·e-XX | · | · |
| | | | | InternVL3-2B | ·e-XX | · | · |
| | | | | YOLO-World S | ·e-XX | · | · |
| | | | | LocateAnything-3B | ·e-XX | · | · |
| Visual Prompting | · (4, 300) | ·e-XX | · | Qwen2.5-VL-3B | ·e-XX | · | · |
| | | | | InternVL3-2B | ·e-XX | · | · |
| | | | | LocateAnything-3B | ·e-XX | · | · |
| OCR | · (4, 300) | ·e-XX | · | Qwen2.5-VL-3B | ·e-XX | · | · |
| | | | | InternVL3-2B | ·e-XX | · | · |
| | | | | LocateAnything-3B | ·e-XX | · | · |

r > 0 = Rex-Omni lebih baik. Kendall W = ukuran efek Friedman (0–1).


### Tabel A3 — Keandalan Lintas Domain (Detection)
F1@IoU0,5, N=300/sel; QC lintas 5 domain
| Model | COCO (umum) | VisDrone (udara) | Brain Tumor (medis) | Carparts (industri) | HAM10000 (dermatologi) | Ā | CV | Stab | **QC domain** [CI] |
|---|---|---|---|---|---|---|---|---|---|
| Rex-Omni-3B | · | ( ) | ( ) | ( ) | ( ) | ( ) | ( ) | ( ) | ( ) |
| Qwen2.5-VL-3B | · | ( ) | ( ) | ( ) | ( ) | ( ) | ( ) | ( ) | ( ) |
| InternVL3-2B | · | ( ) | ( ) | ( ) | ( ) | ( ) | ( ) | ( ) | ( ) |
| YOLO-World S | · | ( ) | ( ) | ( ) | ( ) | ( ) | ( ) | ( ) | ( ) |

`( )` = skenario A25–A40 belum tuntas.


### RQ3 — Cost-of-language (Rex-Omni vs YOLO-World)
| Tugas | F1 Rex-Omni | F1 YOLO-World (τ 0,05) | ΔF1 [CI 95%] | F1 YOLO-World (τ VS) | ΔF1 (τ VS) | Rasio latensi |
|---|---|---|---|---|---|---|
| Detection | · | · | · [·–·] | · | · [·–·] | ·× |
| Pointing | · | · | · [·–·] | · | · [·–·] | ·× |

τ validasi silang 5-fold: ·, ·. Rasio ukuran bobot: ·×.


### Sensitivitas & Ketahanan
- Bobot akurasi w disapu 0–1 (21 titik): pemenang = ·
- Stabilitas #1 (1−CV): urutan = ·
- Determinisme: ·/· sampel A21 identik
- Batas atas YOLO-World (F1=1,0): QC = ·