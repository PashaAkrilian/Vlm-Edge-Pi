"""Unduh adapter hasil tuning dari Kaggle Dataset (ckpt/smoke) -> jalur adapter siap dipasang. Dipakai kernel evaluasi
(fase-t) dan kernel uji ekuivalensi merge (tune-train). K5, 2026-10-01/02.

VLM  : arsip `qlora_state.pack` (tar). Adapter akhir ada di AKAR arsip BILA unggahan akhir sampai; bila tidak, dipakai
       checkpoint TERAKHIR dgn syarat langkahnya == langkah akhir pelatihan (diperiksa, bukan diasumsikan).
YOLO : berkas `yolo_world_tuned.pt`.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tarfile
import time
import zipfile
from pathlib import Path


def log(msg: str) -> None:
    print(msg, flush=True)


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
