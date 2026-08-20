# Index Paper & Referensi

Simpan file PDF paper di folder ini (`artikel/`), lalu daftarkan pada tabel di bawah.

Paper #1–2 adalah model acuan utama (lihat `MEMORY.md`). Paper #3 adalah base architecture
Rex-Omni. Paper #4–9 tentang kompresi/efisiensi VLM & deployment edge (termasuk benchmark
langsung di Raspberry Pi). Paper #10–12 tentang distilasi/model super-ringan untuk deteksi
open-vocabulary. Paper #13–15 menjawab pertanyaan "apakah bisa diimplementasikan ke robot
darat/udara/laut?" — lihat ringkasan di bawah tabel.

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

## Ringkasan: Bisa dipakai untuk robot darat / udara / laut?

Lihat pembahasan lengkap di `docs/` (akan ditambahkan) atau tanyakan ke AI assistant sesi
berikutnya — ringkasan singkat: **prinsip kompresinya generic dan portable ke ketiga domain,
tapi model & data hasil kompresi di proyek ini TIDAK otomatis "plug-and-play" ke robot udara
atau laut** karena perbedaan viewpoint, kondisi visual, dan constraint hardware/real-time
di tiap domain. Detail lihat paper #14–16 di atas.
