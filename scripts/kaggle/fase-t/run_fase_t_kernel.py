#!/usr/bin/env python3
"""
Kaggle Kernel -- Evaluasi MODEL HASIL TUNING (tuning seimbang K5, 2026-10-01): skenario T1..T15
(scripts/eval/run_fase_t.py): {YOLO-World, Rex-Omni, Qwen2.5-VL} x Detection {COCO, Brain Tumor, HAM10000,
Carparts, VisDrone}, 300 sampel evaluasi YANG SAMA dgn Fase A (VisDrone: 100 pertama).

Lingkungan = salinan kernel Fase A (scripts/kaggle/fase-a/run_fase_a_kernel.py) yang terbukti: kredensial dari
Dataset, clone `main`, pin torch/torchvision/Pillow, dataset domain yang sama. Beda: adapter hasil tuning diunduh
dari Kaggle Dataset ckpt dan dipasang tanpa merge lewat adaptor evaluasi (adapter_path).

MODE (CONFIG["mode"]) -- UBAH sebelum push:
  "smoke" -- uji asap: 7 skenario x <= 4 sampel dgn adapter dari dataset SMOKE (latih 12 langkah). Membuktikan jalur
             pemasangan adapter + evaluasi + registri berfungsi di GPU & mengukur latensi (terutama Qwen x VisDrone).
             Hasil ke dataset smoke terpisah; JANGAN dipakai sbg hasil penelitian.
  "full"  -- skenario penuh utk CONFIG["models"]; lanjut lintas sesi (registri & JSONL disinkron ke Kaggle Dataset).

Cara push:  cd scripts/kaggle/fase-t && kaggle kernels push -p .
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tarfile
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

KERNEL_T0 = time.time()
CONFIG = {
    "mode": "smoke",                                   # smoke | full
    "models": ["yolo-world", "rex-omni", "qwen2.5-vl"],   # mode full: model yang dievaluasi di sesi ini
    "time_budget_hours": 11.5,
    "repo_dir": "/kaggle/tmp/Vlm-Edge-Pi",
    # Qwen x VisDrone (T15) TIDAK ikut smoke: latensinya (±215 s/gbr, batas 2.048 token) sudah terukur di uji asap latih.
    "smoke_only": ["T2", "T4", "T7", "T9", "T10", "T12", "T14"],
    "smoke_limit": 4,
    "adapters_full": {"rex-omni": "dimaspashaakrilian/vlm-edge-tune-ckpt-rex",
                      "qwen2.5-vl": "dimaspashaakrilian/vlm-edge-tune-ckpt-qwen",
                      "yolo-world": "dimaspashaakrilian/vlm-edge-tune-ckpt-yolo"},
    "adapters_smoke": {"rex-omni": "dimaspashaakrilian/vlm-edge-tune-smoke-rex",
                       "qwen2.5-vl": "dimaspashaakrilian/vlm-edge-tune-smoke-qwen",
                       "yolo-world": "dimaspashaakrilian/vlm-edge-tune-smoke-yolo"},
    "results_full": "dimaspashaakrilian/vlm-edge-pi-fase-t",
    "results_smoke": "dimaspashaakrilian/vlm-edge-pi-fase-t-smoke",
    "output_dir": "/kaggle/working/fase_t",
    "credentials_path_candidates": [
        "/kaggle/input/vlm-edge-pi-credentials/credentials.json",
        "/kaggle/input/datasets/dimaspashaakrilian/vlm-edge-pi-credentials/credentials.json",
    ],
}


def log(msg: str) -> None:
    print(f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}] {msg}", flush=True)


def run(cmd: str, check: bool = True, **kw) -> subprocess.CompletedProcess:
    log(f"$ {cmd}")
    return subprocess.run(cmd, shell=True, check=check, **kw)


def credentials() -> dict:
    for p in CONFIG["credentials_path_candidates"]:
        try:
            return json.loads(Path(p).read_text())
        except Exception:
            continue
    return {}


def setup_auth() -> dict:
    cred = credentials()
    if not (cred.get("KAGGLE_USERNAME") and cred.get("KAGGLE_KEY")):
        raise RuntimeError("Auth Kaggle gagal -> hasil tak akan tersinkron & adapter tak bisa diunduh. Berhenti.")
    os.environ["KAGGLE_USERNAME"], os.environ["KAGGLE_KEY"] = cred["KAGGLE_USERNAME"], cred["KAGGLE_KEY"]
    log("✅ Kaggle API auth OK")
    return cred


def clone_repo(cred: dict) -> str:
    """Clone TANPA cabang -> selalu `main`: `git push origin HEAD:main` dulu sebelum push kernel."""
    repo = CONFIG["repo_dir"]
    if not os.path.exists(repo):
        tok = cred.get("GITHUB_TOKEN", "")
        url = (f"https://{tok}@github.com/PashaAkrilian/Vlm-Edge-Pi.git" if tok
               else "https://github.com/PashaAkrilian/Vlm-Edge-Pi.git")
        run(f"git clone -q --depth 1 {url} {repo}")
    run(f"git -C {repo} log --oneline -1")
    return repo


def install_deps() -> None:
    """Pin torch 2.7.1/torchvision 0.22.1/Pillow 10.4.0 = Fase A (alasan di sana). transformers 4.51.3 + accelerate 1.10.1 =
    lingkungan LATIH adapter (dan yang dipasang adaptor Rex-Omni di Fase A). Tanpa bitsandbytes/llama-cpp-python:
    evaluasi bf16 penuh + adapter tanpa merge, dan kompilasi llama-cpp-python bisa belasan menit. Mesin TPU TIDAK
    didukung di sini (guard accelerator di bawah)."""
    pip = f"{sys.executable} -m pip"
    run(f"{pip} install -q torch==2.7.1 torchvision==0.22.1 transformers==4.51.3 accelerate==1.10.1 huggingface_hub "
        f"peft==0.15.2 kagglehub qwen_vl_utils==0.0.14 Pillow==10.4.0 ultralytics==8.4.170")


def assert_cuda(repo: str) -> None:
    sys.path.insert(0, f"{repo}/scripts/eval")
    from models.accelerator import detect_accelerator
    actual, _ = detect_accelerator()
    log(f"🔎 accelerator terdeteksi: {actual}")
    if actual != "cuda":
        raise RuntimeError(f"Accelerator '{actual}' != 'cuda' -- kernel dihentikan (kegagalan senyap lebih mahal).")


def fetch_adapter(model: str, slug: str) -> str:
    """Unduh adapter dari Kaggle Dataset ckpt/smoke -> jalur adapter. VLM: arsip qlora_state.pack (akar = adapter akhir,
    HARUS punya adapter_config.json); YOLO: berkas yolo_world_tuned.pt."""
    dl = Path(os.environ.get("ADAPTER_CACHE", "/kaggle/tmp/adapters")) / model
    shutil.rmtree(dl, ignore_errors=True)
    dl.mkdir(parents=True)
    for attempt in range(1, 9):
        r = subprocess.run(f"kaggle datasets download -d {slug} -p {dl} --force --quiet", shell=True,
                           capture_output=True, text=True, timeout=1800)
        if r.returncode == 0 and any(dl.iterdir()):
            break
        log(f"   unduh {slug} gagal (percobaan {attempt}/8): {(r.stderr or r.stdout).strip()[:100]} -- ulang 60 s")
        time.sleep(60)
    else:
        raise RuntimeError(f"adapter {slug} tak bisa diunduh -- evaluasi {model} dibatalkan")
    for z in list(dl.glob("*.zip")):
        with zipfile.ZipFile(z) as zf:
            zf.extractall(dl)
        z.unlink()
    if model == "yolo-world":
        w = next(iter(dl.rglob("yolo_world_tuned.pt")), None)
        if not w:
            raise RuntimeError(f"{slug}: tak ada yolo_world_tuned.pt")
        return str(w)
    pack = next(iter(dl.rglob("qlora_state.pack")), None)
    if not pack:
        raise RuntimeError(f"{slug}: tak ada qlora_state.pack")
    root = dl / "adapter"
    root.mkdir()
    with tarfile.open(pack) as tf:
        try:
            tf.extractall(root, filter="data")
        except TypeError:
            tf.extractall(root)
    meta = root / "training_metadata.json"
    info = json.loads(meta.read_text()) if meta.exists() else {}
    if (root / "adapter_config.json").exists():
        log(f"   adapter {model} (akar arsip): langkah {info.get('global_step')}/{info.get('max_steps')} "
            f"complete={info.get('complete')}")
        return str(root)
    # ⚠️ Cadangan: berkas akar (adapter akhir) bisa TIDAK sampai ke Kaggle (kegagalan senyap `datasets create` rc 0,
    # ditemukan & diperbaiki 2026-10-02). Checkpoint TERAKHIR sama dgn adapter akhir BILA langkahnya == langkah akhir
    # (Trainer memaksa simpan di langkah terakhir) -- diperiksa, bukan diasumsikan.
    cks = sorted((d for d in root.glob("checkpoint-*") if (d / "adapter_config.json").exists()),
                 key=lambda d: int(d.name.split("-")[1]))
    if not cks:
        raise RuntimeError(f"{slug}: arsip tanpa adapter di akar maupun checkpoint -- pelatihan belum menghasilkan adapter")
    st = json.loads((cks[-1] / "trainer_state.json").read_text())
    if st.get("global_step") != st.get("max_steps"):
        raise RuntimeError(f"{slug}: checkpoint terakhir {cks[-1].name} baru langkah {st.get('global_step')}/"
                           f"{st.get('max_steps')} -- pelatihan BELUM selesai, evaluasi tuned dibatalkan")
    log(f"   adapter {model} (checkpoint terakhir {cks[-1].name} = langkah akhir {st.get('max_steps')})")
    return str(cks[-1])


def main() -> None:
    smoke = CONFIG["mode"] == "smoke"
    log("=" * 60)
    log(f"🚀 Evaluasi hasil tuning (Fase T) -- mode {CONFIG['mode']}, model {CONFIG['models']}")
    cred = setup_auth()
    os.environ["VLM_EDGE_DISABLE_MODEL_CACHE"] = "1"   # tanpa unggah ulang bobot ke Kaggle Models tiap skenario
    repo = clone_repo(cred)
    install_deps()
    assert_cuda(repo)
    slugs = CONFIG["adapters_smoke" if smoke else "adapters_full"]
    adapters = {m: fetch_adapter(m, slugs[m]) for m in CONFIG["models"]}

    sys.path.insert(0, f"{repo}/scripts/eval")
    import argparse

    from run_fase_t import run_fase_t

    setup_h = (time.time() - KERNEL_T0) / 3600
    budget = max(0.5, CONFIG["time_budget_hours"] - setup_h)
    log(f"⏱  setup {setup_h * 60:.1f} menit; budget orkestrasi {budget:.2f} jam")
    args = argparse.Namespace(
        dry_run=False, output_dir=CONFIG["output_dir"],
        kaggle_dataset=CONFIG["results_smoke" if smoke else "results_full"],
        adapter=[f"{m}={p}" for m, p in adapters.items()], models=CONFIG["models"],
        only=CONFIG["smoke_only"] if smoke else None, limit=CONFIG["smoke_limit"] if smoke else 0,
        time_budget_hours=budget)
    result = run_fase_t(args)
    log("=" * 60)
    log(f"✅ SELESAI: {result}")
    if smoke:
        reg = Path(CONFIG["output_dir"], "scenario_registry.jsonl")
        rows = {}
        for ln in reg.read_text().splitlines() if reg.exists() else []:
            r = json.loads(ln)
            rows[r["scenario_id"]] = r
        for sid, r in sorted(rows.items(), key=lambda kv: int(kv[0][1:])):
            s = r.get("summary") or {}
            f = Path(CONFIG["output_dir"], f"{sid}_{r['params']['model']}_{r['params']['task']}.jsonl")
            lats = sorted(json.loads(x)["latency_s"] for x in f.read_text().splitlines()
                          if x.strip() and "latency_s" in x) if f.exists() else []
            med = lats[len(lats) // 2] if lats else None
            log(f"   {sid:4s} {r['params']['model']:11s} {r['params']['dataset']:11s} {r['status']:12s} "
                f"n={s.get('n_samples')} F1={s.get('f1_at_iou0.5')} latensi_median_s={med}")

if __name__ == "__main__":
    main()
