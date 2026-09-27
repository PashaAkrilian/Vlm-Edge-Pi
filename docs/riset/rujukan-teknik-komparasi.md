# Rujukan Scopus untuk Teknik Komparasi VLM

> Disusun 2026-09-27. Menjawab: *apakah teknik komparasi Fase A (U(x) berbobot + gerbang
> kelayakan + kendala RAM + Pareto + uji berpasangan) punya dasar di artikel Scopus, dan
> apa yang perlu diperbaiki.*
>
> **✅ KEPUTUSAN (2026-09-27, user):** metode #1 (Abdelkader 2026) diterapkan sebagai
> metode **dua bagian** — skor kapabilitas QC + gerbang kelayakan — ditambah 5 domain
> ala #1 (Tabel A3). Implementasi: `desain-penelitian.md` §9 poin 5 & §12.1,
> `scripts/analysis/fase_a_komparasi.py`. P1–P6 di bawah sudah ditangani di sana.

## Cara verifikasi

- **DOI & metadata**: Crossref API (judul, jurnal, volume, tanggal).
- **Status Scopus**: halaman Scopus Preview `scopus.com/sourceid/<id>` (id dari Wikidata
  P1156) — kolom *"Years currently covered by Scopus"*. Semua 10 jurnal aktif tercakup s.d.
  2026. Artikel terbitan Agustus–September 2026 bisa belum muncul di pencarian dokumen
  Scopus karena jeda indeksasi, tetapi jurnalnya tercakup.
- **Isi**: teks lengkap dibaca untuk #1–#8 (Europe PMC / halaman penerbit). #9 hanya
  abstrak (ScienceDirect meminta CAPTCHA), #10 abstrak + versi arXiv 2508.19294.

## 10 artikel

| # | Artikel | Jurnal (Scopus) | Model dibandingkan | Yang dievaluasi | Cara menentukan pemenang | DOI |
|---|---|---|---|---|---|---|
| 1 | Abdelkader (2026) *VLMs for automated quality control: a benchmarking framework* | Scientific Reports 16:24047 (Scopus 2011–2026) | 9 VLM 1,3B–24B via Ollama/Transformers: DeepSeek-VL-1.3B, Granite3.2-Vision-2B, Gemma3-4B-QAT, LLaVA-7B, Qwen2.5-VL-7B, Llama-3.2-Vision-11B, Gemma3-12B, LLaVA-13B, Mistral-Small3.2-24B | 5 domain (COCO, VisDrone, Brain Tumor, Carparts, HAM10000) × 200 sampel; akurasi, CV lintas domain, bootstrap CI 95% (1000×), Kruskal-Wallis + Mann-Whitney U, η², Cohen's d, latensi/gambar; RTX 4070 12 GB | **Skor gabungan berbobot** QC = 0,6·Akurasi + 0,4·(1−CV) + ambang deploy; tier berdasar CI | [10.1038/s41598-026-55179-4](https://doi.org/10.1038/s41598-026-55179-4) |
| 2 | Essien & Frimpong (2026) *Benchmarking zero-shot open-vocabulary and fine-tuned object detectors…* | Sensors 26(17):5646 (Scopus 2001–2026) | YOLO-World, Grounding DINO, OWL-ViT, OWLv2 (zero-shot) vs YOLOv8s/v9s/11s/26s (fine-tuned) | 31.396 citra, split berkelompok anti-bocor; P/R/F1@IoU0,5, AP50, AP50–95, ms & FPS, recall per kondisi & per skala; A100 MIG | Terbaik **per metrik** per paradigma, tanpa skor gabungan; ambang confidence zero-shot dipilih **hanya di data validasi** | [10.3390/s26175646](https://doi.org/10.3390/s26175646) |
| 3 | Park, Kim & Ko (2025) *Real-time open-vocabulary perception for mobile robots on edge devices* | Frontiers in Robotics and AI 12:1693988 (Scopus 2014–2026) | NanoOWL (3 varian), YOLO-World S/X × NanoSAM, EfficientViT-SAM (5 varian) × TensorRT FP32/FP16/best | RefCOCO+; mIoU, latensi end-to-end/FPS (20 warm-up); **Jetson AGX Orin** MAXN | **Pareto akurasi–latensi + ambang** (mis. >15 FPS) → rekomendasi per skenario; tanpa uji statistik | [10.3389/frobt.2025.1693988](https://doi.org/10.3389/frobt.2025.1693988) |
| 4 | Bulzan, Cernăzanu-Glăvan & Marcu (2026) *Unlocking Object Detection in Vision-Language Models* | IEEE Access 14:46178–46191 (Scopus 2013–2026) | GLM-4.6V-Flash 9B, Qwen3-VL-4B (4-bit, RTX 4090), Llama-4-Maverick (API) | COCO val2017 (5.000), VOC 2012 (500), Clipart1k (500); P/R/F1@IoU0,5, mAP (confidence seragam 1,0), F1 per kategori, recall per ukuran objek, *vocabulary drift*, tingkat gagal-parse, latensi; cek varians 3 seed (σF1 0,4%) | Peringkat F1/mAP + **konsistensi peringkat lintas 3 dataset**; tanpa uji signifikansi | [10.1109/ACCESS.2026.3675517](https://doi.org/10.1109/ACCESS.2026.3675517) |
| 5 | Jahan dkk. (2026) *Comparative evaluation of VLMs for detecting and localizing dental lesions* | Journal of Imaging 12(1):22 (Scopus 2015–2026) | Florence-2 (LoRA), PaliGemma-3B vs YOLOv8x | 172 citra (uji hanya 16); mAP50, mAP75, mAP50–95, P, R pada ambang 0,25 & 0,5; Colab T4 | mAP tertinggi; tanpa uji statistik | [10.3390/jimaging12010022](https://doi.org/10.3390/jimaging12010022) |
| 6 | Nasir, Rehman & Hussain (2026) *VLMs for zero-shot weed detection… UAV-based precision agriculture* | Frontiers in Plant Science 16:1735096 (Scopus 2010–2026) | GPT-4.1, GPT-4o, Gemini 2.5 Flash/Flash-Lite, Llama-4 Scout/Maverick | 441 citra UAV; akurasi deteksi/fase tumbuh/jenis tanaman, lokalisasi (overlap teks→region), rubrik pakar 0–5 (κ Cohen, α Cronbach) | Profil multi-kriteria deskriptif; tanpa skor gabungan | [10.3389/fpls.2025.1735096](https://doi.org/10.3389/fpls.2025.1735096) |
| 7 | Seidel dkk. (2025) *Advancing early wildfire detection: VLMs with UAV remote sensing* | Drones 9(5):347 (Scopus 2017–2026) | GPT-4o, Gemini 1.5/2.0; Qwen2.5-VL 3B/7B/72B; ForestFireVLM-3B/7B (LoRA) | 301 citra eval + FIgLib 4.880; akurasi 11 field, P/R/F1 asap, **latensi di Jetson Orin NX** vs RTX 4060 Ti/4090 (FP8 7B) | Kandidat **disaring anggaran VRAM** (24 GB; ideal 16 GB Orin NX); pemenang = rata-rata **semua** field tanpa bobot | [10.3390/drones9050347](https://doi.org/10.3390/drones9050347) |
| 8 | Izquierdo-Domenech dkk. (2025) *Robust industrial control interpretation through comparative analysis of VLMs* | Machines 13(9):759 (Scopus 2013–2026) | Umum (GPT-4o, GPT-4o mini, Claude 3.7, Molmo-7B, LLaVA-13B), GPT-4o fine-tuned, edge (Moondream2, SmolVLM, PaliGemma-3B, Bunny-Phi-2) | Faktorial 3 kategori × 2 prompt (HTP vs CoT); 249 sampel + augmentasi; MAE, RMSE, R², toleransi ±5%, MCC, macro-F1 | Per metrik + panduan keputusan per kebutuhan; tanpa uji signifikansi formal | [10.3390/machines13090759](https://doi.org/10.3390/machines13090759) |
| 9 | Malkani dkk. (2026) *Robustness, vulnerability, and deployment readiness of CNNs, ViTs, and VLMs…* | Smart Agricultural Technology 14:102434 (Scopus, CiteScore 2025 = 8,6) | ResNet50, EfficientNet-B0, ViT-B16, CLIP ViT-B/32 | PlantVillage 54.305 citra; 5 gangguan (blur, cahaya, bayangan, oklusi, JPEG); robustness, akurasi terburuk, *perturbation sensitivity*, kesiapan deploy, karakteristik komputasi | Indeks multi-kriteria (keseimbangan kinerja–ketahanan–efisiensi) | [10.1016/j.atech.2026.102434](https://doi.org/10.1016/j.atech.2026.102434) |
| 10 | Sapkota & Karkee (2026) *Object detection with multimodal large vision-language models: an in-depth review* | Information Fusion 126:103575 (Scopus 2000–2027) | Review: LVLM vs detektor klasik (YOLO, Mask R-CNN) | Ukuran model, mAP, FPS, kebutuhan VRAM/hardware, adaptabilitas (data sekunder) | Perbandingan kualitatif | [10.1016/j.inffus.2025.103575](https://doi.org/10.1016/j.inffus.2025.103575) |

**Rujukan metodologi pendukung** (bukan komparasi VLM, dipakai untuk membela bobot &
normalisasi):
- Saaty (1990) *How to make a decision: The analytic hierarchy process*, European Journal of
  Operational Research 48(1):9–26 — [10.1016/0377-2217(90)90057-I](https://doi.org/10.1016/0377-2217(90)90057-I) (Scopus 1977–2026).
- García-Cascales & Lamata (2012) *On rank reversal and TOPSIS method*, Mathematical and
  Computer Modelling 56(5–6):123–132 — [10.1016/j.mcm.2011.12.022](https://doi.org/10.1016/j.mcm.2011.12.022) (Scopus 1988–2013, jurnal sudah berhenti terbit).

## Sintesis: bagaimana literatur memilih "model terbaik"

| Teknik | Dipakai oleh | Padanan di desain ini |
|---|---|---|
| Skor gabungan berbobot + ambang | #1 (0,6/0,4) | U(x) 0,5/0,3/0,2 |
| Pareto + ambang kendala | #3 (>15 FPS) | Cek Pareto + RAM ≤ 2,8 GB |
| Pra-saring anggaran memori | #7 (VRAM 24/16 GB) | Gerbang *GGUF-deployable* |
| Per metrik, tanpa agregasi | #2, #4, #5, #6, #8 | Tabel A1 per tugas |
| Rata-rata tanpa bobot atas **semua** field | #7 | Ā — tetapi di sini hanya atas tugas yang didukung (lihat P2) |
| Indeks ketahanan | #9 | Fase D |
| Uji signifikansi | Hanya #1 | Wilcoxon, Friedman, BH-FDR, rank-biserial, bootstrap CI (§9) |

## Penilaian

**Sudah benar & didukung literatur**
1. Membandingkan beberapa VLM + satu detektor spesialis (YOLO-World) pada sampel identik
   (#2, #4, #5, #10).
2. Multi-kriteria akurasi + latensi + ukuran/memori (#1, #3, #7).
3. Skor gabungan berbobot dengan akurasi sebagai bobot terbesar punya preseden Scopus
   Q1 (#1). Analisis sensitivitas 171 kombinasi bobot di desain ini **tidak dilakukan #1**,
   jadi lebih kuat.
4. Kendala keras perangkat (RAM ≤ 2,8 GB) setara pola ambang/anggaran di #3 dan #7.
5. Statistik berpasangan lebih tepat daripada #1: #1 memakai Kruskal-Wallis/Mann-Whitney
   (uji sampel **independen**) padahal semua model diuji pada sampel yang sama; Friedman +
   Wilcoxon signed-rank memang uji untuk data berpasangan.
6. Gagal-parse dihitung sebagai FP (`metrics.py`), bukan dibuang seperti di #4, sehingga
   himpunan evaluasi tiap model tetap identik.

**Perlu diperbaiki**

| # | Masalah | Bukti literatur | Perbaikan |
|---|---|---|---|
| P1 | Gap reproduksi A21: Colab 0,2633 vs Kaggle 0,3684 (Δ≈0,105) — lebih besar dari selisih InternVL2 vs InternVL3 | #4 cek varians 3 seed (σ 0,4%); #1 seed tetap; #7 temperature 0 | Catat versi library, *greedy decoding*, replikasi kecil lintas platform sebelum klaim peringkat model yang skornya berdekatan. Kemenangan Rex-Omni tidak terancam (selisihnya besar). |
| P2 | Ā dirata-rata hanya atas tugas yang didukung → YOLO-World (2/4 tugas) mendapat U tertinggi (0,4661) padahal tidak layak | #7 merata-rata **semua** field | Rata-rata atas 4 tugas, tugas tak didukung = 0 → YOLO-World turun ke **0,1252**, Rex-Omni (0,2558) jadi tertinggi di seluruh tabel; model lain tidak berubah |
| P3 | Bobot 0,5/0,3/0,2 tanpa sitasi | #1 memakai bobot preset serupa; Saaty (1990) untuk AHP | Sitasi #1 sebagai preseden + jadikan sensitivitas 171 kombinasi sebagai pembelaan utama; AHP opsional bila ingin bobot diturunkan |
| P4 | Normalisasi min-max bergantung pada himpunan model → peringkat bisa berbalik bila model ditambah (mis. model 7B) | García-Cascales & Lamata (2012) | Hitung U(x) hanya pada model layak-deploy, **atau** normalisasi dengan batas tetap (anggaran RAM/latensi), bukan min–max data |
| P5 | Titik operasi YOLO-World (confidence 0,05) tidak ditetapkan dengan protokol; VLM tidak punya skor confidence | #2 memilih ambang di data validasi saja; #4: mAP VLM (confidence seragam) tidak setara mAP detektor | Pilih ambang YOLO-World di subset validasi terpisah dari 300 sampel uji; laporkan AP50 sebagai pelengkap |
| P6 | Fase A tidak punya uji omnibus lintas 6 model (H0₁ hanya Rex vs Qwen) | #1 menguji semua model per domain + ukuran efek | Friedman per tugas + post-hoc Wilcoxon (BH-FDR) + rank-biserial + bootstrap CI di Tabel A1 |

## Ide model berparameter besar di Kaggle

- **Pola literatur**: model besar dimasukkan sebagai **referensi/batas atas**, bukan
  kandidat deploy — #1 (s.d. 24B), #7 (72B + cloud), #4 (400B MoE via API), #8 (umum vs
  edge). Temuan berulang: **ukuran tidak menjamin menang** (#4: Llama-4 17B-aktif kalah dari
  4B/9B; #7: Qwen2.5-VL-3B mengalahkan varian lebih besar untuk deteksi asap).
- **Batas Kaggle** (catatan proyek): GPU T4/P100 kelas 16 GB, sesi ~12 jam, kuota GPU & TPU
  terpisah ~30 jam/minggu. VLM 7–8B FP16 (~16–17 GB) tidak muat di satu GPU 16 GB → perlu
  2×T4 atau 4-bit; ~30B hanya 4-bit di 2×T4; 72B tidak realistis. TPU tidak disarankan: adapter belum
  pernah teruji di XLA (lihat `rencana-eksekusi.md` §2).
- **Jetson Nano 4 GB**: bobot LLM 7B Q4_K_M saja ±4,7 GB → tidak mungkin deploy. Model besar
  hanya menjawab *"berapa akurasi yang hilang karena turun ke ukuran edge?"*.
- **Konsekuensi desain**: jangan masukkan model besar ke normalisasi U(x) (P4); beri label
  presisi (FP16 vs 4-bit); tetap evaluasi *zero-shot* — pelatihan (QLoRA) tetap untuk
  pemenang di Fase C.
