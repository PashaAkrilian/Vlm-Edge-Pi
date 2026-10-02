#!/usr/bin/env python3
"""Pemeriksa adapter hasil tuning lewat ADAPTOR EVALUASI SUNGGUHAN (K5, 2026-10-01).

Memuat model dgn adapter_path (jalur yang sama dgn evaluasi tuned: scripts/eval/models/*), memprediksi 1+ gambar
per domain dari manifes, lalu melaporkan jumlah kotak & F1@IoU0,5 mikro (IN-SAMPLE: gambar latih -- hanya penanda
bahwa model tidak rusak & keluarannya terbaca parser evaluasi, BUKAN hasil penelitian).

Lulus bila: tak ada galat, dan >= 3 domain (atau semua bila < 3) menghasilkan >= 1 kotak terbaca.

Pakai: python scripts/tuning/infer_check_adapter.py --model rex|qwen|yolo --adapter DIR_ATAU_PT --manifest DIR --out hasil.json
"""
import argparse
import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts/eval"))

from PIL import Image  # noqa: E402

from metrics import match_predictions, normalize_box  # noqa: E402

ADAPTERS = {"rex": ("models.rex_omni", "RexOmniAdapter"),
            "qwen": ("models.qwen25vl", "Qwen25VLAdapter"),
            "yolo": ("models.yolo_world", "YOLOWorldAdapter")}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=list(ADAPTERS), required=True)
    ap.add_argument("--adapter", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--per-domain", type=int, default=2)
    ap.add_argument("--per-domain-override", default="",
                    help="mis. visdrone=1,coco=3 -- jumlah gambar per domain yang menggantikan --per-domain")
    ap.add_argument("--dump-boxes", action="store_true",
                    help="simpan kotak prediksi & teks keluaran penuh per gambar (utk uji ekuivalensi merge)")
    ap.add_argument("--min-domains", type=int, default=3,
                    help="lulus bila >= N domain menghasilkan kotak (uji asap YOLO 2 epoch: 1)")
    args = ap.parse_args()

    import importlib
    mod, cls = ADAPTERS[args.model]
    ad = getattr(importlib.import_module(mod), cls)(adapter_path=args.adapter)
    t0 = time.time()
    ad.load()
    load_s = round(time.time() - t0, 1)

    root = Path(args.manifest)
    rows = [json.loads(x) for x in (root / "manifest.jsonl").read_text().splitlines() if x.strip()]
    over = {k: int(v) for k, v in (kv.split("=") for kv in args.per_domain_override.split(",") if kv)}
    picked: dict[str, list[dict]] = {}
    for r in rows:
        if len(picked.setdefault(r["domain"], [])) < over.get(r["domain"], args.per_domain):
            picked[r["domain"]].append(r)

    res, tp = [], [0, 0, 0]
    for dom, rs in picked.items():
        for r in rs:
            img = Image.open(root / r["file"]).convert("RGB")
            w, h = img.size
            t1 = time.time()
            out = ad.predict_detection(img, sorted(r["anns"]))
            dt = round(time.time() - t1, 2)
            n_pred = sum(len(v) for v in out["boxes"].values())
            for cat, gts in r["anns"].items():
                preds = []
                for b in out["boxes"].get(cat, []):
                    try:
                        preds.append(normalize_box(tuple(b), w, h, "xyxy_abs"))
                    except Exception:
                        pass
                m = match_predictions(preds, [normalize_box(tuple(g), w, h, "xyxy_abs") for g in gts])
                tp[0] += m.true_positive
                tp[1] += m.false_positive
                tp[2] += m.false_negative
            item = {"domain": dom, "id": r["id"], "n_gt": sum(len(v) for v in r["anns"].values()),
                    "n_pred": n_pred, "latency_s": dt,
                    "raw_output": str(out.get("raw_output", "")) if args.dump_boxes else str(out.get("raw_output", ""))[:300]}
            if args.dump_boxes:
                item["size"] = [w, h]
                item["boxes"] = {c: [list(map(float, b)) for b in bs] for c, bs in out["boxes"].items()}
                item["gt"] = r["anns"]
            res.append(item)
            print(f"  {dom:12s} id={r['id']:5d} gt={res[-1]['n_gt']:3d} pred={n_pred:3d} {dt}s", flush=True)
    doms_with_boxes = {x["domain"] for x in res if x["n_pred"] > 0}
    need = min(args.min_domains, len(picked))
    f1 = 2 * tp[0] / (2 * tp[0] + tp[1] + tp[2]) if (2 * tp[0] + tp[1] + tp[2]) else 0.0
    rep = {"model": args.model, "adapter": args.adapter, "load_s": load_s, "n_images": len(res),
           "f1_micro_insample": round(f1, 4), "domains_with_boxes": sorted(doms_with_boxes),
           "pass": len(doms_with_boxes) >= need, "items": res}
    Path(args.out).write_text(json.dumps(rep, indent=1, ensure_ascii=False))
    print(f"[infer-check] {args.model}: {len(doms_with_boxes)}/{len(picked)} domain berkotak | "
          f"F1 in-sample {f1:.3f} | {'LULUS' if rep['pass'] else 'GAGAL'}")
    sys.exit(0 if rep["pass"] else 1)


if __name__ == "__main__":
    main()
