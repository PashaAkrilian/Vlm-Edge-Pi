# Project Memory — VLM Edge Jetson

## Proyek
Studi eksperimental degradasi akurasi kuantisasi GGUF pada model Vision-Language Grounding lintas-tugas untuk perangkat edge berbatas memori (Jetson Nano).

## Judul Final
"Komparasi Model Vision-Language Grounding dan Degradasi Akurasi Kuantisasi GGUF Lintas Tugas untuk Perangkat Edge Berbatas Memori"

## Model yang Digunakan
| Model | Status | Jalur Deploy |
|---|---|---|
| Rex-Omni-3B | 🏆 Pemenang Fase A | GGUF (llama.cpp) |
| Qwen2.5-VL-3B | LOLOS | GGUF (llama.cpp) |
| InternVL3-2B | LOLOS | GGUF resmi (1,46 GB) |
| YOLO-World S | GUGUR (cakupan 2/4) | ringan (bukan GGUF) |
| LocateAnything-3B | GUGUR (tidak ada jalur deploy) | — |
| InternVL2-2B | Diwakili InternVL3-2B | — |

## Fase A — Status
- **FINAL + A-fix TUNTAS (2026-10-09; dokumen disinkronkan 2026-10-13)**: A1–A40 + A-fix F13–F26 (sel Qwen/IVL detection & pointing diganti; F17 Qwen pointing N=173). Data & registry permanen: `scripts/eval/results/fase_a_afix/` (A1–A40 + overlay F13–F26; F17 & F1–F12 YOLO τ TIDAK di registry).
- **⚠️ Jebakan regenerate**: overlay F menimpa latency (A2a) & A21 (determinisme) di merged dir → setelah `--update-doc` dari `fase_a_afix`, PATCH MANUAL balik: A2a Qwen 7,32 / IVL 3,44; determinisme 30/30; A1 Qwen pointing = 0,5395 [0,481–0,595]ᵈ (footnote d = F17 N=173).
- Metode: QC = 0,6·Ā + 0,4·Stabilitas, Stabilitas = 1/(1+CV)
- Bootstrap CI 95% (B=1000), Friedman per tugas + Wilcoxon BH-FDR

## Fase Lintas Domain (Cross-Domain) — Siap Dieksekusi
- **Script**: `scripts/eval/run_all_crossdomain.py` — orchestrator 5 domain × 4 model
- **Mode**: `--n-samples -1` = SEMUA sampel per domain (otomatis deteksi populasi)
- **Populasi**: COCO=4,952 | VisDrone=548 | Brain Tumor=1,101 | Carparts=401 | HAM10000=7,470
- **Total inference ALL mode**: 57,888 (57,888 = ~64 jam GPU)
- **Visualisasi**: `scripts/analysis/visualisasi_crossdomain.py` — bar chart, heatmap, radar, monitoring dashboard HTML
- **Dry-run**: ✅ BERHASIL (mock model, 10 sampel, `--only domain` OK)
- **Status**: Siap dijalankan di Kaggle Pro / Colab Pro / runPod
- **Command**: `python scripts/eval/run_all_crossdomain.py --n-samples -1 --time-budget-hours 11.5`
- **Resume**: `--only visdrone` (domain tertentu setelah timeout)

## Ukuran Sampel (N=300) — justifikasi berujuk [2026-09-30]
- Evaluasi = SAMPEL 300/sel (acak seed 42, disjoint antarfase), BUKAN seluruh populasi;
  pelatihan penuh Fase C = SELURUH 117.266 gambar COCO train2017 (beda hal).
- Populasi berlabel: COCO det/point 4.952 · VP 3.249 · TotalText 300 (OCR = SELURUHNYA) ·
  VisDrone 548 · Brain Tumor 1.101 · Carparts 388 · HAM10000 7.470 lesi.
- Analisis daya a priori (Cohen 1988; Faul 2007; Hodges & Lehmann 1956; Noether 1987):
  N=300 → efek terkecil terdeteksi d_z 0,166 (α 0,05, daya 0,80); preseden Abdelkader 2026
  = 200/domain. Semua populasi ≈ 336 jam GPU vs 47 jam (N=300). Detail desain §7.

## Literatur (⚠️ [2026-09-30] daftar ini BELUM terverifikasi Scopus — beberapa berupa praprint arXiv/workshop; daftar rujukan Scopus terverifikasi ada di `docs/riset/rujukan-teknik-komparasi.md` & Tinjauan_Pustaka_5_Artikel.docx)
- **Jiang et al. (2026), CVPR** — Rex-Omni: Detect Anything via Next Point Prediction (arXiv:2510.12798)
- **Shin et al. (2026), ICML Workshop** — Rethinking Small VLM Quantization (arXiv:2607.08029) — component-wise quantization di Jetson
- **Egashira et al. (2025), ICML** — Mind the Gap: A Practical Attack on GGUF Quantization (PMLR 267)
- **Abdelkader et al. (2026), Scientific Reports** — Cross-domain eval methods (metode Tabel A3)

## File Penting
- `deliverable/metopen/latex/main.tex` — proposal skripsi **38 halaman** (compile bersih: 0 error,
  0 overfull, 0 overflow margin — scan piksel @140dpi). **[2026-10-05] Format meniru PDF2 rujukan**
  (`reference/4111421048 Proposal Skrips - Sabrina Aziz Auliai.pdf`): tanpa halaman persetujuan
  pembimbing & Alternatif Judul; ToC saling masuk; bab kapital; caption tebal+titik; pustaka
  Harvard (family-first, "dan", tanpa kutip, `vol(hal):awal`) + DOI/URL; NIM 2404220026 polos.
- `deliverable/metopen/docs/tabel-bab4/Dokumen_Tabel_Bab4_Lengkap.{tex,pdf}` — kumpulan tabel Bab 4 per fase,
  **10 hal**; **[2026-10-05] +1 rujukan artikel per fase** (Fase 0 Rex-Omni 2510.12798; A Abdelkader
  Sci Rep 16:24047; B Kurt 2601.14277; C QLoRA 2305.14314; D Hendrycks & Dietterich 1903.12261).
  Sumber `.tex` (situsasi manual, dokumen standalone tanpa bibtex); `.docx` lama belum dihapus
  (menunggu konfirmasi user, TIDAK ikut commit).
- `scripts/analysis/fase_a_komparasi.py` — generator Tabel Komparasi Fase A (740 baris)
- `scripts/analysis/visualisasi_prediksi.py` — visualisasi prediksi per sampel (tanpa GPU)
- `scripts/analysis/visualisasi_crossdomain.py` — visualisasi lintas domain (BARU, dry-run OK)
- `scripts/eval/run_all_crossdomain.py` — orchestrator lintas domain (BARU, dry-run OK)
- `scripts/tuning/qlora_finetune.py` — rewrite total QLoRA (resep resmi Rex-Omni)
- `scripts/eval/results/fase_a/` — 24 JSONL hasil Fase A
- `scripts/eval/results/pelengkap/` — determinisme, model_footprint, yolo_world_tau
- `docs/riset/hasil-komparasi-fase-a.md` — tabel komparasi lengkap (dengan angka)
- `docs/riset/tabel-komparasi-skeleton.md` — tabel tanpa angka (untuk review struktur)

## Hasil Utama
- **Pemenang Fase A: Rex-Omni-3B — PASTI**: QC tugas 0,6671; QC domain 0,5218; gabungan **0,5944** (Qwen 0,4517; IVL 0,3272); menang 21/21 titik λ.
- **A-fix final**: Qwen det 0,5995 / pt 0,5395ᵈ; IVL det 0,4674 / pt 0,4596 (c = A-fix N=300; d = N=173). A2d: det χ²=732,9 W=0,611; pt χ²=295,7 W=0,246 (IVL membaik → spread mengecil); VP/OCR tak berubah.
- Determinisme 30/30 sampel A21 identik (TP/FP/FN & kotak)
- RQ3 **[KOREKSI 2026-09-30]**: angka resmi memakai ambang YOLO-World tervalidasi silang: ΔF1 detection = **0,096 [0,055–0,123]**, pointing = **0,167 [0,126–0,203]**. Angka 0,143 / 0,200 = ambang bawaan 0,05 (melebih-lebihkan selisih) — jangan dikutip sebagai jawaban RQ3.
- Rasio ukuran bobot: 313× (Rex-Omni vs YOLO-World)
- τ validasi silang: 0,15, 0,20 → τ 0,05 mereproduksi Tabel A1 persis

## CLI Tool Sync
- File ini (`MEMORY.md`) adalah sumber tunggal konteks untuk sync lintas CLI tool (opencode, claude code)
- Update setelah setiap commit besar atau perubahan keputusan desain
- Lihat juga `HANDOFF.md` untuk detail teknis eksekusi
- `HANDOFF.md` berisi: struktur direktori, cara compile, cara generate tabel, keputusan desain, platform comparison

## Kaggle CLI (2.2.4) — pelajaran 2026-10-05
- **`kaggle kernels run` TIDAK ADA** → **`kaggle kernels push` = trigger run** (flag `-t/--accelerator`)
- Log live: `kaggle kernels logs <slug> -f` (tanpa `-f` sering kosong; `-f` = follow permanen →
  bungkus `timeout 25 ... -f | tail`)
- `--page-size 200` utk list; python API: `/home/pasha/.local/share/pipx/venvs/kaggle/bin/python`
- Resume kernel: push ulang konfigurasi SAMA → checkpoint per-sample pulih otomatis

## Langkah Selanjutnya
1. **Pantau A40 resume** (kernel `fase-a-orchestrator-gpu` v16) → run 2 bila < 300 → unduh →
   `fase_a_komparasi.py --update-doc` (baris Qwen Tabel A3 lengkap)
2. **Fase B** — kuantisasi GGUF (kontribusi inti); perbaiki dulu `scripts/gguf/convert.py` (mmproj FP16) sebelum B29–B32
3. **[KOREKSI 2026-09-30]** Fase B = kuantisasi GGUF (llama.cpp, dievaluasi di GPU Kaggle). QLoRA = **Fase C**, dilatih di GPU Kaggle — **TIDAK BISA di Jetson Nano** (JetPack 4.6/Python 3.6/CUDA 10.2, Maxwell CC 5.3, RAM 4 GB). Jetson hanya utk deploy + penyetelan runtime.
4. **Keputusan user**: draft Latar Belakang/Tujuan/Metode → ganti `main.tex` atau form terpisah; hapus `.docx` Bab 4

## Jetson & naskah kapita_selekta (2026-11-07)
- Evaluasi Q4_K_M tuned person di Jetson B01 (300 gambar COCO, 5 W, CPU) SELESAI: F1 0,476 / 0,683 (tanpa 3 gambar degenerat), median 716 s, RSS puncak 3,05 GB. Naskah untuk special issue VP-NAV: `deliverable/kapita_selekta/artikel_smds/main.tex`.
- Langkah berikutnya (tabel) dan fakta yang mengubah klaim: `.agent/STATUS.md` bagian "Langkah berikutnya" dan `.agent/HANDOFF.md` entri 2026-11-07.

## Last Updated
2026-11-07 — naskah kapita_selekta → VP-NAV, evaluasi Jetson selesai (lihat `.agent/STATUS.md`); sebelumnya 2026-10-13 — A-fix final disinkronkan ke md/desain/LaTeX (A1, A2b, A2d, A3; compile 0 error);
reorg `docs/proposal/` + `docs/tabel-bab4/` + `article/` 7 folder; data A-fix dipulihkan → `scripts/eval/results/fase_a_afix/`;
sebelumnya 2026-10-05 — A40 resume; format proposal LaTeX meniru PDF2 rujukan
