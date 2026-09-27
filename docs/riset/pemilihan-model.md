# Riset Lanjutan: Pemilihan Model & Teknik Kompresi untuk Perangkat Edge

> Target hardware: **NVIDIA Jetson Nano B01 (4 GB)** sejak 2026-08-24 (sebelumnya
> Raspberry Pi 5). Rujukan "Pi" di bawah yang belum sempat disesuaikan menunjuk ke
> rencana lama; prinsip teknisnya tetap berlaku karena keduanya sama-sama CPU ARM
> dengan jalur deployment GGUF/llama.cpp — yang berubah adalah **anggaran RAM
> (8 GB -> 4 GB shared)**, dan itu justru membuat batasannya LEBIH ketat.

_Ditulis 2026-08-20 (Claude Code), sambil menunggu slot TPU Kaggle. Melengkapi Fase 1
(studi literatur & penetapan model final) di `.agent/PROGRESS.md`. Referensi lengkap ada di
`artikel/README.md`._

> ⚠️ **Update 2026-08-20 (Claude Code, setelah sesi OpenCode)**: Dokumen ini ditulis
> SEBELUM `docs/riset/desain-penelitian.md` memfinalkan **5 model** komparasi resmi (§2.1 di sana).
> Set final = **Rex-Omni-3B, Qwen2.5-VL-3B-Instruct, YOLO-World S, LocateAnything-3B,
> InternVL2-2B** — dua yang terakhir (Qwen2.5-VL-3B-Instruct sebagai model BERDIRI SENDIRI,
> bukan cuma base architecture Rex-Omni; dan InternVL2-2B) **tidak dibahas di tabel di
> bawah**. `desain-penelitian.md` §2.1 adalah rujukan final soal *set model* — tabel di bawah
> ini tetap valid untuk detail teknis kompresi/toolchain per model, plus konteks tambahan
> (Grounding DINO, NanoOWL) yang tidak masuk 5 model final tapi relevan sebagai pembanding
> literatur. Lihat tabel HF model ID di §1.1 (baru) untuk ID persis kelima model final.

## TL;DR

- **Model utama tetap Rex-Omni-3B** — tapi sekarang ada alasan teknis konkret untuk itu
  (bukan cuma "karena bobotnya publik"): Rex-Omni dibangun di atas arsitektur **Qwen2.5-VL**,
  dan Qwen2.5-VL **sudah didukung resmi oleh llama.cpp** (format GGUF) — jalur kompresi ke
  Raspberry Pi sudah ada presedennya, tidak perlu bikin toolchain dari nol.
- **Teknik kompresi yang paling relevan**: kuantisasi ke GGUF format Q4_K_M (lewat
  `llama.cpp`), bukan GPTQ/AWQ murni — karena target akhirnya CPU ARM (Raspberry Pi), dan
  GGUF adalah format yang memang didesain untuk itu (GPTQ/AWQ lebih dioptimalkan untuk GPU).
- **Model pembanding/fallback yang layak dipertimbangkan** kalau Rex-Omni-3B ternyata tidak
  bisa dikompres cukup kecil: **YOLO-World** atau **NanoOWL** — jauh lebih kecil & sudah
  terbukti real-time di edge device, tapi kemampuan bahasanya lebih terbatas (bukan
  referring expression penuh, cuma noun phrase).

---

## 1. Perbandingan Kandidat Model

### 1.1 ID Hugging Face — 5 Model Final (desain-penelitian.md §2.1)

Diverifikasi langsung 2026-08-20 (bukan tebakan), untuk dipakai persis sebagai
`model_path` saat implementasi `scripts/eval/models/<nama>.py` masing-masing:

| Model | HF Model ID | Lisensi | Ada di Kaggle Models? (dicek 2026-08-20) | Paper (`artikel/`) |
|---|---|---|---|---|
| Rex-Omni-3B | `IDEA-Research/Rex-Omni` | — (cek repo) | ❌ Tidak ada — harus inisiasi via kode (HF `snapshot_download`, otomatis di-cache ke Kaggle Model privat setelah run pertama, lihat `scripts/eval/models/kaggle_cache.py`) | #1, `Rex-Omni.pdf` |
| Qwen2.5-VL-3B-Instruct | `Qwen/Qwen2.5-VL-3B-Instruct` | Qwen Research License | ✅ Kemungkinan ada — akun resmi **QwenLM** publish `qwen-lm/qwen2.5-vl` (8 varian ukuran 3.4GB–146GB), slug variasi 3B-Instruct persis belum dipastikan | #3, `Qwen2.5-VL.pdf` |
| YOLO-World S | `wondervictor/YOLO-World-V2.1`; checkpoint `.pth` persis untuk varian S **belum dipastikan** (penamaan repo membingungkan); alternatif lebih praktis: paket `ultralytics` native support, mis. `yolov8s-worldv2.pt` | GPL-3.0 (AGPL kalau lewat Ultralytics) | ⚠️ Ada beberapa upload komunitas, TIDAK ADA yang resmi dari Tencent/AILab-CVC — jangan pakai blind, kualitas/versi tidak terjamin | #30, `YOLO-World.pdf` |
| LocateAnything-3B | `nvidia/LocateAnything-3B` | NVIDIA non-commercial research | ❌ Tidak ada — harus inisiasi via kode | #2, `LocateAnything.pdf` |
| InternVL2-2B | `OpenGVLab/InternVL2-2B` | MIT (cek repo untuk detail) | ❌ Tidak ada model dasar 2B (cuma ada fine-tune 1B tidak resmi dari user lain) — harus inisiasi via kode | #31, `InternVL-1.5.pdf` (⚠️ InternVL2 sendiri tidak punya paper arXiv terpisah, rilis lewat blog resmi) |

> ⚠️ **Lisensi perlu dicek ulang sebelum publikasi skripsi**: YOLO-World lewat
> Ultralytics terikat AGPL-3.0 (implikasi berbeda dari GPL biasa untuk kode turunan) —
> LocateAnything eksplisit *non-commercial research only*. Untuk skripsi (riset
> akademik, tidak komersial) semua kemungkinan aman dipakai, tapi tetap perlu
> dicantumkan di bagian etika/lisensi skripsi.

| Model | Ukuran | Arsitektur | Kemampuan Bahasa | Bukti Edge-Ready | Cocok Jadi Apa |
|---|---|---|---|---|---|
| **Rex-Omni-3B** (IDEA-Research) | 3B | Qwen2.5-VL + next-point-prediction | Referring expression penuh (kalimat kompleks) | Belum ada bukti langsung di Pi — tapi base arch (Qwen2.5-VL) sudah terbukti jalan di GGUF/llama.cpp | **Model utama skripsi** |
| **LocateAnything-3B** (NVIDIA) | 3B | Qwen2.5-3B-Instruct + MoonViT + Parallel Box Decoding | Referring expression penuh | Belum ada bukti di Pi. Arsitektur decoding-nya (parallel, bukan autoregresif) secara teori bisa lebih cepat, tapi juga lebih rumit untuk dikompres/dikonversi ke GGUF (llama.cpp didesain untuk decoding token-demi-token) | Pembanding akurasi (lihat `.agent/MEMORY.md` — bobotnya publik sejak Mei 2026) |
| **Grounding DINO 1.5** | ~172M (Tiny) – lebih besar (Pro) | DINO detector + text encoder | Referring expression (moderat) | Akurasi tertinggi di kelasnya (52.5 AP zero-shot COCO), tapi bukan didesain untuk edge | Baseline akurasi "atas", bukan kandidat deploy |
| **YOLO-World** | Kecil (varian S/X, ~13–71M) | YOLOv8 + RepVL-PAN, vocabulary di-*offline*-kan ke bobot | Terbatas ke **noun phrase** (bukan kalimat kompleks) | **Terbukti**: 52 FPS di V100, ~20x lebih cepat & 5x lebih kecil dari zero-shot detector lain | Fallback kalau Rex-Omni tak muat di Pi |
| **NanoOWL** (+ EfficientViT-SAM) | Sangat kecil | OWL-ViT terdistilasi, dioptimasi TensorRT | Terbatas ke noun phrase | **Terbukti di edge robot**: 47.51 FPS, mIoU 84.64% (paper #28, lihat `artikel/`) — tapi diukur di Jetson (GPU), bukan Pi (CPU-only) | Fallback paling ringan, tapi butuh adaptasi dari TensorRT (Jetson) ke CPU (Pi) |
| **MobileVLM** | 1.4B–2.7B | LLM kecil didesain dari awal untuk mobile | VLM umum (bukan grounding spesifik) | Didesain untuk mobile, tapi bukan model grounding — perlu fine-tune tambahan untuk deteksi objek | Referensi arsitektur kalau perlu redesain dari nol |

### Kenapa bukan langsung pilih YOLO-World/NanoOWL saja?

> ⚠️ **[Direvisi 2026-09-28] Alasan lama di sini melingkar** — berbunyi *"karena judul
> kerja menyebut Vision-Language Model, maka Rex-Omni tetap dipilih"*. Itu memilih model
> karena judulnya, bukan karena kemampuannya, dan pasti diserang penguji. Diganti dengan
> tiga alasan fungsional di bawah, yang kini SUDAH TERUKUR (Fase A, N=300/sel).

Tiga alasan fungsional, bukan alasan judul:

1. **Kosakata terbuka tanpa latih ulang.** Detektor konvensional terkunci pada daftar
   kelas saat dilatih; menambah objek baru di lapangan berarti anotasi + latih ulang.
   Untuk UAV yang misinya berubah-ubah, itu penghalang operasional.
2. **Satu model, empat tugas.** Ini yang paling menentukan di RAM 4 GB *shared*.
   YOLO-World hanya menutup 2 dari 4 tugas — *visual prompting* dan OCR bukan "skornya
   rendah", tapi memang **tidak ada jalurnya di arsitektur** (satu-satunya masukan
   vocabulary adalah `set_classes()` berupa teks; tidak ada decoder teks). Memakai
   detektor konvensional berarti memuat 3 model terpisah — tidak muat.
3. **Referring expression, bukan sekadar *noun phrase*.** YOLO-World bisa "orang";
   Rex-Omni bisa "orang berbaju merah di dekat pintu". Untuk perintah bahasa natural
   lewat ROS (desain-penelitian.md §3.7.6), ini pembeda fungsional.

**Harga yang dibayar (RQ3, terukur).** Dengan ambang *confidence* YOLO-World yang dipilih
lewat validasi silang 5-fold, Rex-Omni unggul +0,096 F1 Detection [0,055–0,123] dan
+0,167 F1 *Pointing* [0,126–0,203], tetapi 5,5–6,5× lebih lambat dan bobotnya 313× lebih
besar. Jadi YOLO-World bukan pembanding formalitas: ia batas bawah biaya yang nyata.

**Batas kondisi yang harus diakui di Bab V.** Kalau daftar kelas TETAP dan data anotasi
tersedia, detektor konvensional yang di-*fine-tune* menang telak — Essien & Frimpong
(2026, *Sensors*) melaporkan F1 YOLO ter-*fine-tune* 0,845–0,866 vs VLM *zero-shot*
0,319–0,548. Perbandingan itu tidak setara dengan Fase A (di sini keduanya *zero-shot*),
tapi menyatakan batasnya secara eksplisit justru memperkuat skripsi.

---

## 2. Teknik Kompresi yang Umum Dipakai (dari literatur)

| Teknik | Cara Kerja Singkat | Kapan Cocok Dipakai | Paper Rujukan |
|---|---|---|---|
| **Kuantisasi Post-Training (PTQ)** | Turunkan presisi bobot (FP16 → INT8/INT4) tanpa training ulang | Paling cepat dicoba, low-risk, biasanya langkah pertama | GPTQ, AWQ, PTQ-Microscaling (`artikel/` #17–19) |
| **GGUF Quantization (khusus llama.cpp)** | Varian kuantisasi PTQ yang dioptimalkan untuk CPU/ARM (bukan GPU) — level umum: Q8_0 (hampir lossless), Q4_K_M (rekomendasi default, ~4.5 bit efektif), Q2_K (ekstrem, akurasi turun jauh) | **Paling relevan untuk Raspberry Pi** — target platform-nya memang CPU ARM | Riset web sesi ini (llama.cpp docs) |
| **Structured Pruning** | Buang seluruh layer/head/channel yang kontribusinya kecil | Kalau kuantisasi saja belum cukup kecil; butuh sedikit data untuk recovery (~5% data asli cukup) | UPop, Structural Pruning of Large VLM (`artikel/` #20–21) |
| **Knowledge Distillation** | Latih model kecil baru meniru output model besar | Kalau target ukuran jauh di bawah kemampuan pruning/kuantisasi saja (mis. mau ke <1B) | ViLD, TinyVLM (`artikel/` #12–13) |
| **Desain ulang arsitektur (redesign)** | Bangun VLM baru yang kecil dari awal, bukan mengecilkan yang besar | Opsi terakhir kalau semua teknik di atas tidak cukup | MobileVLM (`artikel/` #22) |

### Rekomendasi urutan eksperimen (Fase 2, Kaggle)

1. **Baseline** — load Rex-Omni-3B FP16/BF16 apa adanya, catat akurasi + ukuran + latensi.
   (Sudah ada scaffold-nya: `scripts/kaggle/rex-omni-baseline/`.)
2. **GGUF Q8_0** — kuantisasi paling ringan, cek apakah akurasi turun (harusnya minimal).
3. **GGUF Q4_K_M** — kandidat paling realistis untuk Pi 5 (lihat data benchmark
   `artikel/` #24, #27: model besar butuh minimal Q4 untuk throughput layak di SBC).
4. Kalau Q4_K_M masih kurang cepat/kurang muat di RAM Pi 5 (4GB) → lanjut ke pruning
   struktural (`artikel/` #20) di atas hasil Q4_K_M, atau turun ke Q2_K/Q3_K sebagai
   titik ekstrem untuk melihat batas bawah akurasi yang masih "berguna".
5. Sebagai pembanding kontras (opsional tapi kuat untuk skripsi): ulangi pipeline
   evaluasi yang sama di YOLO-World/NanoOWL — untuk mengukur *cost* kemampuan bahasa
   penuh Rex-Omni dibanding detector cepat biasa.

---

## 3. Toolchain Deployment ke Raspberry Pi

| Toolchain | Kelebihan | Kekurangan | Kesimpulan |
|---|---|---|---|
| **llama.cpp + GGUF** | Qwen2.5-VL **sudah didukung resmi**; dipakai di paper `artikel/` #24 & #27 yang benchmark langsung di Raspberry Pi; komunitas besar; `mmproj` (vision encoder) tetap F16 (~1-2GB, tidak dikuantisasi biar tidak rusak) | Butuh convert manual (`convert_hf_to_gguf.py` untuk teks + proses terpisah untuk vision encoder); decoding custom Rex-Omni (next-point-prediction, parsing box dari token) kemungkinan perlu diimplementasikan ulang di luar llama.cpp (parsing text output, bukan modifikasi core engine) | **Kandidat utama** |
| **ONNX Runtime + ARM Compute Library** | Beberapa sumber 2026 menyebut ini "pemenang" untuk edge AI di Pi dibanding TFLite; jalur ekspor dari HuggingFace `transformers` cukup matang (Optimum) | Dukungan VLM multimodal (vision+text sekaligus) di ONNX kurang semapan llama.cpp untuk model seperti Qwen2.5-VL | Alternatif/pembanding |
| **ncnn** | Sangat ringan, populer untuk mobile CV | Dukungan untuk model bahasa/VLM besar seperti Qwen2.5-VL minim — lebih cocok untuk backbone CV murni (mis. kalau nanti pivot ke YOLO-World) | Cadangan kalau pivot ke YOLO-World/NanoOWL |

**Rekomendasi konkret**: jalur **llama.cpp** paling masuk akal untuk Rex-Omni-3B karena
(a) base architecture-nya sudah didukung, (b) ada bukti benchmark langsung di Raspberry Pi
5 dari paper lain yang bisa dijadikan pembanding angka, (c) `scripts/kaggle/push.sh` yang
sudah dibuat bisa dipakai lagi untuk kernel Kaggle baru yang khusus menjalankan proses
konversi GGUF (proses ini butuh CPU/RAM besar, bukan GPU — jadi bisa dijalankan di kernel
Kaggle **CPU-only**, tidak makan kuota GPU/TPU sama sekali).

---

## 4. Risiko & Hal yang Perlu Divalidasi

1. **Decoding logic Rex-Omni bukan next-token biasa** — dia pakai skema
   "next-point-prediction" untuk koordinat box. Perlu dicek apakah ini bisa direplikasi
   murni lewat parsing text output llama.cpp (kemungkinan besar bisa, karena pada akhirnya
   modelnya tetap generate token teks berisi koordinat — lihat format output
   `RexOmniWrapper.inference()` yang sudah diverifikasi sesi sebelumnya), atau perlu
   modifikasi lebih dalam.
2. **LocateAnything pakai Parallel Box Decoding** — ini secara arsitektur BUKAN
   autoregressive next-token biasa, jadi kemungkinan **jauh lebih sulit** dikonversi ke
   GGUF/llama.cpp dibanding Rex-Omni. Ini alasan teknis tambahan (di luar soal bobot
   publik/tidak) untuk tetap pilih Rex-Omni sebagai model utama kompresi.
3. Belum ada bukti langsung "Rex-Omni-3B via GGUF di Raspberry Pi 5" di literatur manapun
   yang ditemukan — ini kemungkinan besar akan jadi **kontribusi orisinal** skripsi ini,
   bukan sekadar replikasi. Bagus untuk skripsi, tapi berarti tidak ada shortcut/rujukan
   langsung — harus dibuktikan sendiri dari nol di Fase 2.

---

## Referensi

Semua paper yang dirujuk di atas ada di `artikel/README.md` (baris #12, #17–22, #24, #27,
#28). Baris #28 (`OpenVocab-EdgeRobot-AccuracyLatency-Tradeoff.pdf`) baru ditambahkan
sesi ini — lihat tabel di sana untuk update.
