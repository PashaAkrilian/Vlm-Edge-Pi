#!/usr/bin/env python3
"""Fase C -- evaluasi GGUF Q4_K_M tuned (person-only) x 4 tugas (C1-C4).

Keputusan 2026-10-22: hanya `q4_k_m_tuned`; FP16 dan Q4_K_M untuned tidak
dijalankan ulang (dipakai dari Fase B: B1-B4 dan B13-B16). Sampel, seed,
offset, dan runner SAMA dengan Fase B supaya pasangan per-sampel sah.

Perbedaan dari Fase B:
  - 4 skenario C1-C4 didefinisikan lokal (tidak memakai generator 16 skenario
    yang masih ada di HEAD);
  - berkas GGUF = model-q4_km.gguf + mmproj-q8_0.gguf hasil kernel
    `fase-c-convert` (bukan model Fase B);
  - keluaran `fase_c_*.jsonl`, registry phase `C`, resource terpisah.

Contoh:
  python scripts/eval/run_fase_c_matrix.py --dry-run
  python scripts/eval/run_fase_c_matrix.py --gguf-dir /tmp/gguf \
      --kaggle-dataset nxtirfan/vlm-eval-results-fasec --time-budget-hours 10
  python scripts/eval/run_fase_c_matrix.py --only C1,C2
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_fase_b_matrix as b  # noqa: E402
from heartbeat import hb  # noqa: E402
from run_fase_a import restore_dir_from_kaggle, sync_dir_to_kaggle  # noqa: E402
from scenario_registry import ScenarioRegistry  # noqa: E402

PHASE = "C"
LEVEL = "q4_k_m"
MMPROJ_QUANT = "q8_0"


def output_path(output_dir: Path, scenario: dict) -> Path:
    return output_dir / f"fase_c_{b.gguf_level(LEVEL)}_tuned_{scenario['task']}.jsonl"


def append_resource(output_dir: Path, row: dict) -> None:
    path = output_dir / "fase_c_resource.jsonl"
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def run_fase_c(args: argparse.Namespace) -> dict:
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if args.kaggle_dataset and not args.dry_run:
        restore_dir_from_kaggle(output_dir, args.kaggle_dataset)

    hb("fase-c-start", f"dataset={args.kaggle_dataset or '-'} "
                       f"budget={args.time_budget_hours}h n={args.n_samples}/{args.n_ocr}")

    registry = ScenarioRegistry(output_dir / "scenario_registry.jsonl")
    only_ids = set(getattr(args, "only", None) or [])
    force_retry_ids = set(getattr(args, "force_retry", None) or [])

    adapter = Path(args.gguf_dir) / f"model-{b.gguf_level(LEVEL)}.gguf"
    mmproj = Path(args.gguf_dir) / f"mmproj-{MMPROJ_QUANT}.gguf"

    # Didefinisikan lokal, bukan dari generate_scenario_matrix_c(): kernel
    # mem-vendor `git archive HEAD`, yang masih berisi generator 16 skenario.
    # Empat baris ini menjaga C1-C4 tetap Q4_K_M tuned x 4 tugas.
    scenarios = [
        {"scenario_id": f"C{i}", "phase": PHASE, "condition": "q4_k_m_tuned",
         "task": task, "quant_level": LEVEL, "mmproj_quant": MMPROJ_QUANT}
        for i, task in enumerate(("detection", "pointing", "visual_prompting", "ocr"), 1)
    ]

    print(f"[run_fase_c] {len(scenarios)} skenario C1-C4 "
          f"(adapter={adapter.name}, mmproj={mmproj.name})")

    def _is_incomplete(sc: dict) -> bool:
        if not getattr(args, "resume_incomplete", False):
            return False
        row = registry.summary_table_by_id().get(sc["scenario_id"])
        if not row or row.get("status") != "done":
            return False
        return (row.get("summary") or {}).get("n_samples", 0) < b.n_target(sc, args)

    on_batch = None
    if args.kaggle_dataset and not args.dry_run:
        def on_batch(n_done: int) -> None:
            print(f"[run_fase_c] sync seluruh dir ({n_done} sampel) -> {args.kaggle_dataset}")
            sync_dir_to_kaggle(output_dir, args.kaggle_dataset)

    if not args.dry_run and (not adapter.exists() or not mmproj.exists()):
        raise SystemExit(f"[run_fase_c] GGUF tidak ada: {adapter} / {mmproj}")

    budget_s = args.time_budget_hours * 3600
    t_start = time.time()
    n_run = n_skipped = n_failed = 0

    for sc in scenarios:
        sid = sc["scenario_id"]
        if only_ids and sid not in only_ids:
            continue
        if registry.is_done(sid) and sid not in force_retry_ids and not _is_incomplete(sc):
            n_skipped += 1
            print(f"[run_fase_c] skip {sid} (done)")
            continue

        remaining_s = budget_s - (time.time() - t_start)
        if remaining_s < 300 and not args.dry_run:
            print(f"[run_fase_c] stop sebelum {sid}: sisa {remaining_s:.0f}s")
            break

        n_pending = sum(
            1 for s in scenarios
            if (not only_ids or s["scenario_id"] in only_ids)
            and not registry.is_done(s["scenario_id"])
        )
        fair_share_h = (remaining_s / 3600) / max(1, n_pending)
        scenario_budget_h = min(fair_share_h, args.max_scenario_hours)

        out_path = output_path(output_dir, sc)
        if sid in force_retry_ids and out_path.exists():
            out_path.unlink()

        params = b.scenario_params(sc, adapter, mmproj)
        registry.mark_in_progress(sid, PHASE, params, str(out_path))
        print(f"[run_fase_c] mulai {sid} ({sc['task']}) budget={scenario_budget_h:.2f}h")
        hb(f"scenario:{sid}", f"{sc['task']} budget={scenario_budget_h:.2f}h")

        old_mmproj = os.environ.get("REX_GGUF_MMPROJ")
        os.environ["REX_GGUF_MMPROJ"] = str(mmproj)
        ram = b.RamPeak()
        ram.start()
        t0 = time.time()
        try:
            summary = b.run_one_scenario(sc, out_path, adapter, mmproj,
                                         scenario_budget_h, args, on_batch)
            peak = ram.stop()
            registry.mark_done(sid, PHASE, params, str(out_path), summary)
            n_run += 1
            f1 = summary.get("f1_at_iou0.5", float("nan"))
            print(f"[run_fase_c] selesai {sid}: F1={f1:.4f} "
                  f"wall={(time.time() - t0) / 60:.1f} mnt RAM={peak:.2f} GB")
        except Exception as e:  # noqa: BLE001
            ram.stop()
            n_failed += 1
            print(f"[run_fase_c] GAGAL {sid}: {type(e).__name__}: {e}")
            summary = None
        finally:
            if old_mmproj is None:
                os.environ.pop("REX_GGUF_MMPROJ", None)
            else:
                os.environ["REX_GGUF_MMPROJ"] = old_mmproj
            append_resource(output_dir, {
                "scenario_id": sid,
                "level": b.gguf_level(LEVEL),
                "task": sc["task"],
                "control": "q4_k_m_tuned",
                "gguf_size_mb": round(adapter.stat().st_size / 1e6, 1) if adapter.exists() else None,
                "mmproj_size_mb": round(mmproj.stat().st_size / 1e6, 1) if mmproj.exists() else None,
                "ram_peak_gb": round(ram.peak_bytes / 1e9, 3),
                "ram_method": ram.method,
                "wall_s": round(time.time() - t0, 1),
                "n_processed_this_run": (summary or {}).get("n_processed_this_run"),
                "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            })

        if args.kaggle_dataset and not args.dry_run:
            sync_dir_to_kaggle(output_dir, args.kaggle_dataset)

    print(f"[run_fase_c] ringkasan: {n_run} jalan, {n_skipped} skip, {n_failed} gagal")
    for row in registry.summary_table():
        if row["phase"] != PHASE or row["status"] != "done":
            continue
        s = row["summary"] or {}
        print(f"  {row['scenario_id']:3s} {row['params']['task']:17s} "
              f"F1={s.get('f1_at_iou0.5', float('nan')):.4f} n={s.get('n_samples', 0)}")

    return {"n_run": n_run, "n_skipped": n_skipped, "n_failed": n_failed}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--output-dir", default="scripts/eval/results/fase_c")
    parser.add_argument("--gguf-dir", default="/tmp/gguf_output")
    parser.add_argument("--kaggle-dataset", default=None)
    parser.add_argument("--time-budget-hours", type=float, default=10.0)
    parser.add_argument("--max-scenario-hours", type=float, default=3.0)
    parser.add_argument("--checkpoint-every", type=int, default=10)
    parser.add_argument("--n-samples", type=int, default=b.N_BY_TASK["detection"])
    parser.add_argument("--n-ocr", type=int, default=b.N_BY_TASK["ocr"])
    parser.add_argument("--force-retry", default="")
    parser.add_argument("--only", default="")
    parser.add_argument("--resume-incomplete", action="store_true")
    args = parser.parse_args()
    args.force_retry = [s.strip() for s in args.force_retry.split(",") if s.strip()]
    args.only = [s.strip() for s in args.only.split(",") if s.strip()]
    run_fase_c(args)


if __name__ == "__main__":
    main()
