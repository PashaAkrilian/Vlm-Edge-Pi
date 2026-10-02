#!/usr/bin/env python3
"""Tabel hasil TUNING SEIMBANG (K5, 2026-10-01): before/after BERPASANGAN + perbandingan tuned-vs-tuned.

Masukan : --zero  folder hasil Fase A (scenario_registry.jsonl + JSONL, mis. unduhan dataset vlm-edge-pi-fase-a)
          --tuned folder hasil Fase T (run_fase_t.py: T1..T15)
Pasangan: tiap sel (model, domain) membandingkan model bawaan vs model hasil tuning pada sampel YANG SAMA
          (sel zero-shot Qwen x VisDrone berasal dari T16 di folder tuned, bukan A40 yang tak lengkap)
          (irisan id; VisDrone = 100 sampel pertama dari 300 yang sama). Metrik = F1@IoU0,5 makro per kategori,
          definisi identik fase_a_komparasi.Group (diverifikasi terhadap aggregate_f1 saat jalan).
Keluaran: T1 -- F1 bawaan vs tuned, Δ [CI 95% BC bootstrap berpasangan], Wilcoxon (BH-FDR), r rank-biserial
          T2 -- QC domain (0,6·Ā + 0,4/(1+CV), lintas 5 domain) bawaan vs tuned, CI bootstrap
          T3 -- tuned-vs-tuned: ΔF1 Rex-Omni − pembanding per domain + peringkat QC tuned

Catatan interpretasi (WAJIB menyertai hasil): latih & uji dari distribusi yang sama → T1/T2 mengukur ADAPTABILITAS,
bukan keandalan zero-shot (Tabel A3). Pemenang Fase A (aturan pra-registrasi) TIDAK diubah oleh hasil ini.
Brain Tumor: set eval berisi irisan bersebelahan dari pemindaian yang sama → CI per-gambar terlalu sempit; kolom CI
Brain memakai bootstrap per-PEMINDAIAN (kluster) bila nama berkas berpola NNNNN_MMM.

Pakai: python scripts/analysis/fase_t_komparasi.py --zero DIR_A --tuned DIR_T --markdown out.md --json out.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fase_a_komparasi import DISPLAY, Group, ci, load, qc_score, rank_biserial  # noqa: E402

DOMS = ["coco", "brain_tumor", "ham10000", "carparts", "visdrone"]
DOM_NAME = {"coco": "COCO", "brain_tumor": "Brain Tumor", "ham10000": "HAM10000", "carparts": "Carparts",
            "visdrone": "VisDrone"}
MODELS_T = ["yolo-world", "rex-omni", "qwen2.5-vl"]
SEED = 42
SCAN_RE = re.compile(r"^(\d{5})_\d+$")
T = "~T"                                   # akhiran kunci model hasil tuning di dict gabungan


def fmt(x, d=4):
    return "—" if x is None else f"{x:.{d}f}".replace(".", ",")


def bh(p: list[float]) -> list[float]:
    """Koreksi Benjamini-Hochberg."""
    p = np.asarray(p, dtype=float)
    n = len(p)
    order = np.argsort(p)
    adj = np.empty(n)
    run = 1.0
    for rank, i in zip(range(n, 0, -1), order[::-1]):
        run = min(run, p[i] * n / rank)
        adj[i] = run
    return adj.tolist()


def iid_weights(n: int, B: int, rng: np.random.Generator) -> np.ndarray:
    """Bobot bootstrap per-gambar (B resample) -- B eksplisit supaya semua domain berukuran sama."""
    W = np.zeros((B, n))
    idx = rng.integers(0, n, size=(B, n))
    np.add.at(W, (np.arange(B)[:, None], idx), 1)
    return W


def wilcoxon_p(x: np.ndarray, y: np.ndarray) -> float:
    """p Wilcoxon berpasangan; semua selisih nol / hasil tak berhingga -> 1,0 (tidak ada bukti perbedaan)."""
    if np.all(x == y):
        return 1.0
    with np.errstate(invalid="ignore", divide="ignore"):
        try:
            p = float(stats.wilcoxon(x, y, zero_method="wilcox", alternative="two-sided").pvalue)
        except ValueError:
            return 1.0
    return p if np.isfinite(p) else 1.0


def cluster_weights(ids: list[str], B: int, rng: np.random.Generator) -> np.ndarray:
    """Bootstrap per-KLUSTER: kluster = pemindaian (Brain Tumor, nama NNNNN_MMM); selain itu tiap gambar = kluster."""
    key = []
    for sid in ids:
        m = SCAN_RE.match(sid.split("_", 2)[-1]) if sid.startswith("braintumor_") else None
        key.append(m.group(1) if m else sid)
    uniq = {k: i for i, k in enumerate(dict.fromkeys(key))}
    cl = np.array([uniq[k] for k in key])
    nc = len(uniq)
    W = np.zeros((B, len(ids)))
    for b in range(B):
        draw = rng.integers(0, nc, size=nc)
        counts = np.bincount(draw, minlength=nc)
        W[b] = counts[cl]
    return W


def load_t(results_dir: Path) -> tuple[dict, dict]:
    """Muat hasil Fase T per SKENARIO (variant-aware): -> (sel tuned, sel zero-shot-pasangan). Registri Fase T memuat
    dua jenis: variant="tuned" (adapter terpasang) dan variant="zero" (T16: Qwen x VisDrone tanpa adapter, pengganti A40
    yang baru 19/300). `fase_a_komparasi.load` memakai kunci (model, task, dataset) sehingga keduanya akan bertabrakan."""
    latest: dict = {}
    for line in (results_dir / "scenario_registry.jsonl").read_text().splitlines():
        if line.strip():
            row = json.loads(line)
            latest[row["scenario_id"]] = row
    tuned, zero = {}, {}
    for sid, row in latest.items():
        p = row["params"]
        f = results_dir / f"{sid}_{p['model']}_{p['task']}.jsonl"
        recs = [r for r in (json.loads(x) for x in f.read_text().splitlines() if x.strip())
                if "match" in r] if f.exists() else []
        cell = {"sid": sid, "status": row["status"], "records": recs, "n_error": 0, "unsupported": False}
        (zero if p.get("variant") == "zero" else tuned)[(p["model"], p["task"], p.get("dataset", "coco"))] = cell
    return tuned, zero


def tuned_cells(tuned: dict) -> dict:
    return {(m + T, t, d): v for (m, t, d), v in tuned.items()
            if v["status"] == "done" and len(v["records"]) > 0}


def analyse(zero: dict, tuned: dict, B: int = 1000, zero_extra: dict | None = None) -> dict:
    # sel zero-shot dari Fase T (T16) MENGGANTIKAN sel Fase A yang tak lengkap (A40 Qwen x VisDrone 19/300)
    zero = {**zero, **{k: v for k, v in (zero_extra or {}).items() if v["status"] == "done" and v["records"]}}
    cells = {**zero, **tuned_cells(tuned)}
    out: dict = {"T1": [], "T2": {}, "T3": [], "avail": {}}
    f1z: dict[tuple, float] = {}
    f1t: dict[tuple, float] = {}
    boot: dict[tuple, tuple] = {}                         # (m, d) -> (zero_boot, tuned_boot)
    pvals = []
    for di, d in enumerate(DOMS):
        for m in MODELS_T:
            if (m + T, "detection", d) not in cells or (m, "detection", d) not in cells:
                continue
            g = Group(cells, "detection", d, [m, m + T])
            if m not in g.models or m + T not in g.models or g.n == 0:
                continue
            rng = np.random.default_rng(SEED + di)        # indeks resample sama utk semua model dlm satu domain
            ones = np.ones(g.n)
            W = cluster_weights(g.ids, B, rng) if d == "brain_tumor" else iid_weights(g.n, B, rng)
            z, t = float(g.f1(m, ones)), float(g.f1(m + T, ones))
            zb, tb = g.f1(m, W), g.f1(m + T, W)
            dlt = t - z
            x, y = g.per_sample_f1[m + T], g.per_sample_f1[m]
            p = wilcoxon_p(x, y)
            f1z[(m, d)], f1t[(m, d)], boot[(m, d)] = z, t, (zb, tb)
            pvals.append(p)
            out["T1"].append({"model": m, "domain": d, "n": g.n, "f1_zero": z, "f1_tuned": t, "delta": dlt,
                              "delta_ci": ci(tb - zb, dlt), "p": p, "r_rb": rank_biserial(x, y),
                              "cluster_ci": d == "brain_tumor"})
    for row, padj in zip(out["T1"], bh(pvals)):
        row["p_adj"] = padj
    # T2 -- QC domain utk model dgn kelima domain tuned
    for m in MODELS_T:
        if all((m, d) in f1t for d in DOMS):
            pz = np.array([f1z[(m, d)] for d in DOMS])
            pt = np.array([f1t[(m, d)] for d in DOMS])
            bz = np.stack([boot[(m, d)][0] for d in DOMS], -1)
            bt = np.stack([boot[(m, d)][1] for d in DOMS], -1)
            qz, qt = qc_score(pz), qc_score(pt)
            qzb, qtb = qc_score(bz)["QC"], qc_score(bt)["QC"]
            out["T2"][m] = {"qc_zero": float(qz["QC"]), "qc_zero_ci": ci(qzb, float(qz["QC"])),
                            "qc_tuned": float(qt["QC"]), "qc_tuned_ci": ci(qtb, float(qt["QC"])),
                            "A_zero": float(qz["A"]), "A_tuned": float(qt["A"]),
                            "CV_zero": float(qz["CV"]), "CV_tuned": float(qt["CV"]),
                            "delta_qc_ci": ci(qtb - qzb, float(qt["QC"] - qz["QC"]))}
    # T3 -- tuned vs tuned: ΔF1 Rex − lain per domain (sampel irisan)
    comps, p3 = [], []
    for di, d in enumerate(DOMS):
        have = [m for m in MODELS_T if (m + T, "detection", d) in cells]
        if "rex-omni" not in have or len(have) < 2:
            continue
        g = Group(cells, "detection", d, [m + T for m in have])
        rng = np.random.default_rng(SEED + 100 + di)
        W = cluster_weights(g.ids, B, rng) if d == "brain_tumor" else iid_weights(g.n, B, rng)
        rex = "rex-omni" + T
        for m in have:
            if m == "rex-omni":
                continue
            a, b = float(g.f1(rex, np.ones(g.n))), float(g.f1(m + T, np.ones(g.n)))
            dd = g.f1(rex, W) - g.f1(m + T, W)
            p = wilcoxon_p(g.per_sample_f1[rex], g.per_sample_f1[m + T])
            comps.append({"domain": d, "vs": m, "n": g.n, "f1_rex": a, "f1_other": b, "delta": a - b,
                          "delta_ci": ci(dd, a - b), "p": p,
                          "r_rb": rank_biserial(g.per_sample_f1[rex], g.per_sample_f1[m + T])})
            p3.append(p)
    for row, padj in zip(comps, bh(p3)):
        row["p_adj"] = padj
    out["T3"] = comps
    out["avail"] = {f"{m}|{d}": len(cells[(m + T, 'detection', d)]["records"])
                    for m in MODELS_T for d in DOMS if (m + T, "detection", d) in cells}
    return out


def render(res: dict) -> str:
    L = ["**Tabel T1 — Tuning seimbang: F1@IoU0,5 bawaan vs tuned (berpasangan)** · Δ = tuned − bawaan [CI 95% BC "
         "bootstrap berpasangan]; Wilcoxon per gambar, BH-FDR; r = rank-biserial (+ = tuned lebih baik)\n",
         "| Model | Domain | n | Bawaan | Tuned | Δ [CI 95%] | p-adj | r |", "|---|---|---|---|---|---|---|---|"]
    for r in res["T1"]:
        star = " ᵃ" if r["cluster_ci"] else ""
        L.append(f"| {DISPLAY.get(r['model'], r['model'])} | {DOM_NAME[r['domain']]} | {r['n']} | {fmt(r['f1_zero'])} | "
                 f"{fmt(r['f1_tuned'])} | {fmt(r['delta'])} [{fmt(r['delta_ci'][0], 3)}–{fmt(r['delta_ci'][1], 3)}]{star} | "
                 f"{r['p_adj']:.1e} | {fmt(r['r_rb'], 3)} |")
    L.append("\nᵃ CI per-pemindaian (kluster) — set eval Brain Tumor berisi irisan bersebelahan dari pemindaian yang sama.\n")
    L.append("\n**Tabel T2 — QC domain (lintas 5 domain) bawaan vs tuned** · hanya model dgn kelima domain tuned lengkap\n")
    L.append("| Model | QC bawaan [CI] | QC tuned [CI] | ΔQC [CI] | Ā bawaan → tuned | CV bawaan → tuned |")
    L.append("|---|---|---|---|---|---|")
    for m, q in res["T2"].items():
        L.append(f"| {DISPLAY.get(m, m)} | {fmt(q['qc_zero'])} [{fmt(q['qc_zero_ci'][0], 3)}–{fmt(q['qc_zero_ci'][1], 3)}] | "
                 f"**{fmt(q['qc_tuned'])}** [{fmt(q['qc_tuned_ci'][0], 3)}–{fmt(q['qc_tuned_ci'][1], 3)}] | "
                 f"{fmt(q['qc_tuned'] - q['qc_zero'])} [{fmt(q['delta_qc_ci'][0], 3)}–{fmt(q['delta_qc_ci'][1], 3)}] | "
                 f"{fmt(q['A_zero'])} → {fmt(q['A_tuned'])} | {fmt(q['CV_zero'], 3)} → {fmt(q['CV_tuned'], 3)} |")
    if not res["T2"]:
        L.append("| (belum ada model dgn kelima domain tuned) | | | | | |")
    L.append("\n**Tabel T3 — Tuned vs tuned: Rex-Omni − pembanding** · ΔF1 [CI 95%], Wilcoxon BH-FDR\n")
    L.append("| Domain | Pembanding | n | F1 Rex tuned | F1 pembanding tuned | ΔF1 [CI 95%] | p-adj | r |")
    L.append("|---|---|---|---|---|---|---|---|")
    for c in res["T3"]:
        L.append(f"| {DOM_NAME[c['domain']]} | {DISPLAY.get(c['vs'], c['vs'])} | {c['n']} | {fmt(c['f1_rex'])} | "
                 f"{fmt(c['f1_other'])} | {fmt(c['delta'])} [{fmt(c['delta_ci'][0], 3)}–{fmt(c['delta_ci'][1], 3)}] | "
                 f"{c['p_adj']:.1e} | {fmt(c['r_rb'], 3)} |")
    if not res["T3"]:
        L.append("| (belum ada domain dgn Rex tuned + pembanding) | | | | | | | |")
    L.append("\n*Interpretasi*: latih & uji dari distribusi yang sama → ini ADAPTABILITAS, bukan keandalan zero-shot. "
             "Pemenang Fase A (aturan pra-registrasi) tidak diubah oleh tabel ini.")
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zero", type=Path, required=True)
    ap.add_argument("--tuned", type=Path, required=True)
    ap.add_argument("--markdown", type=Path)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--boot", type=int, default=1000)
    a = ap.parse_args()
    tuned_cells_, zero_extra = load_t(a.tuned)
    res = analyse(load(a.zero), tuned_cells_, a.boot, zero_extra)
    md = render(res)
    print(md)
    if a.markdown:
        a.markdown.write_text(md + "\n")
    if a.json:
        a.json.write_text(json.dumps(res, indent=1, default=float, ensure_ascii=False))


if __name__ == "__main__":
    main()
