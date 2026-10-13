# 7-vp-nav-ivc — bacaan untuk special issue VP-NAV (Image and Vision Computing)

> Dikumpulkan **2026-10-06** untuk menilai kelayakan menerbitkan riset ini di special issue
> *Visual Perception enabling Autonomous Navigation (VP-NAV)*, jurnal **Image and Vision
> Computing** (Elsevier, ISSN 0262-8856). Analisis kelayakan: [`docs/riset/kelayakan-special-issue-vp-nav.md`](../../docs/riset/kelayakan-special-issue-vp-nav.md).
>
> **Status 16 PDF: semuanya diverifikasi** (`%PDF-`, halaman pertama cocok dengan judul). Folder ini
> ±104 MB; satu berkas (Boroujeni, 45 MB) mendominasi.

## Cara tiap berkas diperoleh

| Cara | Berkas |
|---|---|
| arXiv (**preprint**, bukan versi terbit — kutip DOI versi terbit) | Boroujeni, Montello, Nkegoum, Jin, Han, Xu, Zhang (7 berkas) |
| Open access, curl dari lokasi OA (OpenAlex); tata letak jurnal terlihat di halaman 1 | Yao (MiniCPM-V, *Nat. Commun.*), Yao (AeroVerse), Suwannaphong (repositori Aberdeen) |
| CDN berkas publik MDPI (artikel CC BY; halaman `mdpi.com/.../pdf` menampilkan layar kosong untuk otomasi, tidak dilewati) | Zhou (OVD-UAV), Krupáš |
| ScienceDirect, **login institusi UNNES milik user sendiri** (user login manual; kata sandi tidak pernah diketik/disimpan oleh asisten) | Yang H. (HBMF-YOLO), Upadhyay, Yang C., Guo |

Versi arXiv yang terunduh (penanda di halaman 1 PDF): Boroujeni `2510.26641v4`, Han `2504.02477v3`,
Montello `2501.07451v4`, Nkegoum `2509.20905v1`, Jin `2405.10739v3`, Xu `2504.09587v4`, Zhang `2406.20076v5`.
Sembilan berkas lain (tanpa penanda arXiv) adalah PDF penerbit.

## Daftar (urut kedekatan dengan tema CFP → riset ini)

| # | Berkas | Rujukan (dari OpenAlex + halaman 1 PDF) | Kegunaan untuk riset ini (fakta dari teks PDF) |
|---|---|---|---|
| 1 | `Boroujeni2026-All-you-need-for-object-detection-…` | S. P. H. Boroujeni dkk., *Image Vis. Comput.* 169, 105944 (2026), doi:10.1016/j.imavis.2026.105944 | Survei deteksi objek kendaraan otonom: sensor+fusi, simulator, dataset, dan paradigma VLM/LLM/GenAI. **Terdekat dengan tema CFP**; bukti IVC menerbitkan survei VLM-untuk-persepsi-navigasi. |
| 2 | `Yang2026-HBMF-YOLO-…` | H. Yang dkk., *Image Vis. Comput.* 169, 105958 (2026), doi:10.1016/j.imavis.2026.105958 | **Tolok ukur "bar" IVC untuk edge**: deteksi cuaca buruk (malam/hujan/kabut) di BDD-10k, KITTI, RTTS; dideploy di Jetson AGX Orin, 42 FPS; diuji di kendaraan eksperimen. |
| 3 | `Upadhyay2026-Lightweight-VQA-…` | S. Upadhyay dkk., *Image Vis. Comput.* 170, 105962 (2026), doi:10.1016/j.imavis.2026.105962 | **Pembanding terdekat (edge)**: VQA-lite (distilasi, Soft-MoE) di Jetson **Orin Nano 8 GB**; mengukur memori GPU, latensi, throughput, daya, suhu pada VizWiz. Tidak membahas kuantisasi/grounding → celah riset ini. |
| 4 | `Zhou2025-Open-Vocabulary-detection-UAV-review.pdf` | Y. Zhou dkk., *Drones* 9, 557 (2025), doi:10.3390/drones9080557 | Ulasan OVD untuk UAV. **Menyatakan eksplisit** perlunya riset kompresi (PTQ/QAT) untuk model deteksi vocab-terbuka → mendukung klaim celah. |
| 5 | `Yao2025-Efficient-GPT-4V-level-…` (MiniCPM-V) | Y. Yao dkk., *Nat. Commun.* 16, 5509 (2025), doi:10.1038/s41467-025-61040-5 | Kuantisasi **Q4_K_M via llama.cpp**: memori 16–17 GB → ±5 GB di ponsel. Dasar metodologi GGUF; **tidak** menganalisis degradasi per-tugas grounding. |
| 6 | `Han2025-Multimodal-fusion-and-VLM-…` | X. Han dkk., *Inf. Fusion* 126, 103652 (OpenAlex: 2025), doi:10.1016/j.inffus.2025.103652 | Survei fusi multimodal + VLM untuk robot vision (SLAM, navigasi, scene understanding) — kerangka "task-oriented" untuk Bab pendahuluan. |
| 7 | `Xu2026-GeoNav-…` | H. Xu dkk., *Pattern Recognit.* 177, 113365 (2026), doi:10.1016/j.patcog.2026.113365 | Agen MLLM navigasi UAV berbahasa (landmark → cari target → lokalisasi presisi): contoh **jalur dari grounding ke navigasi** untuk framing. |
| 8 | `Yao2025-AeroVerse-Review-…` | F. Yao dkk., *Innov. Inform.* 1, 100015 (2025), doi:10.59717/j.xinn-inform.2025.100015 | Survei aerial embodied vision-and-language navigation (simulator, dataset, tantangan). |
| 9 | `Krupas2025-Multimodal-AI-for-UAV-…` | M. Krupáš dkk., *Electronics* 14, 3548 (2025), doi:10.3390/electronics14173548 | VLM untuk UAV dalam kolaborasi manusia-mesin. |
| 10 | `Guo2026-Visual-Grounding-in-2D-and-3D-survey.pdf` | K. Guo dkk., *Inf. Fusion* 126, 103625 (2026), doi:10.1016/j.inffus.2025.103625 | Survei visual grounding 2D/3D; definisi/taksonomi tugas grounding. |
| 11 | `Jin2025-Efficient-multimodal-large-language-models-…` | Y. Jin dkk., *Vis. Intell.* 3 (2025), doi:10.1007/s44267-025-00099-6 | Survei MLLM efisien; kuantisasi dibahas luas, tetapi **tidak** ditemukan pembahasan dampaknya pada grounding/deteksi. |
| 12 | `Montello2026-A-survey-on-dynamic-neural-networks-…` | F. Montello dkk., *Image Vis. Comput.* 170, 105980 (2026), doi:10.1016/j.imavis.2026.105980 | Kompresi statis (pruning, kuantisasi) mengabaikan kompleksitas input → bahan diskusi keterbatasan kuantisasi statis di edge. |
| 13 | `Zhang2026-EVF-SAM-…` | Y. Zhang dkk., *Image Vis. Comput.* 173, 106028 (2026), doi:10.1016/j.imavis.2026.106028 | Segmentasi berprompt teks (RefCOCO): contoh riset VLM-grounding yang diterbitkan IVC. Perifer. |
| 14 | `Nkegoum2026-FSMODNet-…` | M. Nkegoum dkk., *Image Vis. Comput.* 175, 106152 (2026), doi:10.1016/j.imavis.2026.106152 | Deteksi few-shot visible+termal (fusi sensor). Perifer; contoh deteksi kondisi sulit di IVC. |
| 15 | `Yang2026-VLM-guided-image-restoration.pdf` | C. Yang dkk., *Image Vis. Comput.* 173, 106091 (2026), doi:10.1016/j.imavis.2026.106091 | VLM untuk restorasi citra terdegradasi. Perifer; terkait Fase D (degradasi). |
| 16 | `Suwannaphong2025-Optimising-TinyML-…` | T. Suwannaphong dkk., *Sci. Rep.* 15, 10081 (2025), doi:10.1038/s41598-025-94205-9 | Kuantisasi + distilasi TinyML untuk lokalisasi indoor di edge (**bukan** visi). Hanya rujukan metodologi kuantisasi di edge. |

## Peringatan penggunaan

- Kutip **versi terbit (DOI)**, bukan preprint arXiv; periksa angka/halaman terhadap versi terbit sebelum dikutip.
- Kolom "Kegunaan" ditulis dari abstrak dan kutipan terpilih, **bukan** dari pembacaan penuh ke-16 makalah.
- Folder `6-scopus-sitasi/` tetap penentu syarat "≥5 artikel jurnal internasional"; folder ini belum diverifikasi status Scopus tiap jurnalnya (IVC: CiteScore 7,7 dan IF 5,0 tertera di halaman jurnal, 2026-10-06).
