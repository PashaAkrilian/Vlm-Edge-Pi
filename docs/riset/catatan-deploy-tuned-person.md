# Catatan: Deploy Q4_K_M Tuned (person-only) ke Jetson Nano B01

Catatan proyek, bukan bagian naskah skripsi. Status 2026-11-01.

## Keputusan

Deploy GGUF Q4_K_M hasil tuning QLoRA (kategori person) ke Jetson Nano B01 untuk demonstrasi.
Keputusan ini diambil meskipun gerbang ekuivalensi merge **gagal**. Gagal gerbang dicatat di bawah dan tidak disembunyikan.

## Status pipeline

| Langkah | Status | Keterangan |
|---|---|---|
| Pelatihan QLoRA person-only | Selesai | 8.014 / 8.014 langkah, `complete: True`, akun 2, dataset `nxtirfan/vlm-edge-person-ckpt` |
| Merge adapter ke Rex-Omni (FP32 lalu FP16) | Selesai | 252 modul LoRA, probe delta maks 0,0060 |
| **Gerbang ekuivalensi merge** | **GAGAL** | Kesepakatan F1 **0,9579** (ambang 0,98). Selisih F1 terhadap GT 0,000 (ambang 0,01 lolos). Teks identik 23,8%. Sampel 21 gambar dari domain latih 5 domain. Kernel `nxtirfan/gate-merge-person` v3 |
| Konversi GGUF | Selesai | F16 6.178 MB, Q4_K_M 1.930 MB, mmproj Q8_0 848 MB. Kernel `nxtirfan/fase-c-convert-person` |
| Evaluasi C1–C4 (F1 tuned vs untuned) | **Berjalan** | Kernel `nxtirfan/fase-c-eval-tuned` (akun 2), output `nxtirfan/vlm-eval-results-fasec` |
| C-5 kontrol ukuran tanpa adapter | Selesai | Base tanpa adapter: FP16 6.800,6 MB, Q4_K_M 2.104,9 MB, mmproj 847,8 MB — identik Fase B. Selisih tuned = output head bertaut yang tidak disimpan ulang |
| C-8 adendum person-only | Selesai | `desain-penelitian.md` §12.3.2 (sebelum C-6 dibuka) |

Catatan gerbang: uji ini memakai data latih 5 domain, bukan COCO person, dan hanya 21 gambar. Uji ulang di jalur FP32 yang persis sama dengan konversi GGUF belum dilakukan.

## Berkas hasil lokal

Lokasi: `~/deploy/gguf-tuned-person/`

```
172c7d98fde9d0e10cb9eb1317e54bed416fb31ef3601883020930249cdbab1f  model-q4_km.gguf     (1.929.901.440 byte)
68cc33c9900d7cce2752a1b68ca41f865d2f54b204dc98b0600f291f1f11c3fc  mmproj-q8_0.gguf     (847.768.736 byte)
```

Verifikasi di Jetson: `sha256sum -c SHA256SUMS.txt` harus OK sebelum uji.

## Langkah deploy (butuh akses fisik ke Jetson)

Dikerjakan oleh pengguna atau dengan akses SSH ke perangkat.

1. Pastikan JetPack 4.6.x, mode MAXN (`sudo nvpmodel -m 0 && sudo jetson_clocks`), dan headless (hemat RAM).
2. Build `llama.cpp` pada commit **d89651a7b2** (sama dengan konversi), CPU-only:
   `cmake -B build -DGGML_NATIVE=ON && cmake --build build -j4 --target llama-server llama-cli`
3. Salin kedua berkas GGUF ke perangkat dan verifikasi checksum.
4. Uji satu gambar dengan `llama-cli` atau `llama-server` (dengan `--mmproj`), catat RAM puncak dan waktu inferensi.
5. Catat versi JetPack, commit llama.cpp, mode daya, dan status swap pada setiap pengukuran.

Risiko yang sudah diketahui:
- Build llama.cpp di JetPack 4.6 belum pernah terbukti. Gagal build berarti deploy tertunda, bukan dibatalkan.
- Bundel 2,78 GB (model 1,93 GB + mmproj 0,85 GB) mendekati anggaran RAM 4 GB. OOM mungkin terjadi.
- Kualitas model tuned belum diukur. Hasil di perangkat hanya memberi tahu apakah model bisa berjalan, bukan seberapa baik.

## Yang belum diketahui

- Apakah model tuned lebih baik dari Q4_K_M tanpa tuning (Fase B). C1–C4 sedang berjalan; belum ada angka F1 tuned.
- Selisih ukuran Q4_K_M tuned 1.930 MB vs Fase B 2.105 MB **sudah dijelaskan C-5**: model dasar tanpa adapter menghasilkan 2.104,9 MB (sama dengan Fase B), jadi selisihnya berasal dari `save_pretrained` model tuned yang tidak menulis ulang `lm_head` karena `tie_word_embeddings: true`. FP16: 6.800,6 vs 6.178,3 MB (Δ 622,3 MB ≈ 151.936 × 2.048 × 2 byte); Q4: Δ 175 MB. Secara fungsional output memakai `token_embd` yang sama, tetapi ini perlu disebut sebagai keterbatasan konversi.
- Apakah GGUF tuned bisa dimuat di Nano: 2,78 GB (model 1,93 + mmproj 0,85) vs anggaran ±2,5–2,8 GB; risiko OOM belum diuji.

## Catatan naskah: klaim streaming

`main.tex` §3.7 masih menulis pemanggilan `llama-server` **3–10 detik**. Angka itu belum didukung pengukuran Nano; laporan Jetson mencatat **868 s/gambar pada 5 W** (`deliverable/kapita_selekta/laporan/hasil-evaluasi-jetson-b01.md`). Konsekuensinya, arsitektur keyframe + CSRT tidak cukup untuk *active tracking* dengan Rex-Omni 3B di Nano. Sebelum sidang, ganti klaim 3–10 detik dengan angka terukur dan batasan; jika demo streaming diperlukan, pakai detektor ringan untuk loop kamera dan VLM hanya untuk query/keyframe, atau pindahkan VLM ke Orin dan ukur ulang. Jangan menulis "VLM real-time 30 FPS di Nano".
