#!/usr/bin/env python3
"""
Entry point harness evaluasi. Jalan di 2 mode:

  --dry-run   : model = MockModelAdapter, dataset = synthetic. TIDAK butuh GPU,
                TIDAK download apapun, TIDAK butuh Kaggle. Untuk menguji harness
                (checkpoint/resume, metrics) di laptop lokal SEBELUM kirim ke
                Kaggle -- lihat MEMORY.md: "wajib diuji dulu secara lokal/simulasi
                sebelum pakai resource asli", prinsip yang sama dipakai di sini
                untuk kode, bukan cuma untuk keputusan beli hardware.

  (default)   : model & dataset asli (Rex-Omni + COCO). HANYA jalan di kernel
                Kaggle (butuh GPU/TPU/CPU kuat + dataset ter-attach). BELUM
                dipush ke Kaggle -- lihat scripts/kaggle/eval-calibration/README.md.

Contoh pakai (lokal, sekarang):
    python scripts/eval/run_eval.py --dry-run --n-samples 20

Contoh pakai (nanti, di kernel Kaggle):
    python scripts/eval/run_eval.py --model rex-omni --task detection \\
        --dataset coco --n-samples 500 --output results/rex-omni_coco_detection.jsonl
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from checkpoint import ResumableCheckpoint  # noqa: E402
from metrics import ParseFailure, aggregate_f1, match_predictions, normalize_box  # noqa: E402


MODEL_REGISTRY = {
    "rex-omni": ("models.rex_omni", "RexOmniAdapter"),
    "qwen2.5-vl": ("models.qwen25vl", "Qwen25VLAdapter"),
    "locateanything": ("models.locate_anything", "LocateAnythingAdapter"),
    "internvl2": ("models.internvl2", "InternVL2Adapter"),
    "yolo-world": ("models.yolo_world", "YOLOWorldAdapter"),
}
"""5 model final (metopen-design.md §2.1). Rex-Omni sudah divalidasi live 3x di
Kaggle (lihat HANDOFF.md); 4 lainnya BELUM PERNAH DITES LIVE -- ditulis dari
riset dokumentasi resmi, lihat docstring masing-masing file untuk detail &
keterbatasan yang diketahui."""


def build_model(name: str, dry_run: bool):
    if dry_run:
        from models.mock import MockModelAdapter

        return MockModelAdapter()
    if name not in MODEL_REGISTRY:
        raise ValueError(
            f"Model '{name}' tidak dikenal. Pilihan: {list(MODEL_REGISTRY)} "
            f"(lihat metopen-design.md §2.1)."
        )
    module_name, class_name = MODEL_REGISTRY[name]
    import importlib

    module = importlib.import_module(module_name)
    return getattr(module, class_name)()


def build_dataset(name: str, dry_run: bool, n_samples: int, seed: int):
    if dry_run:
        from datasets.synthetic import load_samples

        return load_samples(n_samples=n_samples)
    if name == "coco":
        from datasets.coco_detection import load_samples

        return load_samples(n_samples=n_samples, seed=seed)
    raise ValueError(
        f"Dataset '{name}' belum diimplementasikan. Dataset lain (LVIS, RefCOCOg, "
        f"VisDrone, Dense200, dst) menyusul bertahap -- lihat metopen-design.md §2.2."
    )


def run(args: argparse.Namespace, on_batch=None) -> dict:
    """`on_batch`: dipanggil tiap `args.checkpoint_every` sample selesai. Default-nya
    cuma log ke stdout (cukup untuk lokal/dry-run). Kernel Kaggle
    (scripts/kaggle/eval-calibration/run_calibration.py) mengoper callback lain di
    sini yang beneran upload ke Kaggle Dataset privat (metopen-design.md §8.2) --
    lewat parameter, BUKAN edit file ini, supaya satu run_eval.py yang sama dipakai
    baik lokal maupun di Kaggle (tidak ada duplikasi/fork logic)."""
    model = build_model(args.model, args.dry_run)
    dataset = build_dataset(args.dataset, args.dry_run, args.n_samples, args.seed)

    if on_batch is None:
        def on_batch(n_done: int) -> None:
            print(f"[checkpoint] {n_done} sample selesai (batch checkpoint hook terpanggil)")

    checkpoint = ResumableCheckpoint(args.output, on_batch=on_batch, batch_size=args.checkpoint_every)
    n_skipped_resume = 0
    n_processed = 0

    print(f"[run_eval] model={model.name} dry_run={args.dry_run} output={args.output}")
    print(f"[run_eval] {len(checkpoint.done_ids)} sample sudah selesai sebelumnya (resume)")

    t_load0 = time.time()
    model.load()
    print(f"[run_eval] Model dimuat dalam {time.time() - t_load0:.1f}s")

    for sample in dataset:
        if checkpoint.is_done(sample.sample_id):
            n_skipped_resume += 1
            continue

        image = sample.load_image()
        w, h = image.size

        t0 = time.time()
        raw = model.predict_detection(image, sample.categories)
        latency_s = time.time() - t0

        match_totals = {"true_positive": 0, "false_positive": 0, "false_negative": 0}
        per_category = {}
        for cat in sample.categories:
            gt_boxes_raw = sample.ground_truth.get(cat, [])
            pred_boxes_raw = raw["boxes"].get(cat, [])

            gt_boxes = [normalize_box(b, w, h, "xyxy_abs") for b in gt_boxes_raw]

            pred_boxes = []
            n_parse_failures = 0
            for b in pred_boxes_raw:
                try:
                    pred_boxes.append(normalize_box(b, w, h, "xyxy_abs"))
                except ParseFailure:
                    n_parse_failures += 1

            m = match_predictions(pred_boxes, gt_boxes, n_parse_failures=n_parse_failures)
            per_category[cat] = {
                "true_positive": m.true_positive,
                "false_positive": m.false_positive,
                "false_negative": m.false_negative,
                "parse_failures": m.parse_failures,
            }
            for k in match_totals:
                match_totals[k] += per_category[cat][k]

        checkpoint.append(
            {
                "sample_id": sample.sample_id,
                "model": model.name,
                "accelerator": getattr(model, "accelerator", "n/a"),
                "latency_s": round(latency_s, 4),
                "image_size": [w, h],
                "match": match_totals,
                "match_per_category": per_category,
            }
        )
        n_processed += 1

    model.unload()

    all_records = checkpoint.read_all()
    summary = aggregate_f1(all_records)
    summary["n_processed_this_run"] = n_processed
    summary["n_skipped_resume"] = n_skipped_resume
    summary["n_total_in_checkpoint"] = len(all_records)

    print("\n=== RINGKASAN ===")
    for k, v in summary.items():
        print(f"  {k} = {v}")

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="Pakai mock model + data sintetis (tes lokal, tanpa GPU)")
    parser.add_argument(
        "--model", default="rex-omni", choices=list(MODEL_REGISTRY),
        help="Nama model (diabaikan kalau --dry-run). rex-omni sudah divalidasi "
             "live di Kaggle; 4 lainnya belum pernah dites live -- lihat "
             "docstring models/<nama>.py masing-masing.",
    )
    parser.add_argument("--task", default="detection", choices=["detection"], help="Task evaluasi (baru 'detection' yang diimplementasikan)")
    parser.add_argument("--dataset", default="coco", help="Nama dataset (diabaikan kalau --dry-run)")
    parser.add_argument("--n-samples", type=int, default=20, help="Jumlah sampel")
    parser.add_argument("--seed", type=int, default=42, help="Seed sampling (harus tetap sama lintas run, lihat metopen-design.md §6)")
    parser.add_argument("--output", default="scripts/eval/results/run.jsonl", help="Path output JSONL (resumable)")
    parser.add_argument("--checkpoint-every", type=int, default=25, help="Trigger hook checkpoint tiap N sample (metopen-design.md §8.2)")
    args = parser.parse_args()

    if args.dry_run and args.output == parser.get_default("output"):
        args.output = "scripts/eval/results/dry_run.jsonl"

    run(args)


if __name__ == "__main__":
    main()
