"""Gambar contoh 4 degradasi x 2 tingkat (Bab 2.2.6, Tabel 2.4). Pakai: python fig_contoh_degradasi.py GAMBAR.jpg OUT.png
Memakai scripts/eval/degradation.py, jadi parameter pasti sama dengan yang dipakai Fase D."""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))
from degradation import apply_degradation  # noqa: E402

JENIS = [("motion_blur", "Motion blur"), ("gaussian_noise", "Gaussian noise"),
         ("low_light", "Low light"), ("jpeg_compression", "Kompresi JPEG")]
W, H, PAD, BAR = 300, 225, 8, 34
font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 22)


def panel(img, title):
    p = img.convert("RGB").resize((W, H))
    ImageDraw.Draw(p).rectangle([0, 0, W, BAR - 2], fill=(0, 0, 0))
    ImageDraw.Draw(p).text((6, 5), title, fill=(255, 255, 255), font=font)
    return p


src, out = Image.open(sys.argv[1]).convert("RGB"), sys.argv[2]
canvas = Image.new("RGB", (PAD + (W + PAD) * 5, PAD + (H + PAD) * 2), "white")
canvas.paste(panel(src, "Bersih (baseline)"), (PAD, PAD + (H + PAD) // 2))
for c, (kode, nama) in enumerate(JENIS):
    for r, level in enumerate(("mild", "severe")):
        im = panel(apply_degradation(src, kode, level), f"{nama} - {level}")
        canvas.paste(im, (PAD + (W + PAD) * (c + 1), PAD + (H + PAD) * r))
canvas.save(out)
