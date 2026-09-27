"""
Utilitas bersama loader domain tambahan Fase A (A25-A40, desain-penelitian.md §12.1
Tabel A3): VisDrone, Brain Tumor, Carparts, HAM10000.

Kenapa ada domain tambahan (2026-09-27): metode komparasi mengikuti Abdelkader
(2026, Scientific Reports, doi:10.1038/s41598-026-55179-4) yang mengukur keandalan
VLM sebagai stabilitas LINTAS DOMAIN (COCO, VisDrone, Brain Tumor, Carparts,
HAM10000). Dataset di sini = sumber yang SAMA dengan yang dikutip artikel itu.

Semua loader memakai pola sampling yang IDENTIK dengan coco_detection.py:
populasi berlabel diurutkan -> random.Random(seed).shuffle -> slice
[offset:offset+n]. Jadi subset deterministik lintas run/resume (§6 variabel kontrol).
"""

from __future__ import annotations

import os
import random
import shutil
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path


def cache_root() -> Path:
    """Folder unduhan dataset. Di Kaggle /kaggle/tmp (ruang besar, tidak ikut
    output kernel); lokal ~/.cache. Override: env VLM_EDGE_DATA_CACHE."""
    env = os.environ.get("VLM_EDGE_DATA_CACHE", "").strip()
    if env:
        return Path(env)
    if Path("/kaggle").exists():
        return Path("/kaggle/tmp/datasets")
    return Path.home() / ".cache" / "vlm-edge" / "datasets"


def ensure_zip(url: str, name: str, marker: str) -> Path:
    """Unduh & ekstrak `url` ke cache_root()/name kalau `marker` (path relatif)
    belum ada. Unduhan ditulis ke berkas sementara lalu di-rename, jadi unduhan
    yang terputus tidak meninggalkan zip setengah jadi yang dikira lengkap."""
    dest = cache_root() / name
    if (dest / marker).exists():
        return dest
    dest.mkdir(parents=True, exist_ok=True)
    last_err: Exception | None = None
    for attempt in range(3):
        tmp = str(dest / ".unduhan.zip")
        try:
            fd, tmp = tempfile.mkstemp(suffix=".zip", dir=dest)
            os.close(fd)
            print(f"[dataset] Unduh {url} (percobaan {attempt + 1})", flush=True)
            with urllib.request.urlopen(url, timeout=300) as r, open(tmp, "wb") as f:
                shutil.copyfileobj(r, f)
            with zipfile.ZipFile(tmp) as z:
                z.extractall(dest)
            Path(tmp).unlink(missing_ok=True)
            if (dest / marker).exists():
                return dest
            raise FileNotFoundError(f"{marker} tidak ada setelah ekstrak {url}")
        except Exception as e:  # jaringan/zip rusak -> coba lagi
            last_err = e
            Path(tmp).unlink(missing_ok=True)
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"Gagal menyiapkan dataset {name} dari {url}: {last_err}")


def first_existing(candidates: list[Path]) -> Path | None:
    for c in candidates:
        if c.exists():
            return c
    return None


def select(population: list[str], n_samples: int, seed: int, offset: int, domain: str) -> list[str]:
    """Pola sampling coco_detection.py, persis: sort -> shuffle(seed) -> slice."""
    ids = sorted(population)
    random.Random(seed).shuffle(ids)
    chosen = ids[offset:offset + n_samples]
    if len(chosen) < n_samples:
        raise ValueError(
            f"Populasi {domain} tidak cukup: offset={offset} + n_samples={n_samples} "
            f"melebihi {len(ids)} gambar berlabel -- jangan diam-diam kurangi n_samples, "
            f"itu melanggar kesetaraan N=300 (desain-penelitian.md §2.1).")
    return chosen


def yolo_box_to_xyxy(cx: float, cy: float, w: float, h: float, W: int, H: int) -> tuple[float, float, float, float]:
    return ((cx - w / 2) * W, (cy - h / 2) * H, (cx + w / 2) * W, (cy + h / 2) * H)


def fit_scale(image_path: Path) -> float:
    """Faktor skala batas resolusi 1 MP -- SAMA PERSIS dgn ocr_totaltext.MAX_PIXELS
    (satu sumber kebenaran). Dihitung dari header saja, tanpa dekode piksel.

    ⚠️ Wajib utk VisDrone: gambar sampai 2000x1500 (3 MP). Proyek ini sudah pernah
    kena CUDA OOM di vision encoder pada gambar > ~1,4 MP (A4 Rex-Omni OCR, 49/300
    sampel gagal) -- lihat docstring ocr_totaltext.MAX_PIXELS. GT ikut diskalakan
    dgn faktor yang sama, IoU invarian thd penskalaan seragam."""
    from PIL import Image

    from .ocr_totaltext import MAX_PIXELS

    with Image.open(image_path) as probe:
        w, h = probe.size
    return 1.0 if w * h <= MAX_PIXELS else (MAX_PIXELS / (w * h)) ** 0.5


def capped_loader(image_path: Path):
    """Pemuat gambar ber-batas 1 MP (fungsi yang sama dgn loader OCR)."""
    from PIL import Image

    from .ocr_totaltext import MAX_PIXELS, _fit_to_budget

    return lambda p=image_path: _fit_to_budget(Image.open(p).convert("RGB"), MAX_PIXELS)[0]


def scale_boxes(gt: dict, s: float) -> dict:
    return gt if s == 1.0 else {c: [tuple(v * s for v in b) for b in bs] for c, bs in gt.items()}
