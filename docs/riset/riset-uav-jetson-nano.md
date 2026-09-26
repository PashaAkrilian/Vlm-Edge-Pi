# Riset: Jetson Nano B01 sebagai *Companion Computer* UAV (Fokus Computer Vision)

> Disusun 2026-09-26. Tujuan: memetakan **model CV apa** yang nyata dijalankan di
> Jetson Nano pada UAV, **untuk aplikasi apa**, dan **angka performa nyata** yang
> dilaporkan — sebagai preseden literatur untuk skripsi ini (yang memakai Jetson Nano
> B01 sebagai target *deployment*, lihat `desain-penelitian.md` §11).
>
> ⚠️ **Catatan kejujuran**: tidak semua paper di bawah memakai Jetson Nano ORISINAL
> (Maxwell, 4GB — sama dengan B01 milik kita). Banyak literatur UAV terbaru justru
> sudah pindah ke Jetson **Orin** Nano / AGX Xavier yang jauh lebih kuat. Pemisahan
> ini dibuat eksplisit di tabel, jangan sampai tertukar saat dikutip.

---

## 1. Ringkasan temuan utama

**Model yang nyata dipakai di Jetson Nano untuk UAV** (bukan spekulasi — dari paper
yang diunduh):

| Kelas model | Contoh konkret | Sumber |
|---|---|---|
| YOLO ringan (varian *nano*/*tiny*) | YOLOv5n, YOLOv8n, YOLOv9(t), YOLO11n | [8], [9], [2], [3] |
| YOLO yang dimodifikasi utk UAV | **FasterX** (YOLOX + PixSF head + SlimFPN) | [1] |
| Klasifikasi/segmentasi api | model *fire-segmentation* + TensorRT/QAT/AMP | [2] |
| Detektor kecil *custom* hasil NAS | NAS-discovered (−37% GFLOPs vs YOLOv8n) | [7] |

**Aplikasi yang nyata dilaporkan**: deteksi kebakaran hutan/*wildfire* dari udara [2][3],
*surveillance*/pemantauan [3], deteksi drone-lawan (*counter-UAV*) [6], *search and
rescue* [9], pemantauan tanaman & gulma pertanian presisi [7], deteksi objek kecil pada
citra *aerial* (VisDrone) [1], deteksi pejalan kaki + pengenalan aktivitas [5].

**Pola arsitektur yang konsisten di semua paper**: Jetson Nano TIDAK pernah dipakai
untuk model besar — selalu (a) model kelas *nano*/*tiny*, (b) dikompresi/dioptimasi
(TensorRT, FP16, PTQ/QAT), dan (c) dipasang bersama kamera RGB dengan catu daya
terpisah dari sistem penerbangan.

---

## 2. Angka performa nyata yang bisa dikutip

| Temuan | Angka | Sumber |
|---|---|---|
| PTQ pada detektor objek di Jetson Nano | **waktu inferensi turun s.d. 35%**, akurasi turun **<2%** | [4] (mengutip Przewlocka-Rus dkk.) |
| YOLOv8n via TensorRT di Jetson Nano 4GB | 38,6 FPS (jaringan saja); **12,3 FPS sistem hidup** (dgn pra/pasca-proses) | benchmark publik (bukan paper) |
| YOLOv9 + Jetson Nano utk deteksi drone | mAP 95,7%; presisi 0,946; *recall* 0,864; F1 0,903 | [6] |
| Jetson Nano vs Raspberry Pi | Nano lebih cepat & lebih hemat energi, **tapi keduanya tidak memenuhi** kebutuhan *real-time* utk model berat | [4] |
| Daya Jetson Nano | 472 GFLOPS @ ~10 W | umum/datasheet |

**Implikasi langsung ke skripsi ini**: baris pertama tabel (PTQ −35% waktu, <2% akurasi)
adalah preseden literatur paling dekat dengan **RQ4** — bedanya, literatur itu menguji
detektor CNN biasa, sedangkan skripsi ini menguji **VLM *grounding*** dengan kuantisasi
GGUF lintas-tugas. Ini memperkuat argumen kesenjangan (*gap*) di Bab I.

---

## 3. Konfigurasi *companion computer* nyata yang terdokumentasi

Dari [3] (implementasi UAV sungguhan, bukan simulasi):
- **Prosesor**: NVIDIA Jetson Nano **4 GB**, ditempatkan di *cargo bay* pesawat.
- **Sensor**: kamera RGB untuk akuisisi + inferensi *onboard*.
- **Catu daya**: *power bank* 10.000 mAh terpisah, dimodifikasi — **arsitektur daya
  terpisah** yang mengisolasi elektronik payload dari subsistem penerbangan (supaya
  lonjakan arus payload tidak mengganggu *flight controller*).
- **Alasan pemilihan**: akselerasi GPU + kompatibilitas *framework deep learning* di
  bawah kendala SWaP (*size, weight, and power*).

Dari [2]: Jetson Nano **P3450** (kode papan *Developer Kit* — sama keluarga dengan B01),
dioptimasi dengan TensorRT + *Quantization Aware Training* + *Automatic Mixed Precision*
+ kuantisasi FP16, termasuk penulisan *custom CUDA kernel driver* untuk menekan waktu
klasifikasi & konsumsi daya.

Pola integrasi ke *flight controller* (dari praktik lapangan, bukan paper): Jetson
dihubungkan ke Pixhawk lewat **UART/MAVLink** (kabel JST-GH 4-pin ke port TELEM,
dipetakan ke `/dev/ttyTHS1`), data pose dari node ROS dikirim ke topik
`/mavros/vision_pose/pose`.

---

## 4. Daftar artikel

### Sudah diunduh ke `article/`

| # | File | Paper | Hardware yang dipakai | Relevansi |
|---|---|---|---|---|
| [1] | `UAV-FasterX-EdgeGPU-JetsonNano.pdf` | FasterX: Real-Time Object Detection Based on Edge GPUs for UAV Applications (arXiv:2209.03157) | **Jetson Nano** + NX | ⭐ Dataset **VisDrone** — sama dgn dataset *Pointing* skripsi ini |
| [2] | `UAV-WildfireDetection-DroneNetworks.pdf` | Hardware Acceleration for Real-Time Wildfire Detection Onboard Drone Networks (arXiv:2401.08105) | **Jetson Nano P3450** | ⭐ Paling dekat ke B01; TensorRT/QAT/AMP/FP16 |
| [3] | `UAV-WildfireDataset-CompactYOLO.pdf` | Impact of Dataset Composition on Embedded Real-Time UAV Wildfire Detection Using Compact YOLO Models (arXiv:2608.07554) | **Jetson Nano 4 GB** | ⭐ Implementasi UAV fisik lengkap + arsitektur daya |
| [4] | `UAV-YOLO-PerformanceAnalysis.pdf` | A Performance Analysis of You Only Look Once Models (arXiv:2502.15737) | **Jetson Nano**, Orin, Xavier, AGX | ⭐ Sumber angka PTQ −35%/<2% |
| [5] | `UAV-BenchmarkingJetsonEdgeDevices.pdf` | Benchmarking Jetson Edge Devices with an End-to-end Video-based Anomaly Detection System (arXiv:2307.16834) | **Jetson Nano 4GB** vs AGX Xavier vs Orin Nano | Metodologi benchmark lintas-generasi Jetson |
| [6] | `UAV-AerialDetectionReasoning-EmbeddedUAV.pdf` | Real-time Aerial Detection and Reasoning on Embedded-UAVs (arXiv:2305.12414) | ⚠️ Jetson **TX2** (bukan Nano), DJI Matrice 100 | Pipeline deteksi + pengenalan aktivitas |
| [7] | `UAV-WeedDetection-EdgeDevices.pdf` | Resource-Constrained UAV-Based Weed Detection on Edge Devices (arXiv:2604.23442) | ⚠️ AGX Xavier / Orin (bukan Nano) | Pertanian presisi, desain hemat sumber daya |
| [8] | `UAV-Dependability-Survey.pdf` | Dependability of UAV-Based Networks and Computing Systems: A Survey (arXiv:2506.16786) | ⚠️ survei umum, bukan Jetson-spesifik | Konteks luas sistem UAV (54 hlm) |

### Belum bisa diunduh otomatis (MDPI memblokir *bot*) — unduh manual

| Paper | DOI / tautan | Kenapa penting |
|---|---|---|
| Edge Computing-Driven Real-Time Drone Detection Using YOLOv9 and NVIDIA Jetson Nano | [10.3390/drones8110680](https://doi.org/10.3390/drones8110680) | ⭐⭐ **Paling cocok judulnya** — YOLOv9 + Jetson Nano, mAP 95,7% |
| Real-Time Search and Rescue with Drones: Deep Learning for Small-Object Detection Based on YOLO | [10.3390/drones9080514](https://doi.org/10.3390/drones9080514) | SAR + deteksi objek kecil dari udara |
| Deployment-Aware NAS for Lightweight UAV Object Detectors in Precision Agriculture | [10.3390/agriengineering8020043](https://doi.org/10.3390/agriengineering8020043) | NAS hasilkan model −37% GFLOPs, +28,1% kecepatan di Jetson Nano |
| On-Board Small-Scale Object Detection for UAVs | [10.3390/drones7050310](https://doi.org/10.3390/drones7050310) | Deteksi objek kecil *on-board* |

> Cara unduh manual: buka tautan DOI di peramban → tombol "Download PDF" (MDPI *open
> access*, gratis, tidak perlu akun). Ini pola yang sama dengan `applsci-16-03679.pdf`
> dkk. yang sudah diunduh manual pada 2026-09-07.

---

## 5. Catatan untuk skripsi

1. **Tidak ada satu pun** paper di atas yang menjalankan **VLM** (model bahasa-visual)
   di Jetson Nano untuk UAV — semuanya detektor CNN (keluarga YOLO). Ini memperkuat
   klaim kesenjangan penelitian skripsi ini, dan sebaiknya dikutip persis begitu di
   Bab I/II: preseden *ada* untuk CNN ringan, **belum ada** untuk VLM *grounding*.
2. **Peringatan realisme**: [4] mencatat Jetson Nano "tidak memenuhi kebutuhan
   *real-time*" untuk model berat, dan benchmark publik menunjukkan YOLOv8n pun hanya
   ~12 FPS end-to-end. Karena VLM 3B jauh lebih berat dari YOLOv8n, ekspektasi latensi
   VLM di B01 harus ditulis konservatif (konsisten dgn arsitektur *keyframe* §3.7.4 —
   VLM dipanggil berkala, bukan tiap frame).
3. **Kalau nanti Fase D/validasi fisik jadi dilakukan**, konfigurasi daya terpisah di
   [3] (payload vs *flight subsystem*) adalah preseden yang bisa dikutip langsung.
