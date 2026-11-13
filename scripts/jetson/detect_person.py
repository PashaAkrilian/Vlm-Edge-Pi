"""Deteksi person pada satu gambar lewat llama-server di Jetson.

Menampilkan kotak pixel pada gambar asli. Jika --out diisi, kotak juga digambar
ke berkas hasil (hijau = prediksi).

Prasyarat: llama-server berjalan di 127.0.0.1:8080 (scripts/jetson/serve_llama.sh).

Pakai:
  .venv/bin/python scripts/jetson/detect_person.py --image foto.jpg
  .venv/bin/python scripts/jetson/detect_person.py --image foto.jpg --out hasil.jpg
"""
from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vlm_client import VLMClient, smart_resize  # noqa: E402

PROMPT = "Detect person. Output the bounding box coordinates in [x0, y0, x1, y1] format."
DEFAULT_REX = Path.home() / "Rex-Omni"


def load_parser(rex_dir: Path):
    spec = importlib.util.spec_from_file_location("rex_parser", rex_dir / "rex_omni" / "parser.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--server", default="http://127.0.0.1:8080")
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--rex-dir", default=str(DEFAULT_REX))
    a = ap.parse_args()

    img_path = Path(a.image).expanduser()
    if not img_path.exists():
        print(f"gambar tidak ditemukan: {img_path}", file=sys.stderr)
        return 1

    client = VLMClient(base_url=a.server, max_tokens=a.max_tokens, timeout_s=a.timeout)
    if not client.health():
        print("llama-server belum siap. Jalankan scripts/jetson/serve_llama.sh dulu.", file=sys.stderr)
        return 1

    img = Image.open(img_path).convert("RGB")
    rh, rw = smart_resize(img.size[1], img.size[0])
    text = client.ask(img, PROMPT)

    parser = load_parser(Path(a.rex_dir).expanduser())
    parsed = parser.parse_prediction(text, rw, rh, "detection") if text else {}
    sx, sy = img.size[0] / rw, img.size[1] / rh

    boxes = []
    for p in parsed.get("person", []):
        if p.get("type") == "box" and len(p.get("coords", [])) == 4:
            x0, y0, x1, y1 = p["coords"]
            boxes.append((x0 * sx, y0 * sy, x1 * sx, y1 * sy))

    print(f"jumlah person terdeteksi: {len(boxes)}")
    for i, (x0, y0, x1, y1) in enumerate(boxes, 1):
        print(f"  {i}: [{x0:.0f}, {y0:.0f}, {x1:.0f}, {y1:.0f}]")

    if a.out:
        draw = ImageDraw.Draw(img)
        for x0, y0, x1, y1 in boxes:
            draw.rectangle([x0, y0, x1, y1], outline=(0, 200, 0), width=3)
        img.save(Path(a.out).expanduser(), quality=90)
        print(f"gambar hasil: {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
