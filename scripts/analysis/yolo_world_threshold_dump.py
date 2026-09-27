#!/usr/bin/env python3
"""
Rekam prediksi YOLO-World BESERTA skor confidence pada 300 sampel Detection &
Pointing Fase A yang SAMA PERSIS (seed 42), lalu hitung TP/FP/FN per sampel untuk
sederet ambang tau. Hasilnya dipakai `fase_a_komparasi.py` untuk memilih ambang
lewat validasi silang 5-fold -- bukan dipilih bebas.

KENAPA SCRIPT INI ADA (2026-09-27, kelemahan P5 di docs/riset/rujukan-teknik-komparasi.md):
Adapter YOLO-World memakai confidence 0,05 yang ditetapkan tanpa protokol. F1 di
satu titik operasi sangat bergantung pada ambang itu, jadi F1 YOLO-World (dan
besaran *cost-of-language* RQ3) bisa bias. Essien & Frimpong (2026, Sensors)
memilih ambang HANYA di data validasi. JSONL Fase A tidak menyimpan skor
confidence, sehingga penyetelan ulang wajib lewat eksekusi ulang ini.

Pemeriksaan bawaan: pada tau = 0,05 (ambang asli adapter) F1 mikro HARUS sama
dengan A17/A18 (0,5852 / 0,5646). Kalau beda, lingkungan atau versi ultralytics
sudah berubah dan hasilnya tidak boleh digabung dengan Fase A.

Pencocokan meniru cabang Detection & Pointing di run_eval.py baris demi baris
(normalize_box -> match_predictions; titik tengah box -> match_points). Urutan
kotak dipertahankan seperti keluaran ultralytics (terurut skor), dan penyaringan
dengan tau tidak mengubah urutan relatifnya -- penting karena pencocokan greedy.

CARA PAKAI (kernel Kaggle ber-GPU):
    python scripts/analysis/yolo_world_threshold_dump.py \\
        --output /kaggle/working/yolo_world_tau.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

# 0,05 ... 0,95. Batas bawah = ambang asli adapter, jadi titik operasi Fase A
# selalu ada di grid dan bisa direproduksi.
TAUS = [round(0.05 * k, 2) for k in range(1, 20)]
N_SAMPLES = 300
SEED = 42


def _match_sample(task: str, sample, dets: list, w: int, h: int, tau: float) -> list[int]:
    """TP/FP/FN satu sampel pada ambang tau -- replika cabang run_eval.py."""
    from metrics import ParseFailure, match_points, match_predictions, normalize_box

    kept = [(cat, box) for cat, box, conf in dets if conf >= tau]
    tp = fp = fn = 0
    for cat in sample.categories:
        cat_boxes = [box for c, box in kept if c == cat]
        if task == "detection":
            gt = [normalize_box(b, w, h, "xyxy_abs") for b in sample.ground_truth.get(cat, [])]
            preds, n_pf = [], 0
            for b in cat_boxes:
                try:
                    preds.append(normalize_box(tuple(b), w, h, "xyxy_abs"))
                except ParseFailure:
                    n_pf += 1
            m = match_predictions(preds, gt, n_parse_failures=n_pf)
        else:
            points = [((x1 + x2) / 2, (y1 + y2) / 2) for x1, y1, x2, y2 in cat_boxes]
            m = match_points(points, sample.ground_truth_masks.get(cat, []))
        tp += m.true_positive
        fp += m.false_positive
        fn += m.false_negative
    return [tp, fp, fn]


def run_task(adapter, task: str, out_f) -> tuple[int, int, int, int]:
    from run_eval import build_dataset

    tot = [0, 0, 0]
    n = 0
    for sample in build_dataset("coco", False, N_SAMPLES, SEED, 0, task):
        image = sample.load_image()
        w, h = image.size
        # Panggilan IDENTIK dgn YOLOWorldAdapter.predict_detection/predict_pointing,
        # hanya ditambah membaca `conf`. Adapter sengaja tidak diubah.
        adapter._model.set_classes(sample.categories)
        res = adapter._model.predict(image, conf=adapter.confidence_threshold, verbose=False)[0]
        dets = []
        if res.boxes is not None:
            for box, ci, cf in zip(res.boxes.xyxy.tolist(), res.boxes.cls.tolist(),
                                   res.boxes.conf.tolist()):
                dets.append((sample.categories[int(ci)], box, float(cf)))
        per_tau = {f"{t:.2f}": _match_sample(task, sample, dets, w, h, t) for t in TAUS}
        out_f.write(json.dumps({"task": task, "sample_id": sample.sample_id,
                                "n_det": len(dets), "per_tau": per_tau}) + "\n")
        out_f.flush()
        for k in range(3):
            tot[k] += per_tau["0.05"][k]
        n += 1
    return n, *tot


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--output", default="yolo_world_tau.jsonl")
    ap.add_argument("--tasks", default="detection,pointing")
    args = ap.parse_args()

    from run_eval import build_model

    adapter = build_model("yolo-world", dry_run=False)
    adapter.load()

    reference = {"detection": 0.5852, "pointing": 0.5646}   # Tabel A1, tau = 0,05
    with open(args.output, "w") as out_f:
        for task in [t.strip() for t in args.tasks.split(",") if t.strip()]:
            n, tp, fp, fn = run_task(adapter, task, out_f)
            f1 = 2 * tp / (2 * tp + fp + fn) if (tp + fp + fn) else 0.0
            ok = abs(f1 - reference.get(task, f1)) < 5e-4
            print(f"[yolo-tau] {task}: n={n}  F1@tau=0,05 = {f1:.4f}  "
                  f"(A1 = {reference.get(task)})  -> {'REPRODUKSI OK' if ok else 'BEDA -- JANGAN DIPAKAI'}",
                  flush=True)
    print(f"[yolo-tau] selesai -> {args.output}")


if __name__ == "__main__":
    main()
