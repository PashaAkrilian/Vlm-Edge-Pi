#!/usr/bin/env python3
"""Fine-tuning YOLO-World-S (ultralytics) pada data tuning seimbang (K5, 2026-10-01).

Data = MANIFES YANG SAMA dgn tuning VLM (scripts/tuning/build_tune_dataset.py: campuran 5 domain, bebas
kebocoran thd 300 sampel eval Fase A). Yang berbeda hanya resep latih: YOLO-World = detektor konvolusi
kecil, bukan VLM -> tak memakai LoRA; seluruh jaringan dilatih (ultralytics, encoder teks CLIP beku) dgn
resep standarnya selama --epochs. "Anggaran seimbang" di sini = data identik + latih sampai konvergen, bukan
jumlah gambar-dilihat yang sama (1 epoch tak cukup utk detektor).

Kosakata = gabungan semua nama kategori manifes (COCO+VisDrone+Brain+Carparts+HAM, nama persis spt prompt
evaluasi). Validasi internal ultralytics (utk best.pt) diambil dari KUMPULAN LATIH (tiap k-ke gambar per domain),
TIDAK PERNAH dari 300 sampel evaluasi.

Evaluasi: bobot hasil (best.pt) dipasang lewat YOLOWorldAdapter(adapter_path=...) -- ambang & set_classes per
gambar IDENTIK Fase A (conf 0,05).

Pakai:  python scripts/tuning/yolo_world_finetune.py --manifest ~/.cache/vlm-edge/tune-data --out /kaggle/working/yolo
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path


def load_manifest(root: Path) -> list[dict]:
    rows = [json.loads(x) for x in (root / "manifest.jsonl").read_text().splitlines() if x.strip()]
    for r in rows:
        r["abs"] = root / r["file"]
    return sorted(rows, key=lambda r: r["id"])


def link_or_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        return
    try:
        os.link(src, dst)
    except OSError:                       # lintas filesystem (mis. /kaggle/input -> /kaggle/working)
        shutil.copy2(src, dst)


def build_yolo_dataset(rows: list[dict], out: Path, val_every: int) -> tuple[Path, list[str], dict]:
    names = sorted({c for r in rows for c in r["anns"]})
    cid = {n: i for i, n in enumerate(names)}
    per_dom: dict[str, int] = {}
    n_val = 0
    for r in rows:
        k = per_dom.get(r["domain"], 0)
        per_dom[r["domain"]] = k + 1
        split = "val" if k % val_every == val_every - 1 else "train"
        n_val += split == "val"
        stem = f"{r['id']:05d}"
        link_or_copy(r["abs"], out / "images" / split / f"{stem}.jpg")
        lines = []
        for cat, boxes in r["anns"].items():
            for x0, y0, x1, y1 in boxes:
                x0, x1 = max(0.0, min(r["w"], x0)), max(0.0, min(r["w"], x1))
                y0, y1 = max(0.0, min(r["h"], y0)), max(0.0, min(r["h"], y1))
                if x1 - x0 < 1 or y1 - y0 < 1:
                    continue
                lines.append(f"{cid[cat]} {(x0 + x1) / 2 / r['w']:.6f} {(y0 + y1) / 2 / r['h']:.6f} "
                             f"{(x1 - x0) / r['w']:.6f} {(y1 - y0) / r['h']:.6f}")
        lab = out / "labels" / split / f"{stem}.txt"
        lab.parent.mkdir(parents=True, exist_ok=True)
        lab.write_text("\n".join(lines) + "\n")
    yaml = out / "data.yaml"
    yaml.write_text(f"path: {out}\ntrain: images/train\nval: images/val\nnames:\n" +
                    "".join(f"  {i}: {json.dumps(n)}\n" for i, n in enumerate(names)))
    return yaml, names, {"n_train": len(rows) - n_val, "n_val": n_val, "n_names": len(names)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", default="/kaggle/working/yolo")
    ap.add_argument("--base", default="yolov8s-worldv2.pt", help="checkpoint dasar = yang dipakai Fase A")
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--imgsz", type=int, default=640, help="sama dgn default prediksi Fase A")
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--val-every", type=int, default=20, help="tiap k-ke gambar per domain jadi validasi internal")
    ap.add_argument("--n-samples", type=int, default=0, help="uji asap: ambil rata N gambar dari manifes")
    ap.add_argument("--device", default="0")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    out = Path(args.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    rows = load_manifest(Path(args.manifest).expanduser())
    if args.n_samples:
        rows = rows[::max(1, len(rows) // args.n_samples)][:args.n_samples]
    data_yaml, names, info = build_yolo_dataset(rows, out / "data", args.val_every)
    print(f"[yolo-tune] {len(rows)} gambar -> train {info['n_train']} / val-internal {info['n_val']}; "
          f"{info['n_names']} nama kategori", flush=True)

    from ultralytics import YOLOWorld
    model = YOLOWorld(args.base)
    model.train(data=str(data_yaml), epochs=args.epochs, imgsz=args.imgsz, batch=args.batch, device=args.device,
                workers=args.workers, seed=args.seed, deterministic=True, project=str(out / "runs"), name="tune",
                exist_ok=True, plots=False, verbose=True)
    best = out / "runs" / "tune" / "weights" / "best.pt"
    last = out / "runs" / "tune" / "weights" / "last.pt"
    final = best if best.exists() else last
    if not final.exists():
        sys.exit(f"[yolo-tune] ❌ tak ada bobot hasil di {final.parent}")
    shutil.copy2(final, out / "yolo_world_tuned.pt")
    res = out / "runs" / "tune" / "results.csv"
    meta = {"base": args.base, "epochs": args.epochs, "imgsz": args.imgsz, "batch": args.batch, "seed": args.seed,
            "manifest": args.manifest, "n_images": len(rows), **info, "names": names,
            "weights": str(out / "yolo_world_tuned.pt"),
            "results_tail": res.read_text().splitlines()[-2:] if res.exists() else None}
    (out / "training_metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    print(f"[yolo-tune] ✅ selesai -> {out / 'yolo_world_tuned.pt'}")


if __name__ == "__main__":
    main()
