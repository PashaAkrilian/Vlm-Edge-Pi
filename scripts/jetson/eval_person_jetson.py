"""Evaluasi model tuned (person) yang sudah berjalan di Jetson Nano B01.

Mengukur dua hal pada subset COCO val2017 yang memuat orang:
  1. Akurasi deteksi person: precision, recall, F1 (IoU >= 0.5, pencocokan serakah).
  2. Performa: latensi per gambar, RAM puncak llama-server (VmHWM), RAM tersedia
     minimum sistem, suhu maksimum, dan mode daya.

Prompt dan parser sama dengan Rex-Omni resmi. Keduanya dimuat langsung dari
berkas repo Rex-Omni (`parser.py`, `tasks.py`) yang hanya memakai stdlib, sehingga
torch tidak diperlukan.

Hasil per gambar disimpan ke jsonl dan dilanjutkan otomatis jika skrip dihentikan.

Prasyarat:
  - llama-server berjalan di 127.0.0.1:8080 (scripts/jetson/serve_llama.sh, dengan --special)
  - anotasi COCO: <coco>/annotations/instances_val2017.json
  - repo Rex-Omni: --rex-dir (default ~/Rex-Omni)

Pakai:
  python3 scripts/jetson/eval_person_jetson.py --n 30 --seed 42 --out-dir ~/eval_jetson
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import random
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Dict, List, Tuple

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vlm_client import VLMClient, smart_resize  # noqa: E402

PROMPT = "Detect person. Output the bounding box coordinates in [x0, y0, x1, y1] format."
IMG_URL = "http://images.cocodataset.org/val2017/{}"
IOU_THR = 0.5


def load_parser(rex_dir: Path):
    """Muat parser.py tanpa menjalankan rex_omni/__init__.py (yang menarik torch)."""
    spec = importlib.util.spec_from_file_location("rex_parser", rex_dir / "rex_omni" / "parser.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def select_samples(ann_path: Path, n: int, seed: int) -> List[dict]:
    data = json.load(open(ann_path))
    person_imgs = {}
    for a in data["annotations"]:
        if a["category_id"] == 1 and not a.get("iscrowd", 0):
            person_imgs.setdefault(a["image_id"], []).append(a["bbox"])
    images = {im["id"]: im for im in data["images"]}
    ids = sorted(person_imgs)
    random.Random(seed).shuffle(ids)
    out = []
    for iid in ids[:n]:
        im = images[iid]
        out.append({"image_id": iid, "file_name": im["file_name"], "width": im["width"],
                    "height": im["height"], "gt": person_imgs[iid]})
    return out


def fetch(file_name: str, cache: Path) -> Path:
    p = cache / file_name
    if not p.exists():
        cache.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".part")
        urllib.request.urlretrieve(IMG_URL.format(file_name), tmp)
        os.replace(tmp, p)
    return p


def iou(a: Tuple[float, ...], b: Tuple[float, ...]) -> float:
    ix0, iy0 = max(a[0], b[0]), max(a[1], b[1])
    ix1, iy1 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix1 - ix0) * max(0.0, iy1 - iy0)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def match(preds: List[Tuple[float, ...]], gts: List[Tuple[float, ...]]) -> Tuple[int, int, int]:
    """Pencocokan serakah per skor IoU. Mengembalikan (TP, FP, FN)."""
    used = set()
    tp = 0
    for p in preds:
        best, bi = 0.0, -1
        for j, g in enumerate(gts):
            if j in used:
                continue
            v = iou(p, g)
            if v > best:
                best, bi = v, j
        if bi >= 0 and best >= IOU_THR:
            used.add(bi)
            tp += 1
    return tp, len(preds) - tp, len(gts) - tp


class ResourceSampler:
    """Catat RAM tersedia minimum dan suhu maksimum selama evaluasi."""

    def __init__(self) -> None:
        self.min_avail_mb = float("inf")
        self.max_temp_c = 0.0
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._run, daemon=True)

    @staticmethod
    def _avail_mb() -> float:
        for line in open("/proc/meminfo"):
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) / 1024.0
        return float("nan")

    @staticmethod
    def _temp_c() -> float:
        vals = []
        for z in Path("/sys/class/thermal").glob("thermal_zone*/temp"):
            try:
                vals.append(int(z.read_text()) / 1000.0)
            except Exception:
                pass
        return max(vals) if vals else 0.0

    def _run(self) -> None:
        while not self._stop.is_set():
            self.min_avail_mb = min(self.min_avail_mb, self._avail_mb())
            self.max_temp_c = max(self.max_temp_c, self._temp_c())
            self._stop.wait(0.5)

    def start(self) -> None:
        self._t.start()

    def stop(self) -> None:
        self._stop.set()
        self._t.join(timeout=2)


def server_peak_rss_mb() -> float:
    """VmHWM llama-server: puncak RSS sepanjang hidup proses (dikelola kernel)."""
    try:
        out = subprocess.run(["pgrep", "-f", "llama-server -m"], capture_output=True, text=True).stdout.split()
        if not out:
            return float("nan")
        for line in open(f"/proc/{out[0]}/status"):
            if line.startswith("VmHWM:"):
                return int(line.split()[1]) / 1024.0
    except Exception:
        pass
    return float("nan")


def power_mode() -> str:
    try:
        r = subprocess.run(["nvpmodel", "-q"], capture_output=True, text=True)
        for line in r.stdout.splitlines():
            if "Power Mode" in line:
                return line.split(":", 1)[1].strip()
    except Exception:
        pass
    return "unknown"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--coco", default=str(Path.home() / "coco"))
    ap.add_argument("--rex-dir", default=str(Path.home() / "Rex-Omni"))
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--server", default="http://127.0.0.1:8080")
    ap.add_argument("--out-dir", default=str(Path.home() / "eval_jetson"))
    a = ap.parse_args()

    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    cache = out / "images"
    jl = out / "per_sample.jsonl"

    parser = load_parser(Path(a.rex_dir))
    samples = select_samples(Path(a.coco) / "annotations" / "instances_val2017.json", a.n, a.seed)
    done = set()
    if jl.exists():
        for line in open(jl):
            done.add(json.loads(line)["image_id"])

    client = VLMClient(base_url=a.server, max_tokens=1024, timeout_s=1800)
    if not client.health():
        print("llama-server belum siap di", a.server, file=sys.stderr)
        return 1

    sampler = ResourceSampler()
    sampler.start()
    with open(jl, "a") as f:
        for s in samples:
            if s["image_id"] in done:
                continue
            img = Image.open(fetch(s["file_name"], cache)).convert("RGB")
            rh, rw = smart_resize(img.size[1], img.size[0])
            t0 = time.time()
            try:
                text = client.ask(img, PROMPT)
                err = None
            except Exception as e:  # noqa: BLE001 -- satu gambar gagal tidak menghentikan evaluasi
                text, err = "", f"{type(e).__name__}: {e}"
            latency = time.time() - t0

            parsed = parser.parse_prediction(text, rw, rh, "detection") if text else {}
            sx, sy = s["width"] / rw, s["height"] / rh
            preds = []
            for p in parsed.get("person", []):
                if p.get("type") == "box" and len(p.get("coords", [])) == 4:
                    x0, y0, x1, y1 = p["coords"]
                    preds.append((x0 * sx, y0 * sy, x1 * sx, y1 * sy))
            gts = [(x, y, x + w, y + h) for x, y, w, h in s["gt"]]
            tp, fp, fn = match(preds, gts)

            rec = {"image_id": s["image_id"], "file_name": s["file_name"], "latency_s": round(latency, 2),
                   "tp": tp, "fp": fp, "fn": fn, "n_pred": len(preds), "n_gt": len(gts),
                   "pred_boxes": [[round(v, 1) for v in b] for b in preds],
                   "gt_boxes": [[round(v, 1) for v in b] for b in gts],
                   "raw": text, "error": err}
            f.write(json.dumps(rec) + "\n")
            f.flush()
            print(f"{s['image_id']}: lat={latency:.1f}s tp={tp} fp={fp} fn={fn}", flush=True)
    sampler.stop()

    all_rows = [json.loads(l) for l in open(jl)]
    # Baris yang error (mis. timeout) tidak dihitung sebagai hasil model.
    rows = [r for r in all_rows if not r["error"]]
    tp = sum(r["tp"] for r in rows)
    fp = sum(r["fp"] for r in rows)
    fn = sum(r["fn"] for r in rows)
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec_ = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec_ / (prec + rec_) if prec + rec_ else 0.0
    lats = sorted(r["latency_s"] for r in rows)
    summary = {
        "n_images": len(rows),
        "n_errors": len(all_rows) - len(rows),
        "error_image_ids": [r["image_id"] for r in all_rows if r["error"]],
        "precision": round(prec, 4), "recall": round(rec_, 4), "f1": round(f1, 4),
        "tp": tp, "fp": fp, "fn": fn,
        "latency_median_s": round(lats[len(lats) // 2], 2) if lats else None,
        "latency_mean_s": round(sum(lats) / len(lats), 2) if lats else None,
        "server_peak_rss_mb": round(server_peak_rss_mb(), 1),
        "min_mem_available_mb": round(sampler.min_avail_mb, 1),
        "max_temp_c": round(sampler.max_temp_c, 1),
        "power_mode": power_mode(),
        "iou_threshold": IOU_THR,
        "prompt": PROMPT,
        "seed": a.seed,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
