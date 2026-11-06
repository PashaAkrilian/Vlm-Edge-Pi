"""Gambar contoh per tugas grounding dari anotasi asli (COCO val2017 dan TotalText uji). Pakai: python fig_contoh_tugas.py OUTDIR"""
import json, sys
from collections import defaultdict
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

C = Path.home() / ".cache/vlm-edge"
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
font = ImageFont.load_default()
W = 640

coco = json.load(open(C / "coco2017/annotations/instances_val2017.json"))
names = {c["id"]: c["name"] for c in coco["categories"]}
have = {p.name for p in (C / "coco2017/val2017").glob("*.jpg")}
imgs = {i["id"]: i for i in coco["images"] if i["file_name"] in have}
by = defaultdict(list)
for a in coco["annotations"]:
    if a["image_id"] in imgs:
        by[a["image_id"]].append(a)

def fit(im):
    s = W / im.width
    return im.resize((W, int(im.height * s))), s

def caption(im, text):
    d = ImageDraw.Draw(im)
    d.rectangle([0, im.height - 18, im.width, im.height], fill=(0, 0, 0))
    d.text((6, im.height - 14), text, fill=(255, 255, 255), font=font)
    return im

# 1) Detection: satu gambar dengan beberapa kategori
iid = next(k for k in by if 3 <= len(by[k]) <= 6 and len({a["category_id"] for a in by[k]}) >= 2)
im = Image.open(C / "coco2017/val2017" / imgs[iid]["file_name"]).convert("RGB")
im, s = fit(im)
d = ImageDraw.Draw(im)
for a in by[iid]:
    x, y, w, h = [v * s for v in a["bbox"]]
    d.rectangle([x, y, x + w, y + h], outline=(255, 60, 60), width=2)
    d.text((x + 3, y + 3), names[a["category_id"]], fill=(255, 255, 0), font=font)
caption(im, "Detection: kotak acuan dan label kategori COCO").save(OUT / "task_detection.png")

# 2) Pointing: mask objek + titik acuan (pusat mask)
iid = next(k for k in by if any(isinstance(a.get("segmentation"), list) for a in by[k]) and 2 <= len(by[k]) <= 8)
im = Image.open(C / "coco2017/val2017" / imgs[iid]["file_name"]).convert("RGB")
im, s = fit(im)
over = Image.new("RGBA", im.size, (0, 0, 0, 0))
od = ImageDraw.Draw(over)
ann = [a for a in by[iid] if isinstance(a.get("segmentation"), list)][:3]
for a in ann:
    for poly in a["segmentation"]:
        pts = [(poly[i] * s, poly[i + 1] * s) for i in range(0, len(poly), 2)]
        od.polygon(pts, fill=(60, 200, 255, 110), outline=(60, 200, 255, 255))
im = Image.alpha_composite(im.convert("RGBA"), over).convert("RGB")
d = ImageDraw.Draw(im)
for a in ann:
    x, y, w, h = [v * s for v in a["bbox"]]
    cx, cy = x + w / 2, y + h / 2
    d.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=(255, 40, 40), outline=(255, 255, 255))
caption(im, "Pointing: titik prediksi harus jatuh di dalam mask objek acuan").save(OUT / "task_pointing.png")

# 3) Visual prompting: satu contoh (hijau) dan instance sejenis (merah)
def vp_pick():
    for k in by:
        for c in {a["category_id"] for a in by[k]}:
            same = [a for a in by[k] if a["category_id"] == c and a["bbox"][2] * a["bbox"][3] >= 6000]
            if 3 <= len(same) <= 6:
                return k, c, same
    raise SystemExit("tidak ada kandidat visual prompting")
iid, cat, same = vp_pick()
im = Image.open(C / "coco2017/val2017" / imgs[iid]["file_name"]).convert("RGB")
im, s = fit(im)
d = ImageDraw.Draw(im)
for i, a in enumerate(same):
    x, y, w, h = [v * s for v in a["bbox"]]
    col = (60, 220, 60) if i == 0 else (255, 60, 60)
    d.rectangle([x, y, x + w, y + h], outline=col, width=3 if i == 0 else 2)
caption(im, f"Visual prompting: kotak hijau sebagai contoh, kotak merah sebagai target ({names[cat]})").save(OUT / "task_vp.png")

# 4) OCR: TotalText uji, kotak dan teks acuan
rec = json.loads(open(C / "totaltext/TotalText.jsonl").readline())
im = Image.open(C / "totaltext/totaltext" / Path(rec["image_path"]).name).convert("RGB")
im, s = fit(im)
d = ImageDraw.Draw(im)
for text, boxes in rec["gt"].items():
    for x1, y1, x2, y2 in boxes:
        d.rectangle([x1 * s, y1 * s, x2 * s, y2 * s], outline=(255, 60, 60), width=2)
        d.text((x1 * s, max(0, y1 * s - 12)), text, fill=(255, 255, 0), font=font)
caption(im, "OCR: kotak teks dengan label string acuan (TotalText)").save(OUT / "task_ocr.png")
print("ok", sorted(p.name for p in OUT.glob("task_*.png")))
