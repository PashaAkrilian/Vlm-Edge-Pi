"""
Loader VisDrone2019-DET-val untuk task Detection -- domain "pengawasan udara"
(A25-A40, desain-penelitian.md §12.1 Tabel A3). Domain paling relevan untuk
skenario UAV skripsi ini.

Sumber: split val resmi VisDrone2019-DET (548 gambar) -- sama dengan yang dikutip
Abdelkader (2026) [github.com/VisDrone/VisDrone-Dataset]. Diambil dari aset rilis
Ultralytics (isi = zip resmi, format anotasi asli VisDrone), diverifikasi
2026-09-27: 548 gambar + 548 anotasi.

Format baris anotasi VisDrone-DET:
    bbox_left, bbox_top, bbox_width, bbox_height, score, object_category, truncation, occlusion
Aturan evaluasi resmi yang diikuti: `score == 1` berarti box ikut dievaluasi
(0 = diabaikan); kategori 0 ("ignored regions") dan 11 ("others") dibuang.

Nama kategori untuk prompt: nama resmi, kecuali dua yang dibuat alami supaya
bermakna sebagai prompt bahasa (berlaku SAMA untuk semua model):
"motor" -> "motorcycle", "awning-tricycle" -> "awning tricycle".

⚠️ Domain ini padat: median 65 objek per gambar (maks 317). VLM generatif
membayar dengan latensi tinggi & bisa terpotong batas token keluaran adapternya --
itu bagian dari hasil (konfigurasi model SAMA dgn Fase A), bukan cacat loader.
"""

from __future__ import annotations

import os
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

from PIL import Image

from ._domain import cache_root, capped_loader, ensure_zip, first_existing, fit_scale, scale_boxes, select
from .base import SampleRef

URL = "https://github.com/ultralytics/assets/releases/download/v0.0.0/VisDrone2019-DET-val.zip"
SPLIT_DIR = "VisDrone2019-DET-val"
CATEGORY_NAMES = {
    1: "pedestrian", 2: "people", 3: "bicycle", 4: "car", 5: "van", 6: "truck",
    7: "tricycle", 8: "awning tricycle", 9: "bus", 10: "motorcycle",
}


def _resolve_root() -> Path:
    env = os.environ.get("VISDRONE_ROOT", "").strip()
    if env:
        return Path(env)
    found = first_existing([
        cache_root() / "visdrone" / SPLIT_DIR,
        Path("/content/visdrone") / SPLIT_DIR,
    ])
    if found:
        return found
    return ensure_zip(URL, "visdrone", f"{SPLIT_DIR}/annotations") / SPLIT_DIR


def _parse(ann_path: Path) -> dict[str, list[tuple[float, float, float, float]]]:
    gt: dict[str, list[tuple[float, float, float, float]]] = defaultdict(list)
    for line in ann_path.read_text().splitlines():
        f = [x for x in line.strip().split(",") if x != ""]
        if len(f) < 6:
            continue
        x, y, w, h, score, cat = (float(f[0]), float(f[1]), float(f[2]),
                                  float(f[3]), int(f[4]), int(f[5]))
        if score != 1 or cat not in CATEGORY_NAMES or w <= 0 or h <= 0:
            continue
        gt[CATEGORY_NAMES[cat]].append((x, y, x + w, y + h))
    return dict(gt)


def load_samples(n_samples: int = 300, root: Path | None = None, seed: int = 42,
                 offset: int = 0) -> Iterator[SampleRef]:
    root = root or _resolve_root()
    ann_dir, img_dir = root / "annotations", root / "images"
    if not ann_dir.exists():
        raise FileNotFoundError(f"Anotasi VisDrone tidak ditemukan di {ann_dir}")
    labeled = {p.stem: _parse(p) for p in ann_dir.glob("*.txt")}
    population = [stem for stem, gt in labeled.items() if gt]
    for stem in select(population, n_samples, seed, offset, "VisDrone"):
        image_path = img_dir / f"{stem}.jpg"
        gt = scale_boxes(labeled[stem], fit_scale(image_path))   # batas 1 MP, lihat _domain.fit_scale
        yield SampleRef(
            sample_id=f"visdrone_val_{stem}",
            categories=sorted(gt),
            ground_truth=gt,
            load_image=capped_loader(image_path),
        )
