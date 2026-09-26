"""
Loader COCO val2017 untuk task Detection -- dipakai untuk kalibrasi harness
(docs/riset/desain-penelitian.md §8.1) dan Fase A/B evaluasi sungguhan di Kaggle.

Path disesuaikan dengan struktur riil dataset Kaggle `awsaf49/coco-2017-dataset`
(diverifikasi langsung lewat `kaggle datasets files` 2026-08-20 -- BUKAN tebakan):
  /kaggle/input/coco-2017-dataset/coco2017/annotations/instances_val2017.json
  /kaggle/input/coco-2017-dataset/coco2017/val2017/<file_name>.jpg

⚠️ TODO sebelum run kalibrasi sungguhan: cek `evaluation/eval_coco.sh` resmi
Rex-Omni untuk memastikan daftar kategori & format prompt yang dipakai SAMA
dengan yang dipakai menghasilkan angka di paper -- toleransi kalibrasi cuma
±0.5% (desain-penelitian.md §8.1), jadi mismatch kecil di daftar kategori saja
bisa bikin kalibrasi gagal padahal harness-nya sendiri benar.

Sengaja TIDAK pakai pycocotools (butuh compile C extension, titik gagal
tambahan yang tidak perlu) -- parsing JSON manual sudah cukup untuk kebutuhan
loader ini (bounding box + kategori per gambar).
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterator
import os
from pathlib import Path

from PIL import Image

from .base import SampleRef

# BARU 2026-09-08: struktur mount Kaggle ternyata BEDA antar tipe kernel --
# terverifikasi langsung (kernel debug CPU-only) bahwa path flat lama
# (/kaggle/input/coco-2017-dataset/...) TIDAK ADA, yang ada cuma struktur baru
# ber-namespace pemilik (/kaggle/input/datasets/<owner>/<slug>/...). TAPI di
# kernel GPU sungguhan (eval-resume-anti-timeout-gpu), path flat untuk dataset
# lain (vlm-edge-pi-credentials) justru BERHASIL. Kesimpulan: konvensi mount
# beda antara image kernel GPU vs CPU (atau sejenisnya) -- daripada pilih 1
# asumsi, coba KEDUA kandidat, pakai yang pertama ada.
# [2026-09-26] Kandidat Colab ditambahkan sbg jalur cadangan saat kuota/antrean
# Kaggle tidak memungkinkan (lihat docs/riset/rencana-eksekusi.md §5). Urutan
# TIDAK diubah -- Kaggle tetap dicoba duluan supaya perilaku di Kaggle persis sama
# seperti sebelumnya; kandidat Colab cuma terpakai kalau path Kaggle tidak ada.
# Override manual: set env COCO_ROOT (dipakai notebook Colab kalau data ditaruh di
# lokasi lain, mis. Google Drive).
_ROOT_CANDIDATES = [
    Path("/kaggle/input/coco-2017-dataset/coco2017"),
    Path("/kaggle/input/datasets/awsaf49/coco-2017-dataset/coco2017"),
    Path("/content/coco2017"),                       # Colab: unduh langsung
    Path("/content/drive/MyDrive/vlm-edge/coco2017"),  # Colab: persisten via Drive
]


def _resolve_root() -> Path:
    env = os.environ.get("COCO_ROOT", "").strip()
    if env:
        return Path(env)
    for candidate in _ROOT_CANDIDATES:
        if candidate.exists():
            return candidate
    return _ROOT_CANDIDATES[0]  # fallback ke path lama -- biar pesan error tetap informatif


DEFAULT_ROOT = _resolve_root()


def load_samples(
    n_samples: int = 500,
    root: Path = DEFAULT_ROOT,
    split: str = "val2017",
    seed: int = 42,
    offset: int = 0,
) -> Iterator[SampleRef]:
    """`offset`: [BARU 2026-09-10] indeks awal setelah shuffle -- MEKANISME UTAMA
    sampling disjoint antar fase (desain-penelitian.md §7). Dgn `seed` yang SAMA di semua
    fase, urutan shuffle identik, jadi slice [offset:offset+n_samples] dari fase berbeda
    dijamin TIDAK BERIRISAN selama range-nya tidak tumpang tindih -- lebih kuat drpd
    pakai seed berbeda per fase (yang cuma bikin overlap KECIL KEMUNGKINANnya, bukan
    MUSTAHIL). Konvensi offset per fase (Detection/COCO): Fase A=0 (n=300),
    Fase B=300 (n=500), Fase C=800 (n=300), Fase D=1100 (n=300) -- lihat run_fase_a.py.
    Fase 0 (kalibrasi) TIDAK ikut skema ini krn dia pakai SELURUH populasi (n=4952),
    bukan subset -- disjoint-ness cuma relevan utk perbandingan antar subset A/B/C/D."""
    ann_path = root / "annotations" / f"instances_{split}.json"
    img_dir = root / split
    if not ann_path.exists():
        tried = ", ".join(str(c / "annotations" / f"instances_{split}.json") for c in _ROOT_CANDIDATES)
        raise FileNotFoundError(
            f"Anotasi COCO tidak ditemukan di {ann_path}. Pastikan dataset "
            f"'awsaf49/coco-2017-dataset' sudah di-attach ke kernel Kaggle. "
            f"Path yang dicoba: {tried}"
        )

    with open(ann_path, encoding="utf-8") as f:
        coco = json.load(f)

    cat_id_to_name = {c["id"]: c["name"] for c in coco["categories"]}
    img_id_to_info = {im["id"]: im for im in coco["images"]}

    anns_by_image: dict[int, list[dict]] = defaultdict(list)
    for ann in coco["annotations"]:
        anns_by_image[ann["image_id"]].append(ann)

    # Sampling deterministik (bukan acak per-run) -- WAJIB supaya subset yang
    # dipakai selalu SAMA lintas run/resume (lihat desain-penelitian.md §6, variabel
    # kontrol "Sampel gambar": dataset & subset identik untuk semua varian).
    image_ids = sorted(anns_by_image.keys())
    import random

    rng = random.Random(seed)
    rng.shuffle(image_ids)
    selected_ids = image_ids[offset:offset + n_samples]
    if len(selected_ids) < n_samples:
        raise ValueError(
            f"Populasi tidak cukup: offset={offset} + n_samples={n_samples} = "
            f"{offset + n_samples} melebihi total {len(image_ids)} gambar berlabel. "
            f"Kalau ini terjadi antar fase A/B/C/D, cek alokasi offset di run_fase_a.py "
            f"-- jangan diam-diam kurangi n_samples, itu mengubah power analysis §7."
        )

    for image_id in selected_ids:
        info = img_id_to_info[image_id]
        file_name = info["file_name"]
        image_path = img_dir / file_name

        ground_truth: dict[str, list[tuple[float, float, float, float]]] = defaultdict(list)
        categories_present: set[str] = set()
        for ann in anns_by_image[image_id]:
            cat_name = cat_id_to_name[ann["category_id"]]
            x, y, w, h = ann["bbox"]  # COCO format: [x, y, width, height]
            ground_truth[cat_name].append((x, y, x + w, y + h))
            categories_present.add(cat_name)

        yield SampleRef(
            sample_id=f"coco_val2017_{image_id}",
            categories=sorted(categories_present),
            ground_truth=dict(ground_truth),
            load_image=lambda p=image_path: Image.open(p).convert("RGB"),
        )
