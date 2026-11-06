"""Gambar hasil prediksi model Jetson: bounding box prediksi vs ground truth.

Membaca per_sample.jsonl dari eval_person_jetson.py. Setiap gambar digambar dengan:
  - hijau : ground truth (kotak person dari COCO)
  - merah : prediksi model tuned yang berjalan di Jetson
Hasil disimpan ke <out-dir>/vis/ dan satu index.md untuk ditinjau.

Pakai:
  python3 scripts/jetson/visualize_predictions.py --out-dir ~/eval_jetson --limit 20
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw


def draw(img_path: Path, gt: list, pred: list, out_path: Path, title: str) -> None:
    img = Image.open(img_path).convert("RGB")
    d = ImageDraw.Draw(img)
    for x0, y0, x1, y1 in gt:
        d.rectangle([x0, y0, x1, y1], outline=(0, 200, 0), width=3)
    for x0, y0, x1, y1 in pred:
        d.rectangle([x0, y0, x1, y1], outline=(255, 0, 0), width=2)
    d.rectangle([0, 0, img.width, 18], fill=(0, 0, 0))
    d.text((4, 3), title, fill=(255, 255, 255))
    img.save(out_path, quality=90)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=str(Path.home() / "eval_jetson"))
    ap.add_argument("--limit", type=int, default=0, help="0 = semua gambar")
    a = ap.parse_args()

    out = Path(a.out_dir)
    vis = out / "vis"
    vis.mkdir(parents=True, exist_ok=True)
    rows = [json.loads(l) for l in open(out / "per_sample.jsonl")]
    if a.limit:
        rows = rows[: a.limit]

    lines = ["# Visualisasi prediksi model Jetson", "",
             "Hijau = ground truth, merah = prediksi model.", ""]
    for r in rows:
        if "pred_boxes" not in r or not r.get("file_name") or r.get("error"):
            continue  # baris error (timeout) bukan hasil model
        src = out / "images" / r["file_name"]
        if not src.exists():
            continue
        dst = vis / f"{r['image_id']}.jpg"
        title = f"id={r['image_id']} TP={r['tp']} FP={r['fp']} FN={r['fn']} lat={r['latency_s']}s"
        draw(src, r["gt_boxes"], r["pred_boxes"], dst, title)
        lines.append(f"## {r['image_id']}")
        lines.append(f"- TP={r['tp']} FP={r['fp']} FN={r['fn']} latensi={r['latency_s']} s")
        lines.append(f"![{r['image_id']}](vis/{dst.name})")
        lines.append("")
    (out / "index.md").write_text("\n".join(lines))
    print(f"ok: {len(rows)} baris, visualisasi di {vis}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
