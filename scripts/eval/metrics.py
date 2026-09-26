"""
Normalisasi output & metrik evaluasi, sesuai protokol fairness di
docs/riset/desain-penelitian.md §2.3:

- Semua koordinat dinormalisasi ke format [ymin, xmin, ymax, xmax] pada rentang
  integer [0, 1000] (skala relatif terhadap ukuran gambar asli), TERLEPAS dari
  format asli output tiap model (box absolut piksel, box relatif [0,1], dsb).
- Kegagalan parsing output model (mis. model kuantisasi rendah keluar teks bebas,
  bukan koordinat) dicatat sebagai failure-to-parse -> IoU = 0, BUKAN dibuang dari
  sampel (supaya tidak bias -- lihat desain-penelitian.md §2.3 poin 2).

Metrik utama: F1@IoU0.5 (dipakai di semua hipotesis H0 di desain-penelitian.md §5).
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


def point_in_polygon(x: float, y: float, polygon: list[float]) -> bool:
    """Ray-casting standar. `polygon` = [x1,y1,x2,y2,...] format COCO (list datar,
    genap panjangnya). Piksel absolut, skala apapun asal konsisten dgn `x,y`."""
    n = len(polygon) // 2
    if n < 3:
        return False
    pts = [(polygon[2 * i], polygon[2 * i + 1]) for i in range(n)]
    inside = False
    xj, yj = pts[-1]
    for xi, yi in pts:
        if (yi > y) != (yj > y):
            x_intersect = (xj - xi) * (y - yi) / (yj - yi) + xi
            if x < x_intersect:
                inside = not inside
        xj, yj = xi, yi
    return inside


def point_in_mask(x: float, y: float, segmentation: Any) -> bool:
    """Cek titik (x,y) piksel absolut jatuh di dalam mask segmentasi GT COCO.

    `segmentation` format COCO -- 2 kemungkinan:
    - list[list[float]] -- poligon (kasus umum, `iscrowd=0`), bisa multi-poligon
      per instance (region terputus) -- match kalau titik di DALAM SALAH SATU.
    - dict (RLE, `iscrowd=1`, kerumunan) -- SENGAJA TIDAK didekode (hindari
      dependency `pycocotools`, konsisten dgn keputusan `coco_detection.py`:
      "butuh compile C extension, titik gagal tambahan yang tidak perlu").
      Instance crowd jarang jadi target utama evaluasi pointing per objek
      individual -- return False (fail-soft, bukan crash), dicatat sbg limitasi
      di Schema.md §6.2."""
    if isinstance(segmentation, dict):
        return False  # RLE/crowd -- lihat catatan di atas
    return any(point_in_polygon(x, y, poly) for poly in segmentation)


def match_points(
    pred_points: list[tuple[float, float]],
    gt_masks: list[Any],
) -> "MatchResult":
    """Matching utk task Pointing (Schema.md §6.1) -- BEDA dari `match_predictions`:
    tidak pakai IoU/threshold sama sekali, match kalau titik prediksi jatuh di
    dalam mask GT. Greedy: tiap GT dapat maksimal 1 titik, tiap titik dipakai
    maksimal 1 GT (urutan GT apa adanya, konsisten dgn `calculate_pointing_metrics`
    resmi Rex-Omni yang juga tidak mengurutkan berdasar skor -- MLLM tidak
    punya confidence score, lihat Schema.md §6)."""
    result = MatchResult()
    used_pred = [False] * len(pred_points)
    for mask in gt_masks:
        matched = False
        for pi, (x, y) in enumerate(pred_points):
            if used_pred[pi]:
                continue
            if point_in_mask(x, y, mask):
                used_pred[pi] = True
                result.true_positive += 1
                matched = True
                break
        if not matched:
            result.false_negative += 1
    result.false_positive = sum(1 for u in used_pred if not u)
    return result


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
    """Agregasi F1@IoU0.5 dari banyak record hasil `match_predictions` yang sudah
    disimpan sebagai dict (lihat run_eval.py -- tiap record JSONL punya key
    'match_per_category' berisi tp/fp/fn per kategori per sample).

    Macro-average PER KATEGORI: TP/FP/FN dijumlah per kategori dulu (lintas semua
    gambar), precision & recall dihitung SEKALI per kategori, baru precision &
    recall itu dirata-rata TANPA bobot lintas kategori -- F1 dihitung dari harmonic
    mean precision & recall hasil rata-rata tsb.

    [FIX 2026-09-10] Sebelumnya fungsi ini micro-average (semua TP/FP/FN dari SEMUA
    kategori & gambar dipool jadi satu angka dulu, baru dihitung P/R/F1 sekali) --
    valid secara statistik, TAPI bukan protokol resmi paper Rex-Omni. Ditemukan saat
    kalibrasi Fase 0 (desain-penelitian.md §8.1/§12.0) gagal toleransi 0.5% dengan gap
    10.58 poin (micro F1=0.6142 vs paper 0.720) -- setelah dicek metodologi paper
    §5.1 (arXiv:2510.12798 hlm.14): "Recall and Precision are computed per category
    and then averaged, while F1 is taken as their harmonic mean" -- itu macro-average
    PER KATEGORI, bukan micro. COCO punya distribusi kategori sangat timpang (mis.
    'person' puluhan-ribu instance vs kategori langka cuma ratusan) sehingga micro
    vs macro bisa beda signifikan -- kategori sering mendominasi micro-average,
    sedangkan macro-average per-kategori memberi bobot setara ke semua 80 kategori.
    Diganti ke macro-per-kategori di SINI (bukan fungsi terpisah khusus kalibrasi)
    supaya definisi metrik F1@IoU0.5 konsisten dipakai di Fase 0/A/B/C sepanjang
    skripsi -- bukan cuma dipakai pas mengecek kalibrasi. Baris totals TP/FP/FN
    mentah tetap dilaporkan untuk transparansi diagnostik, TAPI precision/recall/f1
    yang jadi metrik utama sekarang berasal dari macro-average, bukan dari totals
    mentah ini."""
    from collections import defaultdict

    cat_tp: dict[str, int] = defaultdict(int)
    cat_fp: dict[str, int] = defaultdict(int)
    cat_fn: dict[str, int] = defaultdict(int)
    for r in records:
        for cat, m in (r.get("match_per_category") or {}).items():
            cat_tp[cat] += m["true_positive"]
            cat_fp[cat] += m["false_positive"]
            cat_fn[cat] += m["false_negative"]

    categories = sorted(set(cat_tp) | set(cat_fp) | set(cat_fn))
    precisions = []
    recalls = []
    for cat in categories:
        tp_c, fp_c, fn_c = cat_tp[cat], cat_fp[cat], cat_fn[cat]
        precisions.append(tp_c / (tp_c + fp_c) if (tp_c + fp_c) else 0.0)
        recalls.append(tp_c / (tp_c + fn_c) if (tp_c + fn_c) else 0.0)

    precision = sum(precisions) / len(precisions) if precisions else 0.0
    recall = sum(recalls) / len(recalls) if recalls else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0

    # Totals mentah (micro) -- disimpan untuk diagnostik/transparansi saja.
    tp_total = sum(r["match"]["true_positive"] for r in records)
    fp_total = sum(r["match"]["false_positive"] for r in records)
    fn_total = sum(r["match"]["false_negative"] for r in records)

    return {
        "n_samples": len(records),
        "n_categories": len(categories),
        "true_positive": tp_total,
        "false_positive": fp_total,
        "false_negative": fn_total,
        "precision": precision,
        "recall": recall,
        "f1_at_iou0.5": f1,
    }


def normalize_ocr_text(text: str) -> str:
    """[BARU 2026-09-13] Normalisasi string teks OCR sebelum dicocokkan GT<->prediksi.

    DISALIN DARI PROTOKOL RESMI, bukan pilihan sendiri. Sumber: repo resmi
    IDEA-Research/Rex-Omni (branch `master`, BUKAN `main` -- default branch-nya
    memang master), file `evaluation/metrics/other_metric.py`:

      1. `RexOmniMetric.calculate_metrics_for_sample()` me-lowercase SEMUA key
         gt & prediksi lebih dulu:
             gt_boxes   = {k.lower(): v for k, v in gt_boxes.items()}
             pred_boxes = {k.lower(): v for k, v in pred_boxes.items()}
      2. lalu `normalize_category_name(category, task_name)` dipanggil; untuk
         task_name di {"common_object_detection", "long_tailed_object_detection",
         "dense_object_detection"} isinya:
             "".join(c.lower() for c in category if c.isalpha())
         -> lowercase + BUANG semua karakter non-huruf (angka, tanda baca, spasi).

    ⚠️ Anotasi eval resmi TotalText memang ber-`task_name` **"common_object_detection"**
    (diverifikasi langsung dari file TotalText.jsonl: 300/300 baris bernilai itu) --
    jadi cabang pertama itulah yang berlaku untuk OCR kita, bukan cabang "else".
    Kelihatan aneh (OCR kok dilabeli object detection), tapi itu apa adanya di
    data resmi; JANGAN "dibetulkan" jadi cabang else tanpa cek ulang ke sumber.

    Konsekuensi yang disengaja (ikut resmi): "STOP"/"stop"/"Stop." semua jadi
    "stop" (case & tanda baca tidak dihitung sbg kesalahan baca), dan teks
    angka murni mis. "2024" jadi string kosong "". Karakter CJK LOLOS filter
    (`"多".isalpha()` == True di Python), jadi teks non-Latin tetap ikut dinilai.
    """
    return "".join(c.lower() for c in text if c.isalpha())


def merge_boxes_by_normalized_text(
    boxes_by_text: dict[str, list], normalize=normalize_ocr_text
) -> dict[str, list]:
    """Kelompokkan ulang {teks: [box,...]} memakai kunci hasil normalisasi.

    ⚠️ SENGAJA BEDA dari implementasi resmi pada satu titik: kode resmi menulis
    `processed_gt_boxes[processed_category] = gt_boxes[category]` (ASSIGN), jadi
    kalau dua teks berbeda menormalisasi ke kunci yang sama (mis. "2024" dan "!!"
    sama2 jadi "", atau "Stop" dan "STOP." sama2 jadi "stop") box milik teks
    pertama DITIMPA & hilang dari ground-truth maupun dari hitungan total. Itu
    bug hilang-data di sisi upstream, bukan keputusan metodologis -- di sini
    dipakai `extend` (GABUNG) supaya tidak ada box GT yang lenyap diam-diam.
    Perbedaan ini kecil (tabrakan kunci jarang) tapi dicatat eksplisit di sini
    supaya tidak dikira kelalaian.
    """
    merged: dict[str, list] = {}
    for text, boxes in (boxes_by_text or {}).items():
        merged.setdefault(normalize(str(text)), []).extend(boxes)
    return merged
