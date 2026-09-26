"""
Loader COCO val2017 untuk task Pointing (docs/riset/skema-evaluasi.md §6.1: match berbasis
point-in-mask, BUKAN IoU box). Reuse gambar+anotasi PERSIS sama dengan
coco_detection.py -- field `segmentation` (bukan `bbox`) yang diekstrak.

Kenapa dataclass TERPISAH (`PointingSampleRef`, bukan reuse `SampleRef`): bentuk
ground truth beda fundamental (list mask/polygon per instance, bukan 1 box per
instance) -- overload `SampleRef.ground_truth` dgn union type box-atau-mask akan
bikin setiap consumer (metrics.py, run_eval.py) harus cek tipe tiap saat dipakai.
Dataclass terpisah = tidak mungkin salah pakai (mis. coba hitung IoU dari mask).
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from PIL import Image

from .coco_detection import _resolve_root  # reuse resolusi path yg sama


@dataclass
class PointingSampleRef:
    sample_id: str
    categories: list[str]
    # kategori -> list mask (1 mask per instance), format segmentation COCO asli
    # (list[list[float]] poligon, ATAU dict RLE utk iscrowd=1 -- lihat
    # metrics.py::point_in_mask utk cara keduanya ditangani).
    ground_truth_masks: dict[str, list[Any]]
    load_image: Callable[[], Image.Image]


DEFAULT_ROOT = _resolve_root()


def load_samples(
    n_samples: int = 300,
    root: Path = DEFAULT_ROOT,
    split: str = "val2017",
    seed: int = 42,
    offset: int = 0,
) -> Iterator[PointingSampleRef]:
    """Param & urutan sampling IDENTIK dgn coco_detection.py::load_samples (seed
    sama, offset sama) -- Pointing dan Detection Fase A boleh pakai gambar yg SAMA
    (bukan double-dipping krn mengukur task/metrik berbeda, §7 disjoint cuma
    relevan ANTAR FASE A/B/C/D, bukan antar task dlm 1 fase)."""
    ann_path = root / "annotations" / f"instances_{split}.json"
    img_dir = root / split
    if not ann_path.exists():
        raise FileNotFoundError(
            f"Anotasi COCO tidak ditemukan di {ann_path}. Pastikan dataset "
            f"'awsaf49/coco-2017-dataset' sudah di-attach ke kernel Kaggle."
        )

    with open(ann_path, encoding="utf-8") as f:
        coco = json.load(f)

    cat_id_to_name = {c["id"]: c["name"] for c in coco["categories"]}
    img_id_to_info = {im["id"]: im for im in coco["images"]}

    anns_by_image: dict[int, list[dict]] = defaultdict(list)
    for ann in coco["annotations"]:
        anns_by_image[ann["image_id"]].append(ann)

    image_ids = sorted(anns_by_image.keys())
    import random

    rng = random.Random(seed)
    rng.shuffle(image_ids)
    selected_ids = image_ids[offset:offset + n_samples]
    if len(selected_ids) < n_samples:
        raise ValueError(
            f"Populasi tidak cukup: offset={offset} + n_samples={n_samples} = "
            f"{offset + n_samples} melebihi total {len(image_ids)} gambar berlabel."
        )

    for image_id in selected_ids:
        info = img_id_to_info[image_id]
        image_path = img_dir / info["file_name"]

        ground_truth_masks: dict[str, list[Any]] = defaultdict(list)
        categories_present: set[str] = set()
        for ann in anns_by_image[image_id]:
            cat_name = cat_id_to_name[ann["category_id"]]
            seg = ann.get("segmentation")
            if not seg:
                continue  # instance tanpa data segmentasi -- jarang, tapi ada di COCO
            ground_truth_masks[cat_name].append(seg)
            categories_present.add(cat_name)

        # Gambar yang SEMUA instance-nya kebetulan tanpa segmentasi (sangat jarang)
        # -- lewati, konsisten dgn coco_detection.py yang juga cuma iterasi image_id
        # yg muncul di anns_by_image (bukan filter tambahan yang bisa nyembunyiin bug).
        if not categories_present:
            continue

        yield PointingSampleRef(
            sample_id=f"coco_val2017_{image_id}",
            categories=sorted(categories_present),
            ground_truth_masks=dict(ground_truth_masks),
            load_image=lambda p=image_path: Image.open(p).convert("RGB"),
        )
