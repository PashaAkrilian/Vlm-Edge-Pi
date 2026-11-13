# Catatan GPU dan suhu: untuned vs tuned (Jetson Nano B01, mode 5 W)

Dicatat 12 Nov 2026 dari `summary.json` dan pengukuran tegrastats.

| Metrik | Untuned Q4_K_M (110 gambar) | Tuned Q4_K_M (110 gambar) |
|---|---|---|
| Penggunaan GPU (GR3D) | tidak tercatat di run | tidak tercatat di run |
| Suhu maksimum | 50 °C | 50 °C |
| Puncak RSS server | 2990 MB | 2815 MB |
| RAM tersedia minimum | 1411 MB | 2244 MB |
| Median latensi | 806 s | 788 s |

Catatan:
- Inferensi berjalan di CPU (build llama.cpp tanpa CUDA). Pengukuran tegrastats saat fase lowres: GR3D_FREQ 0%, CPU sekitar 90–99% pada 4 core.
- Suhu tercatat dari sensor per run, bukan dari tegrastats. Kedua run mencapai 50 °C.
- Penggunaan GPU tidak dicatat selama run `untuned` dan `tuned`. Pengukuran GR3D di atas hanya dari fase lowres, dan karena inferensi CPU, nilainya 0%.
