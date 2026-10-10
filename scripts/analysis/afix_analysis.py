#!/usr/bin/env python3
"""
Analisis OFFLINE hasil A-fix (perbaikan validitas Fase A + BDD100K). Dibuat 2026-10-08. Protokol: docs/riset/desain-penelitian.md §14.1.
Tanpa GPU; memakai ulang mesin statistik `fase_a_komparasi.py` (Group, bootstrap BC, QC, keputusan gabungan) agar angka
sebanding 1:1 dengan Tabel A1-A3 yang sudah terbit.

Subperintah:
  sensitivity  Ganti sel Qwen (skor ketat/resmi/jamak) dan InternVL3 (diperbaiki) pada tabel Fase A, hitung ulang QC tugas,
               QC domain, keputusan gabungan (21 titik λ) -> apakah pemenang berubah? (V0 asli ... V5 gabungan)
  labels       Qwen: skor ketat vs resmi vs jamak per skenario + CI bootstrap selisih + kosakata label yang tak cocok
  yolo-tau     YOLO-World: τ dipilih di blok VALIDASI per domain, diterapkan ke blok UJI; bandingkan dgn τ = 0,05 (Fase A)
  bdd          BDD100K: F1 per strata per model (CI BC), selisih terhadap clear_day, pemenang per strata
  taxonomy     Taksonomi galat (terlewat / salah lokasi / salah label / duplikat / halusinasi / gagal parse) per model

Contoh:
  python3 scripts/analysis/afix_analysis.py sensitivity --orig <dir fase_a lengkap A1-A40> --afix <dir_g0> <dir_g1> [--pelengkap <dir>]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "eval"))
sys.path.insert(0, str(HERE))

import fase_a_komparasi as K  # noqa: E402
from metrics import aggregate_f1, box_iou, match_predictions  # noqa: E402

TAU_GRID = [0.001, 0.005, 0.01, 0.02, 0.05, 0.1, 0.15, 0.2, 0.3]   # pra-registrasi §14.1 poin 4
TAU_FASE_A = 0.05
BDD_CODES = ["clear_day", "clear_night", "clear_dawndusk", "rainy_day", "snowy_day", "foggy_any"]
# Pengguna jalan (relevan navigasi) vs infrastruktur (traffic sign/light): dipisah dalam laporan BDD (pra-registrasi §14.1 poin 5)
ROAD_USERS = {"person", "rider", "car", "truck", "bus", "bicycle", "motorcycle", "train"}


# ───────────────────────── pemuatan ─────────────────────────

def load_dirs(dirs: list[Path]) -> list[dict]:
    """Registry + JSONL dari beberapa direktori pekerja -> daftar skenario {sid, params, status, records, n_error, dir}."""
    out = []
    for d in dirs:
        d = Path(d)
        reg = d / "scenario_registry.jsonl"
        if not reg.exists():
            continue
        latest = {}
        for line in reg.read_text().splitlines():
            if line.strip():
                row = json.loads(line)
                latest[row["scenario_id"]] = row
        for sid, row in latest.items():
            p = row["params"]
            f = d / f"{sid}_{p['model']}_{p['task']}.jsonl"
            recs, n_err = [], 0
            if f.exists():
                for line in f.read_text().splitlines():
                    if not line.strip():
                        continue
                    r = json.loads(line)
                    if r.get("status") == "load_error":
                        n_err += 1
                    elif "match" in r:
                        recs.append(r)
            out.append({"sid": sid, "params": p, "status": row["status"], "records": recs, "n_error": n_err, "dir": str(d)})
    return out


def variant_records(recs: list[dict], variant: str) -> list[dict]:
    """strict = apa adanya; official/plural = ganti `match`/`match_per_category` dgn `match_norm[variant]` (kotak ketat dipertahankan
    di per-kategori supaya konsumen `fase_a_komparasi` yang membaca pred_boxes/gt_boxes tidak patah)."""
    if variant == "strict":
        return recs
    out = []
    for r in recs:
        mn = (r.get("match_norm") or {}).get(variant)
        if mn is None:
            out.append(r)
            continue
        r2 = dict(r)
        r2["match"] = mn["match"]
        per = {}
        for cat, v in mn["match_per_category"].items():
            base = dict((r.get("match_per_category") or {}).get(cat, {}))
            base.update(v)
            base.setdefault("pred_boxes", [])
            base.setdefault("gt_boxes", [])
            per[cat] = base
        r2["match_per_category"] = per
        out.append(r2)
    return out


def cells_from(scen: list[dict], split: str = "test", variant: str = "strict") -> dict:
    """-> {(model, task, dataset): {...}} pada format `fase_a_komparasi.load` (hanya blok `split`; BDD100K ikut sbg dataset 'bdd100k')."""
    cells = {}
    for s in scen:
        p = s["params"]
        if p.get("split", "test") != split:
            continue
        key = (p["model"], p["task"], p.get("dataset", "coco"))
        cells[key] = {"sid": s["sid"], "status": s["status"], "records": variant_records(s["records"], variant),
                      "n_error": s["n_error"], "unsupported": False}
    return cells


def substitute(orig: dict, fix: dict, models: set[str]) -> tuple[dict, list]:
    """Salin `orig`; ganti sel (model, task, dataset) milik `models` yang ada di `fix`, berstatus done, dan N penuh. Dataset BDD tak ikut."""
    new = dict(orig)
    replaced = []
    for key, cell in fix.items():
        if key[0] in models and key[2] in K.DOMAINS and cell["status"] == "done" and len(cell["records"]) >= K.N_FULL:
            new[key] = cell
            replaced.append(key)
    return new, sorted(replaced)


# ───────────────────────── sensitivitas pemenang ─────────────────────────

def summarize(res: dict, replaced: list) -> dict:
    rows = {}
    for m in res["eligible"]:
        qt = float(res["A2b"][m]["QC"])
        qd = res["A3"]["rows"][m].get("QC")
        rows[m] = {"qc_tugas": qt, "qc_domain": None if qd is None else float(qd),
                   "gabungan": None if qd is None else 0.5 * (qt + float(qd))}
    ok = {m: r for m, r in rows.items() if r["gabungan"] is not None}
    winner = max(ok, key=lambda m: ok[m]["gabungan"]) if ok else None
    sweep = res["gabungan"]["sweep"]
    return {"rows": rows, "winner_lambda_half": winner,
            "leader_counts": dict(Counter(s["leader"] for s in sweep)), "n_lambda": len(sweep),
            "all_sure": all(s["sure"] for s in sweep), "replaced": [list(k) for k in replaced],
            "a1": {m: {t: (None if res["A1"][m][t] is None else res["A1"][m][t]["f1"]) for t in K.TASKS} for m in res["A1"]}}


def sensitivity(orig_cells: dict, scen: list[dict], pelengkap: Path | None) -> dict:
    strict, off, plu = (cells_from(scen, variant=v) for v in ("strict", "official", "plural"))
    variants = {"V0 Fase A asli": (orig_cells, [])}
    variants["V1 Qwen ulang, skor ketat (uji reproduksi)"] = substitute(orig_cells, strict, {"qwen2.5-vl"})
    variants["V2 Qwen skor resmi"] = substitute(orig_cells, off, {"qwen2.5-vl"})
    variants["V3 Qwen skor jamak"] = substitute(orig_cells, plu, {"qwen2.5-vl"})
    variants["V4 InternVL3 diperbaiki"] = substitute(orig_cells, strict, {"internvl3"})
    c5, r5 = substitute(orig_cells, plu, {"qwen2.5-vl"})
    c5, r5b = substitute(c5, strict, {"internvl3"})
    variants["V5 Qwen jamak + InternVL3 diperbaiki"] = (c5, r5 + r5b)
    out = {}
    for name, (cells, replaced) in variants.items():
        out[name] = summarize(K.analyse(cells, pelengkap), replaced)
    return out


def render_sensitivity(res: dict) -> str:
    L = ["**Sensitivitas pemenang Fase A terhadap perbaikan validitas (A-fix)** — QC tugas / QC domain / gabungan ½(tugas+domain)\n",
         "| Varian | Sel diganti | Rex-Omni | Qwen2.5-VL | InternVL3 | Pemenang (λ=½) | Rex memimpin di (dari 21 λ) |", "|---|---|---|---|---|---|---|"]
    for name, r in res.items():
        def cell(m):
            x = r["rows"].get(m)
            return "—" if not x or x["gabungan"] is None else f"{K.f(x['qc_tugas'])} / {K.f(x['qc_domain'])} / **{K.f(x['gabungan'])}**"
        L.append(f"| {name} | {len(r['replaced'])} | {cell('rex-omni')} | {cell('qwen2.5-vl')} | {cell('internvl3')} | "
                 f"{r['winner_lambda_half']} | {r['leader_counts'].get('rex-omni', 0)}/{r['n_lambda']} |")
    base = res.get("V0 Fase A asli")
    if base:
        flips = [n for n, r in res.items() if r["winner_lambda_half"] != base["winner_lambda_half"]]
        L.append(f"\nPemenang berubah pada varian: {flips if flips else 'TIDAK ada'}.")
    return "\n".join(L)


# ───────────────────────── Qwen: ketat vs ternormalisasi ─────────────────────────

def labels_report(scen: list[dict], seed: int = K.SEED, B: int = K.B_BOOT) -> dict:
    rng = np.random.default_rng(seed)
    out = {}
    for s in scen:
        p = s["params"]
        if p["model"] != "qwen2.5-vl" or p.get("split", "test") != "test" or not s["records"]:
            continue
        recs = s["records"]
        n = len(recs)
        W = K.boot_weights(n, rng)
        per_var = {}
        for v in ("strict", "official", "plural"):
            rv = variant_records(recs, v)
            per_cat = [{c: [m["true_positive"], m["false_positive"], m["false_negative"]]
                        for c, m in (r.get("match_per_category") or {}).items()} for r in rv]
            f1 = float(K.counts_f1(per_cat, np.ones((1, n)))[0])
            per_var[v] = {"f1": f1, "boot": K.counts_f1(per_cat, W)}
        vocab = Counter()
        lost_all = {"strict": 0, "plural": 0}
        for r in recs:
            for lab, bxs in (r.get("unmatched_boxes") or r.get("unmatched_points") or {}).items():
                vocab[lab] += len(bxs)
            strict_pred = r["match"]["true_positive"] + r["match"]["false_positive"]
            plural_m = (r.get("match_norm") or {}).get("plural", {}).get("match")
            lost_all["strict"] += int(strict_pred == 0)
            lost_all["plural"] += int(plural_m is not None and plural_m["true_positive"] + plural_m["false_positive"] == 0)
        d_off = per_var["official"]["boot"] - per_var["strict"]["boot"]
        d_plu = per_var["plural"]["boot"] - per_var["strict"]["boot"]
        out[s["sid"]] = {
            "task": p["task"], "dataset": p["dataset"], "n": n,
            "f1_strict": per_var["strict"]["f1"], "f1_official": per_var["official"]["f1"], "f1_plural": per_var["plural"]["f1"],
            "delta_official": per_var["official"]["f1"] - per_var["strict"]["f1"],
            "delta_official_ci": K.ci(d_off, per_var["official"]["f1"] - per_var["strict"]["f1"]),
            "delta_plural": per_var["plural"]["f1"] - per_var["strict"]["f1"],
            "delta_plural_ci": K.ci(d_plu, per_var["plural"]["f1"] - per_var["strict"]["f1"]),
            "images_no_prediction": lost_all, "top_unmatched_labels": vocab.most_common(15),
            "n_unmatched_boxes": int(sum(vocab.values()))}
    return out


# ───────────────────────── YOLO-World: τ lewat validasi ─────────────────────────

def f1_at_tau(records: list[dict], tau: float) -> float:
    """F1 makro per kategori pada ambang τ, dihitung ulang dari kotak+skor tersimpan (urutan tak memengaruhi pencocokan greedy-IoU)."""
    cat = defaultdict(lambda: [0, 0, 0])
    for r in records:
        for c, v in (r.get("match_per_category") or {}).items():
            scores = v.get("pred_scores")
            preds = v["pred_boxes"] if scores is None else [b for b, sc in zip(v["pred_boxes"], scores) if sc >= tau]
            m = match_predictions([tuple(b) for b in preds], [tuple(b) for b in v["gt_boxes"]], n_parse_failures=v.get("parse_failures", 0))
            cat[c][0] += m.true_positive
            cat[c][1] += m.false_positive
            cat[c][2] += m.false_negative
    return K.macro_prf(cat)[2]


def select_tau(val_records: list[dict]) -> tuple[float, dict]:
    curve = {t: f1_at_tau(val_records, t) for t in TAU_GRID}
    best = max(TAU_GRID, key=lambda t: (round(curve[t], 12), t))      # seri -> τ lebih besar
    return best, curve


def yolo_tau_report(scen: list[dict], orig_cells: dict | None = None) -> dict:
    by = defaultdict(dict)
    for s in scen:
        p = s["params"]
        if p["model"] == "yolo-world" and s["records"]:
            by[p["dataset"]][p.get("split", "test")] = s
    out = {}
    for ds, d in by.items():
        if "val" not in d or "test" not in d:
            continue
        tau, curve = select_tau(d["val"]["records"])
        test = d["test"]["records"]
        row = {"tau_selected": tau, "f1_val_at_selected": curve[tau], "val_curve": curve, "n_val": len(d["val"]["records"]),
               "n_test": len(test), "f1_test_at_selected": f1_at_tau(test, tau), "f1_test_at_005": f1_at_tau(test, TAU_FASE_A)}
        if orig_cells is not None and (("yolo-world", "detection", ds) in orig_cells):
            ref = aggregate_f1(orig_cells[("yolo-world", "detection", ds)]["records"])["f1_at_iou0.5"]
            row["f1_fase_a_published"] = ref
            row["reproduksi_selisih"] = abs(row["f1_test_at_005"] - ref)    # HARUS ~0 (uji kewarasan)
        out[ds] = row
    return out


# ───────────────────────── BDD100K per strata ─────────────────────────

def stratum_of(sample_id: str) -> str | None:
    for code in BDD_CODES:
        if sample_id.startswith(f"bdd100k_{code}_"):
            return code
    return None


def _counts(recs: list[dict]) -> list[dict]:
    return [{c: [m["true_positive"], m["false_positive"], m["false_negative"]]
             for c, m in (r.get("match_per_category") or {}).items()} for r in recs]


def bdd_report(scen: list[dict], seed: int = K.SEED, B: int = K.B_BOOT) -> dict:
    rng = np.random.default_rng(seed)
    out: dict = {}
    for s in scen:
        p = s["params"]
        if p.get("dataset") != "bdd100k" or p.get("split", "test") != "test" or not s["records"]:
            continue
        model = p["model"]
        groups: dict[str, list[dict]] = defaultdict(list)
        for r in s["records"]:
            code = stratum_of(r["sample_id"])
            if code:
                groups[code].append(r)
        res = {"n_total": len(s["records"]), "strata": {}}
        allc = _counts(s["records"])
        res["f1_all"] = float(K.counts_f1(allc, np.ones((1, len(allc))))[0])
        boots = {}
        for code in BDD_CODES:
            recs = groups.get(code, [])
            if not recs:
                continue
            c = _counts(recs)
            W = K.boot_weights(len(recs), rng)
            pt = float(K.counts_f1(c, np.ones((1, len(recs))))[0])
            bt = K.counts_f1(c, W)
            boots[code] = bt
            lat = [r["latency_s"] for r in recs if r.get("latency_s") is not None]
            tp = sum(r["match"]["true_positive"] for r in recs)
            fp = sum(r["match"]["false_positive"] for r in recs)
            fn = sum(r["match"]["false_negative"] for r in recs)
            ru = [0, 0]      # pengguna jalan (metrik berorientasi navigasi): [TP, FN] kategori ROAD_USERS
            for r in recs:
                for cat, m in (r.get("match_per_category") or {}).items():
                    if cat in ROAD_USERS:
                        ru[0] += m["true_positive"]
                        ru[1] += m["false_negative"]
            res["strata"][code] = {"n": len(recs), "f1": pt, "ci": K.ci(bt, pt),
                                   "f1_micro": (2 * tp / (2 * tp + fp + fn)) if (2 * tp + fp + fn) else 0.0,
                                   "recall_road_users": (ru[0] / (ru[0] + ru[1])) if (ru[0] + ru[1]) else None,
                                   "latency_median_s": float(np.median(lat)) if lat else None}
        ref = "clear_day"
        if ref in res["strata"]:
            for code, st in res["strata"].items():
                if code == ref:
                    continue
                d = boots[code] - boots[ref]                     # strata independen -> selisih bootstrap independen
                dp = st["f1"] - res["strata"][ref]["f1"]
                st["delta_vs_clear_day"] = dp
                st["delta_ci"] = K.ci(d, dp)
        out[model] = res
    best = {}
    for code in BDD_CODES:
        cand = {m: r["strata"][code]["f1"] for m, r in out.items() if code in r["strata"]}
        if cand:
            best[code] = max(cand, key=cand.get)
    return {"models": out, "best_per_stratum": best}


# ───────────────────────── taksonomi galat ─────────────────────────

def match_pairs(preds: list, gts: list, thr: float = 0.5) -> tuple[list[tuple[int, int]], list[float]]:
    """Salinan setia algoritma `metrics.match_predictions` yang MENGEMBALIKAN pasangan (indeks pred, indeks gt)."""
    cands = []
    for pi, p in enumerate(preds):
        for gi, g in enumerate(gts):
            iou = box_iou(tuple(p), tuple(g))
            if iou >= thr:
                cands.append((iou, pi, gi))
    cands.sort(key=lambda c: c[0], reverse=True)
    used_p, used_g, pairs = set(), set(), []
    for iou, pi, gi in cands:
        if pi in used_p or gi in used_g:
            continue
        used_p.add(pi)
        used_g.add(gi)
        pairs.append((pi, gi))
    return pairs, []


def taxonomy_record(rec: dict, near: float = 0.1) -> Counter:
    """Klasifikasi galat satu gambar (lintas kategori). Kategori kolom: TP, terlewat, salah_lokasi, salah_label, duplikat, halusinasi."""
    per = rec.get("match_per_category") or {}
    preds_all = [(c, tuple(b)) for c, v in per.items() for b in v.get("pred_boxes", [])]
    gts_all = [(c, tuple(b)) for c, v in per.items() for b in v.get("gt_boxes", [])]
    cnt: Counter = Counter()
    matched_g: set[int] = set()
    matched_p: set[int] = set()
    for c in per:
        pi_idx = [i for i, (cc, _) in enumerate(preds_all) if cc == c]
        gi_idx = [i for i, (cc, _) in enumerate(gts_all) if cc == c]
        pairs, _ = match_pairs([preds_all[i][1] for i in pi_idx], [gts_all[i][1] for i in gi_idx])
        for a, b in pairs:
            matched_p.add(pi_idx[a])
            matched_g.add(gi_idx[b])
            cnt["TP"] += 1
    for gi, (gc, gb) in enumerate(gts_all):
        if gi in matched_g:
            continue
        same = [box_iou(pb, gb) for pc, pb in preds_all if pc == gc]
        other = [box_iou(pb, gb) for pc, pb in preds_all if pc != gc]
        if any(0.5 <= x for x in other):
            cnt["salah_label"] += 1
        elif any(near <= x < 0.5 for x in same):
            cnt["salah_lokasi"] += 1
        else:
            cnt["terlewat"] += 1
    for pi, (pc, pb) in enumerate(preds_all):
        if pi in matched_p:
            continue
        if any(box_iou(pb, gb) >= 0.5 for gc, gb in gts_all if gc == pc):
            cnt["duplikat"] += 1
        elif any(box_iou(pb, gb) >= near for gc, gb in gts_all if gc == pc):
            cnt["fp_lokasi"] += 1
        elif any(box_iou(pb, gb) >= 0.5 for gc, gb in gts_all if gc != pc):
            cnt["fp_salah_label"] += 1
        else:
            cnt["halusinasi"] += 1
    cnt["gagal_parse"] += sum(v.get("parse_failures", 0) for v in per.values())
    return cnt


def taxonomy_report(scen: list[dict]) -> dict:
    out = {}
    for s in scen:
        p = s["params"]
        if p["task"] != "detection" or p.get("split", "test") != "test" or not s["records"]:
            continue
        tot: Counter = Counter()
        for r in s["records"]:
            tot.update(taxonomy_record(r))
        out[s["sid"]] = {"model": p["model"], "dataset": p["dataset"], "counts": dict(tot)}
    return out


# ───────────────────────── CLI ─────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["sensitivity", "labels", "yolo-tau", "bdd", "taxonomy"])
    ap.add_argument("--afix", nargs="+", required=True, help="direktori hasil A-fix (satu per pekerja)")
    ap.add_argument("--orig", default=None, help="direktori Fase A lengkap A1-A40 (untuk sensitivity & rujukan yolo-tau)")
    ap.add_argument("--pelengkap", default=None)
    ap.add_argument("--json", default=None, help="tulis hasil mentah ke berkas JSON")
    a = ap.parse_args()
    scen = load_dirs([Path(d) for d in a.afix])
    orig = K.load(Path(a.orig)) if a.orig else None
    pel = Path(a.pelengkap) if a.pelengkap else None
    if a.cmd == "sensitivity":
        if orig is None:
            ap.error("sensitivity butuh --orig")
        res = sensitivity(orig, scen, pel)
        print(render_sensitivity(res))
    elif a.cmd == "labels":
        res = labels_report(scen)
        for sid, r in res.items():
            print(f"{sid} {r['task']}/{r['dataset']} n={r['n']}: ketat {r['f1_strict']:.4f} | resmi {r['f1_official']:.4f} | jamak {r['f1_plural']:.4f} "
                  f"(Δjamak {r['delta_plural']:+.4f} CI {r['delta_plural_ci'][0]:+.4f}..{r['delta_plural_ci'][1]:+.4f}); "
                  f"gambar tanpa prediksi ketat→jamak {r['images_no_prediction']['strict']}→{r['images_no_prediction']['plural']}; "
                  f"kotak tak cocok {r['n_unmatched_boxes']}; label teratas {r['top_unmatched_labels'][:6]}")
    elif a.cmd == "yolo-tau":
        res = yolo_tau_report(scen, orig)
        for ds, r in res.items():
            print(f"{ds}: τ*={r['tau_selected']} F1 uji {r['f1_test_at_selected']:.4f} (τ=0,05: {r['f1_test_at_005']:.4f}"
                  + (f"; Fase A terbit {r['f1_fase_a_published']:.4f}, selisih reproduksi {r['reproduksi_selisih']:.2e}" if 'f1_fase_a_published' in r else "") + ")")
    elif a.cmd == "bdd":
        res = bdd_report(scen)
        for m, r in res["models"].items():
            print(f"\n{m} (n={r['n_total']}, F1 gabungan {r['f1_all']:.4f})")
            for code, st in r["strata"].items():
                d = f" Δ vs clear_day {st['delta_vs_clear_day']:+.4f} [{st['delta_ci'][0]:+.3f},{st['delta_ci'][1]:+.3f}]" if "delta_vs_clear_day" in st else ""
                ru = "—" if st["recall_road_users"] is None else f"{st['recall_road_users']:.3f}"
                print(f"  {code:15s} n={st['n']:3d} F1 {st['f1']:.4f} [{st['ci'][0]:.3f}-{st['ci'][1]:.3f}] mikro {st['f1_micro']:.3f} recall-pengguna-jalan {ru}{d}")
        print("\nTerbaik per strata:", res["best_per_stratum"])
    else:
        res = taxonomy_report(scen)
        for sid, r in res.items():
            print(sid, r["model"], r["dataset"], r["counts"])
    if a.json:
        Path(a.json).write_text(json.dumps(res, ensure_ascii=False, indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)))


if __name__ == "__main__":
    main()
