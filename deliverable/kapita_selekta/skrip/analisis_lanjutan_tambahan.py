#!/usr/bin/env python3
"""Angka tambahan naskah yang tidak dihitung analisis_lanjutan.py:
CI bootstrap rasio latensi per gambar, regresi latensi~token per run, median token/swap, retry.

Pakai: python3 analisis_lanjutan_tambahan.py --data <folder *_per_sample.jsonl> [--ref ../data/per_sample_4096.jsonl]
"""
import argparse, json
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
SEED, B = 42, 10_000


def load(f):
    return {r["image_id"]: r for r in map(json.loads, open(f)) if not r.get("error")}


def ratio_ci(a, b):
    """median rasio latensi a/b per gambar + CI 95% bootstrap persentil."""
    ids = sorted(set(a) & set(b))
    r = np.array([a[i]["latency_s"] / b[i]["latency_s"] for i in ids])
    rng = np.random.default_rng(SEED)
    bs = np.median(r[rng.integers(0, len(r), (B, len(r)))], axis=1)
    lo, hi = np.percentile(bs, [2.5, 97.5])
    return {"n": len(ids), "rasio_median": round(float(np.median(r)), 3), "ci95": [round(float(lo), 3), round(float(hi), 3)]}


def fit(rows):
    X = np.column_stack([np.ones(len(rows)), [r["prompt_tokens"] for r in rows], [r["completion_tokens"] for r in rows]]).astype(float)
    y = np.array([r["latency_s"] for r in rows], float)
    c = np.linalg.lstsq(X, y, rcond=None)[0]
    return {"intersep_s": round(float(c[0]), 1), "s_per_token_prompt": round(float(c[1]), 2),
            "s_per_token_keluaran": round(float(c[2]), 2), "R2": round(float(1 - (y - X @ c).var() / y.var()), 3)}


def per_run(d):
    rows = list(d.values())
    med = lambda k: float(np.median([r[k] for r in rows]))
    return {"n": len(rows), "latensi_median_s": round(med("latency_s"), 1), "prompt_tokens_median": med("prompt_tokens"),
            "completion_tokens_median": med("completion_tokens"), "swap_out_gb_median": round(med("swap_out_kb") / 1e6, 2),
            "retry": [r["image_id"] for r in rows if r.get("attempts", 1) > 1], "regresi": fit(rows)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--ref", default=str(HERE.parent / "data" / "per_sample_4096.jsonl"))
    a = ap.parse_args()
    d = Path(a.data)
    runs = {n: load(d / f"{n}_per_sample.jsonl") for n in ("untuned_q4km", "tuned_rerun", "lowres448")}
    main_run = load(a.ref)
    out = {"per_run": {n: per_run(v) for n, v in runs.items()},
           "rasio_latensi": {"tuned_rerun/untuned": ratio_ci(runs["tuned_rerun"], runs["untuned_q4km"]),
                             "lowres448/tuned_rerun": ratio_ci(runs["lowres448"], runs["tuned_rerun"]),
                             "tuned_rerun/run_utama": ratio_ci(runs["tuned_rerun"], main_run)},
           "guard_attempts": {r["image_id"]: r["attempts"] for r in load(d / "guard_per_sample.jsonl").values()}}
    # angka yang dikutip naskah: gagal keras bila data berubah
    assert out["rasio_latensi"]["lowres448/tuned_rerun"]["ci95"][1] < 1 and out["guard_attempts"][427997] == 2
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
