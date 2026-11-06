#!/usr/bin/env python3
"""Pembanding praktis: detektor YOLO kecil (ONNX, OpenCV DNN, CPU) dengan gambar, IoU, dan pencocokan yang sama dengan eval VLM.

Tujuan: memberi pembaca acuan "berapa yang didapat detektor khusus tugas pada perangkat yang sama" (akurasi + latensi + RAM),
bukan menyatakan siapa detektor orang yang lebih baik. Kelas yang dipakai: person (indeks 0 pada urutan COCO-80).

Pakai (Jetson):
  python3 eval_yolo_person.py --onnx ~/deploy/yolov8n.onnx --ids-file subset_ids.txt \
      --image-cache ~/eval_jetson_4096/images --out-dir ~/lanjutan/yolo_v8n
Ekspor ONNX di PC (bukan di Jetson):  pip install ultralytics && yolo export model=yolov8n.pt format=onnx imgsz=640 opset=12
Format keluaran yang didukung: YOLOv8 (1, 84, N) dan YOLOv5 (1, N, 85). Prasyarat di Jetson: `import cv2` (OpenCV dengan dnn).
Uji logika tanpa model/OpenCV:  python3 eval_yolo_person.py --selftest
"""
import argparse
import json
import resource
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_person_jetson import fetch, iou, match, select_samples  # noqa: E402

SIZE = 640


def letterbox(img):
    """Gambar PIL -> (tensor 1x3x640x640 float32 RGB 0-1, skala r, pad_x, pad_y)."""
    w, h = img.size
    r = min(SIZE / h, SIZE / w)
    nw, nh = int(round(w * r)), int(round(h * r))
    canvas = Image.new("RGB", (SIZE, SIZE), (114, 114, 114))
    px, py = (SIZE - nw) // 2, (SIZE - nh) // 2
    canvas.paste(img.resize((nw, nh), Image.BILINEAR), (px, py))
    x = np.asarray(canvas, dtype=np.float32).transpose(2, 0, 1)[None] / 255.0
    return np.ascontiguousarray(x), r, px, py


def nms_np(boxes, scores, thr):
    order = np.argsort(-scores)
    keep = []
    while order.size:
        i = order[0]
        keep.append(int(i))
        rest = order[1:]
        order = rest[[iou(tuple(boxes[i]), tuple(boxes[j])) < thr for j in rest]] if rest.size else rest
    return keep


def decode(out, r, px, py, w, h, conf=0.25, nms_iou=0.45):
    """Keluaran jaringan -> kotak person [x0, y0, x1, y1] dalam piksel gambar asli (urut skor menurun)."""
    o = np.asarray(out)
    o = o[0] if o.ndim == 3 else o
    if o.shape[0] < o.shape[1]:          # v8: (84, N) -> (N, 84)
        o = o.T
        assert o.shape[1] == 84, f"kolom {o.shape[1]} (harap 84: 4 kotak + 80 kelas COCO)"
        score = o[:, 4]                  # kelas 0 = person
    else:                                # v5: (N, 85) = kotak, objektivitas, 80 kelas
        assert o.shape[1] == 85, f"kolom {o.shape[1]} (harap 85)"
        score = o[:, 4] * o[:, 5]
    m = score >= conf
    o, score = o[m], score[m]
    if not len(o):
        return []
    xyxy = np.stack([o[:, 0] - o[:, 2] / 2, o[:, 1] - o[:, 3] / 2, o[:, 0] + o[:, 2] / 2, o[:, 1] + o[:, 3] / 2], 1)
    xyxy[:, [0, 2]] = ((xyxy[:, [0, 2]] - px) / r).clip(0, w)
    xyxy[:, [1, 3]] = ((xyxy[:, [1, 3]] - py) / r).clip(0, h)
    return [tuple(float(v) for v in xyxy[k]) for k in nms_np(xyxy, score, nms_iou)]


def selftest():
    rng = np.random.default_rng(0)
    for (w, h) in ((640, 480), (1280, 720), (333, 500)):
        gt = [(w * 0.1, h * 0.2, w * 0.3, h * 0.8), (w * 0.55, h * 0.1, w * 0.9, h * 0.6)]
        img = Image.new("RGB", (w, h))
        _, r, px, py = letterbox(img)
        rows = []
        for b in gt + [gt[0]]:           # gt[0] diulang (jitter kecil) -> NMS harus membuangnya
            j = rng.normal(0, 0.5, 4) if b is gt[0] and len(rows) == 2 else 0
            x0, y0, x1, y1 = (np.array(b) + j) * r
            rows.append([(x0 + x1) / 2 + px, (y0 + y1) / 2 + py, x1 - x0, y1 - y0])
        n = 300
        v8 = np.zeros((1, 84, n), np.float32)
        v8[0, :4, :3] = np.array(rows, np.float32).T
        v8[0, 4, :3] = [0.9, 0.8, 0.85]
        v8[0, 4, 3:] = rng.uniform(0, 0.2, n - 3)
        v5 = np.zeros((1, n, 85), np.float32)
        v5[0, :3, :4] = np.array(rows, np.float32)
        v5[0, :3, 4], v5[0, :3, 5] = 0.95, [0.9, 0.85, 0.9]
        v5[0, 3:, 4], v5[0, 3:, 5] = 0.1, 0.1
        for name, out in (("v8", v8), ("v5", v5)):
            got = decode(out, r, px, py, w, h)
            assert len(got) == 2, (name, w, h, len(got))
            for g in gt:
                assert max(iou(g, p) for p in got) > 0.97, (name, w, h)
        print(f"selftest {w}x{h}: v8 dan v5 OK (2 kotak, NMS membuang duplikat, peta balik letterbox tepat)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--onnx", default=None)
    ap.add_argument("--coco", default=str(Path.home() / "coco"))
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ids-file", default=None)
    ap.add_argument("--image-cache", default=None)
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--nms", type=float, default=0.45)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--out-dir", default=str(Path.home() / "lanjutan" / "yolo"))
    a = ap.parse_args()
    if a.selftest:
        selftest()
        return 0
    assert a.onnx, "--onnx wajib"
    import cv2  # noqa: PLC0415 -- hanya dibutuhkan untuk inferensi

    cv2.setNumThreads(a.threads)
    net = cv2.dnn.readNetFromONNX(str(Path(a.onnx).expanduser()))
    out = Path(a.out_dir).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    cache = Path(a.image_cache).expanduser() if a.image_cache else out / "images"
    samples = select_samples(Path(a.coco) / "annotations" / "instances_val2017.json", a.n, a.seed)
    if a.ids_file:
        by_id = {s["image_id"]: s for s in samples}
        samples = [by_id[i] for i in [int(x) for x in Path(a.ids_file).expanduser().read_text().split()]]
    net.setInput(letterbox(Image.new("RGB", (640, 480)))[0])
    net.forward()                         # pemanasan; tidak dihitung
    rows = []
    with open(out / "per_sample.jsonl", "w") as f:
        for s in samples:
            img = Image.open(fetch(s["file_name"], cache)).convert("RGB")
            t0 = time.time()
            x, r, px, py = letterbox(img)
            net.setInput(x)
            preds = decode(net.forward(), r, px, py, img.size[0], img.size[1], a.conf, a.nms)
            lat = time.time() - t0
            gts = [(bx, by, bx + bw, by + bh) for bx, by, bw, bh in s["gt"]]
            tp, fp, fn = match(preds, gts)
            rec = {"image_id": s["image_id"], "file_name": s["file_name"], "latency_s": round(lat, 4), "tp": tp, "fp": fp, "fn": fn,
                   "n_pred": len(preds), "n_gt": len(gts), "attempts": 1, "pred_boxes": [[round(v, 1) for v in b] for b in preds],
                   "gt_boxes": [[round(v, 1) for v in b] for b in gts], "error": None}
            f.write(json.dumps(rec) + "\n")
            rows.append(rec)
    tp, fp, fn = (sum(r_[k] for r_ in rows) for k in ("tp", "fp", "fn"))
    p, rc = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
    lat = sorted(r_["latency_s"] for r_ in rows)
    summary = {"model": Path(a.onnx).name, "n_images": len(rows), "precision": round(p, 4), "recall": round(rc, 4),
               "f1": round(2 * p * rc / max(p + rc, 1e-9), 4), "tp": tp, "fp": fp, "fn": fn, "conf": a.conf, "nms_iou": a.nms,
               "latency_median_s": lat[len(lat) // 2], "latency_mean_s": round(sum(lat) / len(lat), 4),
               "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1), "threads": a.threads}
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
