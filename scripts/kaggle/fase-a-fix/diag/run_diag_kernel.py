#!/usr/bin/env python3
"""
Kernel DIAGNOSTIK perbaikan validitas Fase A ("A-fix"), dijalankan di akun Kaggle mana pun (akun 2 diprioritaskan).
Dibuat 2026-10-08. Rujukan: docs/riset/desain-penelitian.md "Catatan validitas Fase A" + §14 (usulan).

TUJUAN (tanpa menyentuh data uji; semua sampel = blok DEV yang disjoint dari A/B/C/D):
  Pekerja A (GPU 0) -- InternVL3-2B: kenapa koordinat sering rusak/terpotong (COCO 39/300, Carparts 57/300,
      VisDrone 83/300 gambar)? Menguji faktor SATU PER SATU terhadap baseline (bf16, 1 ubin, greedy):
      presisi (fp32), dekode (beam 5), resolusi (6 / 12 ubin dinamis resmi), frasa prompt (resmi: "coordinate").
  Pekerja B (GPU 1) -- (1) YOLO-World: dump skor pada ambang sangat rendah di blok validasi (utk pemilihan ambang
      τ lewat validasi, bukan pada data uji); (2) Qwen2.5-VL: simpan SEMUA keluaran mentah + label di blok dev
      (utk merancang normalisasi label SEBELUM melihat data uji); (3) Rex-Omni: uji asap singkat di akun 2.

BIAYA: dibatasi KERAS oleh `hard_budget_hours` (anak proses dibunuh) + `kaggle kernels push -t <detik>`.
Hasil: /kaggle/working/diag/* (diambil dengan `kaggle kernels output`). TIDAK ada sinkron dataset di kernel ini.

Catatan rahasia: token GitHub dibaca dari dataset kredensial privat dan TIDAK PERNAH dicetak (perintah di-redaksi).
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone

KERNEL_T0 = float(os.environ.get("AFIX_T0", time.time()))   # pekerja memakai T0 milik parent (anggaran satu jam dinding)

CONFIG = {
    "repo_url": "github.com/PashaAkrilian/Vlm-Edge-Pi.git",
    "repo_ref": "main",
    "repo_dir": "/kaggle/tmp/Vlm-Edge-Pi",
    "out_dir": "/kaggle/working/diag",
    "hard_budget_hours": 1.9,          # batas keras seluruh kernel (anak proses dibunuh bila lewat)
    "seed": 42,
    # Blok DEV (disjoint dari A=0..299, B=300..799, C=800..1099, D=1100..1399 pada COCO val2017):
    "coco_dev_offset": 1400,
    "internvl_coco_n": 60,
    "qwen_coco_n": 60,
    "qwen_point_n": 30,
    "yolo_coco_n": 150,
    "domain_dev_offset": 300,          # setelah blok uji Fase A (offset 0, n=300)
    "domain_dev_n": 25,
    "yolo_domain_n": 50,
    "rex_n": 10,
    "internvl_model": "OpenGVLab/InternVL3-2B",
    "internvl_grid": [
        # nama, dtype, ubin maks, num_beams, frasa prompt
        ("D0_baseline_bf16_1tile_greedy", "bf16", 1, 1, "coordinates"),
        ("D1_fp32_1tile_greedy", "fp32", 1, 1, "coordinates"),
        ("D2_bf16_1tile_beam5", "bf16", 1, 5, "coordinates"),
        ("D3_bf16_6tile_greedy", "bf16", 6, 1, "coordinates"),
        ("D4_bf16_6tile_beam5", "bf16", 6, 5, "coordinates"),
        ("D5_bf16_6tile_greedy_officialprompt", "bf16", 6, 1, "coordinate"),
        ("D6_bf16_12tile_greedy", "bf16", 12, 1, "coordinates"),
    ],
    "credentials_candidates": [
        "/kaggle/input/vlm-edge-pi-credentials/credentials.json",
        "/kaggle/input/datasets/dimaspashaakrilian/vlm-edge-pi-credentials/credentials.json",
    ],
}

# Diisi oleh launch.py (cabang repo, pilihan skenario, anggaran) -- JANGAN diubah manual; kosong = bawaan di atas.
_OVERRIDES: dict = {}  # @@LAUNCH_OVERRIDES@@
CONFIG.update(_OVERRIDES)

# ───────────────────────── utilitas murni (diuji lokal) ─────────────────────────

_BOX = r"\[\s*\d+\s*,\s*\d+\s*,\s*\d+\s*,\s*\d+\s*\]"
_VALID_GROUP = re.compile(
    r"(?:<ref>.*?</ref>\s*)?<box>\s*\[\s*" + _BOX + r"(?:\s*,\s*" + _BOX + r")*\s*\]\s*</box>", re.S)


def classify_internvl_output(text: str) -> dict:
    """Format keluaran grounding InternVL: `<ref>x</ref><box>[[a, b, c, d]]</box>` (boleh >1 kotak).
    `malformed` = ada tag <box> TETAPI sisa teks setelah semua kelompok yang SAH dibuang tidak kosong (angka hilang,
    token asing, terpotong). `free_text` = tidak ada tag <box> sama sekali (model menjawab prosa/menolak)."""
    t = text or ""
    valid = _VALID_GROUP.findall(t)
    residual = _VALID_GROUP.sub("", t).replace("---", "").strip()
    has_tag = "<box>" in t
    return {"n_valid_groups": len(valid), "malformed": has_tag and bool(residual),
            "has_box_tag": has_tag, "free_text": (not has_tag) and bool(residual)}


def find_closest_aspect_ratio(aspect_ratio, target_ratios, width, height, image_size):
    """Salinan setia kode resmi InternVL (dynamic_preprocess)."""
    best_ratio_diff = float("inf")
    best_ratio = (1, 1)
    area = width * height
    for ratio in target_ratios:
        target_aspect_ratio = ratio[0] / ratio[1]
        ratio_diff = abs(aspect_ratio - target_aspect_ratio)
        if ratio_diff < best_ratio_diff:
            best_ratio_diff = ratio_diff
            best_ratio = ratio
        elif ratio_diff == best_ratio_diff:
            if area > 0.5 * image_size * image_size * ratio[0] * ratio[1]:
                best_ratio = ratio
    return best_ratio


def dynamic_preprocess(image, min_num=1, max_num=12, image_size=448, use_thumbnail=False):
    """Salinan setia `dynamic_preprocess` resmi InternVL (ubin dinamis menurut rasio aspek)."""
    orig_width, orig_height = image.size
    aspect_ratio = orig_width / orig_height
    target_ratios = set(
        (i, j) for n in range(min_num, max_num + 1) for i in range(1, n + 1) for j in range(1, n + 1)
        if min_num <= i * j <= max_num)
    target_ratios = sorted(target_ratios, key=lambda x: x[0] * x[1])
    target_aspect_ratio = find_closest_aspect_ratio(aspect_ratio, target_ratios, orig_width, orig_height, image_size)
    target_width = image_size * target_aspect_ratio[0]
    target_height = image_size * target_aspect_ratio[1]
    blocks = target_aspect_ratio[0] * target_aspect_ratio[1]
    resized_img = image.resize((target_width, target_height))
    processed = []
    for i in range(blocks):
        box = ((i % (target_width // image_size)) * image_size,
               (i // (target_width // image_size)) * image_size,
               ((i % (target_width // image_size)) + 1) * image_size,
               ((i // (target_width // image_size)) + 1) * image_size)
        processed.append(resized_img.crop(box))
    assert len(processed) == blocks
    if use_thumbnail and len(processed) != 1:
        processed.append(image.resize((image_size, image_size)))
    return processed


# ───────────────────────── infrastruktur ─────────────────────────

_TAG = "P"
_SECRETS: list[str] = []


def scrub(text: str) -> str:
    for sec in _SECRETS:
        if sec:
            text = text.replace(sec, "<rahasia>")
    return text


def log(msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    print(scrub(f"[{ts}][{_TAG}] {msg}"), flush=True)


def run(cmd: str, redact: str = "", **kw) -> subprocess.CompletedProcess:
    """Perintah & galat DISARING dari rahasia (CalledProcessError membawa string perintah penuh -- kebocoran token 2026-10-08)."""
    log(f"$ {cmd}")
    r = subprocess.run(cmd, shell=True, **kw)
    if r.returncode != 0:
        raise RuntimeError(scrub(f"perintah gagal (rc={r.returncode}): {cmd}"))
    return r


def preflight() -> int:
    """Wajib GPU + internet (akun Kaggle tanpa verifikasi telepon diam-diam tidak mendapat keduanya)."""
    smi = subprocess.run("nvidia-smi -L", shell=True, capture_output=True, text=True).stdout.strip()
    n_gpu = len([ln for ln in smi.splitlines() if ln.startswith("GPU ")])
    log(f"nvidia-smi -L ({n_gpu} GPU):\n{smi or '(kosong)'}")
    import socket
    dead = []
    for host in ("github.com", "pypi.org", "huggingface.co"):
        try:
            socket.gethostbyname(host)
        except Exception:
            dead.append(host)
    problems = (["TIDAK ADA GPU"] if n_gpu < 1 else []) + ([f"TIDAK ADA INTERNET (DNS gagal: {dead})"] if dead else [])
    if problems:
        raise RuntimeError("PREFLIGHT GAGAL: " + "; ".join(problems) + ". Penyebab umum: akun Kaggle belum verifikasi telepon.")
    return n_gpu


def find_self_path() -> str | None:
    """Skrip kernel Kaggle belum tentu punya __file__ yang valid -- coba beberapa kandidat, lalu cari penanda unik."""
    cands = [globals().get("__file__"), sys.argv[0] if sys.argv else None]
    cands += sorted(glob.glob("/kaggle/src/*.py")) + sorted(glob.glob("/kaggle/working/*.py")) + sorted(glob.glob("/kaggle/tmp/*.py"))
    for p in cands:
        try:
            if p and os.path.isfile(p) and "KERNEL DIAGNOSTIK A-fix" in open(p, encoding="utf-8", errors="ignore").read():
                return os.path.abspath(p)
        except Exception:
            continue
    return None


def read_credentials() -> dict:
    # JANGAN glob rekursif di /kaggle/input: dataset COCO (±165 ribu berkas) membuatnya berjalan berpuluh menit.
    cands = list(CONFIG["credentials_candidates"]) + sorted(glob.glob("/kaggle/input/*/credentials.json")) \
        + sorted(glob.glob("/kaggle/input/datasets/*/*/credentials.json"))
    for p in cands:
        try:
            with open(p) as f:
                data = json.load(f)
            log(f"kredensial dibaca dari {p} (kunci: {sorted(data)})")
            return data
        except Exception:
            continue
    raise RuntimeError("dataset kredensial tidak ditemukan -- lampirkan vlm-edge-pi-credentials ke kernel")


def clone_repo(token: str) -> str:
    d = CONFIG["repo_dir"]
    if os.path.exists(d):
        return d
    url = f"https://{token}@{CONFIG['repo_url']}" if token else f"https://{CONFIG['repo_url']}"
    run(f"git clone --depth 1 --branch {CONFIG['repo_ref']} {url} {d}")
    # buang token dari konfigurasi remote supaya tidak tersimpan di disk kernel
    subprocess.run(f"git -C {d} remote set-url origin https://{CONFIG['repo_url']}", shell=True, check=False)
    return d


def install_deps() -> None:
    """Sama dengan kernel Fase A yang sudah terbukti (pin torch 2.7.1/torchvision 0.22.1) + dependensi semua adaptor,
    dipasang SEKALI di sini supaya dua pekerja paralel tidak berebut pip."""
    pip = f"{sys.executable} -m pip"
    run(f"{pip} install -q torch==2.7.1 torchvision==0.22.1 transformers==4.51.3 accelerate==1.10.1 "
        "huggingface_hub peft bitsandbytes datasets kagglehub qwen_vl_utils==0.0.14 Pillow==10.4.0 "
        "einops timm")
    run(f"{pip} install -q ultralytics")


def gpu_inventory(out_dir: str) -> int:
    """Inventaris GPU lewat subproses -- proses parent TIDAK boleh membuat konteks CUDA (memori GPU 0 dipakai pekerja A)."""
    txt = subprocess.run("nvidia-smi -L", shell=True, capture_output=True, text=True).stdout
    log("nvidia-smi -L:\n" + txt.strip())
    code = ("import torch,json;n=torch.cuda.device_count();"
            "print(json.dumps({'torch':torch.__version__,'n':n,'names':[torch.cuda.get_device_name(i) for i in range(n)],"
            "'cc':[list(torch.cuda.get_device_capability(i)) for i in range(n)],'bf16':torch.cuda.is_bf16_supported()}))")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    n = 0
    try:
        info = json.loads(r.stdout.strip().splitlines()[-1])
        n = int(info["n"])
        log(f"torch {info['torch']} | device_count={n} | {info['names']} | cc={info['cc']} | bf16(torch)={info['bf16']}")
        with open(f"{out_dir}/gpu_inventory.txt", "w") as f:
            f.write(txt + json.dumps(info) + "\n")
    except Exception:
        log("inventaris torch gagal: " + (r.stderr.strip()[-400:] or r.stdout.strip()[-400:]))
    return n


def _prep_repo_imports(repo_dir: str) -> None:
    for m in [m for m in sys.modules if m == "datasets" or m.startswith("datasets.")]:
        del sys.modules[m]            # jangan bentrok dengan paket HF `datasets`
    sys.path.insert(0, f"{repo_dir}/scripts/eval")
    os.environ["VLM_EDGE_DISABLE_MODEL_CACHE"] = "1"   # cache Kaggle Model akun 1 tidak ada di akun 2; jangan unggah ±7 GB


def _dump(f, obj) -> None:
    f.write(json.dumps(obj, ensure_ascii=False) + "\n")
    f.flush()


def _norm(box_xyxy, w, h):
    from metrics import ParseFailure, normalize_box
    try:
        return normalize_box(box_xyxy, w, h, "xyxy_abs")
    except ParseFailure:
        return None


# ───────────────────────── PEKERJA A: diagnosis InternVL3 ─────────────────────────

def worker_a(cfg: dict) -> None:
    import torch
    import torchvision.transforms as T
    from huggingface_hub import snapshot_download
    from torchvision.transforms.functional import InterpolationMode
    from transformers import AutoModel, AutoTokenizer

    repo = cfg["repo_dir"]
    _prep_repo_imports(repo)
    from datasets.coco_detection import load_samples
    from metrics import ParseFailure, aggregate_f1, match_predictions, normalize_box
    from models.internvl2 import _parse_internvl_boxes

    out = cfg["out_dir"]
    samples = list(load_samples(n_samples=cfg["internvl_coco_n"], seed=cfg["seed"], offset=cfg["coco_dev_offset"]))
    log(f"A: {len(samples)} gambar COCO dev (offset {cfg['coco_dev_offset']})")
    path = snapshot_download(repo_id=cfg["internvl_model"])
    tok = AutoTokenizer.from_pretrained(path, trust_remote_code=True, use_fast=False)
    mean, std = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)
    tf = T.Compose([T.Lambda(lambda im: im.convert("RGB")),
                    T.Resize((448, 448), interpolation=InterpolationMode.BICUBIC),
                    T.ToTensor(), T.Normalize(mean=mean, std=std)])

    loaded = {"name": None, "model": None}

    def get_model(dtype_name: str):
        if loaded["name"] != dtype_name:
            loaded["model"] = None
            import gc
            gc.collect()
            torch.cuda.empty_cache()
            dt = {"bf16": torch.bfloat16, "fp16": torch.float16, "fp32": torch.float32}[dtype_name]
            m = AutoModel.from_pretrained(path, torch_dtype=dt, low_cpu_mem_usage=True,
                                          use_flash_attn=False, trust_remote_code=True).eval().to("cuda")
            loaded["model"], loaded["name"] = m, dtype_name
            log(f"A: model dimuat dtype={dtype_name}")
        return loaded["model"], {"bf16": torch.bfloat16, "fp16": torch.float16, "fp32": torch.float32}[dtype_name]

    summaries = []
    for name, dtype_name, tiles, beams, wording in cfg["internvl_grid"]:
        if time.time() - KERNEL_T0 > cfg["hard_budget_hours"] * 3600 * 0.92:
            log(f"A: anggaran waktu hampir habis -- lewati {name}")
            continue
        try:
            model, dt = get_model(dtype_name)
            recs, n_q, n_mal, n_nogroup, n_free, n_degen, n_boxes, lat = [], 0, 0, 0, 0, 0, 0, []
            with open(f"{out}/internvl_{name}.jsonl", "w") as f:
                for s in samples:
                    img = s.load_image()
                    w, h = img.size
                    if tiles == 1:
                        pv = tf(img).unsqueeze(0)
                    else:
                        pv = torch.stack([tf(t) for t in dynamic_preprocess(img, max_num=tiles, image_size=448, use_thumbnail=True)])
                    pv = pv.to(dt).to("cuda")
                    per_cat, tot = {}, {"true_positive": 0, "false_positive": 0, "false_negative": 0}
                    for cat in s.categories:
                        q = (f"<image>\nPlease provide the bounding box {wording} of the region this sentence describes: "
                             f"<ref>{cat}</ref>")
                        t0 = time.time()
                        raw = model.chat(tok, pv, q, generation_config=dict(max_new_tokens=1024, do_sample=False, num_beams=beams))
                        dtq = time.time() - t0
                        lat.append(dtq)
                        c = classify_internvl_output(raw)
                        n_q += 1
                        n_mal += int(c["malformed"])
                        n_nogroup += int(c["n_valid_groups"] == 0)
                        n_free += int(c["free_text"])
                        parsed = _parse_internvl_boxes(raw, w, h)
                        preds = []
                        for lab, bxs in parsed.items():
                            for b in bxs:
                                n_boxes += 1
                                try:
                                    preds.append(normalize_box(b, w, h, "xyxy_abs"))
                                except ParseFailure:
                                    n_degen += 1
                        gts = [normalize_box(b, w, h, "xyxy_abs") for b in s.ground_truth.get(cat, [])]
                        m = match_predictions(preds, gts)
                        per_cat[cat] = {"true_positive": m.true_positive, "false_positive": m.false_positive,
                                        "false_negative": m.false_negative, "parse_failures": 0}
                        for k in tot:
                            tot[k] += per_cat[cat][k]
                        _dump(f, {"cfg": name, "sample_id": s.sample_id, "category": cat, "n_gt": len(gts), "n_pred": len(preds),
                                  "raw_output": raw, "latency_s": round(dtq, 3), "n_tiles": int(pv.shape[0]), **c})
                    recs.append({"match": tot, "match_per_category": per_cat})
            agg = aggregate_f1(recs)
            sm = {"cfg": name, "dtype": dtype_name, "tiles": tiles, "beams": beams, "wording": wording,
                  "n_queries": n_q, "malformed_rate": round(n_mal / max(1, n_q), 4),
                  "no_valid_group_rate": round(n_nogroup / max(1, n_q), 4), "free_text_rate": round(n_free / max(1, n_q), 4),
                  "degenerate_box_rate": round(n_degen / max(1, n_boxes), 4), "n_boxes": n_boxes,
                  "f1_dev": round(agg["f1_at_iou0.5"], 4), "precision": round(agg["precision"], 4), "recall": round(agg["recall"], 4),
                  "latency_median_s": round(sorted(lat)[len(lat) // 2], 3) if lat else None,
                  "latency_total_min": round(sum(lat) / 60, 2)}
            summaries.append(sm)
            log(f"A: {json.dumps(sm)}")
            with open(f"{out}/internvl_summary.json", "w") as sf:
                json.dump(summaries, sf, indent=1)
        except Exception as e:
            import traceback
            log(f"A: KONFIGURASI {name} GAGAL: {type(e).__name__}: {e}\n{traceback.format_exc()[-1500:]}")
            summaries.append({"cfg": name, "error": f"{type(e).__name__}: {e}"})
            with open(f"{out}/internvl_summary.json", "w") as sf:
                json.dump(summaries, sf, indent=1)
    log("A: selesai")


# ───────────────────────── PEKERJA B: YOLO + Qwen + Rex ─────────────────────────

def _domains(cfg):
    import importlib
    spec = [("brain_tumor", "datasets.brain_tumor_detection"), ("ham10000", "datasets.ham10000_detection"),
            ("carparts", "datasets.carparts_detection")]
    return [(name, importlib.import_module(mod)) for name, mod in spec]


def worker_b(cfg: dict) -> None:
    repo = cfg["repo_dir"]
    _prep_repo_imports(repo)
    from datasets import coco_detection, coco_pointing
    out = cfg["out_dir"]
    seed = cfg["seed"]

    # ── B1. YOLO-World: skor pada ambang sangat rendah, blok VALIDASI (utk memilih τ tanpa menyentuh data uji) ──
    try:
        from models.yolo_world import YOLOWorldAdapter
        y = YOLOWorldAdapter(confidence_threshold=0.001)
        y.load()
        jobs = [("coco", coco_detection, cfg["coco_dev_offset"], cfg["yolo_coco_n"])] + \
               [(n, m, cfg["domain_dev_offset"], cfg["yolo_domain_n"]) for n, m in _domains(cfg)]
        with open(f"{out}/yolo_dev.jsonl", "w") as f:
            for dom, mod, off, n in jobs:
                try:
                    n_done = 0
                    for s in mod.load_samples(n_samples=n, seed=seed, offset=off):
                        img = s.load_image()
                        w, h = img.size
                        y._model.set_classes(s.categories)
                        r = y._model.predict(img, conf=0.001, verbose=False)[0]
                        pred = {}
                        if r.boxes is not None:
                            for bx, ci, sc in zip(r.boxes.xyxy.tolist(), r.boxes.cls.tolist(), r.boxes.conf.tolist()):
                                nb = _norm(tuple(bx), w, h)
                                if nb is not None:
                                    pred.setdefault(s.categories[int(ci)], []).append([round(v, 1) for v in nb] + [round(sc, 5)])
                        gt = {c: [[round(v, 1) for v in _norm(b, w, h)] for b in bs if _norm(b, w, h) is not None]
                              for c, bs in s.ground_truth.items()}
                        _dump(f, {"domain": dom, "sample_id": s.sample_id, "image_size": [w, h], "pred": pred, "gt": gt})
                        n_done += 1
                    log(f"B: YOLO dev {dom}: {n_done} gambar")
                except Exception as e:
                    log(f"B: YOLO dev {dom} GAGAL: {type(e).__name__}: {e}")
        y.unload()
    except Exception as e:
        import traceback
        log(f"B: YOLO GAGAL TOTAL: {type(e).__name__}: {e}\n{traceback.format_exc()[-1200:]}")

    # ── B2. Qwen2.5-VL: SEMUA keluaran mentah + label (perancangan normalisasi label) ──
    try:
        from models.qwen25vl import Qwen25VLAdapter
        q = Qwen25VLAdapter()
        q.load()
        jobs = [("coco", coco_detection, cfg["coco_dev_offset"], cfg["qwen_coco_n"])] + \
               [(n, m, cfg["domain_dev_offset"], cfg["domain_dev_n"]) for n, m in _domains(cfg)]
        with open(f"{out}/qwen_dev_detection.jsonl", "w") as f:
            for dom, mod, off, n in jobs:
                try:
                    for s in mod.load_samples(n_samples=n, seed=seed, offset=off):
                        if time.time() - KERNEL_T0 > cfg["hard_budget_hours"] * 3600 * 0.92:
                            raise TimeoutError("anggaran waktu")
                        img = s.load_image()
                        t0 = time.time()
                        r = q.predict_detection(img, s.categories)
                        _dump(f, {"domain": dom, "sample_id": s.sample_id, "categories": s.categories,
                                  "n_gt": {c: len(v) for c, v in s.ground_truth.items()},
                                  "raw_output": r["raw_output"],
                                  "out_labels": {lab: len(bx) for lab, bx in r["boxes"].items()},
                                  "latency_s": round(time.time() - t0, 3), "image_size": list(img.size)})
                    log(f"B: Qwen deteksi dev {dom} selesai")
                except Exception as e:
                    log(f"B: Qwen deteksi dev {dom} berhenti: {type(e).__name__}: {e}")
        with open(f"{out}/qwen_dev_pointing.jsonl", "w") as f:
            try:
                for s in coco_pointing.load_samples(n_samples=cfg["qwen_point_n"], seed=seed, offset=cfg["coco_dev_offset"]):
                    img = s.load_image()
                    t0 = time.time()
                    r = q.predict_pointing(img, s.categories)
                    _dump(f, {"sample_id": s.sample_id, "categories": s.categories, "raw_output": r["raw_output"],
                              "out_labels": {lab: len(p) for lab, p in r["points"].items()},
                              "latency_s": round(time.time() - t0, 3)})
            except Exception as e:
                log(f"B: Qwen pointing dev berhenti: {type(e).__name__}: {e}")
        q.unload()
    except Exception as e:
        import traceback
        log(f"B: Qwen GAGAL TOTAL: {type(e).__name__}: {e}\n{traceback.format_exc()[-1200:]}")

    # ── B3. Rex-Omni: uji asap di akun 2 (jalur unduh model + format keluaran mentah) ──
    try:
        from models.rex_omni import RexOmniAdapter
        rx = RexOmniAdapter()
        rx.load()
        with open(f"{out}/rex_smoke.jsonl", "w") as f:
            for s in coco_detection.load_samples(n_samples=cfg["rex_n"], seed=seed, offset=cfg["coco_dev_offset"]):
                img = s.load_image()
                t0 = time.time()
                r = rx.predict_detection(img, s.categories)
                _dump(f, {"sample_id": s.sample_id, "categories": s.categories,
                          "raw_output": r["raw_output"], "out_labels": {lab: len(bx) for lab, bx in r["boxes"].items()},
                          "latency_s": round(time.time() - t0, 3)})
        rx.unload()
    except Exception as e:
        import traceback
        log(f"B: Rex-Omni GAGAL: {type(e).__name__}: {e}\n{traceback.format_exc()[-1200:]}")
    log("B: selesai")


# ───────────────────────── PARENT ─────────────────────────

def main() -> None:
    global _TAG
    ap = argparse.ArgumentParser()
    ap.add_argument("--worker", choices=["A", "B"], default=None)
    args, _ = ap.parse_known_args()
    cfg = json.loads(os.environ["AFIX_CFG"]) if args.worker else dict(CONFIG)

    if args.worker:
        _TAG = args.worker
        os.makedirs(cfg["out_dir"], exist_ok=True)
        {"A": worker_a, "B": worker_b}[args.worker](cfg)
        return

    log("=" * 60)
    log("KERNEL DIAGNOSTIK A-fix")
    out = cfg["out_dir"]
    os.makedirs(out, exist_ok=True)
    preflight()
    creds = read_credentials()
    _SECRETS.extend([creds.get("GITHUB_TOKEN", ""), creds.get("KAGGLE_KEY", "")])
    if creds.get("KAGGLE_USERNAME") and creds.get("KAGGLE_KEY"):
        os.environ["KAGGLE_USERNAME"], os.environ["KAGGLE_KEY"] = creds["KAGGLE_USERNAME"], creds["KAGGLE_KEY"]
    log(f"akun kernel: {creds.get('KAGGLE_USERNAME')}")
    repo = clone_repo(creds.get("GITHUB_TOKEN", ""))
    head = subprocess.run(f"git -C {repo} rev-parse HEAD", shell=True, capture_output=True, text=True).stdout.strip()
    log(f"commit repo: {head} (ref {cfg['repo_ref']})")
    install_deps()
    n_gpu = gpu_inventory(out)
    with open(f"{out}/meta.json", "w") as f:
        json.dump({"commit": head, "ref": cfg["repo_ref"], "n_gpu": n_gpu, "t_setup_s": round(time.time() - KERNEL_T0),
                   "config": {k: v for k, v in cfg.items() if k != "credentials_candidates"}}, f, indent=1)
    if n_gpu < 1:
        raise RuntimeError("tidak ada GPU CUDA -- hentikan (jangan menghabiskan kuota di CPU)")

    # Uji GPU kedua (membuktikan rencana 2 proses paralel per sesi)
    if n_gpu >= 2:
        r = subprocess.run([sys.executable, "-c",
                            "import torch;x=torch.ones(1000,1000,device='cuda');print('GPU1 ok:',torch.cuda.get_device_name(0),float(x.sum()))"],
                           env=dict(os.environ, CUDA_VISIBLE_DEVICES="1"), capture_output=True, text=True)
        log("uji GPU 1 (CUDA_VISIBLE_DEVICES=1): " + (r.stdout.strip() or r.stderr.strip()[-300:]))

    env_cfg = json.dumps(cfg)
    me = find_self_path()
    log(f"berkas skrip sendiri: {me}")
    procs = {}
    if me is None:
        log("PERINGATAN: berkas skrip tidak ditemukan -- pekerja dijalankan berurutan di dalam proses ini (GPU 0)")
        os.environ["AFIX_CFG"] = env_cfg
        os.environ["AFIX_T0"] = str(KERNEL_T0)
        worker_a(cfg)
        worker_b(cfg)
    else:
        os.makedirs("/kaggle/tmp", exist_ok=True)
        selfcopy = "/kaggle/tmp/afix_diag_self.py"
        with open(me, "rb") as src, open(selfcopy, "wb") as dst:
            dst.write(src.read())
        for w, gpu in (("A", "0"), ("B", "1" if n_gpu >= 2 else "0")):
            env = dict(os.environ, CUDA_VISIBLE_DEVICES=gpu, AFIX_CFG=env_cfg, AFIX_T0=str(KERNEL_T0), PYTHONUNBUFFERED="1")
            procs[w] = subprocess.Popen([sys.executable, selfcopy, "--worker", w], env=env)
            log(f"pekerja {w} dimulai pada GPU {gpu} (pid {procs[w].pid})")
            if n_gpu < 2:
                procs[w].wait()      # satu GPU: berurutan (jangan berebut memori)

    deadline = KERNEL_T0 + cfg["hard_budget_hours"] * 3600
    while any(p.poll() is None for p in procs.values()):
        if time.time() > deadline:
            log("ANGGARAN WAKTU HABIS -- membunuh pekerja")
            for p in procs.values():
                if p.poll() is None:
                    p.kill()
            break
        time.sleep(20)
    log("pekerja selesai: " + json.dumps({w: p.poll() for w, p in procs.items()}))
    log(f"berkas keluaran: {sorted(os.listdir(out))}")
    log(f"total waktu kernel: {(time.time() - KERNEL_T0) / 3600:.2f} jam")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log(f"GAGAL: {type(e).__name__}: {scrub(str(e))}")
        raise SystemExit(1)
