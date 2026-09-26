"""
Bedah penyebab False Positive (FP) pada hasil kalibrasi Fase 0, untuk investigasi
sisa gap presisi vs angka resmi paper Rex-Omni (desain-penelitian.md §8.1).

Latar belakang: setelah fix macro-average per kategori (2026-09-10, lihat
metrics.py::aggregate_f1), gap F1 turun dari 10.58 poin -> 3.41 poin, TAPI recall
sudah nyaris pas (selisih 0.7 poin) sedangkan precision masih jauh (selisih 6.4
poin) -- mengindikasikan kelebihan FP genuine (bukan kegagalan parsing, sudah
diverifikasi cuma 0.58% dari total FP). Skrip ini butuh field 'pred_boxes' dan
'gt_boxes' per kategori di tiap record JSONL (baru ditambahkan 2026-09-10 di
run_eval.py) -- TIDAK bisa dipakai pada hasil run LAMA yang belum punya field ini.

Klasifikasi tiap prediksi yang berstatus FP (tidak match GT manapun di IoU>=0.5,
sesuai match_predictions() di metrics.py):
  - "duplicate": IoU-nya terhadap prediksi LAIN (kategori & gambar sama) yang
    BERHASIL match GT >= DUP_IOU_THRESHOLD -> kemungkinan model mengulang
    prediksi untuk objek yang sama (sudah dilaporkan sbg pola gagal MLLM di
    paper §5.3 "Structured duplicate predictions").
  - "near_miss": IoU terbaik terhadap GT kategori sama ada di rentang
    [NEAR_MISS_MIN, 0.5) -- lokasi kurang lebih benar, cuma box-nya kurang pas.
  - "hallucination": IoU terbaik terhadap GT kategori sama < NEAR_MISS_MIN --
    tidak ada korespondensi spasial sama sekali, kemungkinan deteksi halusinasi
    murni atau kategori salah total.

Pakai: python3 analyze_precision_gap.py <path_ke_jsonl>
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from metrics import box_iou, match_predictions

DUP_IOU_THRESHOLD = 0.5
NEAR_MISS_MIN = 0.1


def classify_record_fps(per_category: dict) -> Counter:
    counts: Counter = Counter()

    for cat, m in per_category.items():
        pred_boxes = [tuple(b) for b in m.get("pred_boxes", [])]
        gt_boxes = [tuple(b) for b in m.get("gt_boxes", [])]
        if not pred_boxes:
            continue

        match = match_predictions(pred_boxes, gt_boxes, iou_threshold=0.5)
        # Rekonstruksi ulang siapa yang matched (match_predictions tidak
        # mengembalikan index -- ulang logikanya persis di sini, ringan
        # karena jumlah box per kategori per gambar kecil).
        used_gt = [False] * len(gt_boxes)
        used_pred = [False] * len(pred_boxes)
        candidates = []
        for pi, pred in enumerate(pred_boxes):
            for gi, gt in enumerate(gt_boxes):
                iou = box_iou(pred, gt)
                if iou >= 0.5:
                    candidates.append((iou, pi, gi))
        candidates.sort(key=lambda c: c[0], reverse=True)
        for iou, pi, gi in candidates:
            if used_pred[pi] or used_gt[gi]:
                continue
            used_pred[pi] = True
            used_gt[gi] = True

        matched_pred_idx = [pi for pi in range(len(pred_boxes)) if used_pred[pi]]
        fp_idx = [pi for pi in range(len(pred_boxes)) if not used_pred[pi]]

        for pi in fp_idx:
            pred = pred_boxes[pi]

            # Cek duplikat: IoU tinggi terhadap prediksi lain (kategori sama)
            # yang SUDAH matched ke GT.
            is_dup = False
            for pj in matched_pred_idx:
                if box_iou(pred, pred_boxes[pj]) >= DUP_IOU_THRESHOLD:
                    is_dup = True
                    break
            if is_dup:
                counts["duplicate"] += 1
                continue

            # Near-miss vs hallucination: IoU terbaik terhadap GT kategori sama.
            best_iou = max((box_iou(pred, gt) for gt in gt_boxes), default=0.0)
            if best_iou >= NEAR_MISS_MIN:
                counts["near_miss"] += 1
            else:
                counts["hallucination"] += 1

    return counts


def main(path: str) -> None:
    total = Counter()
    n_records_with_boxes = 0
    n_records_without_boxes = 0

    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            per_category = record.get("match_per_category") or {}
            has_boxes = any("pred_boxes" in m for m in per_category.values())
            if per_category and not has_boxes:
                n_records_without_boxes += 1
                continue
            if per_category:
                n_records_with_boxes += 1
            total += classify_record_fps(per_category)

    print(f"File: {path}")
    print(f"Records dgn pred_boxes/gt_boxes: {n_records_with_boxes}")
    if n_records_without_boxes:
        print(f"⚠️  Records TANPA pred_boxes (hasil lama, dilewati): {n_records_without_boxes}")
    print()
    grand_total = sum(total.values())
    if grand_total == 0:
        print("Tidak ada FP yang bisa diklasifikasi (cek apakah file punya field pred_boxes/gt_boxes).")
        return
    for label in ("duplicate", "near_miss", "hallucination"):
        n = total[label]
        pct = 100 * n / grand_total
        print(f"  {label:15s}: {n:6d}  ({pct:5.1f}%)")
    print(f"  {'TOTAL FP':15s}: {grand_total:6d}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(f"Pakai: python3 {Path(__file__).name} <path_ke_jsonl>")
        sys.exit(1)
    main(sys.argv[1])
