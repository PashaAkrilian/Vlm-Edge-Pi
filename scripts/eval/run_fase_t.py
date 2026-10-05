#!/usr/bin/env python3
"""Orkestrator evaluasi MODEL HASIL TUNING -- tuning seimbang (keputusan K5, 2026-10-01).

Mengevaluasi tiap model yang sudah dituning (adapter LoRA / bobot YOLO) pada Detection di 5 domain,
dgn 300 sampel evaluasi YANG SAMA dgn Fase A (seed 42, offset 0) -> perbandingan before/after BERPASANGAN.
VisDrone dibatasi 100 sampel pertama (irisan awal dari 300 yang sama; ±16 jam Qwen terlalu mahal).

Skenario T1..T15 = {yolo-world, rex-omni, qwen2.5-vl} x {coco, brain_tumor, ham10000, carparts, visdrone}
(urutan tercepat dulu). T16 = pasangan ZERO-SHOT Qwen2.5-VL x VisDrone (100 gbr pertama, tanpa adapter): A40 Fase A baru
19/300 dan tak dilanjutkan; T16 dijalankan dgn konfigurasi identik supaya sel itu berpasangan (variant="zero"). Konfigurasi evaluasi IDENTIK Fase A (adaptor, prompt, batas token, ambang 0,05);
satu-satunya beda = bobot (adapter terpasang tanpa merge). Pemenang Fase A TIDAK berubah (aturan
pra-registrasi); hasil ini = analisis kedua "adaptabilitas".

Dipisah dari run_fase_a.py (yang sudah teruji berlapis) supaya kode Fase A tidak disentuh. Pola sama:
registry JSONL append-only, hasil per-skenario JSONL, sync ke Kaggle Dataset tiap skenario, lanjut lintas sesi.
Skenario hanya ditandai 'done' bila jumlah sampelnya PENUH (jangan ulangi kesalahan "done tapi 112/300").

Pakai:
  python scripts/eval/run_fase_t.py --output-dir /kaggle/working/fase_t --kaggle-dataset USER/vlm-edge-pi-fase-t \\
      --adapter rex-omni=/kaggle/input/.../rex --adapter qwen2.5-vl=/kaggle/input/.../qwen \\
      --adapter yolo-world=/kaggle/input/.../yolo.pt --models rex-omni --time-budget-hours 11
"""
from __future__ import annotations

import argparse
import itertools
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from run_fase_a import restore_dir_from_kaggle, sync_dir_to_kaggle  # noqa: E402
from scenario_registry import ScenarioRegistry  # noqa: E402

N_SAMPLES = 300
N_VISDRONE = 100
SEED = 42
OFFSET = 0
T_MODELS = ["yolo-world", "rex-omni", "qwen2.5-vl"]                       # tercepat dulu
T_DOMAINS = ["coco", "brain_tumor", "ham10000", "carparts", "visdrone"]


def generate_scenario_matrix_t(adapters: dict[str, str], include_zero: bool = False) -> list[dict]:
    """T1..T15. `adapters` = {model: jalur adapter/bobot}; model tanpa adapter tetap diberi ID (urutan stabil)
    tapi tak bisa dijalankan sampai adapternya ada."""
    rows = []
    for i, (m, d) in enumerate(itertools.product(T_MODELS, T_DOMAINS), start=1):
        rows.append({"scenario_id": f"T{i}", "model": m, "task": "detection", "dataset": d, "variant": "tuned",
                     "n_samples": N_VISDRONE if d == "visdrone" else N_SAMPLES, "adapter": adapters.get(m)})
    assert len(rows) == 15
    # T16 = pasangan zero-shot Qwen x VisDrone (tanpa adapter). TIDAK lagi bawaan sejak 2026-10-05: A40 Fase A kini tuntas
    # 300/300 dan analisis (fase_t_komparasi) memakainya lewat irisan id. Hanya dijalankan bila diminta eksplisit (--only T16).
    if include_zero:
        rows.append({"scenario_id": "T16", "model": "qwen2.5-vl", "task": "detection", "dataset": "visdrone",
                     "variant": "zero", "n_samples": N_VISDRONE, "adapter": None})
    return rows


def scenario_output_path(out: Path, sc: dict) -> Path:
    return out / f"{sc['scenario_id']}_{sc['model']}_{sc['task']}.jsonl"


def run_scenario(sc: dict, out: Path, dry_run: bool, budget_hours: float) -> dict:
    import run_eval

    args = argparse.Namespace(
        dry_run=dry_run, model=sc["model"], task=sc["task"], dataset=sc["dataset"],
        n_samples=sc["n_samples"] if not dry_run else 10, seed=SEED, offset=OFFSET,
        output=str(scenario_output_path(out, sc)), checkpoint_every=10,
        time_budget_hours=max(0.1, budget_hours), kaggle_dataset=None, adapter=sc["adapter"])
    return run_eval.run(args)


def run_fase_t(args: argparse.Namespace) -> dict:
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    if args.kaggle_dataset and not args.dry_run:
        restore_dir_from_kaggle(out, args.kaggle_dataset)
    adapters = dict(kv.split("=", 1) for kv in (args.adapter or []))
    unknown = set(adapters) - set(T_MODELS)
    if unknown:
        raise SystemExit(f"[run_fase_t] --adapter berisi model tak dikenal: {sorted(unknown)} (pilihan {T_MODELS})")
    scenarios = generate_scenario_matrix_t(adapters, include_zero=bool(args.only and "T16" in args.only))
    if args.models:
        scenarios = [s for s in scenarios if s["model"] in set(args.models)]
    if args.only:
        scenarios = [s for s in scenarios if s["scenario_id"] in set(args.only)]
    if getattr(args, "limit", 0):                       # uji asap: batasi sampel (JANGAN pakai utk hasil penelitian)
        for s in scenarios:
            s["n_samples"] = min(s["n_samples"], args.limit)
    reg = ScenarioRegistry(out / "scenario_registry.jsonl")
    t0, n_run, n_skip, n_fail = time.time(), 0, 0, 0
    for sc in scenarios:
        sid = sc["scenario_id"]
        if reg.is_done(sid):
            n_skip += 1
            print(f"[run_fase_t] ⏭️  {sid} ({sc['model']}/{sc['dataset']}) sudah 'done' -- skip")
            continue
        if sc["variant"] == "tuned" and not sc["adapter"] and not args.dry_run:
            print(f"[run_fase_t] ⚠️  {sid} ({sc['model']}) tak punya --adapter -- dilewati")
            n_fail += 1
            continue
        remaining_h = args.time_budget_hours - (time.time() - t0) / 3600
        if remaining_h * 60 < 5 and not args.dry_run:
            print(f"[run_fase_t] 🛑 budget waktu hampir habis -- berhenti sebelum {sid}; lanjutkan di run berikutnya")
            break
        print(f"[run_fase_t] ▶️  {sid} ({sc['model']}/{sc['dataset']}, n={sc['n_samples']}) mulai ({remaining_h:.2f} jam sisa)")
        reg.mark_in_progress(sid, "T", sc, str(scenario_output_path(out, sc)))
        try:
            summary = run_scenario(sc, out, args.dry_run, remaining_h)
        except Exception as e:                                              # kegagalan satu skenario tak menghentikan sisanya
            print(f"[run_fase_t] ❌ {sid} GAGAL ({type(e).__name__}: {e}) -- tidak ditandai done, dicoba ulang run berikutnya")
            n_fail += 1
            continue
        target = 10 if args.dry_run else sc["n_samples"]
        n_done = summary.get("n_samples", 0)
        if n_done >= target:
            reg.mark_done(sid, "T", sc, str(scenario_output_path(out, sc)), summary)
            n_run += 1
            print(f"[run_fase_t] ✅ {sid} selesai: F1@IoU0.5={summary.get('f1_at_iou0.5', float('nan')):.4f} (n={n_done})")
        else:
            print(f"[run_fase_t] ⏸️  {sid} baru {n_done}/{target} sampel (budget habis) -- BELUM done, lanjut di run berikutnya")
            if args.kaggle_dataset and not args.dry_run:
                sync_dir_to_kaggle(out, args.kaggle_dataset)
            break
        if args.kaggle_dataset and not args.dry_run:
            sync_dir_to_kaggle(out, args.kaggle_dataset)
    if args.kaggle_dataset and not args.dry_run:
        sync_dir_to_kaggle(out, args.kaggle_dataset)
    left = [s["scenario_id"] for s in scenarios if not reg.is_done(s["scenario_id"])]
    print(f"[run_fase_t] ringkasan: {n_run} dijalankan, {n_skip} dilewati(sudah done), {n_fail} gagal/tanpa adapter; "
          f"belum done: {left}")
    return {"n_run": n_run, "n_skipped": n_skip, "n_failed": n_fail, "pending": left}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--output-dir", default="scripts/eval/results/fase_t")
    ap.add_argument("--kaggle-dataset", default=None)
    ap.add_argument("--adapter", action="append", metavar="MODEL=JALUR",
                    help="adapter/bobot tuning per model (boleh berulang): rex-omni=..., qwen2.5-vl=..., yolo-world=...")
    ap.add_argument("--models", nargs="+", choices=T_MODELS, help="batasi ke model tertentu")
    ap.add_argument("--only", nargs="+", help="batasi ke scenario_id tertentu (mis. T7 T8)")
    ap.add_argument("--limit", type=int, default=0, help="uji asap: maks sampel per skenario (0 = penuh)")
    ap.add_argument("--time-budget-hours", type=float, default=11.0)
    ap.add_argument("--dry-run", action="store_true", help="model tiruan + data sintetis (uji alur, tanpa GPU)")
    run_fase_t(ap.parse_args())


if __name__ == "__main__":
    main()
