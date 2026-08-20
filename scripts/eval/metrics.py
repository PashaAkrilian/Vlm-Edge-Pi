"""
Normalisasi output & metrik evaluasi, sesuai protokol fairness di
docs/metopen-design.md §2.3:

- Semua koordinat dinormalisasi ke format [ymin, xmin, ymax, xmax] pada rentang
  integer [0, 1000] (skala relatif terhadap ukuran gambar asli), TERLEPAS dari
  format asli output tiap model (box absolut piksel, box relatif [0,1], dsb).
- Kegagalan parsing output model (mis. model kuantisasi rendah keluar teks bebas,
  bukan koordinat) dicatat sebagai failure-to-parse -> IoU = 0, BUKAN dibuang dari
  sampel (supaya tidak bias -- lihat metopen-design.md §2.3 poin 2).

Metrik utama: F1@IoU0.5 (dipakai di semua hipotesis H0 di metopen-design.md §5).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

BoxYXYX = tuple[float, float, float, float]  # (ymin, xmin, ymax, xmax), skala [0,1000]


class ParseFailure(Exception):
    """Ditandai eksplisit (bukan exception generik) supaya caller bisa membedakan
    'model gagal menghasilkan format spasial valid' dari bug pada harness itu sendiri."""


def normalize_box(
    box: tuple[float, float, float, float],
    image_width: int,
    image_height: int,
    src_format: str = "xyxy_abs",
) -> BoxYXYX:
    """Konversi box dari format sumber ke [ymin, xmin, ymax, xmax] skala [0, 1000].

    src_format yang didukung:
    - "xyxy_abs": (x0, y0, x1, y1) dalam piksel absolut (format Rex-Omni,
      lihat rex_omni.inference() -> extracted_predictions -> coords)
    - "xyxy_norm01": (x0, y0, x1, y1) dalam rentang [0, 1] relatif gambar
    - "yxyx_norm1000": sudah dalam format target -- dikembalikan apa adanya
      (setelah divalidasi rentangnya), untuk model yang native output-nya
      memang begini (mis. beberapa VLM Qwen-family memakai skala 1000).
    """
    if image_width <= 0 or image_height <= 0:
        raise ValueError(f"Ukuran gambar tidak valid: {image_width}x{image_height}")

    if src_format == "xyxy_abs":
        x0, y0, x1, y1 = box
        ymin = (y0 / image_height) * 1000
        xmin = (x0 / image_width) * 1000
        ymax = (y1 / image_height) * 1000
        xmax = (x1 / image_width) * 1000
    elif src_format == "xyxy_norm01":
        x0, y0, x1, y1 = box
        ymin, xmin, ymax, xmax = y0 * 1000, x0 * 1000, y1 * 1000, x1 * 1000
    elif src_format == "yxyx_norm1000":
        ymin, xmin, ymax, xmax = box
    else:
        raise ValueError(f"src_format tidak dikenal: {src_format}")

    # Clamp ke [0, 1000] -- model kadang keluar sedikit di luar batas gambar.
    ymin, xmin, ymax, xmax = (max(0.0, min(1000.0, v)) for v in (ymin, xmin, ymax, xmax))
    if ymax <= ymin or xmax <= xmin:
        raise ParseFailure(f"Box degenerate setelah normalisasi: {(ymin, xmin, ymax, xmax)}")
    return (ymin, xmin, ymax, xmax)


def box_iou(a: BoxYXYX, b: BoxYXYX) -> float:
    """IoU dua box format (ymin, xmin, ymax, xmax), skala apapun asal konsisten."""
    ay0, ax0, ay1, ax1 = a
    by0, bx0, by1, bx1 = b

    inter_y0 = max(ay0, by0)
    inter_x0 = max(ax0, bx0)
    inter_y1 = min(ay1, by1)
    inter_x1 = min(ax1, bx1)

    inter_h = max(0.0, inter_y1 - inter_y0)
    inter_w = max(0.0, inter_x1 - inter_x0)
    inter_area = inter_h * inter_w

    area_a = max(0.0, ay1 - ay0) * max(0.0, ax1 - ax0)
    area_b = max(0.0, by1 - by0) * max(0.0, bx1 - bx0)
    union = area_a + area_b - inter_area

    if union <= 0:
        return 0.0
    return inter_area / union


@dataclass
class MatchResult:
    """Hasil pencocokan prediksi vs ground-truth untuk SATU kategori pada SATU gambar."""

    true_positive: int = 0
    false_positive: int = 0
    false_negative: int = 0
    parse_failures: int = 0
    matched_ious: list[float] = field(default_factory=list)

    @property
    def precision(self) -> float:
        denom = self.true_positive + self.false_positive
        return self.true_positive / denom if denom else 0.0

    @property
    def recall(self) -> float:
        denom = self.true_positive + self.false_negative
        return self.true_positive / denom if denom else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if (p + r) else 0.0


def match_predictions(
    predictions: list[BoxYXYX],
    ground_truths: list[BoxYXYX],
    iou_threshold: float = 0.5,
    n_parse_failures: int = 0,
) -> MatchResult:
    """Greedy matching prediksi<->GT berbasis IoU tertinggi dulu (standar evaluasi
    deteksi single-class per kategori). Satu GT hanya boleh dipasangkan sekali.

    `n_parse_failures`: jumlah prediksi yang GAGAL diparse jadi box (dihitung
    sebagai FP -- model "mengklaim" ada objek tapi tidak bisa dibaca koordinatnya).
    """
    result = MatchResult(parse_failures=n_parse_failures)
    used_gt = [False] * len(ground_truths)

    # Urutkan pasangan (pred, gt) berdasarkan IoU menurun -> greedy matching.
    candidates: list[tuple[float, int, int]] = []
    for pi, pred in enumerate(predictions):
        for gi, gt in enumerate(ground_truths):
            iou = box_iou(pred, gt)
            if iou >= iou_threshold:
                candidates.append((iou, pi, gi))
    candidates.sort(key=lambda c: c[0], reverse=True)

    used_pred = [False] * len(predictions)
    for iou, pi, gi in candidates:
        if used_pred[pi] or used_gt[gi]:
            continue
        used_pred[pi] = True
        used_gt[gi] = True
        result.true_positive += 1
        result.matched_ious.append(iou)

    result.false_positive += sum(1 for u in used_pred if not u) + n_parse_failures
    result.false_negative += sum(1 for u in used_gt if not u)
    return result


def aggregate_f1(records: list[dict[str, Any]]) -> dict[str, float]:
    """Agregasi micro-averaged F1@IoU0.5 dari banyak record hasil `match_predictions`
    yang sudah disimpan sebagai dict (lihat run_eval.py -- tiap record JSONL punya
    key 'match' berisi tp/fp/fn/parse_failures per sample).

    Micro-averaging (jumlah TP/FP/FN dulu, baru hitung P/R/F1) dipakai -- bukan
    macro-average per-gambar -- supaya gambar dengan banyak objek tidak
    under-weighted dibanding gambar dengan sedikit objek."""
    tp = sum(r["match"]["true_positive"] for r in records)
    fp = sum(r["match"]["false_positive"] for r in records)
    fn = sum(r["match"]["false_negative"] for r in records)
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return {
        "n_samples": len(records),
        "true_positive": tp,
        "false_positive": fp,
        "false_negative": fn,
        "precision": precision,
        "recall": recall,
        "f1_at_iou0.5": f1,
    }
