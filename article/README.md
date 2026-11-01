# Index Paper & Referensi

> **Struktur 2026-10-13**: 64 PDF dikelompokkan per PERAN dalam penelitian, bukan lagi
> satu folder datar (perombakan awal 2026-09-26 dengan 44 PDF; root dikosongkan
> 2026-10-13 — PDF nyangkut dipindah ke folder perannya, 1 duplikat dihapus).
> Cari berdasarkan kebutuhan:

| Folder | Isi | Dipakai untuk |
|---|---|---|
| `1-model-diuji/` | Paper resmi model yang dibandingkan (Rex-Omni, Qwen2.5-VL, InternVL, YOLO-World, dll.) | Justifikasi pemilihan model (Bab II) |
| `2-kompresi/` | GPTQ, AWQ, QLoRA, evaluasi kuantisasi GGUF, pruning | Landasan teori kompresi (Bab II), desain Fase B/C |
| `3-edge-benchmark/` | Benchmark empiris di SBC/edge device | Angka pembanding & ekspektasi performa |
| `4-uav/` | 8 paper Jetson-as-companion-computer untuk UAV | Konteks aplikasi & bukti *research gap* |
| `5-survei/` | Survei VLM/ViT/edge deployment | Pemetaan lanskap (Bab II) |
| `6-scopus-sitasi/` | **Artikel Scopus** yang disitasi formal | Memenuhi syarat rujukan jurnal internasional |
| `7-vp-nav-ivc/` | 16 PDF (2026-10-06) untuk menilai & menyiapkan naskah special issue **VP-NAV** (*Image and Vision Computing*): survei VLM-untuk-persepsi, tolok ukur edge IVC 2026, VLM/UAV, kuantisasi edge. Indeks + asal tiap berkas di `7-vp-nav-ivc/README.md` | Posisi riset & tolok ukur eksperimen; analisis di [`docs/riset/kelayakan-special-issue-vp-nav.md`](../docs/riset/kelayakan-special-issue-vp-nav.md) |
| `8-streaming-jetson/` | 10 PDF (2026-11-01) tentang streaming kamera & latensi VLM/detektor di Jetson/edge | Dasar keputusan arsitektur deploy kamera Jetson Nano 4 GB (lihat tabel di bawah) |

⚠️ Folder `6-scopus-sitasi/` yang menentukan pemenuhan syarat "≥5 artikel jurnal
internasional". Sisanya rujukan teknis/preprint — boleh dikutip, tapi tidak dihitung.


Simpan file PDF paper di folder ini (`artikel/`), lalu daftarkan pada tabel di bawah.

Paper #1–2 adalah model acuan utama (lihat `.agent/MEMORY.md`). Paper #3 adalah base architecture
Rex-Omni. Paper #4–9 tentang kompresi/efisiensi VLM & deployment edge (termasuk benchmark
langsung di Raspberry Pi). Paper #10–12 tentang distilasi/model super-ringan untuk deteksi
open-vocabulary. Paper #13–15 menjawab pertanyaan "apakah bisa diimplementasikan ke robot
darat/udara/laut?" — lihat ringkasan di bawah tabel. Paper #17–27 (ditambahkan 2026-08-20,
riset lanjutan fokus kompresi→Raspberry Pi) adalah pendalaman teknik kuantisasi (GPTQ/AWQ),
pruning VLM, dan bukti empiris LLM/VLM berjalan langsung di Raspberry Pi/SBC lain.

| No | Judul Paper | Penulis/Tahun | Relevansi | File |
|----|-------------|---------------|-----------|------|
| 1  | Rex-Omni: Detect Anything via Next Point Prediction | Qing Jiang, Junan Huo, Xingyu Chen, et al. (IDEA-Research), 2025 — arXiv:2510.12798 | **Model acuan eksperimen utama.** Grounding/deteksi objek 3B-parameter via next-point-prediction, dasar untuk semua eksperimen kompresi di proyek ini. | `1-model-diuji/Rex-Omni.pdf` |
| 2  | LocateAnything: Fast and High-Quality Vision-Language Grounding with Parallel Box Decoding | NVIDIA Research, 2026 — arXiv:2605.27365 | Pembanding konseptual utama. Bobot model (`nvidia/LocateAnything-3B`) sebenarnya **sudah tersedia publik di Hugging Face** per Juni 2026 — perlu update `.agent/MEMORY.md`/asumsi awal riset jika akan dipertimbangkan ulang sebagai model acuan alternatif. | `1-model-diuji/LocateAnything.pdf` |
| 3  | Qwen2.5-VL Technical Report | Shuai Bai et al. (Qwen Team, Alibaba), 2025 — arXiv:2502.13923 | Base architecture yang dipakai Rex-Omni (fine-tuned di atas Qwen2.5-VL). Penting untuk memahami komponen apa saja yang bisa/perlu dikompresi. | `1-model-diuji/Qwen2.5-VL.pdf` |
| 4  | Vision-Language Models for Edge Networks: A Comprehensive Survey | 2025 — arXiv:2502.07855 | Survei teknik kompresi VLM (pruning, quantization, distillation) & tantangan deployment edge — peta jalan umum untuk Fase 2 (kompresi). | `5-survei/VLM-Edge-Networks-Survey.pdf` |
| 5  | A Survey on Efficient Vision-Language Models | 2025 — arXiv:2504.09724 | Survei teknik efisiensi VLM: quantization, low-rank approximation, pruning, knowledge distillation. | `5-survei/Efficient-VLM-Survey.pdf` |
| 6  | Rethinking Small VLM Quantization: From Component-Wise Analysis to Hardware-Aware Edge Deployment | 2026 — arXiv:2607.08029 | Analisis kuantisasi per-komponen untuk VLM kecil, hardware-aware — sangat relevan untuk strategi kuantisasi Rex-Omni-3B target Pi 5. | `2-kompresi/Small-VLM-Quantization-Edge.pdf` |
| 7  | Vision Transformers on the Edge: A Comprehensive Survey of Model Compression and Acceleration Strategies | 2025 — arXiv:2503.02891 | Survei kompresi & akselerasi ViT (backbone visual VLM) di edge device. | `5-survei/ViT-Edge-Compression-Survey.pdf` |
| 8  | Efficient Edge Deployment of Quantized YOLOv4-Tiny for Aerial Emergency Object Detection on Raspberry Pi 5 | 2025 — arXiv:2506.09300 | **Benchmark langsung di Raspberry Pi 5** (28.2 ms/inferensi, 13.85 W) — referensi angka pembanding untuk Fase 4 (simulasi resource) & Fase 6 (deploy). | `3-edge-benchmark/YOLOv4Tiny-RaspberryPi5-Aerial.pdf` |
| 9  | A Comprehensive Evaluation of Deep Learning Object Detection Models on Heterogeneous Edge Devices | 2024 — arXiv:2409.16808 | Benchmark YOLOv8/EfficientDet/SSD di Raspberry Pi 3/4/5 (dengan/tanpa Coral TPU), Jetson Nano/Orin — data pembanding kecepatan/energi/akurasi. | `3-edge-benchmark/ObjectDetection-EdgeDevices-Benchmark.pdf` |
| 10 | Lite VLA: Efficient Vision-Language-Action Control on CPU-Bound Edge Robots | 2025 — arXiv:2511.05642 | VLA (bukan cuma grounding) dengan LoRA + 4-bit quantization berjalan di Raspberry Pi 4 CPU — referensi teknik kompresi & ekspektasi latensi realistis di Pi. | `3-edge-benchmark/LiteVLA-EdgeRobot.pdf` |
| 11 | Embodied Foundation Models at the Edge: A Survey of Deployment Constraints and Mitigation Strategies | 2026 — arXiv:2603.16952 | Survei kendala deployment foundation model (termasuk VLM) di robot edge & strategi mitigasinya. | `5-survei/EmbodiedFM-Edge-Survey.pdf` |
| 12 | TinyVLM: Zero-Shot Object Detection on Microcontrollers via Vision-Language Distillation with Matryoshka Embeddings | 2026 — arXiv:2603.00136 | Contoh ekstrem distilasi VLM ke perangkat jauh lebih terbatas dari Pi (mikrokontroler) — referensi batas bawah kompresi yang mungkin. | `1-model-diuji/TinyVLM-Microcontroller.pdf` |
| 13 | Open-vocabulary Object Detection via Vision and Language Knowledge Distillation (ViLD) | Xiuye Gu, Tsung-Yi Lin, Weicheng Kuo, Yin Cui (Google Research), 2021 — arXiv:2104.13921 | Paper foundational teknik distilasi VLM→detector ringan untuk deteksi open-vocabulary — dasar konseptual banyak paper distilasi setelahnya. | `1-model-diuji/ViLD-OpenVocab-Distillation.pdf` |
| 14 | Vision-Language Navigation for Aerial Robots: Towards the Era of Large Language Models | 2026 — arXiv:2604.07705 | **Jawaban untuk domain udara**: tantangan spesifik VLM grounding di drone/UAV (6-DoF, viewpoint dari ketinggian, computational constraint onboard). | `5-survei/AerialVLN-Survey.pdf` |
| 15 | A Structured Review of Underwater Object Detection Challenges and Solutions: From Traditional to Large Vision Language Models | 2025 — arXiv:2509.08490 | **Jawaban untuk domain laut**: tantangan spesifik deteksi objek bawah air (degradasi visual, turbidity) & potensi/batas LVLM di sana. | `5-survei/UnderwaterOD-LVLM-Review.pdf` |
| 16 | Deploying Foundation Model-Enabled Air and Ground Robots in the Field: Challenges and Opportunities | 2025 — arXiv:2505.09477 | **Jawaban untuk domain darat+udara sekaligus**: studi lapangan nyata deployment foundation model di robot darat dan udara — tantangan generalisasi lintas platform. | `5-survei/AirGroundRobots-FoundationModels.pdf` |
| 17 | GPTQ: Accurate Post-Training Quantization for Generative Pre-trained Transformers | Elias Frantar, Saleh Ashkboos, Torsten Hoefler, Dan Alistarh, 2023 (ICLR) — arXiv:2210.17323 | **Teknik kuantisasi foundational.** Kuantisasi 1-shot berbasis informasi orde-2, turunkan bit-width ke 3–4 bit dengan akurasi terjaga — kandidat metode untuk mengompresi Rex-Omni-3B di Fase 2. | `2-kompresi/GPTQ.pdf` |
| 18 | AWQ: Activation-aware Weight Quantization for LLM Compression and Acceleration | Ji Lin, Jiaming Tang, Haotian Tang, et al. (MIT, 2023) — arXiv:2306.00978 | Kuantisasi hardware-friendly, hanya kuantisasi bobot berdasar aktivasi — sering dipakai bareng/dibanding GPTQ, relevan untuk keputusan metode kuantisasi Rex-Omni-3B. | `2-kompresi/AWQ.pdf` |
| 19 | Post Training Quantization of Large Language Models with Microscaling Formats | 2024 — arXiv:2405.07135 | Teknik PTQ lebih baru dengan format microscaling — pembanding tambahan terhadap GPTQ/AWQ. | `2-kompresi/PTQ-MicroscalingFormats.pdf` |
| 20 | Structural Pruning of Large Vision Language Models: A Comprehensive Study on Pruning Dynamics, Recovery, and Data Efficiency | 2026 — arXiv:2604.24380 | Studi mendalam pruning struktural pada VLM besar: recovery hanya butuh ~5% data asli untuk tetap 95% performa — sangat relevan untuk strategi pruning Rex-Omni-3B. | `2-kompresi/StructuralPruning-LargeVLM.pdf` |
| 21 | UPop: Unified and Progressive Pruning for Compressing Vision-Language Transformers | 2023 — arXiv:2301.13741 | Paper foundational pruning terstruktur (baris/kolom) khusus untuk Vision-Language Transformer. | `2-kompresi/UPop-VLM-Pruning.pdf` |
| 22 | MobileVLM: A Fast, Strong and Open Vision Language Assistant for Mobile Devices | Xiangxiang Chu et al., 2023 — arXiv:2312.16886 | Contoh desain VLM efisien (1.4B–2.7B) dari awal untuk mobile — referensi arsitektur kalau kompresi Rex-Omni tidak cukup dan perlu redesain/distilasi ke arsitektur lebih kecil. | `1-model-diuji/MobileVLM.pdf` |
| 23 | Efficient Deployment of Vision-Language Models on Mobile Devices: A Case Study on OnePlus 13R | 2025 — arXiv:2507.08505 | **Studi kasus deployment VLM ke perangkat riil** — template metodologi yang bisa ditiru untuk studi kasus deployment Rex-Omni ke Raspberry Pi 5 di skripsi ini. | `3-edge-benchmark/VLM-MobileDeployment-CaseStudy.pdf` |
| 24 | An Evaluation of LLMs Inference on Popular Single-board Computers | 2025 — arXiv:2511.07425 | **Benchmark 25 LLM terkuantisasi langsung di Raspberry Pi 5** (dan SBC lain) pakai Ollama/Llamafile — data pembanding throughput/power paling relevan untuk Fase 4 & 6. | `3-edge-benchmark/LLM-Inference-SingleBoardComputers.pdf` |
| 25 | Scaling Laws for Energy Efficiency of Local LLMs | 2026 — arXiv:2512.16531 | Benchmark sistematis LLM di Raspberry Pi 5 dari sisi hukum skala efisiensi energi — relevan untuk analisis trade-off ukuran model vs konsumsi daya di skripsi. | `3-edge-benchmark/ScalingLaws-EnergyEfficiency-LocalLLM.pdf` |
| 26 | Sustainable LLM Inference for Edge AI: Evaluating Quantized LLMs for Energy Efficiency, Output Accuracy, and Inference Latency | 2025 — arXiv:2504.03360 | Evaluasi LLM terkuantisasi dari 3 sisi sekaligus (energi, akurasi, latensi) — kerangka evaluasi yang relevan ditiru untuk laporan hasil di skripsi. | `3-edge-benchmark/Sustainable-LLM-Inference-EdgeAI.pdf` |
| 27 | LLMPi: Optimizing LLMs for High-Throughput on Raspberry Pi | Ardakani et al., CVPR 2025 Workshop (EDGE) | **Paling langsung relevan secara judul** — optimasi LLM untuk throughput tinggi spesifik di Raspberry Pi. | `3-edge-benchmark/LLMPi-RaspberryPi.pdf` |
| 28 | Real-time open-vocabulary perception for mobile robots on edge devices: a systematic analysis of the accuracy-latency trade-off | Jongyoon Park, Pileun Kim, Daeil Ko (Korea Aerospace University), Frontiers in Robotics and AI, 2025 | Bandingkan NanoOWL vs YOLO-World + NanoSAM/EfficientViT-SAM di robot mobile edge — sumber utama perbandingan model kandidat "cepat tapi bahasa terbatas" di `docs/riset/pemilihan-model.md`. | `6-scopus-sitasi/OpenVocab-EdgeRobot-AccuracyLatency-Tradeoff.pdf` |
| 29 | Which Quantization Should I Use? A Unified Evaluation of llama.cpp Quantization on Llama-3.1-8B-Instruct | Uygar Kurt, 2026 — arXiv:2601.14277 | **Landasan metodologi evaluasi kuantisasi** untuk `docs/riset/desain-penelitian.md` — evaluasi sistematis level kuantisasi GGUF (3–8 bit K-quant & legacy) terhadap benchmark reasoning/knowledge/instruction-following + perplexity + throughput CPU. Diperluas oleh skripsi ini dari LLM teks-only ke VLM grounding multi-task. | `2-kompresi/UnifiedEval-LlamaCpp-Quantization.pdf` |
| 30 | YOLO-World: Real-Time Open-Vocabulary Object Detection | Tianheng Cheng, Lin Song, Yixiao Ge, et al. (Tencent AI Lab), CVPR 2024 — arXiv:2401.17270 | **Salah satu dari 5 model komparasi** di `docs/riset/desain-penelitian.md` §2.1 (varian S: 13M param, 77M setelah reparam). Pembanding *cost-of-language* — detector cepat (52 FPS di V100) tapi vocabulary "di-offline-kan", bukan referring expression penuh. | `1-model-diuji/YOLO-World.pdf` |
| 31 | InternVL 1.5: Closing the Gap to Commercial Multimodal Models with Open-Source Suites | Zhe Chen, Weiyun Wang, Hao Tian, et al. (OpenGVLab/Shanghai AI Lab), 2024 — arXiv:2404.16821 | Arsitektur dasar **InternVL2-2B**, salah satu dari 5 model komparasi (`desain-penelitian.md` §2.1) — pembanding batas bawah ukuran VLM. ⚠️ InternVL2 sendiri **tidak punya paper arXiv terpisah** (rilis lewat [blog post](https://internvl.github.io/blog/2024-07-02-InternVL-2.0/) resmi OpenGVLab) — paper ini adalah rujukan akademik terdekat untuk arsitekturnya. | `1-model-diuji/InternVL-1.5.pdf` |
| 32 | Object detection on low-compute edge SoCs: a reproducible benchmark and deployment guidelines | *Scientific Reports* (Nature), 2026 — **terindeks Scopus** | Landasan metodologi *benchmark* reproducible untuk deteksi objek di edge SoC — pembanding langsung praktik pelaporan hasil (akurasi × latensi × resource) untuk Bab 4. Ditemukan & diunduh otomatis 2026-09-07. | `6-scopus-sitasi/ObjectDetection-LowComputeEdgeSoC-Benchmark.pdf` |
| 33 | Multi-Objective Evaluation of Lightweight AI Models on Low-Cost Edge Devices Using Pareto Fronts | Patricio Rojas-Carrasco, Maria Guinaldo, 2026 — *Applied Sciences* 16(8):3679, MDPI — **terindeks Scopus** | **Landasan langsung Tabel A2 (§12.1 `desain-penelitian.md`)** — Tabel 6 paper ini (Pareto-efficient configurations: akurasi×latensi×memori) jadi pola persis Tabel A2b/A2c kita. Diunduh manual oleh user 2026-09-07 (proteksi bot MDPI blokir fetch otomatis). | `6-scopus-sitasi/applsci-16-03679.pdf` |
| 34 | Systematic Review of Quantization-Optimized Lightweight Transformer Architectures for Real-Time Fruit Ripeness Detection on Edge Devices | Donny Maulana, R Kanesaraj Ramasamy, 2026 — *Computers* 15(1):69, MDPI — **terindeks Scopus** | Systematic review (PRISMA, 22 studi dari Scopus/IEEE/ScienceDirect) — Tabel 5 (kategori ekstraksi data: arsitektur/kuantisasi/metrik/hardware/dataset) memvalidasi field `Schema.md` sudah selaras standar lapangan. Diunduh manual 2026-09-07. | `6-scopus-sitasi/computers-15-00069.pdf` |
| 35 | Beyond Accuracy in AI: A Multi-Objective Benchmark of Inductive Bias, Robustness, Computational Efficiency, and Pareto-Optimal Trade-Off | Hüseyin Enes Okutan, Muhammet Baykara, 2026 — *Applied Sciences* 16(10):4637, MDPI — **terindeks Scopus** | Tabel 18/23 paper ini (rekomendasi multi-kriteria per use-case, BUKAN 1 skor gabungan) jadi landasan langsung Tabel A2c §12.1 — insight utama: Pareto front dihitung per-pasangan kriteria, bisa beda pemenang per pasangan. Diunduh manual 2026-09-07. | `6-scopus-sitasi/applsci-16-04637-v2.pdf` |
| 36 | Vision-Language Models for automated quality control: a benchmarking framework and comprehensive study | Mohamed Abdelkader, 2026 — *Scientific Reports* 16, 24047, Nature — **terindeks Scopus** | **Landasan langsung metode komparasi dua bagian** (skor QC = 0,6·$\bar{A}$ + 0,4·Stabilitas; gerbang kelayakan) dan **5 domain lintas** Tabel A3 (COCO/VisDrone/Brain/Carparts/HAM10000). Dipakai intensif di `deliverable/metopen/latex/main.tex` sebagai `\textcite{Abdelkader2026}`. Dipindahkan dari root 2026-10-13. | `6-scopus-sitasi/s41598-026-55179-4.pdf` |
| 37 | Benchmarking Zero-Shot Open-Vocabulary and Fine-Tuned Object Detectors for Underground Mine Personnel Detection | Ellen Essien, Samuel Frimpong, 2026 — *Sensors* 26(17):5646, MDPI — **terindeks Scopus** | Protokol **pemilihan ambang $\tau$ YOLO-World lewat validasi silang 5-fold** — persis yang dipakai di Fase A (ujicoba ambang; dikutip sebagai `\cite{EssienFrimpong2026}` di main.tex). Dipindahkan dari root 2026-10-13. | `6-scopus-sitasi/sensors-26-05646.pdf` |
| 38 | InternVL3: Exploring Advanced Training and Test-Time Recipes for Open-Source Multimodal Models | Jinguo Zhu et al. (OpenGVLab/Shanghai AI Lab), 2025 — arXiv:2504.10479 | **Paper resmi InternVL3-2B** — model yang benar-benar diuji di Fase A (pengganti InternVL2-2B); melengkapi `InternVL-1.5.pdf` (#31) yang hanya landasan arsitektur generasi lama. Dipindahkan dari root 2026-10-13. | `1-model-diuji/InternVL3.pdf` |
| 39 | QuantFT-VL: Harmonizing Quantization and LoRA for Efficient Mobile Vision–Language Model Fine-Tuning | 2026 — *Algorithms* 19(3):364, MDPI | **Kuantisasi + LoRA serentak** (inisialisasi LoRA dari residu kuantisasi, `Q + AB^T`) — rujukan teknis desain **Fase C** (interaksi *tuning* × kuantisasi, QLoRA-vs-FP16) yang berfokus pada pemulihan akurasi akibat kompresi. Dipindahkan dari root 2026-10-13. | `2-kompresi/QuantFT-VL.pdf` |

## Tambahan 2026-11-01: streaming kamera di Jetson 4 GB

| No | Paper | Model yang diukur | Hasil kunci |
|---|---|---|---|
| 40 | Benchmarking DL Models on NVIDIA Jetson Nano for Real-Time Systems (arXiv:2406.17749) | AlexNet, VGG, ResNet, SqueezeNet, DenseNet, ShuffleNetV2, MobileNetV2, ResNetV2, 3D-CNN, AE | Jetson Nano 4 GB + TensorRT: rata-rata +16,11%; MobileNetV2 5,04 s → 0,30 s (16,7×) |
| 41 | Benchmarking Jetson Edge Devices with an End-to-end Video-based Anomaly Detection System (arXiv:2307.16834) | RTFM + ResNet50-I3D (PySlowfast) | **Jetson Nano 4 GB: 1,55 FPS, RAM 2,61 GB**; Orin Nano 47,56 FPS (3,11 GB) |
| 42 | A Performance Analysis of YOLO Models for Constrained Edge Devices in Drone Applications (arXiv:2502.15737) | YOLOv8n, YOLOv8s | Orin Nano INT8 44,9 FPS; pipeline end-to-end ±20 FPS; RPi5 7–8 FPS (bukan Nano) |
| 43 | LiteVLM (arXiv:2506.07416) | VLM pipeline (patch/token selection + speculative decoding) | DRIVE Thor: latensi 2,5× lebih rendah; 3,2× dengan FP8 |
| 44 | Venus (arXiv:2512.07344) | VLM online video + edge memory/keyframe retrieval | 15×–131× lebih cepat; keyframe dikirim ke VLM cloud |
| 45 | edgeVLM (arXiv:2508.12638) | SVLM lokal + LVLM cloud | Arsitektur real-time cloud–edge; bukan model tunggal |
| 46 | Mobile-VideoGPT (arXiv:2503.21782) | Mobile-VideoGPT-0.5B | Jetson Orin: 7,3 token/detik |
| 47 | VLMs on the Edge for Real-Time Robotic Perception (arXiv:2601.14921) | LLaMA-3.2-11B-Vision, Qwen2-VL-2B | Qwen2-VL-2B sub-detik di edge node (bukan Nano) |
| 48 | K-Track (arXiv:2512.10628) | CoTracker3, Track-On, SpatialTracker, TAPIR | Keyframe + Kalman, 5–10× lebih cepat, >85% akurasi; uji utama di Orin Nano |
| 49 | Dispider (arXiv:2501.03218) | Video LLM streaming | Pisahkan persepsi/keputusan/reaksi agar video tidak terblokir decoding |

Kesimpulan untuk Nano B01 4 GB: detektor kecil (YOLOv8n/MobileNetV2) masih bisa beberapa FPS; VLM 3B tidak layak untuk frame kamera. Arsitektur yang didukung bukti: keyframe VLM + tracker/Kalman (K-Track), atau detektor real-time + VLM asinkron.

## ⚠️ Catatan penamaan folder (2026-09-07)

Folder ini **berganti nama dari `artikel/` menjadi `article/`** di suatu titik (bukan
dilakukan lewat sesi Claude Code ini) — tapi hampir SEMUA dokumen proyek (`README.md`,
`.agent/MEMORY.md`, `.agent/HANDOFF.md`, `.agent/PROGRESS.md`, `docs/*.md`) masih merujuk ke `artikel/` dengan
ejaan Indonesia (konsisten dengan konvensi "seluruh dokumen Bahasa Indonesia" di
`.agent/MEMORY.md`). Belum diputuskan/diperbaiki: apakah folder dikembalikan ke `artikel/`
(lebih konsisten, perubahan lebih kecil), atau seluruh referensi di dokumen diubah ke
`article/`. Lihat `.agent/HANDOFF.md` entri 2026-09-07 kalau ada tindak lanjut.

## Riset lanjutan: pemilihan model & teknik kompresi

Sintesis lengkap (perbandingan kandidat model, teknik kompresi, toolchain deployment ke
Raspberry Pi) ada di **[`docs/riset/pemilihan-model.md`](../docs/riset/pemilihan-model.md)**.

## Ringkasan: Bisa dipakai untuk robot darat / udara / laut?

Lihat pembahasan lengkap di `docs/` (akan ditambahkan) atau tanyakan ke AI assistant sesi
berikutnya — ringkasan singkat: **prinsip kompresinya generic dan portable ke ketiga domain,
tapi model & data hasil kompresi di proyek ini TIDAK otomatis "plug-and-play" ke robot udara
atau laut** karena perbedaan viewpoint, kondisi visual, dan constraint hardware/real-time
di tiap domain. Detail lihat paper #14–16 di atas.
