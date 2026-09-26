"""
Loader COCO val2017 untuk task Visual Prompting (docs/riset/skema-evaluasi.md §4.3/§6.1 --
matching SAMA PERSIS dengan Detection: IoU box ≥ 0.5 + kategori cocok).

Ide task: model diberi CONTOH box (1 instance dari suatu kategori) lalu diminta
menemukan instance LAIN dari kategori yang sama di gambar itu -- menguji
kemampuan "prompt-by-example" tanpa menyebut nama kategorinya sama sekali
(beda dari Detection yang menyebut nama kategori sbg teks).

Konstruksi dari COCO (TIDAK butuh dataset baru): untuk tiap gambar, ambil
kategori yang punya ≥2 instance -- instance PERTAMA (urut `id` anotasi, biar
deterministik lintas run) jadi CONTOH/visual prompt, SISANYA jadi ground truth
yang harus ditemukan model. Kategori dgn <2 instance dilewati (tidak ada yang
tersisa untuk dicari setelah 1 dipakai jadi contoh).

⚠️ Konsekuensi: jumlah GT per gambar LEBIH SEDIKIT dari Detection (1 instance
per kategori "dikorbankan" jadi contoh), dan gambar yang SEMUA kategorinya cuma
punya 1 instance akan dilewati total. Ini disengaja & wajar untuk task ini,
TAPI berarti subset gambar efektifnya TIDAK identik dengan Detection/Pointing --
dicatat di sini supaya tidak disalahartikan sbg bug saat angka n_samples beda.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PIL import Image

from .coco_detection import _resolve_root

Box = tuple[float, float, float, float]


@dataclass
class VisualPromptingSampleRef:
    sample_id: str
    categories: list[str]
    # kategori -> box CONTOH (visual prompt) yang diberikan ke model
    example_boxes: dict[str, list[Box]]
    # kategori -> box yang HARUS ditemukan model (instance sisanya), xyxy piksel absolut
    ground_truth: dict[str, list[Box]]
    load_image: Callable[[], Image.Image]


DEFAULT_ROOT = _resolve_root()


def load_samples(
    n_samples: int = 300,
    root: Path = DEFAULT_ROOT,
    split: str = "val2017",
    seed: int = 42,
    offset: int = 0,
) -> Iterator[VisualPromptingSampleRef]:
    """Urutan shuffle & offset IDENTIK dgn coco_detection.py (seed sama) -- tapi
    gambar tanpa kategori ber-≥2-instance DILEWATI, jadi jumlah sampel yang
    benar-benar keluar bisa < n_samples kalau kebetulan banyak yang dilewati.
    Karena itu kandidat diambil LEBIH BANYAK dari n_samples (lihat `pool_size`)
    lalu dipotong setelah filter -- supaya tetap dapat n_samples penuh."""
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

    n_yielded = 0
    for image_id in image_ids[offset:]:
        if n_yielded >= n_samples:
            return

        by_cat: dict[str, list[dict]] = defaultdict(list)
        for ann in anns_by_image[image_id]:
            by_cat[cat_id_to_name[ann["category_id"]]].append(ann)

        example_boxes: dict[str, list[Box]] = {}
        ground_truth: dict[str, list[Box]] = {}
        for cat, anns in by_cat.items():
            if len(anns) < 2:
                continue  # tidak ada sisa utk dicari setelah 1 jadi contoh
            anns_sorted = sorted(anns, key=lambda a: a["id"])  # deterministik
            def _to_xyxy(a: dict) -> Box:
                x, y, w, h = a["bbox"]
                return (x, y, x + w, y + h)
            example_boxes[cat] = [_to_xyxy(anns_sorted[0])]
            ground_truth[cat] = [_to_xyxy(a) for a in anns_sorted[1:]]

        if not example_boxes:
            continue  # gambar ini tidak punya kategori ber-≥2-instance

        info = img_id_to_info[image_id]
        image_path = img_dir / info["file_name"]
        n_yielded += 1
        yield VisualPromptingSampleRef(
            sample_id=f"coco_val2017_{image_id}",
            categories=sorted(example_boxes.keys()),
            example_boxes=example_boxes,
            ground_truth=ground_truth,
            load_image=lambda p=image_path: Image.open(p).convert("RGB"),
        )
