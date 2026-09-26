# Kernel Kaggle — Fase A Orchestrator

Menjalankan `scripts/eval/run_fase_a.py` di Kaggle GPU: 5 model × task Detection
(5 dari 20 skenario Fase A — Pointing/Visual Prompting/OCR belum diimplementasikan,
lihat `docs/riset/desain-penelitian.md` §12.1 & `.agent/HANDOFF.md` 2026-09-10).

## Prasyarat

1. Dataset checkpoint privat sudah dibuat (sekali saja):
   `dimaspashaakrilian/vlm-edge-pi-fase-a` (kosong, diisi otomatis oleh kernel).
2. Kredensial via Kaggle Dataset privat `vlm-edge-pi-credentials` (GITHUB_TOKEN,
   KAGGLE_USERNAME, KAGGLE_KEY) — SAMA dengan yang dipakai
   `scripts/kaggle/eval-calibration/`, lihat `.agent/HANDOFF.md` 2026-09-07 untuk detail
   kenapa bukan Kaggle Secrets biasa (bug CLI push).

## ⚠️ Status validasi (2026-09-10)

Cuma **Rex-Omni** yang sudah pernah divalidasi live di Kaggle GPU (3× sesi
sebelumnya, lihat `.agent/HANDOFF.md`). **Qwen2.5-VL, YOLO-World, LocateAnything,
InternVL2 BELUM PERNAH dites live** — adapter-nya ditulis dari riset dokumentasi
resmi masing-masing model, bisa saja ada bug yang baru ketahuan saat run
sungguhan (persis seperti Rex-Omni dulu butuh 6 bug diperbaiki sebelum jalan).

`run_fase_a.py` mengisolasi kegagalan PER SKENARIO (1 model gagal tidak
menghentikan model lain) — kalau ada yang gagal, `scenario_registry.jsonl` akan
mencatatnya tetap `"in_progress"` (bukan `"done"`), jalankan ulang kernel ini
untuk retry setelah bug diperbaiki (skenario yang sudah `"done"` otomatis skip).

## Cara push

```bash
# WAJIB: pastikan branch kerja sudah di-fast-forward ke main (kernel SELALU
# clone `main`, bukan branch kerja — lihat catatan di run_fase_a_kernel.py)
git fetch origin main && git merge-base --is-ancestor origin/main HEAD && \
  git push origin HEAD:main

cd scripts/kaggle/fase-a
kaggle kernels push -p .
```

## Cara cek hasil

```bash
kaggle kernels status dimaspashaakrilian/fase-a-orchestrator-gpu
kaggle kernels output dimaspashaakrilian/fase-a-orchestrator-gpu -p /tmp/fase_a_output
```

Hasil per skenario: `/tmp/fase_a_output/fase_a/A{1,5,9,13,17}_<model>_detection.jsonl`
+ `scenario_registry.jsonl` (status semua 20 skenario, termasuk yang
`not_implemented`).
