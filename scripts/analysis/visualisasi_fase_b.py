#!/usr/bin/env python3
"""
Visualisasi hasil Fase B: level kuantisasi GGUF berdampingan untuk gambar yang sama.

Dibangun di atas visualisasi_prediksi.py (Fase A) -- fungsi gambar/matching/legenda
di-IMPORT dari sana supaya warna & aturan TP/FP identik (tidak ada duplikasi logic
yang bisa menyimpang). YANG BERBEDA: sumbu perbandingannya bukan MODEL, melainkan
LEVEL KUANTISASI (+ kontrol resolusi/mmproj) dari satu model (Rex-Omni).

Sumber data: file hasil run_fase_b_matrix.py dengan pola nama
  fase_b_{level}_{dataset}_{task}[_res640][_mmprojq8].jsonl
dibaca langsung (bukan lewat registry) supaya skenario yang masih berjalan
(in_progress, JSONL per-sampel sudah ada) pun bisa ditampilkan sebagian.
Kolom diurutkan: 6 level inti (fp16 -> q4_0), lalu @640, lalu mmproj Q8_0.

Koordinat bila kolom @640 ikut tampil: record menyimpan prediksi ternormalisasi
(0-1000) hasil ruang input resized -- pecahannya setara ruang GT asli, jadi
menggambar dgn image_size asli tetap benar (lihat run_eval --resize).

Warna (legenda sama dgn Fase A, dicetak di tiap gambar):
  hijau = GT ditemukan, kuning putus = GT terlewat, biru = prediksi benar,
  merah = prediksi salah, ungu putus = kotak contoh (visual prompting).

Keluaran:
  <out>/<tugas>/perbandingan/NN_<sample_id>.jpg   -- semua level berdampingan
  <out>/<tugas>/<level>/NN_<sample_id>.jpg        -- per level
  <out>/index.html

Contoh:
  python scripts/analysis/visualisasi_fase_b.py \\
      --results-dir scripts/eval/results/fase_b --out hasil_visual_fase_b --n 8
  # data dry-run (tanpa COCO lokal):
  python scripts/analysis/visualisasi_fase_b.py --results-dir /tmp/... --dry-run
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import visualisasi_prediksi as va  # noqa: E402  (render/matching/legenda dipakai ulang)

# Nama kolom mengikuti ejaan FILE GGUF (q4_km, bukan q4_k_m scenario_matrix).
LEVELS = ["fp16", "q8_0", "q5_km", "q4_km", "q4_ks", "q4_0"]
DISPLAY_LEVEL = {"fp16": "FP16 (baseline)", "q8_0": "Q8_0", "q5_km": "Q5_K_M",
                 "q4_km": "Q4_K_M", "q4_ks": "Q4_K_S", "q4_0": "Q4_0"}
TAGS = ["", "_res640", "_mmprojq8"]
TAG_LABEL = {"": "", "_res640": " @640", "_mmprojq8": " +mmprojQ8"}
TASKS = ["detection", "pointing", "visual_prompting", "ocr"]
SEED, OFFSET = 42, 0       # parameter sampling Fase B (run_fase_b_matrix)

FNAME_RE = re.compile(
    r"^fase_b_(?P<level>.+?)_(?P<dataset>[a-z0-9]+)_"
    r"(?P<task>detection|pointing|visual_prompting|ocr)"
    r"(?P<tag>_res640|_mmprojq8)?\.jsonl$"
)


def col_key(level: str, tag: str) -> str:
    return level + tag


def col_sort_key(col: tuple[str, str]) -> tuple[int, int]:
    level, tag = col
    return (LEVELS.index(level) if level in LEVELS else len(LEVELS), TAGS.index(tag) if tag in TAGS else 9)


def col_title(col: tuple[str, str]) -> str:
    level, tag = col
    base = DISPLAY_LEVEL.get(level, level.upper())
    return base + TAG_LABEL.get(tag, f" {tag}")


def load_cells(results_dir: Path) -> dict:
    """-> {(task, dataset, level, tag): {sample_id: record}} dari file fase_b_*.jsonl.
    (level, tag) = kolom. Skenario in_progress ikut tampil (resume per-sampel)."""
    cells: dict = {}
    if not results_dir.exists():
        raise FileNotFoundError(f"{results_dir} tidak ada")
    for f in sorted(results_dir.glob("fase_b_*.jsonl")):
        if f.name == "fase_b_resource.jsonl":        # bukan hasil evaluasi
            continue
        m = FNAME_RE.match(f.name)
        if not m:
            print(f"[visual-b] ⚠️  {f.name} tidak cocok pola -- dilewati", flush=True)
            continue
        recs = {}
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                x = json.loads(line)
                if "match" in x:                     # load_error / parsial tanpa metrik dilewati
                    recs[x["sample_id"]] = x
        if recs:
            key = (m["task"], m["dataset"], m["level"], m["tag"] or "")
            cells[key] = recs
    return cells


def sample_refs(task: str, dataset: str, wanted: set[str], n_want: int, dry: bool) -> dict:
    """SampleRef lewat loader evaluasi YANG SAMA (seed/offset sama) -> {sample_id: ref}."""
    from run_eval import build_dataset
    out = {}
    for ref in build_dataset(dataset, dry, n_want, SEED, OFFSET, task):
        if ref.sample_id in wanted:
            out[ref.sample_id] = ref
            if len(out) == len(wanted):
                break
    return out


def run_group(cells: dict, task: str, dataset: str, n: int, out: Path, dry: bool) -> dict | None:
    cols = sorted({(k[2], k[3]) for k in cells if k[0] == task and k[1] == dataset}, key=col_sort_key)
    if not cols:
        return None
    rec_maps = [cells[(task, dataset, lv, tg)] for lv, tg in cols]
    common = set.intersection(*(set(m) for m in rec_maps))
    if not common:
        return None
    n_want = max(len(m) for m in rec_maps)
    refs_all = sample_refs(task, dataset, common, n_want, dry)
    order = [sid for sid in refs_all][:n]
    if not order:
        return None
    va.fetch_coco_images(order)
    tag = task if dataset == "coco" else f"{task}_{dataset}"
    print(f"[visual-b] {tag}: {len(order)} gambar x {len(cols)} kolom "
          f"({', '.join(col_title(c) for c in cols)})", flush=True)
    (out / tag / "perbandingan").mkdir(parents=True, exist_ok=True)
    entries = []
    for k, sid in enumerate(order):
        ref = refs_all[sid]
        img = ref.load_image()
        tiles = []
        for lv, tg in cols:
            rec = cells[(task, dataset, lv, tg)].get(sid)
            tile, stat = va.render(task, img, rec, ref, "")
            title = col_title((lv, tg))
            if rec is not None:
                # Angka judul = hitungan RESMI dari record (pewarnaan dihitung ulang
                # dari box tersimpan, sama catatan ±1 pasangan ambang seperti Fase A).
                mt = rec["match"]
                stat = {"tp": mt["true_positive"], "fp": mt["false_positive"],
                        "fn": mt["false_negative"]}
            tile = va.with_header(tile, title, stat)
            d = out / tag / col_key(lv, tg)
            d.mkdir(parents=True, exist_ok=True)
            tile.save(d / f"{k:02d}_{sid}.jpg", quality=90)
            tiles.append(tile)
        cmp_ = va.grid(tiles, cols=min(len(tiles), 4))
        cmp_ = va.grid([va.legend(cmp_.width, task), cmp_], cols=1)
        p = out / tag / "perbandingan" / f"{k:02d}_{sid}.jpg"
        cmp_.save(p, quality=88)
        entries.append({"sid": sid, "cmp": str(p.relative_to(out))})
    return {"tag": tag, "task": task, "dataset": dataset, "entries": entries}


def write_index(out: Path, groups: list[dict]) -> None:
    parts = ["<!doctype html><meta charset='utf-8'><title>Visualisasi Prediksi Fase B</title>",
             "<style>body{font-family:sans-serif;margin:16px;background:#fafafa}h2{margin-top:32px}"
             "img{max-width:100%;border:1px solid #ddd;margin:6px 0}nav a{margin-right:12px}</style>",
             "<h1>Visualisasi prediksi — Fase B (kuantisasi GGUF Rex-Omni)</h1>",
             "<p>Biru = prediksi benar, merah = prediksi salah, hijau = kebenaran ditemukan, "
             "kuning putus-putus = kebenaran terlewat, ungu putus-putus = kotak contoh (visual prompting). "
             "Kolom = level kuantisasi, diurutkan dari FP16 (baseline) hingga Q4_0; "
             "suffix @640 = kontrol resolusi, +mmprojQ8 = kuantisasi encoder visual.</p><nav>"]
    parts += [f"<a href='#{g['tag']}'>{html.escape(g['tag'])}</a>" for g in groups]
    parts.append("</nav>")
    for g in groups:
        parts.append(f"<h2 id='{g['tag']}'>{html.escape(g['tag'])}</h2>")
        for e in g["entries"]:
            parts.append(f"<p><b>{html.escape(e['sid'])}</b><br>"
                         f"<img loading='lazy' src='{html.escape(e['cmp'])}'>")
    (out / "index.html").write_text("\n".join(parts))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results-dir", type=Path, default=Path("scripts/eval/results/fase_b"))
    ap.add_argument("--out", type=Path, default=Path("hasil_visual_fase_b"))
    ap.add_argument("--n", type=int, default=8, help="jumlah gambar per tugas")
    ap.add_argument("--tasks", default=",".join(TASKS))
    ap.add_argument("--dry-run", action="store_true",
                    help="Loader data sintetis (uji galeri tanpa COCO lokal; samakan dengan data dry-run)")
    args = ap.parse_args()

    cells = load_cells(args.results_dir)
    if not cells:
        print(f"[visual-b] tidak ada hasil fase_b_*.jsonl di {args.results_dir}")
        return
    args.out.mkdir(parents=True, exist_ok=True)
    jobs = [(t, "coco") for t in args.tasks.split(",") if t]
    # dataset lain selain coco: muncul otomatis dari file yang ada
    extra = sorted({(k[0], k[1]) for k in cells if k[1] != "coco"})
    jobs += [j for j in extra if j not in jobs]
    groups = []
    for task, ds in jobs:
        try:
            g = run_group(cells, task, ds, args.n, args.out, args.dry_run)
        except (FileNotFoundError, OSError) as e:
            print(f"[visual-b] {task}/{ds} DILEWATI: data gambar tidak tersedia ({e})", flush=True)
            continue
        if g:
            groups.append(g)
    write_index(args.out, groups)
    print(f"[visual-b] selesai -> {args.out / 'index.html'}")


if __name__ == "__main__":
    main()
