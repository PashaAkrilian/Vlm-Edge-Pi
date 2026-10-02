#!/usr/bin/env python3
"""Uji ekuivalensi merge LoRA -> bobot bf16 (K5, 2026-10-02).

Pertanyaan: model yang adapternya DIGABUNG ke bobot (cepat, tak ada perlambatan LoRA 1,5-2,4x) berperilaku sama dengan
adapter TANPA merge (setia pada yang dilatih)? Merge ke bf16 membulatkan delta LoRA yang kecil, jadi tak boleh diasumsikan.

Cara: adaptor evaluasi dijalankan dua kali pada gambar YANG SAMA (dari manifes LATIH -- bukan sampel eval): tanpa merge
vs dengan merge (env VLM_EDGE_MERGE_ADAPTER=1). Kriteria PRA-REGISTRASI (ditulis sebelum melihat hasil), keduanya harus lolos:
  (1) F1 kesepakatan (prediksi merge, dgn prediksi tanpa-merge sbg acuan; IoU 0,5; mikro) >= 0,98
  (2) |F1 thd GT (merge) - F1 thd GT (tanpa merge)| <= 0,01 (mikro, gambar yang sama)
Dilaporkan juga: fraksi teks keluaran identik, median latensi kedua varian (kecepatan yang dihemat).

Pakai: python scripts/tuning/merge_equivalence_check.py --model rex|qwen --adapter DIR --manifest DIR --out hasil.json
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts/eval"))

from metrics import match_predictions, normalize_box  # noqa: E402

AGREE_MIN = 0.98
GT_DELTA_MAX = 0.01


def _norm(boxes: list, w: int, h: int) -> list:
    out = []
    for b in boxes:
        try:
            out.append(normalize_box(tuple(b), w, h, "xyxy_abs"))
        except Exception:                      # kotak degenerate: dilewati (sama perlakuannya di kedua varian)
            pass
    return out


def _micro(tp: int, fp: int, fn: int) -> float:
    return 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else 0.0


def compare(a: dict, b: dict) -> dict:
    """a = tanpa merge, b = dengan merge (keluaran infer_check_adapter --dump-boxes)."""
    ia, ib = {x["id"]: x for x in a["items"]}, {x["id"]: x for x in b["items"]}
    ids = sorted(set(ia) & set(ib))
    agree = [0, 0, 0]
    gt_a = [0, 0, 0]
    gt_b = [0, 0, 0]
    same_text = 0
    per_domain: dict[str, list[float]] = {}
    for i in ids:
        x, y = ia[i], ib[i]
        w, h = x["size"]
        same_text += x["raw_output"] == y["raw_output"]
        cats = set(x["gt"]) | set(x["boxes"]) | set(y["boxes"])
        for c in cats:
            pa, pb = _norm(x["boxes"].get(c, []), w, h), _norm(y["boxes"].get(c, []), w, h)
            g = _norm(x["gt"].get(c, []), w, h)
            m = match_predictions(pb, pa)                       # merge vs acuan tanpa-merge
            agree[0] += m.true_positive; agree[1] += m.false_positive; agree[2] += m.false_negative
            ma, mb = match_predictions(pa, g), match_predictions(pb, g)
            for acc, mm in ((gt_a, ma), (gt_b, mb)):
                acc[0] += mm.true_positive; acc[1] += mm.false_positive; acc[2] += mm.false_negative
        per_domain.setdefault(x["domain"], []).append(1.0 if x["raw_output"] == y["raw_output"] else 0.0)
    f_agree, f_a, f_b = _micro(*agree), _micro(*gt_a), _micro(*gt_b)
    lat_a = [ia[i]["latency_s"] for i in ids]
    lat_b = [ib[i]["latency_s"] for i in ids]
    rep = {"n_images": len(ids), "f1_agreement": round(f_agree, 4), "f1_gt_unmerged": round(f_a, 4),
           "f1_gt_merged": round(f_b, 4), "delta_f1_gt": round(f_b - f_a, 4),
           "identical_text_fraction": round(same_text / max(1, len(ids)), 3),
           "identical_text_by_domain": {d: round(sum(v) / len(v), 2) for d, v in per_domain.items()},
           "latency_median_unmerged_s": round(statistics.median(lat_a), 2) if lat_a else None,
           "latency_median_merged_s": round(statistics.median(lat_b), 2) if lat_b else None}
    if lat_a and lat_b and statistics.median(lat_b) > 0:
        rep["speedup"] = round(statistics.median(lat_a) / statistics.median(lat_b), 2)
    rep["criteria"] = {"agreement_ge_0.98": f_agree >= AGREE_MIN, "abs_delta_gt_le_0.01": abs(f_b - f_a) <= GT_DELTA_MAX}
    rep["pass"] = all(rep["criteria"].values()) and len(ids) > 0
    return rep


def run_variant(model: str, adapter: str, manifest: str, out: Path, merge: bool, per_domain: int, override: str) -> dict:
    env = dict(os.environ, VLM_EDGE_MERGE_ADAPTER="1" if merge else "0")
    cmd = [sys.executable, str(REPO / "scripts/tuning/infer_check_adapter.py"), "--model", model, "--adapter", adapter,
           "--manifest", manifest, "--out", str(out), "--per-domain", str(per_domain),
           "--per-domain-override", override, "--dump-boxes", "--min-domains", "1"]
    print(f"[merge-check] varian {'DIGABUNG' if merge else 'TANPA merge'}: {' '.join(cmd[2:6])}", flush=True)
    subprocess.run(cmd, env=env, check=False)
    return json.loads(Path(out).read_text())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", choices=["rex", "qwen"], required=True)
    ap.add_argument("--adapter", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--per-domain", type=int, default=5)
    ap.add_argument("--per-domain-override", default="visdrone=1",
                    help="VisDrone sedikit saja (Qwen ±215 s/gambar) -- ekuivalensi numerik tak butuh banyak gambar berat")
    a = ap.parse_args()
    out = Path(a.out)
    ra = run_variant(a.model, a.adapter, a.manifest, out.with_suffix(".unmerged.json"), False, a.per_domain, a.per_domain_override)
    rb = run_variant(a.model, a.adapter, a.manifest, out.with_suffix(".merged.json"), True, a.per_domain, a.per_domain_override)
    rep = {"model": a.model, "adapter": a.adapter, **compare(ra, rb)}
    out.write_text(json.dumps(rep, indent=1, ensure_ascii=False))
    print("[merge-check]", json.dumps({k: v for k, v in rep.items() if k not in ("adapter",)}, ensure_ascii=False))
    print(f"[merge-check] {a.model}: {'EKUIVALEN -> boleh memakai merge utk evaluasi (hemat waktu)' if rep['pass'] else 'TIDAK ekuivalen -> tetap TANPA merge'}")
    sys.exit(0 if rep["pass"] else 1)


if __name__ == "__main__":
    main()
