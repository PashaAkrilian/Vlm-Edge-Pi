# Index Paper & Referensi

Simpan file PDF paper di folder ini (`artikel/`), lalu daftarkan pada tabel di bawah.

Paper #1–2 adalah model acuan utama (lihat `MEMORY.md`). Paper #3 adalah base architecture
Rex-Omni. Paper #4–9 tentang kompresi/efisiensi VLM & deployment edge (termasuk benchmark
langsung di Raspberry Pi). Paper #10–12 tentang distilasi/model super-ringan untuk deteksi
open-vocabulary. Paper #13–15 menjawab pertanyaan "apakah bisa diimplementasikan ke robot
darat/udara/laut?" — lihat ringkasan di bawah tabel. Paper #17–27 (ditambahkan 2026-08-20,
riset lanjutan fokus kompresi→Raspberry Pi) adalah pendalaman teknik kuantisasi (GPTQ/AWQ),
pruning VLM, dan bukti empiris LLM/VLM berjalan langsung di Raspberry Pi/SBC lain.

| No | Judul Paper | Penulis/Tahun | Relevansi | File |
|----|-------------|---------------|-----------|------|
| 1  | Rex-Omni: Detect Anything via Next Point Prediction | Qing Jiang, Junan Huo, Xingyu Chen, et al. (IDEA-Research), 2025 — arXiv:2510.12798 | **Model acuan eksperimen utama.** Grounding/deteksi objek 3B-parameter via next-point-prediction, dasar untuk semua eksperimen kompresi di proyek ini. | `Rex-Omni.pdf` |
| 2  | LocateAnything: Fast and High-Quality Vision-Language Grounding with Parallel Box Decoding | NVIDIA Research, 2026 — arXiv:2605.27365 | Pembanding konseptual utama. Bobot model (`nvidia/LocateAnything-3B`) sebenarnya **sudah tersedia publik di Hugging Face** per Juni 2026 — perlu update `MEMORY.md`/asumsi awal riset jika akan dipertimbangkan ulang sebagai model acuan alternatif. | `LocateAnything.pdf` |
| 3  | Qwen2.5-VL Technical Report | Shuai Bai et al. (Qwen Team, Alibaba), 2025 — arXiv:2502.13923 | Base architecture yang dipakai Rex-Omni (fine-tuned di atas Qwen2.5-VL). Penting untuk memahami komponen apa saja yang bisa/perlu dikompresi. | `Qwen2.5-VL.pdf` |
| 4  | Vision-Language Models for Edge Networks: A Comprehensive Survey | 2025 — arXiv:2502.07855 | Survei teknik kompresi VLM (pruning, quantization, distillation) & tantangan deployment edge — peta jalan umum untuk Fase 2 (kompresi). | `VLM-Edge-Networks-Survey.pdf` |
| 5  | A Survey on Efficient Vision-Language Models | 2025 — arXiv:2504.09724 | Survei teknik efisiensi VLM: quantization, low-rank approximation, pruning, knowledge distillation. | `Efficient-VLM-Survey.pdf` |
| 6  | Rethinking Small VLM Quantization: From Component-Wise Analysis to Hardware-Aware Edge Deployment | 2026 — arXiv:2607.08029 | Analisis kuantisasi per-komponen untuk VLM kecil, hardware-aware — sangat relevan untuk strategi kuantisasi Rex-Omni-3B target Pi 5. | `Small-VLM-Quantization-Edge.pdf` |
| 7  | Vision Transformers on the Edge: A Comprehensive Survey of Model Compression and Acceleration Strategies | 2025 — arXiv:2503.02891 | Survei kompresi & akselerasi ViT (backbone visual VLM) di edge device. | `ViT-Edge-Compression-Survey.pdf` |
| 8  | Efficient Edge Deployment of Quantized YOLOv4-Tiny for Aerial Emergency Object Detection on Raspberry Pi 5 | 2025 — arXiv:2506.09300 | **Benchmark langsung di Raspberry Pi 5** (28.2 ms/inferensi, 13.85 W) — referensi angka pembanding untuk Fase 4 (simulasi resource) & Fase 6 (deploy). | `YOLOv4Tiny-RaspberryPi5-Aerial.pdf` |
| 9  | A Comprehensive Evaluation of Deep Learning Object Detection Models on Heterogeneous Edge Devices | 2024 — arXiv:2409.16808 | Benchmark YOLOv8/EfficientDet/SSD di Raspberry Pi 3/4/5 (dengan/tanpa Coral TPU), Jetson Nano/Orin — data pembanding kecepatan/energi/akurasi. | `ObjectDetection-EdgeDevices-Benchmark.pdf` |
| 10 | Lite VLA: Efficient Vision-Language-Action Control on CPU-Bound Edge Robots | 2025 — arXiv:2511.05642 | VLA (bukan cuma grounding) dengan LoRA + 4-bit quantization berjalan di Raspberry Pi 4 CPU — referensi teknik kompresi & ekspektasi latensi realistis di Pi. | `LiteVLA-EdgeRobot.pdf` |
| 11 | Embodied Foundation Models at the Edge: A Survey of Deployment Constraints and Mitigation Strategies | 2026 — arXiv:2603.16952 | Survei kendala deployment foundation model (termasuk VLM) di robot edge & strategi mitigasinya. | `EmbodiedFM-Edge-Survey.pdf` |
| 12 | TinyVLM: Zero-Shot Object Detection on Microcontrollers via Vision-Language Distillation with Matryoshka Embeddings | 2026 — arXiv:2603.00136 | Contoh ekstrem distilasi VLM ke perangkat jauh lebih terbatas dari Pi (mikrokontroler) — referensi batas bawah kompresi yang mungkin. | `TinyVLM-Microcontroller.pdf` |
| 13 | Open-vocabulary Object Detection via Vision and Language Knowledge Distillation (ViLD) | Xiuye Gu, Tsung-Yi Lin, Weicheng Kuo, Yin Cui (Google Research), 2021 — arXiv:2104.13921 | Paper foundational teknik distilasi VLM→detector ringan untuk deteksi open-vocabulary — dasar konseptual banyak paper distilasi setelahnya. | `ViLD-OpenVocab-Distillation.pdf` |
| 14 | Vision-Language Navigation for Aerial Robots: Towards the Era of Large Language Models | 2026 — arXiv:2604.07705 | **Jawaban untuk domain udara**: tantangan spesifik VLM grounding di drone/UAV (6-DoF, viewpoint dari ketinggian, computational constraint onboard). | `AerialVLN-Survey.pdf` |
| 15 | A Structured Review of Underwater Object Detection Challenges and Solutions: From Traditional to Large Vision Language Models | 2025 — arXiv:2509.08490 | **Jawaban untuk domain laut**: tantangan spesifik deteksi objek bawah air (degradasi visual, turbidity) & potensi/batas LVLM di sana. | `UnderwaterOD-LVLM-Review.pdf` |
| 16 | Deploying Foundation Model-Enabled Air and Ground Robots in the Field: Challenges and Opportunities | 2025 — arXiv:2505.09477 | **Jawaban untuk domain darat+udara sekaligus**: studi lapangan nyata deployment foundation model di robot darat dan udara — tantangan generalisasi lintas platform. | `AirGroundRobots-FoundationModels.pdf` |
| 17 | GPTQ: Accurate Post-Training Quantization for Generative Pre-trained Transformers | Elias Frantar, Saleh Ashkboos, Torsten Hoefler, Dan Alistarh, 2023 (ICLR) — arXiv:2210.17323 | **Teknik kuantisasi foundational.** Kuantisasi 1-shot berbasis informasi orde-2, turunkan bit-width ke 3–4 bit dengan akurasi terjaga — kandidat metode untuk mengompresi Rex-Omni-3B di Fase 2. | `GPTQ.pdf` |
| 18 | AWQ: Activation-aware Weight Quantization for LLM Compression and Acceleration | Ji Lin, Jiaming Tang, Haotian Tang, et al. (MIT, 2023) — arXiv:2306.00978 | Kuantisasi hardware-friendly, hanya kuantisasi bobot berdasar aktivasi — sering dipakai bareng/dibanding GPTQ, relevan untuk keputusan metode kuantisasi Rex-Omni-3B. | `AWQ.pdf` |
| 19 | Post Training Quantization of Large Language Models with Microscaling Formats | 2024 — arXiv:2405.07135 | Teknik PTQ lebih baru dengan format microscaling — pembanding tambahan terhadap GPTQ/AWQ. | `PTQ-MicroscalingFormats.pdf` |
| 20 | Structural Pruning of Large Vision Language Models: A Comprehensive Study on Pruning Dynamics, Recovery, and Data Efficiency | 2026 — arXiv:2604.24380 | Studi mendalam pruning struktural pada VLM besar: recovery hanya butuh ~5% data asli untuk tetap 95% performa — sangat relevan untuk strategi pruning Rex-Omni-3B. | `StructuralPruning-LargeVLM.pdf` |
| 21 | UPop: Unified and Progressive Pruning for Compressing Vision-Language Transformers | 2023 — arXiv:2301.13741 | Paper foundational pruning terstruktur (baris/kolom) khusus untuk Vision-Language Transformer. | `UPop-VLM-Pruning.pdf` |
| 22 | MobileVLM: A Fast, Strong and Open Vision Language Assistant for Mobile Devices | Xiangxiang Chu et al., 2023 — arXiv:2312.16886 | Contoh desain VLM efisien (1.4B–2.7B) dari awal untuk mobile — referensi arsitektur kalau kompresi Rex-Omni tidak cukup dan perlu redesain/distilasi ke arsitektur lebih kecil. | `MobileVLM.pdf` |
| 23 | Efficient Deployment of Vision-Language Models on Mobile Devices: A Case Study on OnePlus 13R | 2025 — arXiv:2507.08505 | **Studi kasus deployment VLM ke perangkat riil** — template metodologi yang bisa ditiru untuk studi kasus deployment Rex-Omni ke Raspberry Pi 5 di skripsi ini. | `VLM-MobileDeployment-CaseStudy.pdf` |
| 24 | An Evaluation of LLMs Inference on Popular Single-board Computers | 2025 — arXiv:2511.07425 | **Benchmark 25 LLM terkuantisasi langsung di Raspberry Pi 5** (dan SBC lain) pakai Ollama/Llamafile — data pembanding throughput/power paling relevan untuk Fase 4 & 6. | `LLM-Inference-SingleBoardComputers.pdf` |
| 25 | Scaling Laws for Energy Efficiency of Local LLMs | 2026 — arXiv:2512.16531 | Benchmark sistematis LLM di Raspberry Pi 5 dari sisi hukum skala efisiensi energi — relevan untuk analisis trade-off ukuran model vs konsumsi daya di skripsi. | `ScalingLaws-EnergyEfficiency-LocalLLM.pdf` |
| 26 | Sustainable LLM Inference for Edge AI: Evaluating Quantized LLMs for Energy Efficiency, Output Accuracy, and Inference Latency | 2025 — arXiv:2504.03360 | Evaluasi LLM terkuantisasi dari 3 sisi sekaligus (energi, akurasi, latensi) — kerangka evaluasi yang relevan ditiru untuk laporan hasil di skripsi. | `Sustainable-LLM-Inference-EdgeAI.pdf` |
| 27 | LLMPi: Optimizing LLMs for High-Throughput on Raspberry Pi | Ardakani et al., CVPR 2025 Workshop (EDGE) | **Paling langsung relevan secara judul** — optimasi LLM untuk throughput tinggi spesifik di Raspberry Pi. | `LLMPi-RaspberryPi.pdf` |
| 28 | Real-time open-vocabulary perception for mobile robots on edge devices: a systematic analysis of the accuracy-latency trade-off | Jongyoon Park, Pileun Kim, Daeil Ko (Korea Aerospace University), Frontiers in Robotics and AI, 2025 | Bandingkan NanoOWL vs YOLO-World + NanoSAM/EfficientViT-SAM di robot mobile edge — sumber utama perbandingan model kandidat "cepat tapi bahasa terbatas" di `docs/pemilihan-model-dan-teknik-kompresi.md`. | `OpenVocab-EdgeRobot-AccuracyLatency-Tradeoff.pdf` |
| 29 | Which Quantization Should I Use? A Unified Evaluation of llama.cpp Quantization on Llama-3.1-8B-Instruct | Uygar Kurt, 2026 — arXiv:2601.14277 | **Landasan metodologi evaluasi kuantisasi** untuk `docs/metopen-design.md` — evaluasi sistematis level kuantisasi GGUF (3–8 bit K-quant & legacy) terhadap benchmark reasoning/knowledge/instruction-following + perplexity + throughput CPU. Diperluas oleh skripsi ini dari LLM teks-only ke VLM grounding multi-task. | `UnifiedEval-LlamaCpp-Quantization.pdf` |

## Riset lanjutan: pemilihan model & teknik kompresi

Sintesis lengkap (perbandingan kandidat model, teknik kompresi, toolchain deployment ke
Raspberry Pi) ada di **[`docs/pemilihan-model-dan-teknik-kompresi.md`](../docs/pemilihan-model-dan-teknik-kompresi.md)**.

## Ringkasan: Bisa dipakai untuk robot darat / udara / laut?

Lihat pembahasan lengkap di `docs/` (akan ditambahkan) atau tanyakan ke AI assistant sesi
berikutnya — ringkasan singkat: **prinsip kompresinya generic dan portable ke ketiga domain,
tapi model & data hasil kompresi di proyek ini TIDAK otomatis "plug-and-play" ke robot udara
atau laut** karena perbedaan viewpoint, kondisi visual, dan constraint hardware/real-time
di tiap domain. Detail lihat paper #14–16 di atas.
