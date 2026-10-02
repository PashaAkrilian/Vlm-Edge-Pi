#!/usr/bin/env python3
"""
Kernel Kaggle -- TUNING SEIMBANG (keputusan K5, 2026-10-01): latih Rex-Omni & Qwen2.5-VL (QLoRA) dan
YOLO-World pada data campuran 5 domain YANG SAMA (dataset `vlm-edge-tune-data`, dibangun scripts/tuning/
build_tune_dataset.py, bebas kebocoran thd 300 sampel eval Fase A).

MODE (CONFIG["mode"]) -- UBAH sebelum `kaggle kernels push` (env var terbukti tak andal lewat CLI push):
  "smoke" -- UJI ASAP utk tiap model di CONFIG["smoke_models"]; membuktikan, bukan mengasumsikan:
               1. model termuat & loss berhingga pada campuran 5 domain NYATA (termasuk VisDrone: urutan terpanjang)
               2. memori GPU cukup (puncak GB tercatat) & tak ada sampel terpotong
               3. adapter terunggah ke Kaggle Dataset
               4. ADAPTOR EVALUASI sungguhan (scripts/eval/models/*, adapter_path) memuat adapter itu & memprediksi
               5. detik/langkah pada campuran nyata -> proyeksi biaya penuh
             Laporan: /kaggle/working/smoke_report.json. (Lanjut-latih lintas sesi sudah terbukti di uji asap Fase C
             v3 dan kodenya tak berubah, jadi tidak diulang di sini.)
  "full"  -- latih CONFIG["model"] penuh (rex | qwen | yolo); VLM lanjut otomatis dari checkpoint terakhir:
             jalankan ulang kernel yang sama tiap sesi sampai training_metadata.complete = true.
  "merge_check" -- uji ekuivalensi merge LoRA (scripts/tuning/merge_equivalence_check.py) utk CONFIG["model"] (rex | qwen)
             pada adapter PENUH dari dataset ckpt: bila merge setara tanpa-merge, evaluasi tuned secepat bawaan.

Cara push:  cd scripts/kaggle/tune-train && kaggle kernels push -p .
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

KERNEL_T0 = time.time()
CONFIG = {
    "mode": "smoke",                       # smoke | full | merge_check
    "model": "rex",                        # hanya utk mode full: rex | qwen | yolo
    "smoke_models": ["rex", "qwen", "yolo"],
    "repo_dir": "/kaggle/tmp/Vlm-Edge-Pi",
    "data_candidates": ["/kaggle/input/vlm-edge-tune-data",
                        "/kaggle/input/datasets/dimaspashaakrilian/vlm-edge-tune-data"],
    "ckpt_dataset": {"rex": "dimaspashaakrilian/vlm-edge-tune-ckpt-rex",
                     "qwen": "dimaspashaakrilian/vlm-edge-tune-ckpt-qwen",
                     "yolo": "dimaspashaakrilian/vlm-edge-tune-ckpt-yolo"},
    "smoke_dataset": {"rex": "dimaspashaakrilian/vlm-edge-tune-smoke-rex",
                      "qwen": "dimaspashaakrilian/vlm-edge-tune-smoke-qwen",
                      "yolo": "dimaspashaakrilian/vlm-edge-tune-smoke-yolo"},
    "credentials_path_candidates": [
        "/kaggle/input/vlm-edge-pi-credentials/credentials.json",
        "/kaggle/input/datasets/dimaspashaakrilian/vlm-edge-pi-credentials/credentials.json",
    ],
    # versi DIPIN = lingkungan Fase A/C yang terbukti; ultralytics dipin ke versi yang mereproduksi hasil Kaggle Fase A.
    "pip": ("torch==2.7.1 torchvision==0.22.1 transformers==4.51.3 accelerate==1.10.1 peft==0.15.2 "
            "bitsandbytes==0.46.1 Pillow==10.4.0 huggingface_hub qwen_vl_utils==0.0.14 kagglehub"),
    "pip_yolo": "ultralytics==8.4.170",
    # panjang urutan maks per model (token). Qwen: JSON ±28 token/kotak -> VisDrone jauh lebih panjang dari Rex.
    "max_length": {"rex": 4096, "qwen": 6144},
    "time_budget_hours": 11.0,
    "yolo_epochs": 30,
    "smoke_steps": 12,                     # langkah optimasi (x8 gambar) per VLM pada uji asap
}
WORK = Path("/kaggle/working")
PER_FORMAT = {"rex": "rex", "qwen": "qwen"}


def log(msg: str) -> None:
    print(f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}] {msg}", flush=True)


def run(cmd: str, check: bool = True, env: dict | None = None, tee: Path | None = None) -> subprocess.CompletedProcess:
    log(f"$ {cmd}")
    if tee:                                  # simpan keluaran utk diperiksa (mis. peringatan sampel terpotong)
        return subprocess.run(f"set -o pipefail; {cmd} 2>&1 | tee {tee}", shell=True, check=check, env=env,
                              executable="/bin/bash")
    return subprocess.run(cmd, shell=True, check=check, env=env)


def credentials() -> dict:
    for p in CONFIG["credentials_path_candidates"]:
        if Path(p).exists():
            return json.loads(Path(p).read_text())
    return {}


def setup(need_yolo: bool) -> tuple[str, str]:
    cred = credentials()
    if cred.get("KAGGLE_USERNAME") and cred.get("KAGGLE_KEY"):
        os.environ["KAGGLE_USERNAME"], os.environ["KAGGLE_KEY"] = cred["KAGGLE_USERNAME"], cred["KAGGLE_KEY"]
        log("✅ Kaggle API auth OK")
    else:
        sys.exit("❌ kredensial Kaggle tidak ada -- adapter tidak bisa diunggah, batal")
    os.environ["VLM_EDGE_DISABLE_MODEL_CACHE"] = "1"   # cek adaptor evaluasi: tanpa unggah ulang bobot ke Kaggle Models
    repo = CONFIG["repo_dir"]
    if not Path(repo).exists():
        tok = cred.get("GITHUB_TOKEN", "")
        url = (f"https://{tok}@github.com/PashaAkrilian/Vlm-Edge-Pi.git" if tok
               else "https://github.com/PashaAkrilian/Vlm-Edge-Pi.git")
        run(f"git clone -q --depth 1 {url} {repo}")
    run(f"git -C {repo} log --oneline -1")
    run(f"{sys.executable} -m pip install -q {CONFIG['pip']}")
    if need_yolo:
        run(f"{sys.executable} -m pip install -q {CONFIG['pip_yolo']}")
    run(f"{sys.executable} -c \"import torch,transformers,peft,bitsandbytes as b;"
        f"print('VERSI', torch.__version__, transformers.__version__, peft.__version__, b.__version__,"
        f" torch.cuda.get_device_name(0), torch.cuda.get_device_capability(0))\"")
    src = next((c for c in CONFIG["data_candidates"] if Path(c, "manifest.jsonl").exists()), None)
    if src is None:
        sys.exit(f"❌ dataset latih tidak ditemukan di {CONFIG['data_candidates']}")
    # ⚠️ Kaggle MERATAKAN folder yang diunggah -> semua gambar dibungkus SATU arsip `images.pack` (ekstensi netral,
    # tidak dibongkar Kaggle); struktur images/<domain>/<uid>.jpg dipulihkan di sini sehingga jalur manifes valid.
    data = "/kaggle/tmp/tune-data"
    if not Path(data, "manifest.jsonl").exists():
        import tarfile
        Path(data).mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(src, "manifest.jsonl"), data)
        with tarfile.open(Path(src, "images.pack")) as tf:
            try:
                tf.extractall(data, filter="data")
            except TypeError:
                tf.extractall(data)
    n = sum(1 for _ in open(Path(data, "manifest.jsonl")))
    n_img = sum(1 for _ in Path(data, "images").rglob("*.jpg"))
    if n != n_img:
        sys.exit(f"❌ manifes {n} baris != {n_img} gambar hasil ekstraksi -- dataset rusak")
    log(f"✅ data latih: {data} ({n} gambar, manifes cocok)")
    return repo, data


def meta(out: str) -> dict:
    p = Path(out, "training_metadata.json")
    return json.loads(p.read_text()) if p.exists() else {}


def finite_losses(m: dict) -> tuple[bool, list]:
    losses = [x.get("loss", x.get("train_loss")) for x in m.get("log_tail", []) if "loss" in x or "train_loss" in x]
    return bool(losses) and all(v == v and abs(v) != float("inf") for v in losses), losses


def vlm_cmd(model: str, repo: str, data: str, out: str, slug: str, extra: str) -> str:
    return (f"{sys.executable} {repo}/scripts/tuning/qlora_finetune.py --manifest {data} --format {PER_FORMAT[model]} "
            f"--output-dir {out} --kaggle-dataset {slug} --max-length {CONFIG['max_length'][model]} {extra}")


def kaggle_upload(slug: str, files: list[Path], msg: str) -> bool:
    """Unggah beberapa berkas sbg 1 versi Kaggle Dataset privat (buat bila belum ada)."""
    with tempfile.TemporaryDirectory() as tmp:
        for f in files:
            shutil.copy2(f, Path(tmp) / f.name)
        (Path(tmp) / "dataset-metadata.json").write_text(json.dumps(
            {"id": slug, "title": slug.split("/")[-1], "licenses": [{"name": "other"}]}))
        exists = subprocess.run(f"kaggle datasets status {slug}", shell=True, capture_output=True,
                                text=True, timeout=300).returncode == 0
        cmd = (f"kaggle datasets version -p {tmp} -m '{msg}' --quiet" if exists
               else f"kaggle datasets create -p {tmp} --quiet")
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=3600)
        out = (r.stdout + r.stderr)
        # ⚠️ `kaggle datasets create` mengembalikan rc 0 walau GAGAL ("creation error ... already in use"): sahkan lewat teks.
        ok = r.returncode == 0 and "being created" in out.lower() and "error" not in out.lower()
        log(f"   {'versi baru' if exists else 'buat'} dataset {slug}: {'OK' if ok else 'GAGAL'} {out.strip()[:140]}")
        return ok


def infer_check(model: str, repo: str, data: str, adapter: str, out_json: Path, env: dict,
                min_domains: int = 3) -> dict:
    r = run(f"{sys.executable} {repo}/scripts/tuning/infer_check_adapter.py --model {model} --adapter {adapter} "
            f"--manifest {data} --out {out_json} --min-domains {min_domains}", check=False, env=env)
    return json.loads(out_json.read_text()) if out_json.exists() else {"pass": False, "rc": r.returncode}


def smoke_vlm(model: str, repo: str, data: str, env: dict) -> dict:
    out = str(WORK / f"smoke_{model}")
    steps = CONFIG["smoke_steps"]
    n_img = steps * 8
    rep: dict = {"model": model, "started": datetime.now(timezone.utc).isoformat()}
    t0 = time.time()
    # --n-samples N: contoh MERATA lintas manifes (semua domain, termasuk VisDrone), bukan hanya blok pertama.
    r = run(vlm_cmd(model, repo, data, out, CONFIG["smoke_dataset"][model],
                    f"--n-samples {n_img} --max-steps {steps} --save-steps {steps} --sync-every-min 0 "
                    f"--time-budget-hours 1.5"), check=False, env=env, tee=WORK / f"train_{model}.log")
    m = meta(out)
    ok, losses = finite_losses(m)
    rep["train"] = {"rc": r.returncode, "wall_s": round(time.time() - t0),
                    **{k: m.get(k) for k in ("global_step", "max_steps", "complete", "precision", "seconds_per_step",
                                             "peak_gpu_gb", "log_tail")}}
    rep["checks"] = {"loss_finite": ok, "completed": bool(m.get("complete")),
                     "no_truncation": ("dipotong" not in (WORK / f"train_{model}.log").read_text()
                                       if (WORK / f"train_{model}.log").exists() else False)}
    sps = m.get("seconds_per_step")
    if sps:
        # langkah penuh = ceil(jumlah gambar manifes / 8); detik/langkah diukur pada campuran data nyata
        n_all = sum(1 for _ in open(Path(data, "manifest.jsonl")))
        steps_full = -(-n_all // 8)
        rep["projection"] = {"images": n_all, "steps_full": steps_full, "seconds_per_step": sps,
                             "hours_full": round(steps_full * sps / 3600, 2)}
    if m.get("complete"):
        ic = infer_check(model, repo, data, out, WORK / f"infer_{model}.json", env)
        rep["inference_check"] = {k: ic.get(k) for k in ("pass", "load_s", "f1_micro_insample", "domains_with_boxes")}
        rep["checks"]["adapter_loads_and_predicts_via_eval_adapter"] = bool(ic.get("pass"))
    rep["all_pass"] = all(rep["checks"].values())
    return rep


def smoke_yolo(repo: str, data: str, env: dict) -> dict:
    out = WORK / "smoke_yolo"
    t0 = time.time()
    r = run(f"{sys.executable} {repo}/scripts/tuning/yolo_world_finetune.py --manifest {data} --out {out} "
            f"--n-samples 400 --epochs 2 --batch 16 --device 0", check=False, env=env)
    w = out / "yolo_world_tuned.pt"
    rep: dict = {"model": "yolo", "train": {"rc": r.returncode, "wall_s": round(time.time() - t0)},
                 "checks": {"trained": w.exists()}}
    if w.exists():
        kaggle_upload(CONFIG["smoke_dataset"]["yolo"], [w, out / "training_metadata.json"], "smoke")
        # smoke = 2 epoch pada 400 gbr (±50 iterasi): model belum mendeteksi di semua domain; yang diuji = jalur muat+prediksi
        ic = infer_check("yolo", repo, data, str(w), WORK / "infer_yolo.json", env, min_domains=1)
        rep["inference_check"] = {k: ic.get(k) for k in ("pass", "f1_micro_insample", "domains_with_boxes")}
        rep["checks"]["adapter_loads_and_predicts_via_eval_adapter"] = bool(ic.get("pass"))
        rep["train"]["wall_s_per_epoch_est"] = round((time.time() - t0) / 2)
    rep["all_pass"] = all(rep["checks"].values())
    return rep


def smoke(repo: str, data: str) -> None:
    env = dict(os.environ, CUDA_VISIBLE_DEVICES="0", PYTHONUNBUFFERED="1",
               PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True")      # GPU mepet (Qwen puncak 13,4 GiB dari 14,5): kurangi fragmentasi
    report: dict = {"started": datetime.now(timezone.utc).isoformat(), "models": {}}
    for m in CONFIG["smoke_models"]:
        log("=" * 60 + f"\n   SMOKE {m}")
        try:
            report["models"][m] = smoke_yolo(repo, data, env) if m == "yolo" else smoke_vlm(m, repo, data, env)
        except Exception as e:                                      # satu model gagal tak menghentikan yang lain
            report["models"][m] = {"all_pass": False, "error": f"{type(e).__name__}: {e}"}
        (WORK / "smoke_report.json").write_text(json.dumps(report, indent=1))
        shutil.rmtree(WORK / f"smoke_{m}", ignore_errors=True) if m != "yolo" else None   # lepas disk utk model berikut
    report["all_pass"] = all(v.get("all_pass") for v in report["models"].values())
    (WORK / "smoke_report.json").write_text(json.dumps(report, indent=1))
    log("=" * 60)
    for m, v in report["models"].items():
        log(f"  {'✅' if v.get('all_pass') else '❌'} {m}: {json.dumps({k: v.get(k) for k in ('checks', 'projection', 'error')})[:300]}")
    log(f"  SEMUA LULUS: {report['all_pass']}")


def full(repo: str, data: str) -> None:
    model = CONFIG["model"]
    env = dict(os.environ, CUDA_VISIBLE_DEVICES="0", PYTHONUNBUFFERED="1",
               PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True")
    elapsed_h = (time.time() - KERNEL_T0) / 3600
    budget = max(0.5, CONFIG["time_budget_hours"] - elapsed_h)
    if model == "yolo":
        out = WORK / "yolo"
        run(f"{sys.executable} {repo}/scripts/tuning/yolo_world_finetune.py --manifest {data} --out {out} "
            f"--epochs {CONFIG['yolo_epochs']} --batch 16 --device 0", check=False, env=env)
        w = out / "yolo_world_tuned.pt"
        if w.exists():
            kaggle_upload(CONFIG["ckpt_dataset"]["yolo"], [w, out / "training_metadata.json"], "full")
            ic = infer_check("yolo", repo, data, str(w), WORK / "infer_yolo.json", env)
            log(f"infer-check: {ic.get('pass')} F1 in-sample {ic.get('f1_micro_insample')}")
        return
    out = str(WORK / model)
    run(vlm_cmd(model, repo, data, out, CONFIG["ckpt_dataset"][model],
                f"--n-epochs 1 --save-steps 100 --time-budget-hours {budget:.2f}"), check=False, env=env)
    m = meta(out)
    log(json.dumps({k: m.get(k) for k in ("global_step", "max_steps", "complete", "seconds_per_step", "peak_gpu_gb")}))
    if m.get("complete"):
        ic = infer_check(model, repo, data, out, WORK / f"infer_{model}.json", env)
        log(f"infer-check: {ic.get('pass')} F1 in-sample {ic.get('f1_micro_insample')} -- adapter akhir ada di "
            f"{CONFIG['ckpt_dataset'][model]} (akar arsip qlora_state.pack)")
    else:
        log("⏸️  BELUM selesai -- jalankan ulang kernel ini utk melanjutkan dari checkpoint")


def merge_check(repo: str, data: str) -> None:
    model = CONFIG["model"]
    if model not in ("rex", "qwen"):
        sys.exit("❌ merge_check hanya utk rex | qwen")
    env = dict(os.environ, CUDA_VISIBLE_DEVICES="0", PYTHONUNBUFFERED="1", PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True")
    sys.path.insert(0, f"{repo}/scripts/eval")
    from adapter_fetch import fetch_adapter
    adapter = fetch_adapter({"rex": "rex-omni", "qwen": "qwen2.5-vl"}[model], CONFIG["ckpt_dataset"][model])
    out = WORK / f"merge_{model}.json"
    run(f"{sys.executable} {repo}/scripts/tuning/merge_equivalence_check.py --model {model} --adapter {adapter} "
        f"--manifest {data} --out {out}", check=False, env=env)
    log(out.read_text() if out.exists() else "❌ laporan merge tidak terbentuk")


def main() -> None:
    log(f"Tuning seimbang -- mode {CONFIG['mode']}" + (f", model {CONFIG['model']}" if CONFIG["mode"] != "smoke" else ""))
    need_yolo = (CONFIG["model"] == "yolo") if CONFIG["mode"] != "smoke" else ("yolo" in CONFIG["smoke_models"])
    repo, data = setup(need_yolo)
    {"smoke": smoke, "full": full, "merge_check": merge_check}[CONFIG["mode"]](repo, data)


if __name__ == "__main__":
    main()
