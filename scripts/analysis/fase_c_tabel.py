#!/usr/bin/env python3
"""
Tabel C1-C3 Fase C (`q4_k_m_tuned`) dari JSONL per sampel -- protokol: docs/riset/desain-penelitian.md §12.3.1 (adendum 2026-10-24).

Masukan: dua folder hasil; `load()` menerima `fase_b_{level}_coco_{task}.jsonl`
(format runner Fase B) atau `fase_c_{level}_tuned_{task}.jsonl` (runner Fase C):
  --b-dir  : hasil Fase B (FP16 = `fp16`, untuned = `q4_km`)
  --c-dir  : hasil evaluasi GGUF tuned (level yang sama `q4_km`, GGUF berbeda)
Perhitungan:
  C1  R/P/F1 makro per kategori (metrics.aggregate_f1, definisi IDENTIK Fase A/B) utk FP16, Q4_K_M untuned, Q4_K_M tuned + selisih.
  C2  Wilcoxon signed-rank BERPASANGAN (F1 per sampel, dipasangkan lewat sample_id): tuned vs untuned = keluarga PRIMER (BH-FDR, m=4);
      tuned vs FP16 = keluarga sekunder (BH sendiri). Ukuran efek = rank-biserial bertanda (+ = tuned lebih baik).
  C3  kehilangan kuantisasi, pemulihan oleh tuning (poin; persen HANYA bila FP16-Q4untuned > 0) dan QC (retensi F1 vs FP16, rata-rata 4 tugas).
Pakai:  python scripts/analysis/fase_c_tabel.py --b-dir DIR --c-dir DIR [--level q4_km] [--json out.json] [--markdown out.md]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy import stats

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "eval"))

from metrics import aggregate_f1  # noqa: E402

TASKS = ["detection", "pointing", "visual_prompting", "ocr"]
TASK_DISPLAY = {"detection": "Detection", "pointing": "Pointing", "visual_prompting": "Visual Prompting", "ocr": "OCR"}
ALPHA = 0.05


def load(dirpath: Path, level: str, task: str) -> list[dict]:
    # Fase B memakai fase_b_<level>_coco_<task>; runner Fase C menulis
    # fase_c_<level>_tuned_<task>. Keduanya diterima supaya C-7 tidak perlu rename.
    candidates = [Path(dirpath) / f"fase_b_{level}_coco_{task}.jsonl",
                  Path(dirpath) / f"fase_c_{level}_tuned_{task}.jsonl"]
    f = next((p for p in candidates if p.exists()), None)
    if f is None:
        raise FileNotFoundError(" atau ".join(str(p) for p in candidates))
    rows = [json.loads(x) for x in f.read_text().splitlines() if x.strip()]
    return [r for r in rows if r.get("status") != "load_error" and "match" in r]


def subset(records: list[dict], keep) -> list[dict]:
    """Salin record dgn hanya kategori yang lolos `keep`, lalu hitung ulang totals
    mentah (aggregate_f1 tetap memakai match_per_category utk P/R/F1 makro)."""
    out = []
    for r in records:
        mpc = {k: v for k, v in (r.get("match_per_category") or {}).items() if keep(k)}
        if not mpc:
            continue
        m = {key: sum(v[key] for v in mpc.values())
             for key in ("true_positive", "false_positive", "false_negative")}
        out.append({**r, "match_per_category": mpc, "match": m})
    return out


def f1_per_sample(recs: list[dict]) -> dict[str, float]:
    out = {}
    for r in recs:
        m = r["match"]
        den = 2 * m["true_positive"] + m["false_positive"] + m["false_negative"]
        out[r["sample_id"]] = 2 * m["true_positive"] / den if den else 0.0
    return out


def rank_biserial(x: np.ndarray, y: np.ndarray) -> float:
    d = x - y
    d = d[d != 0]
    if d.size == 0:
        return 0.0
    r = stats.rankdata(np.abs(d))
    return float((r[d > 0].sum() - r[d < 0].sum()) / r.sum())


def paired(a: dict[str, float], b: dict[str, float]) -> dict:
    """a = tuned, b = pembanding; hanya sample_id yang ada di KEDUANYA. Wilcoxon dua sisi (zero_method='wilcox')."""
    ids = sorted(set(a) & set(b))
    x, y = np.array([a[i] for i in ids]), np.array([b[i] for i in ids])
    if len(ids) == 0 or np.all(x == y):
        return {"n": len(ids), "p": 1.0, "r_rb": 0.0, "mean_diff": 0.0}
    res = stats.wilcoxon(x, y, zero_method="wilcox", alternative="two-sided")
    return {"n": len(ids), "p": float(res.pvalue), "r_rb": rank_biserial(x, y), "mean_diff": float((x - y).mean())}


def analyse(b_dir: Path, c_dir: Path, level: str = "q4_km") -> dict:
    out: dict = {"level": level, "tasks": {}}
    for t in TASKS:
        fp, un, tu = load(b_dir, "fp16", t), load(b_dir, level, t), load(c_dir, level, t)
        agg = {k: aggregate_f1(v) for k, v in (("fp16", fp), ("untuned", un), ("tuned", tu))}
        ps = {k: f1_per_sample(v) for k, v in (("fp16", fp), ("untuned", un), ("tuned", tu))}
        lat = {k: float(np.median([r["latency_s"] for r in v if r.get("latency_s") is not None] or [np.nan]))
               for k, v in (("untuned", un), ("tuned", tu))}
        out["tasks"][t] = {
            "n": {k: len(v) for k, v in (("fp16", fp), ("untuned", un), ("tuned", tu))},
            "prf": {k: [agg[k]["recall"], agg[k]["precision"], agg[k]["f1_at_iou0.5"]] for k in agg},
            "cmp_primary": paired(ps["tuned"], ps["untuned"]),
            "cmp_secondary": paired(ps["tuned"], ps["fp16"]),
            "latency_median_s": lat,
        }
        if t == "detection":
            pv = {}
            for name, recs in (("fp16", fp), ("untuned", un), ("tuned", tu)):
                pv[name] = {
                    "person": aggregate_f1(subset(recs, lambda c: c == "person")),
                    "non_person": aggregate_f1(subset(recs, lambda c: c != "person")),
                }
            out["tasks"][t]["person_vs_other"] = pv
    for key in ("cmp_primary", "cmp_secondary"):         # BH-FDR per keluarga (m = 4 tugas)
        padj = stats.false_discovery_control([out["tasks"][t][key]["p"] for t in TASKS], method="bh")
        for t, pa in zip(TASKS, padj):
            out["tasks"][t][key]["p_adj"] = float(pa)
            out["tasks"][t][key]["sig"] = bool(pa < ALPHA)
    ret = {k: [] for k in ("untuned", "tuned")}
    for t in TASKS:
        f = {k: out["tasks"][t]["prf"][k][2] for k in ("fp16", "untuned", "tuned")}
        loss, rec = f["fp16"] - f["untuned"], f["tuned"] - f["untuned"]
        out["tasks"][t]["c3"] = {"loss_quant": loss, "recovery_points": rec,
                                 "recovery_pct": (100 * rec / loss) if loss > 0 else None}
        for k in ret:
            ret[k].append(f[k] / f["fp16"] if f["fp16"] > 0 else float("nan"))
    out["qc_retention_pct"] = {k: float(100 * np.nanmean(v)) for k, v in ret.items()}
    return out


def f4(x: float) -> str:
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.4f}".replace(".", ",")


def render(res: dict) -> str:
    L = ["**Tabel C1 — Akurasi per Kondisi** (R / P / F1@IoU0,5)\n",
         "| Kondisi | " + " | ".join(f"{TASK_DISPLAY[t]} R | P | F1" for t in TASKS) + " |", "|---|" + "---|" * 12]
    for k, name in (("fp16", "FP16 – Untuned (Fase B)"), ("untuned", "Q4_K_M – Untuned (Fase B)"), ("tuned", "Q4_K_M – Tuned (QLoRA)")):
        L.append(f"| {name} | " + " | ".join(" | ".join(f4(v) for v in res["tasks"][t]["prf"][k]) for t in TASKS) + " |")
    L.append("| Δ F1 (Tuned − Untuned, poin) | " + " | ".join(
        f"— | — | {100 * (res['tasks'][t]['prf']['tuned'][2] - res['tasks'][t]['prf']['untuned'][2]):+.2f}".replace(".", ",") for t in TASKS) + " |")
    pv = res["tasks"]["detection"].get("person_vs_other")
    if pv:
        L += ["\n**Tabel C1b — Detection: person vs non-person** (F1@IoU0,5)\n",
              "| Kondisi | Person F1 | Non-person F1 |", "|---|---|---|"]
        for k, name in (("fp16", "FP16 – Untuned"), ("untuned", "Q4_K_M – Untuned"), ("tuned", "Q4_K_M – Tuned")):
            L.append(f"| {name} | {f4(pv[k]['person']['f1_at_iou0.5'])} | {f4(pv[k]['non_person']['f1_at_iou0.5'])} |")
    L += ["\n**Tabel C2 — Uji Hipotesis** (Wilcoxon berpasangan + BH-FDR per keluarga)\n",
          "| Perbandingan | Tugas | n | p | p-adj | rank-biserial | Signifikan? |", "|---|---|---|---|---|---|---|"]
    for key, name in (("cmp_primary", "Tuned vs Untuned (primer)"), ("cmp_secondary", "Tuned vs FP16 (sekunder)")):
        for t in TASKS:
            c = res["tasks"][t][key]
            L.append(f"| {name} | {TASK_DISPLAY[t]} | {c['n']} | {f4(c['p'])} | {f4(c['p_adj'])} | {c['r_rb']:+.3f} | {'Ya' if c['sig'] else 'Tidak'} |".replace(".", ","))
    L += ["\n**Tabel C3 — Pemulihan Akurasi dan QC**\n",
          "| Tugas | F1 FP16 | F1 Q4 Untuned | F1 Q4 Tuned | Kehilangan kuantisasi (poin) | Pemulihan (poin) | Pemulihan (%) |", "|---|---|---|---|---|---|---|"]
    for t in TASKS:
        r, c = res["tasks"][t]["prf"], res["tasks"][t]["c3"]
        pct = "—" if c["recovery_pct"] is None else f"{c['recovery_pct']:.1f}".replace(".", ",")
        L.append(f"| {TASK_DISPLAY[t]} | {f4(r['fp16'][2])} | {f4(r['untuned'][2])} | {f4(r['tuned'][2])} | "
                 f"{100 * c['loss_quant']:+.2f} | {100 * c['recovery_points']:+.2f} | {pct} |".replace(".", ","))
    q = res["qc_retention_pct"]
    L.append(f"| **QC (retensi F1 vs FP16, %)** | 100,00 | {q['untuned']:.2f} | {q['tuned']:.2f} | | | |".replace(".", ","))
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--b-dir", required=True)
    ap.add_argument("--c-dir", required=True)
    ap.add_argument("--level", default="q4_km")
    ap.add_argument("--json")
    ap.add_argument("--markdown")
    a = ap.parse_args()
    res = analyse(Path(a.b_dir), Path(a.c_dir), a.level)
    md = render(res)
    print(md)
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1))
    if a.markdown:
        Path(a.markdown).write_text(md + "\n")


if __name__ == "__main__":
    main()
