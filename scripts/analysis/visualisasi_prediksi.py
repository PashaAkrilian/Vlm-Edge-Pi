#!/usr/bin/env python3
"""
Visualisasi hasil INFERENSI tiap model: gambar yang sama, prediksi tiap model
digambar di atasnya, supaya bisa dilihat langsung apa yang ditebak model.

TANPA GPU dan TANPA menjalankan ulang model: prediksi dibaca dari JSONL per sampel
(hasil Fase A), gambar dibaca lewat LOADER EVALUASI YANG SAMA (seed/offset/N sama,
pengecilan 1 MP sama) -- jadi yang tampil persis gambar yang dinilai.

Warna (legenda juga tercetak di tiap gambar):
  hijau       = kebenaran (GT) yang DITEMUKAN model
  kuning      = kebenaran (GT) yang TERLEWAT (false negative)
  biru        = prediksi BENAR (true positive, IoU >= 0,5 / titik di dalam masker)
  merah       = prediksi SALAH (false positive)
  ungu putus  = kotak CONTOH yang diberikan ke model (khusus visual prompting)
Pencocokan TP/FP memakai aturan IDENTIK evaluasi (greedy IoU tertinggi dulu utk
kotak; greedy urutan GT utk titik-dalam-masker), lihat scripts/eval/metrics.py.

Keluaran:
  <out>/<tugas>[_<domain>]/<model>/NN_<sample_id>.jpg    -- per model
  <out>/<tugas>[_<domain>]/perbandingan/NN_<sample_id>.jpg -- semua model berdampingan
  <out>/index.html                                         -- galeri untuk dibuka di browser

Contoh:
    COCO_ROOT=~/.cache/vlm-edge/coco2017 TOTALTEXT_ROOT=~/.cache/vlm-edge/totaltext \\
    python scripts/analysis/visualisasi_prediksi.py \\
        --results-dir scripts/eval/results/fase_a --out hasil_visual --n 8
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

from metrics import box_iou, point_in_mask  # noqa: E402

MODELS = ["rex-omni", "qwen2.5-vl", "internvl3", "yolo-world", "locateanything"]
DISPLAY = {"rex-omni": "Rex-Omni-3B", "qwen2.5-vl": "Qwen2.5-VL-3B", "internvl3": "InternVL3-2B",
           "yolo-world": "YOLO-World S", "locateanything": "LocateAnything-3B",
           "internvl2": "InternVL2-2B"}
TASKS = ["detection", "pointing", "visual_prompting", "ocr"]
DOMAINS = ["visdrone", "brain_tumor", "carparts", "ham10000"]
SEED, N_EVAL, OFFSET = 42, 300, 0          # parameter sampling Fase A (desain §7)

C_GT_HIT, C_GT_MISS = (40, 200, 70), (245, 200, 0)
C_TP, C_FP, C_EX = (30, 120, 255), (235, 40, 40), (170, 60, 220)
TILE_W = 520


_FONTS = ["/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",   # CJK: teks OCR non-Latin
          "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
          "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]


def font(size: int) -> ImageFont.ImageFont:
    for f in _FONTS:
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    try:
        return ImageFont.load_default(size=size)
    except TypeError:                                  # Pillow lama
        return ImageFont.load_default()


# ── Data ─────────────────────────────────────────────────────────────────────
def load_cells(results_dir: Path) -> dict:
    """-> {(model, task, dataset): {sample_id: record}} utk skenario berstatus done."""
    latest = {}
    for line in (results_dir / "scenario_registry.jsonl").read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            latest[r["scenario_id"]] = r
    cells = {}
    for sid, r in latest.items():
        p = r["params"]
        f = results_dir / f"{sid}_{p['model']}_{p['task']}.jsonl"
        if r["status"] != "done" or not f.exists():
            continue
        recs = {}
        for line in f.read_text().splitlines():
            if line.strip():
                x = json.loads(line)
                if "match" in x:
                    recs[x["sample_id"]] = x
        cells[(p["model"], p["task"], p.get("dataset", "coco"))] = recs
    return cells


def sample_refs(task: str, dataset: str, wanted: set[str]) -> dict:
    """Ambil SampleRef lewat loader evaluasi yang sama -> {sample_id: ref}."""
    from run_eval import build_dataset
    out = {}
    for ref in build_dataset(dataset, False, N_EVAL, SEED, OFFSET, task):
        if ref.sample_id in wanted:
            out[ref.sample_id] = ref
            if len(out) == len(wanted):
                break
    return out


def fetch_coco_images(sample_ids: list[str]) -> None:
    """Ambil gambar COCO val2017 yang dibutuhkan SAJA dari server resmi COCO bila belum
    ada lokal -- tidak perlu mengunduh seluruh val2017 (~1 GB) hanya untuk beberapa
    gambar. Berkas sama persis dgn isi val2017.zip resmi."""
    import os
    import urllib.request
    root = os.environ.get("COCO_ROOT", "").strip()
    if not root:
        return
    img_dir = Path(root) / "val2017"
    img_dir.mkdir(parents=True, exist_ok=True)
    for sid in sample_ids:
        if not sid.startswith("coco_val2017_"):
            continue
        name = f"{int(sid.rsplit('_', 1)[1]):012d}.jpg"
        dst = img_dir / name
        if not dst.exists():
            urllib.request.urlretrieve(f"http://images.cocodataset.org/val2017/{name}", dst)


# ── Pencocokan (identik metrics.match_predictions / match_points) ────────────
def assign_boxes(pred: list, gt: list, thr: float = 0.5) -> tuple[list[bool], list[bool]]:
    cand = sorted(((box_iou(p, g), pi, gi) for pi, p in enumerate(pred) for gi, g in enumerate(gt)
                   if box_iou(p, g) >= thr), reverse=True)
    up, ug = [False] * len(pred), [False] * len(gt)
    for _, pi, gi in cand:
        if not up[pi] and not ug[gi]:
            up[pi] = ug[gi] = True
    return up, ug


def assign_points(points: list, masks: list) -> tuple[list[bool], list[bool]]:
    up, ug = [False] * len(points), [False] * len(masks)
    for gi, m in enumerate(masks):
        for pi, (x, y) in enumerate(points):
            if not up[pi] and point_in_mask(x, y, m):
                up[pi] = ug[gi] = True
                break
    return up, ug


# ── Gambar ───────────────────────────────────────────────────────────────────
def to_px(b: list[float], w: int, h: int) -> tuple[float, float, float, float]:
    """[ymin, xmin, ymax, xmax] skala 0-1000 -> (x0, y0, x1, y1) piksel."""
    y0, x0, y1, x1 = b
    return x0 * w / 1000, y0 * h / 1000, x1 * w / 1000, y1 * h / 1000


def dashed_rect(d: ImageDraw.ImageDraw, box, color, width: int, dash: int = 8) -> None:
    x0, y0, x1, y1 = box
    for (a, b, c, e) in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)):
        n = max(1, int(((c - a) ** 2 + (e - b) ** 2) ** 0.5 // dash))
        for k in range(0, n, 2):
            t0, t1 = k / n, min(1.0, (k + 1) / n)
            d.line([(a + (c - a) * t0, b + (e - b) * t0), (a + (c - a) * t1, b + (e - b) * t1)],
                   fill=color, width=width)


def label(d: ImageDraw.ImageDraw, xy, text: str, color, fnt) -> None:
    x, y = xy
    text = text if len(text) <= 22 else text[:21] + "…"
    bb = d.textbbox((x, y), text, font=fnt)
    d.rectangle((bb[0] - 2, bb[1] - 1, bb[2] + 2, bb[3] + 1), fill=color)
    d.text((x, y), text, fill=(255, 255, 255), font=fnt)


def render(task: str, img: Image.Image, rec: dict | None, ref, model: str) -> tuple[Image.Image, dict]:
    img = img.convert("RGB")
    w, h = img.size
    scale = TILE_W / w
    canvas = img.resize((TILE_W, max(1, int(h * scale))))
    d = ImageDraw.Draw(canvas)
    lw = 3
    fnt = font(13)
    stat = {"tp": 0, "fp": 0, "fn": 0}
    S = lambda box: tuple(v * scale for v in box)          # noqa: E731

    if task == "visual_prompting" and ref is not None:
        for cat, boxes in ref.example_boxes.items():
            for b in boxes:
                dashed_rect(d, S(b), C_EX, 2)
    if rec is None:
        return canvas, stat

    for cat, v in (rec.get("match_per_category") or {}).items():
        stat["fp"] += v.get("parse_failures", 0)
        if task == "pointing":
            masks = ref.ground_truth_masks.get(cat, []) if ref is not None else []
            pts = v.get("pred_points", [])
            up, ug = assign_points(pts, masks)
            for m, hit in zip(masks, ug):
                if isinstance(m, dict):                      # RLE/crowd: tak digambar
                    continue
                for poly in m:
                    xy = [(poly[i] * scale, poly[i + 1] * scale) for i in range(0, len(poly) - 1, 2)]
                    if len(xy) >= 3:
                        d.polygon(xy, outline=C_GT_HIT if hit else C_GT_MISS, width=2)
            for (x, y), ok in zip(pts, up):
                r = 6
                cx, cy = x * scale, y * scale
                d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=C_TP if ok else C_FP, outline=(255, 255, 255))
            stat["tp"] += sum(up); stat["fp"] += len(up) - sum(up); stat["fn"] += len(ug) - sum(ug)
            continue
        pred, gt = v.get("pred_boxes", []), v.get("gt_boxes", [])
        up, ug = assign_boxes(pred, gt)
        for b, hit in zip(gt, ug):
            box = S(to_px(b, w, h))
            if hit:
                d.rectangle(box, outline=C_GT_HIT, width=lw)
            else:
                dashed_rect(d, box, C_GT_MISS, lw)
        for b, ok in zip(pred, up):
            box = S(to_px(b, w, h))
            d.rectangle(box, outline=C_TP if ok else C_FP, width=2)
        # satu label per kategori, di prediksi/GT pertama
        anchor = (pred or gt)
        if anchor:
            bx = S(to_px(anchor[0], w, h))
            label(d, (bx[0] + 2, max(0, bx[1] - 16)), cat, C_TP if any(up) else C_FP if pred else C_GT_MISS, fnt)
        stat["tp"] += sum(up); stat["fp"] += len(up) - sum(up); stat["fn"] += len(ug) - sum(ug)
    return canvas, stat


def with_header(tile: Image.Image, title: str, stat: dict | None, note: str = "") -> Image.Image:
    fb, fs = font(17), font(13)
    head = 50
    out = Image.new("RGB", (tile.width, tile.height + head), (250, 250, 250))
    out.paste(tile, (0, head))
    d = ImageDraw.Draw(out)
    d.text((8, 5), title, fill=(20, 20, 20), font=fb)
    if stat is not None:
        s = stat
        d.text((8, 28), f"TP {s['tp']}   FP {s['fp']}   FN {s['fn']}", fill=(60, 60, 60), font=fs)
    if note:
        d.text((8, 28), note, fill=(150, 30, 30), font=fs)
    return out


def legend(width: int, task: str) -> Image.Image:
    fs = font(13)
    items = [(C_GT_HIT, "GT ditemukan"), (C_GT_MISS, "GT terlewat (putus-putus)"),
             (C_TP, "prediksi benar"), (C_FP, "prediksi salah")]
    if task == "visual_prompting":
        items.append((C_EX, "kotak contoh"))
    im = Image.new("RGB", (width, 26), (255, 255, 255))
    d = ImageDraw.Draw(im)
    x = 8
    for col, t in items:
        d.rectangle((x, 7, x + 14, 19), fill=col)
        d.text((x + 19, 5), t, fill=(30, 30, 30), font=fs)
        x += 30 + int(d.textlength(t, font=fs))
    return im


def grid(tiles: list[Image.Image], cols: int) -> Image.Image:
    rows = (len(tiles) + cols - 1) // cols
    cw = max(t.width for t in tiles)
    rh = [max(t.height for t in tiles[r * cols:(r + 1) * cols]) for r in range(rows)]
    out = Image.new("RGB", (cw * cols + 6 * (cols - 1), sum(rh) + 6 * (rows - 1)), (255, 255, 255))
    y = 0
    for r in range(rows):
        for c, t in enumerate(tiles[r * cols:(r + 1) * cols]):
            out.paste(t, (c * (cw + 6), y))
        y += rh[r] + 6
    return out


# ── Utama ────────────────────────────────────────────────────────────────────
def run_group(cells: dict, task: str, dataset: str, models: list[str], n: int, out: Path) -> dict | None:
    tag = task if dataset == "coco" else f"{task}_{dataset}"
    have = [m for m in models if (m, task, dataset) in cells]
    if not have:
        return None
    common = set.intersection(*(set(cells[(m, task, dataset)]) for m in have))
    if not common:
        return None
    # urutan = urutan evaluasi (loader), N pertama yang ada di semua model
    refs_all = sample_refs(task, dataset, common)
    order = [sid for sid in refs_all][:n]
    fetch_coco_images(order)
    print(f"[visual] {tag}: {len(order)} gambar x {len(models)} model", flush=True)
    (out / tag / "perbandingan").mkdir(parents=True, exist_ok=True)
    entries = []
    for k, sid in enumerate(order):
        ref = refs_all[sid]
        img = ref.load_image()
        tiles = []
        for m in models:
            cell = cells.get((m, task, dataset))
            if cell is None:
                blank = img.convert("RGB").resize((TILE_W, int(img.height * TILE_W / img.width)))
                blank = Image.blend(blank, Image.new("RGB", blank.size, (255, 255, 255)), 0.75)
                tiles.append(with_header(blank, DISPLAY[m], None, "tidak mampu / belum dijalankan"))
                continue
            rec = cell.get(sid)
            tile, stat = render(task, img, rec, ref, m)
            if rec is not None:
                # Angka di judul = hitungan RESMI evaluasi. Pewarnaan dihitung ulang dari
                # kotak tersimpan (dibulatkan 1 desimal) -> pada kasus langka (1 dari 114
                # tile diuji 2026-09-28) satu pasangan tepat di ambang IoU 0,5 berpindah.
                mt = rec["match"]
                stat = {"tp": mt["true_positive"], "fp": mt["false_positive"], "fn": mt["false_negative"]}
            tile = with_header(tile, DISPLAY[m], stat)
            (out / tag / m).mkdir(parents=True, exist_ok=True)
            tile.save(out / tag / m / f"{k:02d}_{sid}.jpg", quality=90)
            tiles.append(tile)
        cmp_ = grid(tiles, cols=min(len(tiles), 3))
        cmp_ = grid([legend(cmp_.width, task), cmp_], cols=1)
        p = out / tag / "perbandingan" / f"{k:02d}_{sid}.jpg"
        cmp_.save(p, quality=88)
        entries.append({"sid": sid, "cmp": str(p.relative_to(out))})
    return {"tag": tag, "task": task, "dataset": dataset, "entries": entries}


def write_index(out: Path, groups: list[dict]) -> None:
    parts = ["<!doctype html><meta charset='utf-8'><title>Visualisasi Prediksi</title>",
             "<style>body{font-family:sans-serif;margin:16px;background:#fafafa}h2{margin-top:32px}"
             "img{max-width:100%;border:1px solid #ddd;margin:6px 0}nav a{margin-right:12px}</style>",
             "<h1>Visualisasi prediksi tiap model — Fase A</h1>",
             "<p>Biru = prediksi benar, merah = prediksi salah, hijau = kebenaran ditemukan, "
             "kuning putus-putus = kebenaran terlewat, ungu putus-putus = kotak contoh (visual prompting).</p><nav>"]
    parts += [f"<a href='#{g['tag']}'>{html.escape(g['tag'])}</a>" for g in groups]
    parts.append("</nav>")
    for g in groups:
        parts.append(f"<h2 id='{g['tag']}'>{html.escape(g['tag'])}</h2>")
        for e in g["entries"]:
            parts.append(f"<p><b>{html.escape(e['sid'])}</b><br><img loading='lazy' src='{html.escape(e['cmp'])}'></p>")
    (out / "index.html").write_text("\n".join(parts))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results-dir", type=Path, default=Path("scripts/eval/results/fase_a"))
    ap.add_argument("--out", type=Path, default=Path("hasil_visual"))
    ap.add_argument("--n", type=int, default=8, help="jumlah gambar per tugas")
    ap.add_argument("--models", default=",".join(MODELS))
    ap.add_argument("--tasks", default=",".join(TASKS))
    ap.add_argument("--domains", default=",".join(DOMAINS),
                    help="domain tambahan (Detection); kosongkan utk COCO saja")
    args = ap.parse_args()
    models = [m for m in args.models.split(",") if m]
    cells = load_cells(args.results_dir)
    args.out.mkdir(parents=True, exist_ok=True)
    groups = []
    jobs = [(t, "coco") for t in args.tasks.split(",") if t] + \
           [("detection", d) for d in args.domains.split(",") if d]
    for task, ds in jobs:
        try:
            g = run_group(cells, task, ds, models, args.n, args.out)
        except (FileNotFoundError, OSError) as e:
            print(f"[visual] {task}/{ds} DILEWATI: data gambar tidak tersedia ({e})", flush=True)
            continue
        if g:
            groups.append(g)
    write_index(args.out, groups)
    print(f"[visual] selesai -> {args.out / 'index.html'}")


if __name__ == "__main__":
    main()
