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
     sama dgn task lain (desain-penelitian.md §8.1).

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
import os
from pathlib import Path

from PIL import Image

from .base import SampleRef

# [2026-09-26] Kandidat Colab ditambahkan (pola sama dgn coco_detection.py) --
# di Colab dataset tidak ter-mount, harus diunduh dulu lewat `kaggle datasets
# download`. Override manual: env TOTALTEXT_ROOT.
# [2026-10-18] Run B1-B24 gagal TOTAL di 6 skenario OCR: kandidat lama hanya
# mencoba gaya lama (slug polos + owner LAMA dimaspashaakrilian), padahal dataset
# skrg di nxtirfan & gaya mount bisa berbeda antar era. Tambah kandidat owner
# baru + penemuan glob (cari TotalText.jsonl di seluruh /kaggle/input) supaya
# kebal terhadap perubahan struktur mount Kaggle.
_ROOT_CANDIDATES = [
    Path("/kaggle/input/vlm-edge-ocr-totaltext"),
    Path("/kaggle/input/datasets/dimaspashaakrilian/vlm-edge-ocr-totaltext"),
    Path("/kaggle/input/datasets/nxtirfan/vlm-edge-ocr-totaltext"),
    Path("/kaggle/input/nxtirfan-vlm-edge-ocr-totaltext"),
    Path("/content/totaltext"),
]


def _discover_candidates() -> list[Path]:
    """Kandidat eksplisit + hasil scan glob /kaggle/input/**/TotalText.jsonl."""
    out = list(_ROOT_CANDIDATES)
    base = Path("/kaggle/input")
    if base.is_dir():
        try:
            for ann in base.glob("**/TotalText.jsonl"):
                p = ann.parent
                if p not in out:
                    out.append(p)
        except OSError:
            pass
    return out


def _resolve_root() -> Path:
    env = os.environ.get("TOTALTEXT_ROOT", "").strip()
    if env:
        return Path(env)
    # [2026-10-17] Dataset yg diunggah via CLI Kaggle tak bisa memuat folder apa
    # adanya -> folder `totaltext` boleh berbentuk totaltext.zip; ekstrak sekali
    # ke /tmp lalu pakai (jsonl ikut disalin). Struktur lama (folder nyata)
    # tetap diprioritaskan.
    fallback: Path | None = None
    for c in _discover_candidates():
        if not c.exists():
            continue
        fallback = fallback or c
        has_ann = (c / "TotalText.jsonl").exists()
        if has_ann and (c / "totaltext").is_dir():
            return c
        z = c / "totaltext.zip"
        if has_ann and z.exists():
            dst = Path("/tmp/vlm-ocr-totaltext")
            if not (dst / "totaltext").is_dir() or not (dst / "TotalText.jsonl").exists():
                import shutil
                import zipfile
                dst.mkdir(parents=True, exist_ok=True)
                with zipfile.ZipFile(z) as zf:
                    zf.extractall(dst)
                shutil.copy2(c / "TotalText.jsonl", dst / "TotalText.jsonl")
            return dst
    return fallback or _ROOT_CANDIDATES[0]


DEFAULT_ROOT = _resolve_root()


MAX_PIXELS = 1_048_576
"""Batas resolusi input (1 megapiksel, mis. 1024x1024). Gambar yang lebih besar
di-resize proporsional, DAN koordinat ground-truth-nya ikut diskalakan.

⚠️ [BARU 2026-09-13] Ini BUKAN optimasi sukarela -- ditambahkan setelah kegagalan
NYATA di Fase A kernel v10: 49 dari 300 sampel A4 (rex-omni/ocr) mati
`torch.OutOfMemoryError` di vision encoder (`F.scaled_dot_product_attention`,
minta alokasi 6.14 GiB pada GPU 15.89 GiB). Penyebabnya ukuran gambar, bukan
gambar yang rusak -- pemisahannya bersih total: SEMUA yang berhasil <=1.328.640
piksel, SEMUA yang OOM >=1.425.000 piksel (terbesar 17.915.904 piksel ~ 18 MP).
Masalah ini tidak pernah muncul di Detection/Pointing/VP karena COCO val2017
maksimal 640px; TotalText jauh lebih besar.

Kenapa 1 MP dan bukan pas di batas OOM (~1.4 juta piksel):
  1. Ambang 1.4 juta itu milik SATU kombinasi GPU+model (T4 16GB + vision encoder
     Qwen2.5-VL). Menyetel cap persis di situ berarti menyetel ke batas empiris
     yang akan bergeser untuk model lain -- Qwen2.5-VL, InternVL2, LocateAnything
     belum dijalankan saat cap ini dibuat, dan satu OOM lagi = satu skenario GPU
     terbuang lagi. 1 MP memberi margin.
  2. Skripsi ini soal deployment EDGE (Jetson Nano). Gambar yang butuh 6 GiB
     memori atensi di T4 16GB jelas di luar jangkauan perangkat target, jadi
     membatasi resolusi input adalah batasan deployment yang REALISTIS, bukan
     akal-akalan menghindari error.

Kenapa ini TIDAK merusak metrik: IoU **invarian terhadap penskalaan seragam** --
prediksi dan ground-truth sama-sama berada di ruang koordinat yang sudah
diskalakan, jadi nilai IoU (dan karenanya TP/FP/FN, precision, recall, F1)
identik dengan hasil di ruang asli. Yang berubah hanya apa yang DILIHAT model,
dan itu berubah SAMA RATA untuk kelima model (§2.1 kesetaraan) karena
penskalaan dilakukan di loader, bukan di adapter masing-masing.
"""


def _fit_to_budget(image: "Image.Image", max_pixels: int) -> tuple["Image.Image", float]:
    """-> (gambar, faktor_skala). Faktor 1.0 kalau gambar sudah cukup kecil."""
    w, h = image.size
    if w * h <= max_pixels:
        return image, 1.0
    scale = (max_pixels / (w * h)) ** 0.5
    new_size = (max(1, int(w * scale)), max(1, int(h * scale)))
    return image.resize(new_size, Image.LANCZOS), scale


_img_index_cache: dict[str, dict[str, Path]] = {}


def _image_index(root: Path) -> dict[str, Path]:
    """[2026-10-18] Index nama-file -> path absolut, dibangun sekali per root.

    Run #1 & #2: 6 skenario OCR (B4/B8/B12/B16 + 2 percobaan lama) GAGAL semua
    `FileNotFoundError: .../totaltext/img627.jpg`. Penyebab: dataset nxtirfan
    mengemas gambar di `totaltext/totaltext/imgNNN.jpg` (level dobel), sedangkan
    anotasi merujuk `totaltext/imgNNN.jpg` -- path literal tak pernah ada.
    `img627.jpg` TERVERIFIKASI ada di level dobel (unduh `kaggle datasets download
    -f`). rglob sekali (300 file, murah) lalu resolve per-sampel lewat index ini."""
    key = str(root)
    idx = _img_index_cache.get(key)
    if idx is None:
        idx = {}
        try:
            for p in root.rglob("*.jpg"):
                idx.setdefault(p.name, p)
        except OSError:
            pass
        _img_index_cache[key] = idx
    return idx


def _resolve_image(root: Path, rel: str) -> Path:
    """Path literal dulu; bila tak ada, cari nama filenya di mana pun dalam root."""
    p = root / rel
    if p.exists():
        return p
    hit = _image_index(root).get(Path(rel).name)
    if hit is not None and hit.exists():
        return hit
    raise FileNotFoundError(
        f"Gambar TotalText tidak ditemukan: {p} (dan tak ada di index {root}) "
        f"-- struktur mount tak dikenal"
    )


def load_samples(
    n_samples: int = 300,
    root: Path = DEFAULT_ROOT,
    seed: int = 42,
    offset: int = 0,
    max_pixels: int = MAX_PIXELS,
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
        # image_path di anotasi resmi berbentuk "totaltext/imgNNN.jpg".
        # [2026-10-18] _resolve_image: fallback index bila dataset mengemas gambar
        # di level dobel (totaltext/totaltext/...) -- tanpa ini 6 skenario OCR
        # gagal sebelum mencapai SATU pun sampel (error terjadi saat iterasi
        # generator, di LUAR try per-sampel run_eval -> unload pun terlewat).
        image_path = _resolve_image(root, row["image_path"])
        stem = Path(row["image_path"]).stem

        # Faktor skala dihitung dari UKURAN FILE saja (tanpa mendekode seluruh
        # gambar): Image.open() malas -- `.size` tersedia dari header. Penting
        # karena loader ini generator yang dipanggil untuk 300 gambar sekaligus,
        # sedangkan piksel aslinya baru dibaca saat load_image() dipanggil.
        with Image.open(image_path) as probe:
            ow, oh = probe.size
        scale = 1.0 if ow * oh <= max_pixels else (max_pixels / (ow * oh)) ** 0.5

        # Ground-truth ikut diskalakan supaya berada di ruang koordinat yang SAMA
        # dengan gambar yang dilihat model. IoU invarian terhadap penskalaan
        # seragam, jadi angka metriknya tidak berubah -- lihat MAX_PIXELS.
        gt = {
            text: [tuple(v * scale for v in b) for b in boxes]
            for text, boxes in row["gt"].items()
        }

        def _load(p=image_path, mp=max_pixels):
            return _fit_to_budget(Image.open(p).convert("RGB"), mp)[0]

        yield SampleRef(
            sample_id=f"totaltext_{stem}",
            categories=sorted(gt.keys()),
            ground_truth=gt,
            load_image=_load,
        )
