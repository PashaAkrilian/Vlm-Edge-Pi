"""
Loader Carparts (Ultralytics carparts-seg) untuk task Detection -- domain
"inspeksi komponen industri" (A25-A40, desain-penelitian.md §12.1 Tabel A3).

Sumber: turunan Ultralytics dari proyek Roboflow Universe yang SAMA dengan yang
dikutip Abdelkader (2026) [universe.roboflow.com/gianmarco-russo-vt9xr/car-seg-un1pm].
Split val = 401 gambar (diverifikasi 2026-09-27; komentar YAML resmi yang
menyebut 276 keliru -- 276 itu split test).

Anotasi asli berupa poligon segmentasi YOLO (ternormalisasi); box = batas
min/max poligon, dikonversi ke piksel absolut.

Kategori "object" DIBUANG: bukan nama bagian mobil, tidak bermakna sebagai prompt.
Nama lain dibuat alami untuk prompt (garis bawah -> spasi, mis. "back_bumper" ->
"back bumper"), berlaku sama untuk semua model.
"""

from __future__ import annotations

import os
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

from PIL import Image

from ._domain import cache_root, capped_loader, ensure_zip, first_existing, fit_scale, scale_boxes, select
from .base import SampleRef

URL = "https://github.com/ultralytics/assets/releases/download/v0.0.0/carparts-seg.zip"
NAMES = ["back_bumper", "back_door", "back_glass", "back_left_door", "back_left_light",
         "back_light", "back_right_door", "back_right_light", "front_bumper", "front_door",
         "front_glass", "front_left_door", "front_left_light", "front_light",
         "front_right_door", "front_right_light", "hood", "left_mirror", "object",
         "right_mirror", "tailgate", "trunk", "wheel"]
DROPPED = {"object"}


def _resolve_root() -> Path:
    env = os.environ.get("CARPARTS_ROOT", "").strip()
    if env:
        return Path(env)
    for c in (cache_root() / "carparts-seg", cache_root() / "carparts-seg" / "carparts-seg",
              Path("/content/carparts-seg")):
        if (c / "labels" / "val").exists():
            return c
    root = ensure_zip(URL, "carparts-seg", "labels/val")
    return root


def load_samples(n_samples: int = 300, root: Path | None = None, seed: int = 42,
                 offset: int = 0) -> Iterator[SampleRef]:
    root = root or _resolve_root()
    lab_dir, img_dir = root / "labels" / "val", root / "images" / "val"
    if not lab_dir.exists():
        raise FileNotFoundError(f"Label carparts val tidak ditemukan di {lab_dir}")
    polys: dict[str, list[tuple[str, list[float]]]] = {}
    for lab in lab_dir.glob("*.txt"):
        rows = []
        for ln in lab.read_text().splitlines():
            v = ln.split()
            if len(v) < 7:
                continue
            name = NAMES[int(v[0])]
            if name in DROPPED:
                continue
            rows.append((name.replace("_", " "), [float(t) for t in v[1:]]))
        if rows:
            polys[lab.stem] = rows
    for stem in select(list(polys), n_samples, seed, offset, "Carparts"):
        img_path = first_existing([img_dir / f"{stem}{ext}" for ext in (".jpg", ".jpeg", ".png")])
        if img_path is None:
            raise FileNotFoundError(f"Gambar carparts {stem} tidak ada di {img_dir}")
        W, H = Image.open(img_path).size
        gt: dict[str, list[tuple[float, float, float, float]]] = defaultdict(list)
        for name, coords in polys[stem]:
            xs, ys = coords[0::2], coords[1::2]
            gt[name].append((min(xs) * W, min(ys) * H, max(xs) * W, max(ys) * H))
        yield SampleRef(
            sample_id=f"carparts_val_{stem}",
            categories=sorted(gt),
            ground_truth=scale_boxes(dict(gt), fit_scale(img_path)),
            load_image=capped_loader(img_path),
        )
