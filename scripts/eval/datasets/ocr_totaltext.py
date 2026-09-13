"""
Loader TotalText untuk task OCR, memakai **anotasi EVAL RESMI Rex-Omni**
(HuggingFace `Mountchicken/Rex-Omni-EvalData`, file
`_annotations/box_eval/TotalText.jsonl`) -- BUKAN parsing ulang dataset TotalText
asli (.mat MATLAB) sendiri.

Kenapa pakai anotasi resmi:
  1. Protokol & subset SAMA PERSIS dgn yang dipakai paper -> angka kita
     sebanding, bukan "mirip-mirip".
  2. File-nya sudah 300 baris (persis N=300 §7) -- tidak perlu sampling sendiri.
  3. Format `gt` = {teks: [[x1,y1,x2,y2]]} PIKSEL absolut -- cocok langsung dgn
     `SampleRef.ground_truth` yang sudah ada, tanpa struktur data baru.

⚠️ PENTING -- OCR di sini **BOX-based, BUKAN polygon**: anotasi resmi Rex-Omni utk
TotalText memakai box 4-angka. Ini BUKAN asumsi: listing API HF repo eval resmi
(2026-09-13) menunjukkan `_annotations/` cuma punya 4 folder -- `box_eval/`,
`point_eval/`, `keypoint_eval/`, `visual_prompt_eval/` -- **TIDAK ADA
`polygon_eval/`** sama sekali. Konsekuensinya matching pakai IoU box biasa
(`match_predictions`, sama spt Detection) -- **`polygon_iou()`/`shapely` TIDAK
DIPERLUKAN**, beda dari dugaan awal di Schema.md §6.1/§6.2 yang menyebut OCR pasti
polygon. Dicatat supaya tidak ada yang menambah dependency shapely tanpa perlu.

⚠️ "Kategori" di sini = **string teks itu sendiri** (mis. "BEST", "SELECTION"),
bukan nama kelas objek. Model TIDAK diberi tahu daftar teksnya (itu justru yang
harus ditemukan+dibaca) -- `sample.categories` dipakai HANYA di sisi metrik untuk
mencocokkan prediksi dgn GT per string teks, persis seperti eval resmi.

⚠️ NORMALISASI TEKS -- lihat `metrics.normalize_ocr_text()`. Field `task_name` di
file anotasi ini bernilai **"common_object_detection"** untuk 300/300 baris
(diverifikasi langsung, bukan ditebak walau namanya membingungkan untuk OCR),
sehingga `normalize_category_name()` resmi memakai cabang "lowercase + buang
karakter non-huruf". Kita ikut persis.

⚠️ SISA PERBEDAAN PROTOKOL vs eval resmi (SENGAJA, didokumentasikan -- bukan
kelalaian). Keduanya diterapkan SAMA RATA ke kelima model, jadi perbandingan
antar-model di Tabel A1/A2 tetap adil; yang tidak berlaku cuma pembandingan
angka absolut kita ke angka paper:
  1. **Pencocokan per-teks vs flatten.** `calculate_detection_metrics()` resmi
     MENGGABUNG semua box lintas teks sebelum matching, sehingga box yang teksnya
     salah-baca masih bisa "menang" mencocoki box GT milik kata LAIN. Di sini
     matching tetap PER string teks (box kata "stop" cuma boleh cocok GT "stop"),
     konsisten dgn protokol Detection/VP proyek ini (Schema.md §6.1) dan lebih
     ketat -- OCR menilai baca+lokasi, bukan lokasi saja.
  2. **Agregasi.** Resmi: rata-rata recall/precision PER GAMBAR lalu F1 harmonik.
     Kita: macro per kunci teks lintas seluruh subset, lewat `aggregate_f1()` yang
     sama dgn task lain (metopen-design.md §8.1).

⚠️ WORD-LEVEL vs PHRASE-LEVEL -- penting saat MENAFSIRKAN angka OCR di Tabel A1.
Anotasi TotalText ini **word-level**: 0 dari 2063 kunci GT mengandung spasi, jadi
"Thank You For Visiting" tersimpan sebagai 4 GT terpisah. Model generatif cenderung
menjawab **frasa**: prediksi resmi Rex-Omni sendiri 585 dari 1535 kunci berupa frasa
multi-kata. Setelah normalisasi, "thankyouforvisiting" tidak akan pernah cocok
dengan "thank"/"you"/"for"/"visiting" -- jadi F1 OCR yang rendah untuk SEMUA model
sebagian besar mencerminkan ketidakcocokan granularitas ini, BUKAN kegagalan
membaca teks. Ini karakteristik protokol resmi (yang juga cuma dapat F1 0.354 di
file ini), bukan bug harness; laporkan apa adanya dan jelaskan sebabnya.

Parser tiap model SENGAJA **tidak** memotong frasa jadi kata terakhir walaupun itu
akan menaikkan F1 -- lihat catatan anti-gaming di
`models/locate_anything.py::_parse_boxes_with_text`.

Angka rujukan (bukan angka paper): file anotasi ini kebetulan menyertakan field
`predict` berisi keluaran Rex-Omni sendiri (dalam bin 0-999; `x1y1x2y2`, BUKAN
yxyx -- diuji: mean best-IoU 0.381 utk xyxy vs 0.074 utk yxyx). Diproses ulang
lokal tanpa GPU: protokol resmi -> F1 0.354; protokol kita -> F1 0.182. Selisih
itu konsisten dgn 2 perbedaan di atas (protokol kita memang lebih ketat).
Dipakai sebagai sanity-check pipeline, JANGAN dikutip sbg "hasil paper".
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

from PIL import Image

from .base import SampleRef

_ROOT_CANDIDATES = [
    Path("/kaggle/input/vlm-edge-ocr-totaltext"),
    Path("/kaggle/input/datasets/dimaspashaakrilian/vlm-edge-ocr-totaltext"),
]


def _resolve_root() -> Path:
    for c in _ROOT_CANDIDATES:
        if c.exists():
            return c
    return _ROOT_CANDIDATES[0]


DEFAULT_ROOT = _resolve_root()


def load_samples(
    n_samples: int = 300,
    root: Path = DEFAULT_ROOT,
    seed: int = 42,
    offset: int = 0,
) -> Iterator[SampleRef]:
    """`seed` diterima demi keseragaman signature dgn loader lain, TAPI TIDAK
    dipakai mengacak: urutan sampel sengaja dibiarkan APA ADANYA sesuai file
    anotasi resmi -- itulah subset persis yang dipakai paper (mengacak ulang
    malah membuat subset kita beda dari mereka tanpa alasan)."""
    ann = root / "TotalText.jsonl"
    if not ann.exists():
        raise FileNotFoundError(
            f"Anotasi OCR tidak ditemukan di {ann}. Pastikan dataset Kaggle "
            f"'dimaspashaakrilian/vlm-edge-ocr-totaltext' sudah di-attach ke kernel. "
            f"Path yang dicoba: {[str(c) for c in _ROOT_CANDIDATES]}"
        )

    with open(ann, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]

    for row in rows[offset:offset + n_samples]:
        # image_path di anotasi resmi berbentuk "totaltext/imgNNN.jpg"
        image_path = root / row["image_path"]
        gt = {text: [tuple(b) for b in boxes] for text, boxes in row["gt"].items()}
        stem = Path(row["image_path"]).stem
        yield SampleRef(
            sample_id=f"totaltext_{stem}",
            categories=sorted(gt.keys()),
            ground_truth=gt,
            load_image=lambda p=image_path: Image.open(p).convert("RGB"),
        )
