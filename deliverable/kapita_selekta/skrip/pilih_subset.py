#!/usr/bin/env python3
"""Pilih subset bertingkat dari 300 gambar untuk run lanjutan di Jetson (jalankan di PC; hasilnya dibawa ke Jetson).

Mengapa subset: satu gambar ~12 menit di Nano, jadi 300 gambar ~3 hari per konfigurasi. Subset 40 gambar (8 per kelompok
jumlah orang) memberi pembanding berpasangan dengan biaya ~9 jam per konfigurasi.

Aturan (tetap, seed 42): kandidat = gambar bersih (n_pred < 300) yang diproses dalam SATU percobaan di run 4096
(latensi referensi tidak tercemar timeout/restart). Kelompok n_gt: 1 | 2-4 | 5-9 | 10-12 | >=13; sampel acak per kelompok.

Keluaran di folder ini: subset_ids.txt, loop_ids.txt (3 keluaran degenerat), repeat_ids.txt (12 gambar, stride 3),
subset_manifest.json.   Pakai:  python3 pilih_subset.py [--per-bucket 8]
"""
import argparse
import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
REF = HERE.parent / "data" / "per_sample_4096.jsonl"
# 110 gambar (daya 80%: ~3 poin F1 dgn SD 0,109 -> n ~ 109). Kelompok 10-12 hanya punya 18 gambar bersih, jadi kuota tidak sama rata.
QUOTA = {"1": 24, "2-4": 24, "5-9": 24, "10-12": 18, ">=13": 20}
BUCKETS = [("1", 1, 1), ("2-4", 2, 4), ("5-9", 5, 9), ("10-12", 10, 12), (">=13", 13, 10 ** 9)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-bucket", type=int, default=8)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(REF)]
    ref = {r["image_id"]: r for r in rows}
    cand = [r for r in rows if r["n_pred"] < 300 and r["attempts"] == 1]
    first, extra, info = [], [], {}
    for name, lo, hi in BUCKETS:
        pool = sorted((r["image_id"] for r in cand if lo <= r["n_gt"] <= hi))
        assert len(pool) >= QUOTA[name] >= a.per_bucket, (name, len(pool))
        head = sorted(random.Random(a.seed * 1000 + lo).sample(pool, a.per_bucket))      # 8 pertama per kelompok = subset awal 40 (tetap)
        rest = [i for i in pool if i not in head]
        tail = sorted(random.Random(a.seed * 1000 + lo + 7).sample(rest, QUOTA[name] - a.per_bucket))
        first += head
        extra += tail
        info[name] = {"kandidat": len(pool), "dipilih": head + tail}
    subset = first + extra          # 40 pertama = uji awal (dapat dijalankan dulu), lalu 70 sisanya
    loop = [r["image_id"] for r in sorted((r for r in rows if r["n_pred"] >= 300), key=lambda r: r["latency_s"])]
    repeat = first[::3][:12]
    assert len(set(subset)) == len(subset) and not set(subset) & set(loop)
    for fn, ids in (("subset_ids.txt", subset), ("loop_ids.txt", loop), ("repeat_ids.txt", repeat)):
        (HERE / fn).write_text("\n".join(map(str, ids)) + "\n")
    est = {k: round(sum(ref[i]["latency_s"] for i in v) / 3600, 1) for k, v in
           (("subset_jam_pada_latensi_referensi", subset), ("repeat_1x_jam", repeat), ("loop_jam", loop))}
    (HERE / "subset_manifest.json").write_text(json.dumps({"seed": a.seed, "per_bucket": a.per_bucket, "kuota": QUOTA, "n_total": len(subset), "buckets": info,
                                                           "loop_ids": loop, "repeat_ids": repeat, "estimasi_jam": est}, indent=1))
    print(f"subset {len(subset)} gambar | loop {len(loop)} | repeat {len(repeat)} | estimasi jam (latensi referensi): {est}")


if __name__ == "__main__":
    main()
