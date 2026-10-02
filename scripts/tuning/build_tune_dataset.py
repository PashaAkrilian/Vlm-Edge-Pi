#!/usr/bin/env python3
"""Pembangun dataset latih campuran 5 domain untuk TUNING SEIMBANG (keputusan K5, 2026-10-01).

Tujuan: data latih IDENTIK untuk semua model (Rex-Omni, Qwen2.5-VL, YOLO-World) dan BEBAS
kebocoran terhadap 300 sampel evaluasi yang sama dengan Fase A (perbandingan before/after
berpasangan). Hanya dijalankan LOKAL/offline (bukan di kernel Kaggle) -- hasilnya (manifes +
gambar) diunggah sbg Kaggle dataset kecil, jadi kernel latih tidak perlu mengunduh COCO/VisDrone penuh.

Prinsip anti-kebocoran per domain (semuanya DIVERIFIKASI audit di akhir, bukan diasumsikan):
  COCO      latih = train2017 (split resmi terpisah dari val2017 tempat sampel eval)
  Brain     populasi eval = train+val digabung (1.101) -> latih = irisan [300:] dari urutan acak
            ber-seed yang SAMA dgn eval (datasets._domain.select). ⚠️ TERPISAH menurut id TIDAK CUKUP
            (temuan 2026-10-01): 38% kandidat berasal dari PEMINDAIAN YANG SAMA dgn gambar eval
            (nama NNNNN_MMM = pemindaian_irisan; irisan bersebelahan berkorelasi 0,999) -> dibuang
            lewat (a) prefiks pemindaian yang sama, (b) korelasi thumbnail, (c) dHash 256-bit.
            Sisa risiko: ~separuh nama berkas tak berpola pemindaian -> independensi pasien tak
            bisa diverifikasi sepenuhnya (keterbatasan, dicatat di laporan).
  HAM10000  1 gambar/lesi di populasi loader -> irisan [300:] = lesi BERBEDA dari lesi eval
  Carparts  eval = val; split train bawaan BOCOR (98% stem val ada di train: varian augmentasi
            Roboflow) -> latih HANYA dari gambar train yang stem-nya TIDAK ada di val maupun test
  VisDrone  latih = DET-train resmi (rekaman berbeda dari val); gambar dgn > MAX_BOX (70) kotak dibuang
            (jawaban VLM generatif ±40 token/kotak -> batas memori GPU; lihat --max-box). Akibatnya latih lebih
            jarang (rata-rata 35 kotak) daripada eval (median 65): keterbatasan yang dicatat.
  Semua     gambar yang MIRIP gambar eval mana pun dibuang (jaring pengaman utk kembaran yang lolos dari
            nama berkas): korelasi thumbnail 32x32 >= CORR_MIN[domain] ATAU jarak dHash 256-bit <= DH_MAX

Konvensi GT = loader evaluasi (scripts/eval/datasets/*) PERSIS: loader yang sama dipanggil, jadi
nama kategori, penyaringan kelas, penurunan kotak dari masker (HAM) dan pembatas gambar 1 MP
(capped_loader) identik. Gambar disimpan sebagai JPEG q95 dalam ukuran SETELAH pembatas; kotak GT
dalam piksel gambar yang disimpan.

Pakai:  python scripts/tuning/build_tune_dataset.py --out ~/.cache/vlm-edge/tune-data   (bawaan --max-box 70)
        python scripts/tuning/build_tune_dataset.py --out ... --audit-only
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import urllib.request
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts/eval"))     # HANYA skrip offline ini -- JANGAN diimpor oleh skrip latih
                                                    # (paket `datasets` lokal menutupi pustaka HF `datasets`).
from datasets import (brain_tumor_detection as brain, carparts_detection as carparts,  # noqa: E402
                      coco_detection as coco, ham10000_detection as ham, visdrone_detection as visdrone)
from datasets._domain import ensure_zip  # noqa: E402

SEED = 42
N_EVAL = 300                 # sampel evaluasi Fase A (offset 0)
DH_MAX = 10                  # jarak Hamming dHash 256-bit <= ini = nyaris identik
CORR_MIN = {"brain_tumor": 0.97}   # ambang korelasi thumbnail; MRI berlatar hitam punya dasar korelasi ~0,94
CORR_DEFAULT = 0.98
SCAN_RE = re.compile(r"^(\d{5})_\d+$")   # nama Brain Tumor 'NNNNN_MMM' = pemindaian NNNNN, irisan MMM
CACHE = Path.home() / ".cache" / "vlm-edge"
COCO_ROOT = CACHE / "coco2017"
HAM_ROOT = CACHE / "ham10000"
BRAIN_ROOT = CACHE / "datasets" / "brain-tumor"
CARPARTS_ROOT = CACHE / "datasets" / "carparts-seg"
VISDRONE_TRAIN_URL = "https://github.com/ultralytics/assets/releases/download/v0.0.0/VisDrone2019-DET-train.zip"
DOMAINS = ["coco", "brain_tumor", "ham10000", "carparts", "visdrone"]
STEM_RE = re.compile(r"\.rf\.[0-9a-f]{32}$")


# ── tanda-tangan visual ──────────────────────────────────────────────────────────
def signature(img: Image.Image) -> tuple[np.ndarray, np.ndarray]:
    """(thumbnail 32x32 abu-abu, rata-rata dikurangi & dinormalkan -> 1024-d ; dHash 16x16 = 256 bit)."""
    g = img.convert("L")
    a = np.asarray(g.resize((32, 32), Image.LANCZOS), dtype=np.float32).flatten()
    a -= a.mean()
    h = np.asarray(g.resize((17, 16), Image.LANCZOS), dtype=np.int16)
    return a / (np.linalg.norm(a) + 1e-6), (h[:, 1:] > h[:, :-1]).flatten()


class EvalIndex:
    """Tanda-tangan 300 gambar eval -> cek kemiripan kandidat."""

    def __init__(self, sigs: list[tuple[np.ndarray, np.ndarray]]):
        self.T = np.stack([s[0] for s in sigs])
        self.H = np.stack([s[1] for s in sigs])

    def nearest(self, sig: tuple[np.ndarray, np.ndarray]) -> tuple[float, int]:
        """(korelasi maks, jarak Hamming dHash min) ke gambar eval mana pun."""
        return float((self.T @ sig[0]).max()), int((self.H != sig[1]).sum(1).min())

    def similar(self, sig, domain: str) -> str | None:
        c, hd = self.nearest(sig)
        if c >= CORR_MIN.get(domain, CORR_DEFAULT):
            return "korelasi"
        if hd <= DH_MAX:
            return "dhash"
        return None


def scan_of(domain: str, sample_id: str) -> str | None:
    """Brain Tumor: id pemindaian dari nama 'NNNNN_MMM'; domain lain / nama tak berpola -> None."""
    if domain != "brain_tumor":
        return None
    m = SCAN_RE.match(sample_id.split("_", 2)[2])
    return m.group(1) if m else None


# ── COCO: gambar sesuai kebutuhan + anotasi ramping (RAM mesin ini hanya 5 GB) ───────
def ensure_coco_image(split: str, image_id: int) -> None:
    f = COCO_ROOT / split / f"{image_id:012d}.jpg"
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".part")
        urllib.request.urlretrieve(f"http://images.cocodataset.org/{split}/{image_id:012d}.jpg", tmp)
        tmp.rename(f)


def ensure_slim_coco() -> Path:
    """instances_train2017.json (470 MB) penuh memuat >3 GB RAM saat json.load -> bentuk berkas RAMPING
    berskema sama (hanya bidang yang dipakai loader: images{id,file_name,width,height},
    annotations{id,image_id,category_id,bbox,iscrowd}, categories) lewat pembacaan streaming."""
    root = CACHE / "coco2017_slim"
    dst = root / "annotations" / "instances_train2017.json"
    if not dst.exists():
        import ijson                                       # hanya dibutuhkan sekali, utk membuat berkas ramping
        src = COCO_ROOT / "annotations" / "instances_train2017.json"
        print("[coco] membuat anotasi ramping train2017 (streaming) ...", flush=True)

        def stream(prefix):
            with open(src, "rb") as f:
                yield from ijson.items(f, prefix, use_float=True)
        slim = {"images": [{k: im[k] for k in ("id", "file_name", "width", "height")} for im in stream("images.item")],
                "annotations": [{k: a[k] for k in ("id", "image_id", "category_id", "bbox", "iscrowd")}
                                for a in stream("annotations.item")],
                "categories": [{"id": c["id"], "name": c["name"]} for c in stream("categories.item")]}
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_suffix(".part")
        tmp.write_text(json.dumps(slim))
        tmp.rename(dst)
        print(f"[coco] ramping: {len(slim['images'])} gambar, {len(slim['annotations'])} anotasi", flush=True)
    link = root / "train2017"
    if not link.exists():
        (COCO_ROOT / "train2017").mkdir(parents=True, exist_ok=True)
        link.symlink_to(COCO_ROOT / "train2017")
    return root


def fix_id(domain: str, sample_id: str) -> str:
    """COCO/Carparts/VisDrone: loader menamai sampel latih dgn awalan split 'val' (nama dikunci utk
    evaluasi) -> beri nama jujur. Brain/HAM TIDAK diubah (token split Brain sudah akurat)."""
    if domain not in ("coco", "carparts", "visdrone"):
        return sample_id
    return sample_id.replace("coco_val2017_", "coco_train2017_", 1).replace("_val_", "_train_", 1)


# ── sampel evaluasi (PERSIS Fase A: offset 0, seed 42, n=300) ─────────────────────
def eval_loader(domain: str):
    if domain == "coco":
        def it():
            for s in coco.load_samples(N_EVAL, root=COCO_ROOT, split="val2017", seed=SEED, offset=0):
                ensure_coco_image("val2017", int(s.sample_id.rsplit("_", 1)[1]))
                yield s
        return it()
    return {"brain_tumor": lambda: brain.load_samples(N_EVAL, root=BRAIN_ROOT, seed=SEED, offset=0),
            "ham10000": lambda: ham.load_samples(N_EVAL, root=HAM_ROOT, seed=SEED, offset=0),
            "carparts": lambda: carparts.load_samples(N_EVAL, root=CARPARTS_ROOT, seed=SEED, offset=0),
            "visdrone": lambda: visdrone.load_samples(N_EVAL, seed=SEED, offset=0)}[domain]()


def eval_info(domain: str) -> dict:
    """ids + indeks kemiripan dari 300 sampel evaluasi."""
    ids, sigs = [], []
    for s in eval_loader(domain):
        ids.append(s.sample_id)
        sigs.append(signature(s.load_image()))
    assert len(ids) == N_EVAL, (domain, len(ids))
    scans = {scan_of(domain, i) for i in ids} - {None}
    return {"ids": ids, "index": EvalIndex(sigs), "scans": scans}


# ── kandidat latih per domain ────────────────────────────────────────────────────
def base_stem(stem: str) -> str:
    return STEM_RE.sub("", stem)


def _symlink_view(view: Path, pairs: list[tuple[Path, Path]], lab_dir: str, img_dir: str) -> None:
    for sub in (lab_dir, img_dir):
        (view / sub).mkdir(parents=True, exist_ok=True)
    for lab, img in pairs:
        for src, sub in ((lab, lab_dir), (img, img_dir)):
            dst = view / sub / src.name
            if not dst.exists():
                dst.symlink_to(src)


def candidates(domain: str, want: int, max_box: int, workdir: Path):
    """-> (iterator SampleRef, info dict). `want` = jumlah kandidat yang diminta (sudah + cadangan)."""
    info: dict = {}
    if domain == "coco":
        slim = ensure_slim_coco()
        def it():
            for s in coco.load_samples(want, root=slim, split="train2017", seed=SEED, offset=0):
                ensure_coco_image("train2017", int(s.sample_id.rsplit("_", 1)[1]))
                yield s
        return it(), info
    if domain == "brain_tumor":
        pool = 1101 - N_EVAL                      # populasi eval = train+val berlabel (1.101), diverifikasi 2026-09-27
        info["pool"] = pool
        return brain.load_samples(min(want, pool), root=BRAIN_ROOT, seed=SEED, offset=N_EVAL), info
    if domain == "ham10000":
        info["pool"] = 7470 - N_EVAL
        return ham.load_samples(want, root=HAM_ROOT, seed=SEED, offset=N_EVAL), info
    if domain == "carparts":
        banned = {base_stem(p.stem) for sp in ("val", "test") for p in (CARPARTS_ROOT / "images" / sp).glob("*.jpg")}
        pairs = []
        for lab in sorted((CARPARTS_ROOT / "labels" / "train").glob("*.txt")):
            if base_stem(lab.stem) in banned:
                continue
            img = CARPARTS_ROOT / "images" / "train" / f"{lab.stem}.jpg"
            if img.exists():
                pairs.append((lab, img))
        view = workdir / "carparts_view"
        _symlink_view(view, pairs, "labels/val", "images/val")
        # loader hanya menyertakan gambar dgn >= 1 kotak setelah kelas 'object' dibuang
        info["pool_gambar_aman"] = len(pairs)
        info["stem_dilarang"] = len(banned)
        return carparts.load_samples(min(want, len(pairs)), root=view, seed=SEED, offset=0), info
    if domain == "visdrone":
        root = ensure_zip(VISDRONE_TRAIN_URL, "visdrone", "VisDrone2019-DET-train/annotations") / "VisDrone2019-DET-train"
        pairs, counts = [], []
        for ann in sorted((root / "annotations").glob("*.txt")):
            gt = visdrone._parse(ann)
            n = sum(len(v) for v in gt.values())
            counts.append(n)
            if 0 < n <= max_box and (root / "images" / f"{ann.stem}.jpg").exists():
                pairs.append((ann, root / "images" / f"{ann.stem}.jpg"))
        view = workdir / "visdrone_view"
        _symlink_view(view, pairs, "annotations", "images")
        c = np.array(counts)
        info.update(pool_total=len(counts), pool_setelah_batas=len(pairs), max_box=max_box,
                    median_kotak_train=float(np.median(c)), persen_lolos_batas=float((c <= max_box).mean()))
        return visdrone.load_samples(min(want, len(pairs)), root=view, seed=SEED, offset=0), info
    raise ValueError(domain)


# ── pembangunan ──────────────────────────────────────────────────────────────────
def build_domain(domain: str, n: int, max_box: int, out: Path, uid0: int, workdir: Path) -> tuple[list[dict], dict]:
    print(f"\n=== {domain}: tanda-tangan {N_EVAL} gambar evaluasi ...", flush=True)
    ev = eval_info(domain)
    cand, info = candidates(domain, int(n * 1.2) + 5, max_box, workdir)
    (out / "images" / domain).mkdir(parents=True, exist_ok=True)
    recs, dropped, seen_boxes = [], defaultdict(list), []
    for s in cand:
        sid = fix_id(domain, s.sample_id)
        sc = scan_of(domain, sid)
        if sc is not None and sc in ev["scans"]:
            dropped["pemindaian_sama"].append(sid)
            continue
        img = s.load_image()
        why = ev["index"].similar(signature(img), domain)
        if why:
            dropped[why].append(sid)
            continue
        anns = {c: [[round(float(v), 2) for v in b] for b in bs] for c, bs in s.ground_truth.items() if bs}
        if not anns:
            continue
        uid = uid0 + len(recs)
        rel = f"images/{domain}/{uid:05d}.jpg"
        img.save(out / rel, quality=95, subsampling=0)
        recs.append({"id": uid, "domain": domain, "src_id": sid, "file": rel,
                     "w": img.size[0], "h": img.size[1], "anns": anns})
        seen_boxes.append(sum(len(b) for b in anns.values()))
        if len(recs) >= n:
            break
        if len(recs) % 100 == 0:
            print(f"   {domain}: {len(recs)}/{n}", flush=True)
    info.update(n_latih=len(recs), n_dibuang={k: len(v) for k, v in dropped.items()},
                contoh_dibuang={k: v[:5] for k, v in dropped.items()},
                kotak_per_gambar_rata=float(np.mean(seen_boxes)) if seen_boxes else 0.0,
                kotak_per_gambar_maks=int(max(seen_boxes)) if seen_boxes else 0,
                kategori=sorted({c for r in recs for c in r["anns"]}))
    print(f"   {domain}: {len(recs)} gambar latih; dibuang {dict(info['n_dibuang'])}", flush=True)
    return recs, info


def audit(out: Path, recs: list[dict]) -> dict:
    """Verifikasi ULANG kebocoran dari manifes+gambar jadi (tidak percaya pada logika pembangun)."""
    rep: dict = {}
    for d in DOMAINS:
        rs = [r for r in recs if r["domain"] == d]
        if not rs:
            continue
        ev = eval_info(d)
        ev_ids = {i.split("_", 2)[-1] if d != "coco" else i.rsplit("_", 1)[1] for i in ev["ids"]}
        tr_ids = {r["src_id"].split("_", 2)[-1] if d != "coco" else r["src_id"].rsplit("_", 1)[1] for r in rs}
        res = {"n_latih": len(rs), "id_beririsan": len(ev_ids & tr_ids)}
        # kemiripan dihitung ULANG dari berkas JPEG yang tersimpan
        near = [ev["index"].nearest(signature(Image.open(out / r["file"]).convert("RGB"))) for r in rs]
        corr_thr = CORR_MIN.get(d, CORR_DEFAULT)
        res.update(korelasi_maks=round(max(c for c, _ in near), 4), korelasi_median=round(float(np.median([c for c, _ in near])), 4),
                   dhash_min=int(min(h for _, h in near)),
                   mirip_korelasi=int(sum(c >= corr_thr for c, _ in near)), mirip_dhash=int(sum(h <= DH_MAX for _, h in near)))
        if d == "brain_tumor":
            res["pemindaian_sama"] = len(({scan_of(d, r["src_id"]) for r in rs} - {None}) & ev["scans"])
            res["tanpa_pola_pemindaian"] = sum(scan_of(d, r["src_id"]) is None for r in rs)   # sisa risiko, bukan kebocoran terukur
        if d == "carparts":
            val_test = {base_stem(p.stem) for sp in ("val", "test") for p in (CARPARTS_ROOT / "images" / sp).glob("*.jpg")}
            res["stem_beririsan_val_test"] = len({base_stem(r["src_id"].split("_", 2)[2]) for r in rs} & val_test)
        if d == "ham10000":
            meta = {r["image_id"]: r["lesion_id"] for r in csv.DictReader(open(HAM_ROOT / "HAM10000_metadata.csv"))}
            ev_les = {meta[i] for i in (x.split("_", 1)[1] for x in ev["ids"])}
            tr_les = [meta[r["src_id"].split("_", 1)[1]] for r in rs]
            res["lesi_beririsan"] = len(ev_les & set(tr_les))
            res["lesi_duplikat_di_latih"] = len(tr_les) - len(set(tr_les))
        if d == "visdrone":
            seq = lambda sid: "_".join(sid.split("_")[2:4])   # 'visdrone_val_0000295_00000_d_...' -> '0000295_00000'
            res["rekaman_beririsan"] = len({seq(i) for i in ev["ids"]} & {seq(r["src_id"]) for r in rs})
        res["BEBAS_KEBOCORAN"] = all(res.get(k, 0) == 0 for k in
                                     ("id_beririsan", "mirip_korelasi", "mirip_dhash", "stem_beririsan_val_test",
                                      "lesi_beririsan", "rekaman_beririsan", "pemindaian_sama"))
        rep[d] = res
        print(f"   audit {d}: {res}", flush=True)
    rep["SEMUA_BEBAS_KEBOCORAN"] = all(v["BEBAS_KEBOCORAN"] for v in rep.values() if isinstance(v, dict))
    return rep


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=CACHE / "tune-data")
    ap.add_argument("--n", type=int, default=800, help="gambar latih per domain")
    ap.add_argument("--max-box", type=int, default=70,
                    help="VisDrone: buang gambar dgn lebih dari ini kotak. 70 = batas AMAN MEMORI Qwen: jawaban JSON ±40 token/kotak "
                         "-> urutan terpanjang 3.795 token = sampel terpanjang yang terukur lolos di T4 (puncak 13,44 GiB dari "
                         "±14,5; uji asap 2026-10-01). Dgn batas 100 urutan mencapai 4.744 token (+25%) -> berisiko kehabisan memori")
    ap.add_argument("--domains", nargs="+", default=DOMAINS, choices=DOMAINS)
    ap.add_argument("--audit-only", action="store_true")
    a = ap.parse_args()
    out = a.out.expanduser()
    out.mkdir(parents=True, exist_ok=True)
    manifest = out / "manifest.jsonl"
    if a.audit_only:
        recs = [json.loads(x) for x in manifest.read_text().splitlines() if x.strip()]
        rep = audit(out, recs)
        (out / "audit.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False))
        print("SEMUA BEBAS KEBOCORAN:", rep["SEMUA_BEBAS_KEBOCORAN"])
        sys.exit(0 if rep["SEMUA_BEBAS_KEBOCORAN"] else 1)
    work = Path(os.environ.get("TUNE_WORKDIR", out / "_work"))
    work.mkdir(parents=True, exist_ok=True)
    allrecs, infos = [], {}
    for d in a.domains:
        recs, infos[d] = build_domain(d, a.n, a.max_box, out, 1 + len(allrecs), work)
        allrecs += recs
    with open(manifest, "w") as f:
        for r in allrecs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("\n=== AUDIT kebocoran dari manifes jadi ===")
    rep = audit(out, allrecs)
    (out / "build_report.json").write_text(json.dumps({"domain": infos, "audit": rep, "seed": SEED,
                                                       "dh_max": DH_MAX, "corr_min": {**{d: CORR_DEFAULT for d in DOMAINS}, **CORR_MIN}, "n_per_domain": a.n},
                                                      indent=1, ensure_ascii=False))
    (out / "audit.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False))
    print(f"\nTOTAL {len(allrecs)} gambar latih -> {out}")
    print("SEMUA BEBAS KEBOCORAN:", rep["SEMUA_BEBAS_KEBOCORAN"])
    sys.exit(0 if rep["SEMUA_BEBAS_KEBOCORAN"] else 1)


if __name__ == "__main__":
    main()
