"""
Loader Brain-tumor (Ultralytics) untuk task Detection -- domain "pencitraan medis"
(A25-A40, desain-penelitian.md §12.1 Tabel A3).

Sumber: dataset yang SAMA dengan yang dikutip Abdelkader (2026)
[huggingface.co/datasets/Ultralytics/Brain-tumor] -- dipakai lewat Kaggle
`ultralytics/brain-tumor`, cadangan zip aset rilis Ultralytics.

⚠️ KEPUTUSAN PROMPT (diverifikasi visual 2026-09-27, bukan asumsi): label asli
dataset hanya "negative"/"positive", dan KEDUA kelas membingkai lesi tumor yang
terlihat pada irisan MRI. Label itu bukan "ada/tidak ada tumor", dan kata
"negative"/"positive" tidak bermakna sebagai prompt bahasa. Maka semua box
dipetakan ke SATU kategori "brain tumor" -- tugasnya jadi lokalisasi tumor,
berlaku sama untuk semua model.

Populasi = split train + val digabung (1.101 gambar berlabel; val saja 223 < 300).
Aman untuk evaluasi zero-shot: tidak ada model yang dilatih di dataset ini oleh
penelitian ini.

Dua tata letak ditangani (diverifikasi 2026-09-27):
  Kaggle : <root>/brain-tumor/{train,valid}/{images,labels}
  zip    : <root>/{images,labels}/{train,val}
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

from PIL import Image

from ._domain import (cache_root, capped_loader, ensure_zip, first_existing, fit_scale,
                      scale_boxes, select, yolo_box_to_xyxy)
from .base import SampleRef

URL = "https://github.com/ultralytics/assets/releases/download/v0.0.0/brain-tumor.zip"
CATEGORY = "brain tumor"
_KAGGLE = [Path("/kaggle/input/brain-tumor"),
           Path("/kaggle/input/datasets/ultralytics/brain-tumor")]


def _split_dirs(root: Path) -> list[tuple[str, Path, Path]]:
    """-> [(nama_split, dir_gambar, dir_label)] untuk tata letak mana pun yang ada."""
    out = []
    for split in ("train", "valid", "val"):
        for img, lab in ((root / "brain-tumor" / split / "images", root / "brain-tumor" / split / "labels"),
                         (root / split / "images", root / split / "labels"),
                         (root / "images" / split, root / "labels" / split)):
            if img.exists() and lab.exists():
                out.append(("val" if split == "valid" else split, img, lab))
                break
    return out


def _resolve_root() -> Path:
    env = os.environ.get("BRAIN_TUMOR_ROOT", "").strip()
    if env:
        return Path(env)
    for c in _KAGGLE + [cache_root() / "brain-tumor"]:
        if c.exists() and _split_dirs(c):
            return c
    return ensure_zip(URL, "brain-tumor", "labels/val")


def load_samples(n_samples: int = 300, root: Path | None = None, seed: int = 42,
                 offset: int = 0) -> Iterator[SampleRef]:
    root = root or _resolve_root()
    splits = _split_dirs(root)
    if not splits:
        raise FileNotFoundError(f"Struktur Brain-tumor tidak dikenali di {root}")
    items: dict[str, tuple[Path, list[list[float]]]] = {}
    for split, img_dir, lab_dir in splits:
        for lab in lab_dir.glob("*.txt"):
            rows = [[float(v) for v in ln.split()[1:5]] for ln in lab.read_text().splitlines() if ln.strip()]
            img = first_existing([img_dir / f"{lab.stem}{ext}" for ext in (".jpg", ".jpeg", ".png")])
            if rows and img is not None:
                items[f"{split}_{lab.stem}"] = (img, rows)
    for key in select(list(items), n_samples, seed, offset, "Brain-tumor"):
        img_path, rows = items[key]
        W, H = Image.open(img_path).size   # header saja, murah
        boxes = [yolo_box_to_xyxy(cx, cy, w, h, W, H) for cx, cy, w, h in rows]
        yield SampleRef(
            sample_id=f"braintumor_{key}",
            categories=[CATEGORY],
            ground_truth=scale_boxes({CATEGORY: boxes}, fit_scale(img_path)),
            load_image=capped_loader(img_path),
        )
