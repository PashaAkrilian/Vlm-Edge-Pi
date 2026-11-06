"""Gambar contoh citra + anotasi asli untuk tiap dataset evaluasi (Bab 3.2). Pakai: python fig_contoh_dataset.py OUT.png"""
import csv, json, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

C = Path.home() / ".cache/vlm-edge"
W = 420
font = ImageFont.load_default()

def panel(img, title):
    img = img.convert("RGB")
    s = W / img.width
    img = img.resize((W, int(img.height * s)))
    if img.height > 380:
        img = img.resize((int(img.width * 380 / img.height), 380))
    ImageDraw.Draw(img).rectangle([0, 0, W, 20], fill=(0, 0, 0))
    ImageDraw.Draw(img).text((6, 4), title, fill=(255, 255, 255), font=font)
    return img, s

def boxes_from_yolo(lbl, img_w, img_h, skip=()):
    out = []
    for ln in lbl.read_text().splitlines():
        v = ln.split()
        if not v or int(v[0]) in skip:
            continue
        vals = [float(x) for x in v[1:]]
        if len(vals) == 4:
            cx, cy, w, h = vals
            out.append([(cx - w / 2) * img_w, (cy - h / 2) * img_h, (cx + w / 2) * img_w, (cy + h / 2) * img_h, None])
        else:
            pts = [(vals[i] * img_w, vals[i + 1] * img_h) for i in range(0, len(vals), 2)]
            out.append([min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts), pts])
    return out

def draw(img, items):
    d = ImageDraw.Draw(img)
    for x1, y1, x2, y2, poly in items:
        if poly:
            d.polygon(poly, outline=(255, 60, 60))
        else:
            d.rectangle([x1, y1, x2, y2], outline=(255, 60, 60), width=3)

panels = []

# COCO val2017: gambar dengan beberapa instance
coco = json.load(open(C / "coco2017/annotations/instances_val2017.json"))
names = {c["id"]: c["name"] for c in coco["categories"]}
by = {}
for a in coco["annotations"]:
    by.setdefault(a["image_id"], []).append(a)
have = {p.name for p in (C / "coco2017/val2017").glob("*.jpg")}
imgs = {i["id"]: i for i in coco["images"] if i["file_name"] in have}
iid = max((k for k in by if k in imgs and len(by[k]) <= 8), key=lambda k: len(by[k]))
info = imgs[iid]
im = Image.open(C / "coco2017/val2017" / info["file_name"])
items = [[a["bbox"][0], a["bbox"][1], a["bbox"][0] + a["bbox"][2], a["bbox"][1] + a["bbox"][3], None] for a in by[iid]]
panels.append(("COCO val2017 (80 kategori)", im, items))

# VisDrone val
vd = C / "datasets/visdrone/VisDrone2019-DET-val"
stem = sorted(p.stem for p in (vd / "annotations").glob("*.txt"))[5]
im = Image.open(vd / "images" / f"{stem}.jpg")
items = []
for ln in (vd / "annotations" / f"{stem}.txt").read_text().splitlines():
    x, y, w, h, score, cat = map(int, ln.split(",")[:6])
    if score == 1 and cat not in (0, 11):
        items.append([x, y, x + w, y + h, None])
panels.append(("VisDrone2019-DET val (udara)", im, items))

# Brain tumor val
bt = C / "datasets/brain-tumor"
lbl = next(p for p in sorted((bt / "labels/val").glob("*.txt")) if p.read_text().strip())
im = Image.open(bt / "images/val" / f"{lbl.stem}.jpg")
panels.append(("Brain Tumor (medis)", im, boxes_from_yolo(lbl, im.width, im.height)))

# Carparts val (buang kelas 18 = object)
cp = C / "datasets/carparts-seg"
lbl = next(p for p in sorted((cp / "labels/val").glob("*.txt")) if any(l.split()[0] != "18" for l in p.read_text().splitlines() if l.strip()))
im = Image.open(next((cp / "images/val").glob(lbl.stem + ".*")))
panels.append(("Carparts-seg val (industri)", im, boxes_from_yolo(lbl, im.width, im.height, skip=(18,))))

# HAM10000: kotak dari batas masker lesi
ham = C / "ham10000"
meta = list(csv.DictReader(open(ham / "HAM10000_metadata.csv")))
r = next(m for m in meta if m["dx"] == "mel")
im = Image.open(next((ham / "ham10000_images_part_1").glob(r["image_id"] + ".jpg"), None) or next((ham / "ham10000_images_part_2").glob(r["image_id"] + ".jpg")))
m = Image.open(ham / "HAM10000_segmentations_lesion_tschandl" / f"{r['image_id']}_segmentation.png").convert("L")
bb = m.point(lambda v: 255 if v > 0 else 0).getbbox()
panels.append((f"HAM10000 (dermatologi, dx={r['dx']})", im, [[bb[0], bb[1], bb[2], bb[3], None]]))

# TotalText uji
rec = json.loads((C / "totaltext/TotalText.jsonl").readline() if False else open(C / "totaltext/TotalText.jsonl").readline())
im = Image.open(C / "totaltext/totaltext" / Path(rec["image_path"]).name)
items = [[b[0], b[1], b[2], b[3], None] for v in rec["gt"].values() for b in v]
panels.append(("TotalText uji (OCR)", im, items))

tiles = []
for title, im, items in panels:
    im = im.convert("RGB")
    sx = im.width
    draw(im, items)
    t, _ = panel(im, title)
    tiles.append(t)

cols = 2
rows = (len(tiles) + cols - 1) // cols
hmax = max(t.height for t in tiles)
out = Image.new("RGB", (cols * (W + 10), rows * (hmax + 10)), "white")
for i, t in enumerate(tiles):
    out.paste(t, ((i % cols) * (W + 10), (i // cols) * (hmax + 10)))
out.save(sys.argv[1])
print("saved", sys.argv[1], out.size)
