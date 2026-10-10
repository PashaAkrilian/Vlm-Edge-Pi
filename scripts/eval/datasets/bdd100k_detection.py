"""
Loader BDD100K untuk task Detection -- domain NAVIGASI jalan raya, bertingkat (strata) cuaca × waktu.
Ditambahkan 2026-10-08 (A-fix; rencana makalah special issue VP-NAV, lihat docs/riset/desain-penelitian.md §14.1).

KENAPA: CFP VP-NAV menyebut "poor lighting, adverse weather, occlusions" dan perception untuk navigasi; COCO/VisDrone/
Brain/HAM/Carparts tidak mewakilinya. BDD100K membawa atribut `weather`, `timeofday`, `scene` per gambar dan atribut
`occluded`/`truncated` per kotak -- dipakai juga oleh studi IVC 2026 (HBMF-YOLO) sehingga sebanding.

SUMBER (diverifikasi 2026-10-08 dengan unduhan berkas tunggal lewat API Kaggle):
  - LABEL: rilis resmi `bdd100k_labels_release/.../bdd100k_labels_images_{train,val}.json` (dari cermin `solesensei/solesensei_bdd100k`);
    dibaca SEKALI secara streaming oleh `freeze_selection()` dan GT terpilih dibekukan di repo -> kernel TIDAK perlu label.
  - GAMBAR: cermin **`awsaf49/bdd100k-dataset`** (`bdd100k/bdd100k/images/100k/{train,val,test}/<name>`, 1280x720; byte-identik dgn
    cermin solesensei pada gambar val yang dibandingkan). ⚠️ Cermin `solesensei` TIDAK lengkap: val ada, tetapi 0 dari 24 gambar train
    terpilih ada di jalur standar (dan ada subfolder aneh `train/testA`, `test/trainB`) -> JANGAN dipakai untuk gambar train.
    Cermin `marquis03/bdd100k` juga tidak memuat gambar train terpilih (0/8); `a7madmostafa/bdd100k-yolo` memuatnya (8/8, jalur beda).
  ⚠️ Lisensi/syarat penggunaan: verifikasi di situs resmi BDD100K sebelum menerbitkan (sumber sekunder menyebut non-komersial).

DESAIN SAMPEL (pra-registrasi, ditetapkan SEBELUM menjalankan model apa pun pada domain ini):
  6 strata × `n_samples/6` gambar. Populasi strata = gabungan train+val (foggy hanya 143 gambar di seluruh dataset):
    clear_day (clear/daytime)    clear_night (clear/night)    clear_dawndusk (clear/dawn-dusk)
    rainy_day (rainy/daytime)    snowy_day (snowy/daytime)    foggy_any (foggy, semua waktu; 143 gambar)
  Model zero-shot (tidak dilatih pada BDD), jadi memakai gambar split train sama sahnya dengan val.
  Pengacakan: sort (split, nama) -> random.Random(seed).shuffle -> slice [offset : offset+per_strata] (POLA SAMA dgn
  _domain.select; `offset` berlaku PER STRATA agar blok dev/uji dapat disjoint). Urutan keluaran = round-robin antar strata,
  sehingga eksekusi yang terpotong anggaran waktu tetap mencakup semua strata secara merata.

SELEKSI DIBEKUKAN: label train ±778 MB; menguraikannya di tiap kernel boros dan memori-berat. Daftar sampel (uji: 50/strata
offset 0; validasi: 10/strata offset 50, seed 42) dibangun SEKALI oleh `freeze_selection()` (streaming, memori kecil) ke
`bdd100k_selection_frozen.json` yang ikut di-commit -- itu artefak pra-registrasi (daftar sampel terkunci sebelum ada hasil).
`load_samples` memakai berkas beku bila blok yang diminta ada; selain itu jatuh kembali ke label JSON (hasil identik).

PROTOKOL SAMA DENGAN DOMAIN LAIN: daftar kategori per gambar = kategori yang ADA di ground-truth (oracle, seperti Rex-Omni
resmi); kotak `box2d` saja (garis lajur/area mengemudi bukan kotak dan diabaikan); kotak berukuran nol dibuang.
Nama kategori utk prompt: nama resmi BDD kecuali dua yang dibuat alami -- "motor" -> "motorcycle", "bike" -> "bicycle"
(berlaku SAMA utk semua model; pola yang sama dgn VisDrone).

ANALISIS LANJUTAN (offline): `sample_id` memuat kode strata, split, dan nama berkas
(`bdd100k_<strata>_<split>_<stem>`), sehingga atribut `scene`/`occluded`/`truncated` per kotak dapat digabung kembali dari
label JSON tanpa inferensi baru. Urutan kotak GT per kategori = urutan di JSON setelah buang kotak berukuran nol.
"""

from __future__ import annotations

import io
import json
import os
import random
import tempfile
import zipfile
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

from ._domain import cache_root, capped_loader, fit_scale, scale_boxes
from .base import SampleRef

LABEL_REL = "bdd100k_labels_release/bdd100k/labels/bdd100k_labels_images_{split}.json"
IMG_REL = "bdd100k/bdd100k/images/100k/{split}/{name}"
_ROOT_CANDIDATES = [
    Path("/kaggle/input/bdd100k-dataset"),
    Path("/kaggle/input/datasets/awsaf49/bdd100k-dataset"),
    Path("/kaggle/input/solesensei_bdd100k"),                      # cadangan: hanya val yang lengkap
    Path("/kaggle/input/datasets/solesensei/solesensei_bdd100k"),
]
SPLITS = ("val", "train")
FROZEN_PATH = Path(__file__).with_name("bdd100k_selection_frozen.json")
FROZEN_BLOCKS = (("test", 50, 0), ("val", 10, 50))   # (nama, gambar per strata, offset per strata)

PROMPT_NAME = {"motor": "motorcycle", "bike": "bicycle"}
DETECTION_CLASSES = {"traffic sign", "traffic light", "car", "rider", "motor", "person", "bus", "truck", "bike", "train"}

# (kode, weather, timeofday); timeofday None = semua waktu
STRATA: list[tuple[str, str, str | None]] = [
    ("clear_day", "clear", "daytime"),
    ("clear_night", "clear", "night"),
    ("clear_dawndusk", "clear", "dawn/dusk"),
    ("rainy_day", "rainy", "daytime"),
    ("snowy_day", "snowy", "daytime"),
    ("foggy_any", "foggy", None),
]


def _resolve_root() -> Path:
    env = os.environ.get("BDD100K_ROOT", "").strip()
    if env:
        return Path(env)
    for c in _ROOT_CANDIDATES:
        if c.exists():
            return c
    return _ROOT_CANDIDATES[0]   # pesan galat tetap informatif


def _frozen_path() -> Path:
    env = os.environ.get("BDD100K_FROZEN", "").strip()
    return Path(env) if env else FROZEN_PATH


def _stratum_of(attrs: dict) -> str | None:
    for code, weather, tod in STRATA:
        if attrs.get("weather") == weather and (tod is None or attrs.get("timeofday") == tod):
            return code
    return None


def _boxes_of(labels: list[dict]) -> dict[str, list[tuple[float, float, float, float]]]:
    gt: dict[str, list[tuple[float, float, float, float]]] = defaultdict(list)
    for lab in labels:
        b = lab.get("box2d")
        cat = lab.get("category")
        if not b or cat not in DETECTION_CLASSES:
            continue
        x1, y1, x2, y2 = float(b["x1"]), float(b["y1"]), float(b["x2"]), float(b["y2"])
        if x2 <= x1 or y2 <= y1:
            continue
        gt[PROMPT_NAME.get(cat, cat)].append((x1, y1, x2, y2))
    return dict(gt)


def _open_labels(root: Path, split: str):
    """Buka label JSON sebagai aliran teks. Cermin Kaggle menyimpan `.json` biasa; unduhan berkas tunggal lewat API berupa
    `.json.zip` -- keduanya didukung (zip dialirkan, tidak diekstrak ke disk)."""
    path = root / LABEL_REL.format(split=split)
    if path.exists():
        return open(path, encoding="utf-8")
    zpath = Path(str(path) + ".zip")
    if zpath.exists():
        zf = zipfile.ZipFile(zpath)
        return io.TextIOWrapper(zf.open(zf.namelist()[0]), encoding="utf-8")
    raise FileNotFoundError(f"Label BDD100K tidak ditemukan: {path} (lampirkan solesensei/solesensei_bdd100k)")


def iter_json_array(f, chunk_bytes: int = 1 << 24) -> Iterator[dict]:
    """Urai larik JSON besar (label train ±778 MB) rekaman demi rekaman dengan memori kecil (`json.load` butuh ±6 GB).
    `f` = objek berkas TEKS yang terbuka (ditutup oleh pemanggil)."""
    dec = json.JSONDecoder()
    buf, pos, eof = "", 0, False
    while "[" not in buf:                      # lompat ke '[' pembuka
        chunk = f.read(chunk_bytes)
        if not chunk:
            return
        buf += chunk
    pos = buf.index("[") + 1
    while True:
        while pos < len(buf) and buf[pos] in " \t\r\n,":
            pos += 1
        if pos >= len(buf):
            chunk = f.read(chunk_bytes)
            if not chunk:
                return
            buf, pos = buf[pos:] + chunk, 0
            continue
        if buf[pos] == "]":
            return
        try:
            obj, end = dec.raw_decode(buf, pos)
        except json.JSONDecodeError:
            if eof:
                raise
            chunk = f.read(chunk_bytes)
            if chunk:
                buf, pos = buf[pos:] + chunk, 0
            else:
                eof = True
            continue
        yield obj
        pos = end


def index_population(root: Path) -> dict[str, list[tuple[str, str]]]:
    """Lintasan 1 -- {kode_strata: [(split, nama_berkas)]} untuk gambar yang punya >=1 kotak sah. Tanpa menyimpan GT."""
    idx: dict[str, list[tuple[str, str]]] = {code: [] for code, _, _ in STRATA}
    for split in SPLITS:
        with _open_labels(root, split) as f:
            for rec in iter_json_array(f):
                code = _stratum_of(rec.get("attributes") or {})
                if code is not None and _boxes_of(rec.get("labels") or []):
                    idx[code].append((split, rec["name"]))
    return idx


def select_names(idx: dict[str, list[tuple[str, str]]], per_stratum: int, seed: int, offset: int) -> dict[str, list[tuple[str, str]]]:
    """Pola _domain.select per strata: sort -> shuffle(seed) -> slice. Populasi tak cukup -> galat KERAS."""
    chosen = {}
    for code, items in idx.items():
        ordered = sorted(items)
        random.Random(seed).shuffle(ordered)
        part = ordered[offset:offset + per_stratum]
        if len(part) < per_stratum:
            raise ValueError(
                f"Populasi strata '{code}' tidak cukup: offset={offset} + n={per_stratum} melebihi {len(ordered)} gambar "
                f"-- jangan diam-diam kurangi n (kesetaraan N lintas domain).")
        chosen[code] = part
    return chosen


def fetch_gt(root: Path, wanted: set[tuple[str, str]]) -> dict[tuple[str, str], dict]:
    """Lintasan 2 -- GT hanya untuk gambar terpilih."""
    out: dict[tuple[str, str], dict] = {}
    for split in SPLITS:
        need = {n for s, n in wanted if s == split}
        if not need:
            continue
        with _open_labels(root, split) as f:
            for rec in iter_json_array(f):
                if rec["name"] in need:
                    out[(split, rec["name"])] = _boxes_of(rec.get("labels") or [])
                    if len([k for k in out if k[0] == split]) >= len(need):
                        break
    missing = wanted - set(out)
    if missing:
        raise RuntimeError(f"{len(missing)} gambar terpilih tidak ditemukan saat mengambil GT (contoh {sorted(missing)[:2]})")
    return out


def _compute_blocks(root: Path, blocks, seed: int) -> tuple[dict, dict]:
    idx = index_population(root)
    picks = {name: select_names(idx, per, seed, off) for name, per, off in blocks}
    wanted = {sn for p in picks.values() for items in p.values() for sn in items}
    gt = fetch_gt(root, wanted)
    sel = {name: {code: [[s, n, {c: [list(b) for b in bx] for c, bx in gt[(s, n)].items()}] for s, n in items]
                  for code, items in p.items()} for name, p in picks.items()}
    return sel, {c: len(v) for c, v in idx.items()}


def freeze_selection(root: Path, out_path: Path | None = None, seed: int = 42, blocks=FROZEN_BLOCKS) -> Path:
    """Bangun & simpan seleksi beku (streaming). Jalankan SEKALI, commit berkasnya SEBELUM ada hasil model (artefak pra-registrasi)."""
    sel, sizes = _compute_blocks(root, blocks, seed)
    out_path = out_path or _frozen_path()
    doc = {"version": 1, "seed": seed, "source": "solesensei/solesensei_bdd100k (label train+val)",
           "strata": [c for c, _, _ in STRATA], "population_sizes": sizes,
           "blocks": {name: {"per_stratum": per, "offset": off, "samples": sel[name]} for name, per, off in blocks}}
    out_path.write_text(json.dumps(doc, separators=(",", ":")))
    return out_path


def _load_frozen(per_stratum: int, seed: int, offset: int) -> dict | None:
    p = _frozen_path()
    if not p.exists():
        return None
    doc = json.loads(p.read_text())
    if doc.get("seed") != seed:
        return None
    for blk in doc["blocks"].values():
        if blk["per_stratum"] == per_stratum and blk["offset"] == offset:
            return {code: [(s, n, {c: [tuple(b) for b in bx] for c, bx in gt.items()}) for s, n, gt in items]
                    for code, items in blk["samples"].items()}
    return None


def _cached_selection(root: Path, per_stratum: int, seed: int, offset: int) -> dict:
    frozen = _load_frozen(per_stratum, seed, offset)
    if frozen is not None:
        return frozen
    cache = cache_root() / f"bdd100k_sel_s{seed}_p{per_stratum}_o{offset}.json"
    if cache.exists():
        try:
            raw = json.loads(cache.read_text())
            return {code: [(a, b, {c: [tuple(x) for x in bx] for c, bx in gt.items()}) for a, b, gt in items]
                    for code, items in raw.items()}
        except Exception:
            pass   # cache rusak -> bangun ulang
    idx = index_population(root)
    names = select_names(idx, per_stratum, seed, offset)
    gt = fetch_gt(root, {sn for items in names.values() for sn in items})
    chosen = {code: [(s, n, gt[(s, n)]) for s, n in items] for code, items in names.items()}
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=cache.parent, suffix=".tmp")
        with os.fdopen(fd, "w") as f:
            json.dump(chosen, f)
        os.replace(tmp, cache)
    except Exception:
        pass       # cache hanya optimisasi
    return chosen


def load_samples(n_samples: int = 300, root: Path | None = None, seed: int = 42, offset: int = 0) -> Iterator[SampleRef]:
    """`n_samples` = TOTAL (harus habis dibagi jumlah strata, 6). `offset` = indeks awal PER STRATA."""
    if n_samples % len(STRATA) != 0:
        raise ValueError(f"n_samples={n_samples} harus kelipatan {len(STRATA)} (jumlah strata BDD100K)")
    per = n_samples // len(STRATA)
    root = root or _resolve_root()
    chosen = _cached_selection(root, per, seed, offset)
    for i in range(per):                       # round-robin antar strata
        for code, _, _ in STRATA:
            split, name, gt = chosen[code][i]
            image_path = root / IMG_REL.format(split=split, name=name)
            if not image_path.exists():
                raise FileNotFoundError(f"Gambar BDD100K tidak ada: {image_path}")
            stem = name.rsplit(".", 1)[0]
            yield SampleRef(
                sample_id=f"bdd100k_{code}_{split}_{stem}",
                categories=sorted(gt),
                ground_truth=scale_boxes(gt, fit_scale(image_path)),
                load_image=capped_loader(image_path),
            )
