"""
Loader HAM10000 untuk task Detection -- domain "dermatologi"
(A25-A40, desain-penelitian.md §12.1 Tabel A3).

Sumber: dataset yang SAMA dengan yang dikutip Abdelkader (2026)
[doi:10.7910/DVN/DBW86T]:
  - gambar + metadata : Kaggle `kmader/skin-cancer-mnist-ham10000`
  - masker lesi       : Kaggle `tschandl/ham10000-lesion-segmentations`
                        (diunggah penulis asli HAM10000; 10.015 PNG biner 0/255,
                         600x450 -- diverifikasi 2026-09-27)

Box GT = batas masker lesi (satu lesi per gambar). Kategori = diagnosis `dx` dalam
bahasa alami, jadi prompt memuat istilah medis yang sebenarnya:
  akiec actinic keratosis | bcc basal cell carcinoma | bkl benign keratosis |
  df dermatofibroma | mel melanoma | nv melanocytic nevus | vasc vascular lesion

⚠️ SATU GAMBAR PER LESI: 10.015 gambar HAM10000 hanya berasal dari 7.470 lesi unik
(satu lesi bisa difoto berkali-kali). Mengambil beberapa foto lesi yang sama
membuat sampel saling berkorelasi (pseudo-replikasi). Per `lesion_id` diambil
`image_id` terkecil secara leksikografis, BARU disampling.
"""

from __future__ import annotations

import csv
import os
from collections.abc import Iterator
from pathlib import Path

from PIL import Image

from ._domain import capped_loader, first_existing, fit_scale, scale_boxes, select
from .base import SampleRef

DX_NAMES = {
    "akiec": "actinic keratosis", "bcc": "basal cell carcinoma", "bkl": "benign keratosis",
    "df": "dermatofibroma", "mel": "melanoma", "nv": "melanocytic nevus", "vasc": "vascular lesion",
}
_IMG_ROOTS = [Path("/kaggle/input/skin-cancer-mnist-ham10000"),
              Path("/kaggle/input/datasets/kmader/skin-cancer-mnist-ham10000"),
              Path("/content/ham10000")]
_MASK_DIRS = [Path("/kaggle/input/ham10000-lesion-segmentations/HAM10000_segmentations_lesion_tschandl"),
              Path("/kaggle/input/datasets/tschandl/ham10000-lesion-segmentations/HAM10000_segmentations_lesion_tschandl"),
              Path("/content/ham10000/HAM10000_segmentations_lesion_tschandl")]


def _roots() -> tuple[Path, Path]:
    img = Path(os.environ["HAM10000_ROOT"]) if os.environ.get("HAM10000_ROOT") else first_existing(_IMG_ROOTS)
    mask = (Path(os.environ["HAM10000_MASK_DIR"]) if os.environ.get("HAM10000_MASK_DIR")
            else first_existing(_MASK_DIRS))
    if img is None or mask is None:
        raise FileNotFoundError(
            "HAM10000 tidak ditemukan -- attach Kaggle dataset "
            "'kmader/skin-cancer-mnist-ham10000' DAN 'tschandl/ham10000-lesion-segmentations' "
            f"(dicoba: {_IMG_ROOTS} / {_MASK_DIRS})")
    return img, mask


def _mask_box(mask_path: Path) -> tuple[float, float, float, float]:
    import numpy as np

    m = np.asarray(Image.open(mask_path).convert("L")) > 0
    ys, xs = np.nonzero(m)
    if xs.size == 0:
        raise ValueError(f"Masker kosong: {mask_path}")
    return (float(xs.min()), float(ys.min()), float(xs.max() + 1), float(ys.max() + 1))


def load_samples(n_samples: int = 300, root: Path | None = None, seed: int = 42,
                 offset: int = 0) -> Iterator[SampleRef]:
    img_root, mask_dir = (root, root / "HAM10000_segmentations_lesion_tschandl") if root else _roots()
    meta = img_root / "HAM10000_metadata.csv"
    rows = list(csv.DictReader(open(meta, newline="")))
    per_lesion: dict[str, dict] = {}
    for r in sorted(rows, key=lambda r: r["image_id"]):
        per_lesion.setdefault(r["lesion_id"], r)          # image_id terkecil per lesi
    by_image = {r["image_id"]: r for r in per_lesion.values()}
    for image_id in select(list(by_image), n_samples, seed, offset, "HAM10000"):
        dx = DX_NAMES[by_image[image_id]["dx"]]
        img_path = first_existing([img_root / part / f"{image_id}.jpg"
                                   for part in ("HAM10000_images_part_1", "HAM10000_images_part_2",
                                                "ham10000_images_part_1", "ham10000_images_part_2")])
        if img_path is None:
            raise FileNotFoundError(f"Gambar {image_id} tidak ada di {img_root}")
        box = _mask_box(mask_dir / f"{image_id}_segmentation.png")
        yield SampleRef(
            sample_id=f"ham10000_{image_id}",
            categories=[dx],
            ground_truth=scale_boxes({dx: [box]}, fit_scale(img_path)),
            load_image=capped_loader(img_path),
        )
