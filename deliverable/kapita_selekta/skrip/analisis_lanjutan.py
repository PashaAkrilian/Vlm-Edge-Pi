#!/usr/bin/env python3
"""Analisis run lanjutan Jetson (jalankan di PC setelah menyalin hasil dari Jetson). Semua bagian opsional: yang direktorinya
tidak ada dilewati. Tidak mengubah apa pun; menulis lanjutan_hasil.json di --root dan mencetak tabel markdown.

Direktori yang dicari di --root (dibuat oleh suite_lanjutan.sh):
  untuned_q4km/   Q4_K_M untuned, subset  -> pembanding berpasangan dengan baseline tuned (run 4096)
  lowres448/      tuned, --max-pixels 200704 -> latensi/akurasi vs resolusi bawaan
  repeat_r1..3/   tuned, 12 gambar x 3     -> variansi latensi antar-run dan determinisme keluaran
  guard/          tuned, 3 gambar loop, batas token kecil -> efek nyata batas token pada ekor latensi
  yolo_*/         detektor YOLO kecil, subset -> acuan akurasi/latensi detektor khusus tugas
Referensi tuned = ../data/per_sample_4096.jsonl (satu percobaan; gambar subset dipilih dari yang attempts==1).

Pakai:  python3 analisis_lanjutan.py --root ~/hasil_jetson_lanjutan        |        python3 analisis_lanjutan.py --selftest
"""
import argparse
import json
import math
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REF = HERE.parent / "data" / "per_sample_4096.jsonl"
B, SEED = 10_000, 42


def load(d):
    f = Path(d) / "per_sample.jsonl"
    return [r for r in map(json.loads, open(f)) if not r.get("error")] if f.exists() else None


def micro(rows):
    tp, fp, fn = (sum(r[k] for r in rows) for k in ("tp", "fp", "fn"))
    return {"P": tp / max(tp + fp, 1), "R": tp / max(tp + fn, 1), "F1": 2 * tp / max(2 * tp + fp + fn, 1), "TP": tp, "FP": fp, "FN": fn}


def f1i(r):
    return 2 * r["tp"] / max(2 * r["tp"] + r["fp"] + r["fn"], 1)


def lat(rows):
    v = np.array([r["latency_s"] for r in rows])
    return {"n": len(v), "median": float(np.median(v)), "mean": float(v.mean()), "p95": float(np.percentile(v, 95)), "max": float(v.max())}


def sign_p(pos, neg):
    n, k = pos + neg, min(pos, neg)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1.0


def paired(a, b):
    """a = konfigurasi diuji, b = pembanding; berpasangan menurut image_id. Selisih = a - b."""
    ia, ib = {r["image_id"]: r for r in a}, {r["image_id"]: r for r in b}
    ids = sorted(set(ia) & set(ib))
    A, Bm = [ia[i] for i in ids], [ib[i] for i in ids]
    d = np.array([f1i(x) - f1i(y) for x, y in zip(A, Bm)])
    rng = np.random.default_rng(SEED)
    idx = rng.integers(0, len(ids), (B, len(ids)))
    tpf = lambda rs, k: np.array([r[k] for r in rs])
    def mf1(rs, ix):
        t, p, n = (tpf(rs, k)[ix].sum(1) for k in ("tp", "fp", "fn"))
        return 2 * t / np.maximum(2 * t + p + n, 1)
    dm = mf1(A, idx) - mf1(Bm, idx)
    q = lambda v: [round(float(x), 4) for x in np.percentile(v, [2.5, 97.5])]
    ratio = [x["latency_s"] / y["latency_s"] for x, y in zip(A, Bm)]
    return {"n": len(ids), "F1_a": micro(A)["F1"], "F1_b": micro(Bm)["F1"], "dF1_mikro": micro(A)["F1"] - micro(Bm)["F1"], "dF1_mikro_ci95": q(dm),
            "dF1_per_gambar_rata": float(d.mean()), "dF1_per_gambar_ci95": q(d[idx].mean(1)),
            "lebih_baik": int((d > 0).sum()), "lebih_buruk": int((d < 0).sum()), "sama": int((d == 0).sum()),
            "p_uji_tanda": sign_p(int((d > 0).sum()), int((d < 0).sum())),
            "lat_a": lat(A), "lat_b": lat(Bm), "rasio_latensi_median_per_gambar": float(np.median(ratio))}


def lat_tokens(rows):
    """latensi ~ prompt_tokens + completion_tokens (OLS): memisahkan biaya prefill dari biaya decoding. None bila kolom hilang/kolinear."""
    if not rows or any(r.get("prompt_tokens") is None or r.get("completion_tokens") is None for r in rows):
        return None
    X = np.column_stack([np.ones(len(rows)), [r["prompt_tokens"] for r in rows], [r["completion_tokens"] for r in rows]]).astype(float)
    y = np.array([r["latency_s"] for r in rows], float)
    if len(rows) < 5 or np.linalg.matrix_rank(X) < 3:
        return None
    c = np.linalg.lstsq(X, y, rcond=None)[0]
    return {"intersep_s": float(c[0]), "s_per_token_prompt": float(c[1]), "s_per_token_keluaran": float(c[2]),
            "R2": float(1 - (y - X @ c).var() / y.var())}


def repeat_stats(dirs):
    runs = [{r["image_id"]: r for r in rows} for rows in dirs]
    ids = sorted(set.intersection(*[set(r) for r in runs]))
    L = np.array([[r[i]["latency_s"] for r in runs] for i in ids])
    cv = L.std(1, ddof=1) / L.mean(1)
    same = [len({r[i].get("raw") for r in runs}) == 1 for i in ids]
    return {"n_gambar": len(ids), "n_run": len(runs), "cv_median": float(np.median(cv)), "cv_maks": float(cv.max()),
            "rasio_maks_min_median": float(np.median(L.max(1) / L.min(1))), "keluaran_identik": f"{sum(same)}/{len(same)}"}


def fmt(v, nd=3):
    return f"{v:.{nd}f}" if isinstance(v, float) else str(v)


def report(root, ref):
    root = Path(root)
    out, md = {}, []
    base = {r["image_id"]: r for r in ref}
    tr = load(root / "tuned_rerun")
    if tr:   # tuned dijalankan ulang pada sesi yang sama -> pembanding utama; juga uji determinisme terhadap run 4096
        same = sum(r.get("raw") == base[r["image_id"]].get("raw") for r in tr if r["image_id"] in base)
        out["tuned_rerun_determinisme"] = {"n": len(tr), "keluaran_identik_dgn_run4096": same}
        md += [f"### Tuned dijalankan ulang (n = {len(tr)}): keluaran identik dgn run 4096 pada {same}/{len(tr)} gambar", ""]
        ref = tr
    # (direktori, judul, urutan): urutan True -> a = referensi tuned, b = hasil baru; selisih = a - b
    pairs = [("untuned_q4km", "Tuned (baseline run 4096) vs Q4_K_M untuned", True, "tuned - untuned"),
             ("lowres448", "448x448 (lowres) vs resolusi bawaan, model tuned", False, "lowres - bawaan")]
    for name, title, ref_first, sel in pairs:
        rows = load(root / name)
        if rows:
            p = paired(ref, rows) if ref_first else paired(rows, ref)
            out[name] = p
            out[name]["lat_tokens"] = lat_tokens(rows)
            md += [f"### {title}  (n = {p['n']} gambar, selisih = {sel}; angka pertama = sisi kiri selisih)", "",
                   f"- F1 mikro: {fmt(p['F1_a'])} vs {fmt(p['F1_b'])}; selisih {fmt(p['dF1_mikro'])} (CI 95% {p['dF1_mikro_ci95']})",
                   f"- F1 per gambar: selisih rata-rata {fmt(p['dF1_per_gambar_rata'])} (CI 95% {p['dF1_per_gambar_ci95']}); lebih baik/buruk/sama = {p['lebih_baik']}/{p['lebih_buruk']}/{p['sama']}; uji tanda p = {fmt(p['p_uji_tanda'])}",
                   f"- latensi median: {p['lat_a']['median']:.0f} s vs {p['lat_b']['median']:.0f} s (rasio median per gambar {p['rasio_latensi_median_per_gambar']:.2f}); rata-rata {p['lat_a']['mean']:.0f} vs {p['lat_b']['mean']:.0f}", ""]
            if out[name]["lat_tokens"]:
                lt = out[name]["lat_tokens"]
                md.append(f"- latensi ~ token prompt + token keluar: {lt['s_per_token_prompt']:.2f} s/token prompt, {lt['s_per_token_keluaran']:.2f} s/token keluar, intersep {lt['intersep_s']:.0f} s, R2 = {lt['R2']:.2f}")
            for fld in ("prompt_tokens", "completion_tokens", "swap_out_kb"):
                if all(r.get(fld) is not None for r in rows):
                    md.append(f"- median {fld}: {np.median([r[fld] for r in rows]):.0f}")
            md.append("")
    reps = [load(root / f"repeat_r{k}") for k in (1, 2, 3)]
    reps = [r for r in reps if r]
    if len(reps) >= 2:
        out["repeat"] = repeat_stats(reps)
        md += ["### Pengulangan latensi (model tuned)", "", "- " + ", ".join(f"{k} = {fmt(v)}" for k, v in out["repeat"].items()), ""]
    g = load(root / "guard")
    if g:
        out["guard"] = [{"image_id": r["image_id"], "latensi_s": r["latency_s"], "completion_tokens": r.get("completion_tokens"), "n_pred": r["n_pred"],
                         "F1": f1i(r), "ref_latensi_s": base[r["image_id"]]["latency_s"], "ref_n_pred": base[r["image_id"]]["n_pred"], "ref_F1": f1i(base[r["image_id"]])} for r in g]
        md += ["### Batas token pada keluaran degenerat", "", "| image_id | latensi (s) | token keluar | n_pred | F1 | latensi ref | n_pred ref | F1 ref |", "|---|---|---|---|---|---|---|---|"]
        md += [f"| {x['image_id']} | {x['latensi_s']:.0f} | {x['completion_tokens']} | {x['n_pred']} | {x['F1']:.3f} | {x['ref_latensi_s']:.0f} | {x['ref_n_pred']} | {x['ref_F1']:.3f} |" for x in out["guard"]] + [""]
    for d in sorted(root.glob("yolo_*")):
        y = load(d)
        if y:
            sub = [base[r["image_id"]] for r in y if r["image_id"] in base]
            out[d.name] = {"yolo": micro(y), "yolo_lat": lat(y), "vlm_tuned_sama_gambar": micro(sub), "vlm_lat": lat(sub), "n": len(y)}
            o = out[d.name]
            md += [f"### {d.name} vs VLM tuned (gambar sama, n = {o['n']})", "",
                   f"- YOLO: P {o['yolo']['P']:.3f}, R {o['yolo']['R']:.3f}, F1 {o['yolo']['F1']:.3f}; latensi median {o['yolo_lat']['median']:.3f} s",
                   f"- VLM tuned: P {o['vlm_tuned_sama_gambar']['P']:.3f}, R {o['vlm_tuned_sama_gambar']['R']:.3f}, F1 {o['vlm_tuned_sama_gambar']['F1']:.3f}; latensi median {o['vlm_lat']['median']:.0f} s", ""]
    (root / "lanjutan_hasil.json").write_text(json.dumps(out, indent=1))
    print("\n".join(md) if md else "Tidak ada direktori hasil yang ditemukan di " + str(root))
    return out


def selftest():
    ref = [json.loads(l) for l in open(REF)]
    base = {r["image_id"]: r for r in ref}
    ids = [int(x) for x in (HERE / "subset_ids.txt").read_text().split()]
    loop = [int(x) for x in (HERE / "loop_ids.txt").read_text().split()]
    rep = [int(x) for x in (HERE / "repeat_ids.txt").read_text().split()]
    rng = np.random.default_rng(1)

    def mk(idlist, lat_mult=1.0, drop=0.0, jitter=0.0):
        rows = []
        for i in idlist:
            r = dict(base[i])
            r["latency_s"] = r["latency_s"] * lat_mult * (1 + rng.normal(0, jitter))
            if r["tp"] and rng.random() < drop:
                r["tp"] -= 1; r["fn"] += 1
            r.update(prompt_tokens=int(rng.integers(350, 450)), completion_tokens=5 * r["n_pred"] + 8, swap_out_kb=0)
            rows.append(r)
        return rows

    with tempfile.TemporaryDirectory() as t:
        root = Path(t)
        def put(name, rows):
            (root / name).mkdir()
            (root / name / "per_sample.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        put("untuned_q4km", mk(ids, 1.1, 0.25)); put("lowres448", mk(ids, 0.7, 0.1))
        for k in (1, 2, 3):
            put(f"repeat_r{k}", mk(rep, 1.0, 0.0, 0.03))
        put("guard", mk(loop, 0.3)); put("yolo_v8n", mk(ids, 0.001, 0.3)); put("tuned_rerun", mk(ids, 1.0, 0.0, 0.02))
        out = report(root, ref)
        assert out["untuned_q4km"]["n"] == len(ids) and out["untuned_q4km"]["dF1_per_gambar_rata"] > 0, "tuned semestinya >= untuned sintetis"
        assert out["tuned_rerun_determinisme"]["n"] == len(ids) and out["untuned_q4km"]["lat_tokens"] is not None and 0 <= out["untuned_q4km"]["p_uji_tanda"] <= 1 and out["repeat"]["n_run"] == 3 and out["repeat"]["n_gambar"] == 12
        assert abs(out["lowres448"]["rasio_latensi_median_per_gambar"] - 0.7) < 0.05 and len(out["guard"]) == 3 and "yolo_v8n" in out
    print("selftest OK")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root")
    ap.add_argument("--ref", default=str(REF))
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest()
        return 0
    report(a.root, [json.loads(l) for l in open(a.ref)])
    return 0


if __name__ == "__main__":
    sys.exit(main())
