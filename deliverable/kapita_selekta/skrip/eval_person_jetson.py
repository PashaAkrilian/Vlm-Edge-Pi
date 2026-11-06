"""Evaluasi model tuned (person) yang sudah berjalan di Jetson Nano B01.

Mengukur dua hal pada subset COCO val2017 yang memuat orang:
  1. Akurasi deteksi person: precision, recall, F1 (IoU >= 0.5, pencocokan serakah).
  2. Performa: latensi per gambar, RAM puncak llama-server (VmHWM), RAM tersedia
     minimum sistem, suhu maksimum, dan mode daya.

Prompt dan parser sama dengan Rex-Omni resmi. Keduanya dimuat langsung dari
berkas repo Rex-Omni (`parser.py`, `tasks.py`) yang hanya memakai stdlib, sehingga
torch tidak diperlukan.

Hasil per gambar disimpan ke jsonl dan dilanjutkan otomatis jika skrip dihentikan.

Penanganan timeout:
  - Jika request ke llama-server timeout, server dimatikan paksa lalu dinyalakan
    ulang (serve_llama.sh) dan ditunggu sampai /health OK, lalu gambar dicoba sekali lagi.
  - Jika tetap gagal, gambar dicatat sebagai `excluded` (kolom error terisi) dan
    tidak dihitung ke metrik. Jumlah dan ID-nya tercantum di summary.json.

Prasyarat:
  - anotasi COCO: <coco>/annotations/instances_val2017.json
  - repo Rex-Omni: --rex-dir (default ~/Rex-Omni)
  - model dan mmproj: --model dan --mmproj (dipakai juga saat restart server)

Pakai:
  python3 scripts/jetson/eval_person_jetson.py --n 300 --seed 42 --max-tokens 4096 \
      --model ~/deploy/gguf-tuned-person/model-q4_km.gguf \
      --mmproj ~/deploy/gguf-tuned-person/mmproj-q8_0.gguf \
      --out-dir ~/eval_jetson_4096

Opsi tambahan (kit lanjutan, lihat README_LANJUTAN.md):
  --ids-file F      hanya gambar dengan image_id di berkas F (satu ID per baris; urutan berkas dipertahankan)
  --image-cache D   direktori gambar COCO yang sudah diunduh (default <out-dir>/images)
  --max-pixels N    batas piksel masukan (mis. 200704 = 448x448) -> lebih sedikit token visual
  --extra-json J    bidang tambahan payload /v1/chat/completions (mis. '{"repeat_penalty":1.1}')
Tiap baris hasil kini juga mencatat prompt_tokens, completion_tokens, finish_reason, swap_in_kb, swap_out_kb, cpu_khz.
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
from typing import List, Tuple

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vlm_client import VLMClient, smart_resize  # noqa: E402
import vlm_client as _vc  # noqa: E402

PROMPT = "Detect person. Output the bounding box coordinates in [x0, y0, x1, y1] format."
IMG_URL = "http://images.cocodataset.org/val2017/{}"
IOU_THR = 0.5
SERVE = Path(__file__).resolve().parent / "serve_llama.sh"
SERVER_BIN_PATTERN = "^/home/jetson/llama.cpp/build/bin/llama-server -m"
HEALTH_URL = "http://127.0.0.1:8080/health"
RESTART_WAIT_S = 900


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


def health_ok() -> bool:
    try:
        with urllib.request.urlopen(HEALTH_URL, timeout=5) as r:
            return r.status == 200
    except Exception:
        return False


def restart_server(args) -> bool:
    """Matikan llama-server yang macet, nyalakan ulang, lalu tunggu sampai /health OK."""
    subprocess.run(["pkill", "-9", "-f", SERVER_BIN_PATTERN], capture_output=True)
    time.sleep(3)
    env = dict(os.environ, MODEL=str(Path(args.model).expanduser()),
               MMPROJ=str(Path(args.mmproj).expanduser()), CTX=str(args.ctx),
               THREADS=str(args.threads))
    log = open(Path.home() / "llama-server.log", "a")
    subprocess.Popen(["bash", str(SERVE)], env=env, stdout=log, stderr=subprocess.STDOUT,
                     start_new_session=True)
    t0 = time.time()
    while time.time() - t0 < RESTART_WAIT_S:
        if health_ok():
            print(f"[restart] server siap setelah {time.time() - t0:.0f} s", flush=True)
            return True
        time.sleep(5)
    print("[restart] server tidak siap dalam batas waktu", flush=True)
    return False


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
        out = subprocess.run(["pgrep", "-f", SERVER_BIN_PATTERN], capture_output=True, text=True).stdout.split()
        if not out:
            return float("nan")
        for line in open(f"/proc/{out[0]}/status"):
            if line.startswith("VmHWM:"):
                return int(line.split()[1]) / 1024.0
    except Exception:
        pass
    return float("nan")


def swap_pages() -> Tuple[int, int]:
    """(pswpin, pswpout) kumulatif dari /proc/vmstat, dalam halaman 4 KB."""
    v = {}
    for line in open("/proc/vmstat"):
        k, n = line.split()
        if k in ("pswpin", "pswpout"):
            v[k] = int(n)
    return v.get("pswpin", 0), v.get("pswpout", 0)


def cpu_khz() -> int:
    try:
        return int(Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq").read_text())
    except Exception:
        return 0


def power_mode() -> str:
    try:
        r = subprocess.run(["nvpmodel", "-q"], capture_output=True, text=True)
        for line in r.stdout.splitlines():
            if "Power Mode" in line:
                return line.split(":", 1)[1].strip()
    except Exception:
        pass
    return "unknown"


def infer(client: VLMClient, img: Image.Image, args, s: dict, parser, rw: int, rh: int):
    """Satu gambar: coba sekali, jika timeout restart server lalu coba lagi. Mengembalikan (text, err, attempts)."""
    err = None
    for attempt in (1, 2):
        try:
            return client.ask(img, PROMPT), None, attempt
        except Exception as e:  # noqa: BLE001 -- satu gambar gagal tidak menghentikan evaluasi
            err = f"{type(e).__name__}: {e}"
            print(f"  gagal percobaan {attempt}: {err}", flush=True)
            if not restart_server(args):
                break
    return "", err, 2


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--coco", default=str(Path.home() / "coco"))
    ap.add_argument("--rex-dir", default=str(Path.home() / "Rex-Omni"))
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--server", default="http://127.0.0.1:8080")
    ap.add_argument("--model", default=str(Path.home() / "deploy/gguf-tuned-person/model-q4_km.gguf"))
    ap.add_argument("--mmproj", default=str(Path.home() / "deploy/gguf-tuned-person/mmproj-q8_0.gguf"))
    ap.add_argument("--ctx", type=int, default=2048)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--out-dir", default=str(Path.home() / "eval_jetson"))
    ap.add_argument("--ids-file", default=None)
    ap.add_argument("--image-cache", default=None)
    ap.add_argument("--max-pixels", type=int, default=None)
    ap.add_argument("--extra-json", default=None)
    a = ap.parse_args()

    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    cache = Path(a.image_cache).expanduser() if a.image_cache else out / "images"
    jl = out / "per_sample.jsonl"
    if a.max_pixels:
        _vc.MAX_PIXELS = a.max_pixels  # dipakai smart_resize di klien DAN di skrip ini (pemetaan koordinat konsisten)

    parser = load_parser(Path(a.rex_dir))
    samples = select_samples(Path(a.coco) / "annotations" / "instances_val2017.json", a.n, a.seed)
    if a.ids_file:
        want = [int(x) for x in Path(a.ids_file).expanduser().read_text().split()]
        by_id = {x["image_id"]: x for x in samples}
        missing = [i for i in want if i not in by_id]
        if missing:
            print("ID tidak ada di sampel --n/--seed ini:", missing[:5], file=sys.stderr)
            return 2
        samples = [by_id[i] for i in want]
    done = set()
    if jl.exists():
        for line in open(jl):
            done.add(json.loads(line)["image_id"])

    client = VLMClient(base_url=a.server, max_tokens=a.max_tokens, timeout_s=a.timeout,
                       extra=json.loads(a.extra_json) if a.extra_json else None)
    if not health_ok():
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
            client.last_meta = None
            sw0 = swap_pages()
            t0 = time.time()
            text, err, attempts = infer(client, img, a, s, parser, rw, rh)
            latency = time.time() - t0
            sw1 = swap_pages()
            meta = (client.last_meta or {}) if not err else {}

            parsed = parser.parse_prediction(text, rw, rh, "detection") if text else {}
            sx, sy = s["width"] / rw, s["height"] / rh
            preds = []
            for p in parsed.get("person", []):
                if p.get("type") == "box" and len(p.get("coords", [])) == 4:
                    x0, y0, x1, y1 = p["coords"]
                    preds.append((x0 * sx, y0 * sy, x1 * sx, y1 * sy))
            gts = [(x, y, x + w, y + h) for x, y, w, h in s["gt"]]
            tp, fp, fn = match(preds, gts) if not err else (0, 0, 0)

            rec = {"image_id": s["image_id"], "file_name": s["file_name"], "latency_s": round(latency, 2),
                   "tp": tp, "fp": fp, "fn": fn, "n_pred": len(preds), "n_gt": len(gts),
                   "attempts": attempts, "max_tokens": a.max_tokens,
                   "pred_boxes": [[round(v, 1) for v in b] for b in preds],
                   "gt_boxes": [[round(v, 1) for v in b] for b in gts],
                   "prompt_tokens": meta.get("prompt_tokens"), "completion_tokens": meta.get("completion_tokens"),
                   "finish_reason": meta.get("finish_reason"), "swap_in_kb": (sw1[0] - sw0[0]) * 4,
                   "swap_out_kb": (sw1[1] - sw0[1]) * 4, "cpu_khz": cpu_khz(),
                   "raw": text, "error": err}
            f.write(json.dumps(rec) + "\n")
            f.flush()
            status = "EXCLUDED" if err else f"tp={tp} fp={fp} fn={fn}"
            print(f"{s['image_id']}: lat={latency:.1f}s {status}", flush=True)
    sampler.stop()

    all_rows = [json.loads(l) for l in open(jl)]
    # Baris yang error (excluded) tidak dihitung sebagai hasil model.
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
        "n_excluded": len(all_rows) - len(rows),
        "excluded_image_ids": [r["image_id"] for r in all_rows if r["error"]],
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
        "max_tokens": a.max_tokens,
        "timeout_s": a.timeout,
        "seed": a.seed,
        "max_pixels": a.max_pixels,
        "ids_file": a.ids_file,
        "extra_json": a.extra_json,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
