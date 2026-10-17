#!/usr/bin/env python3
"""Heartbeat tahap run Fase B ke dataset Kaggle TERPISAH (HB_DATASET).

[2026-10-17] Lahir dari insiden: kernel eval akun2 jalan 4 jam tanpa satu pun
sinkronisasi hasil, dan Kaggle TIDAK menyediakan log selama sesi berjalan
(`kernels logs` baru terisi setelah run selesai; stream RPC butuh web-session).
Satu-satunya jendela observasi dari luar = dataset. Fungsi ini menulis
`heartbeat.json` berisi {stage, detail, t, elapsed_s} dan meng-version-kannya ke
dataset HB_DATASET (bukan dataset hasil -- supaya tidak pernah menyentuh file
resume skenario). Versi ber-timestamp juga mencatat tahap pada pesan commit-nya,
sehingga riwayat versi dataset = garis waktu tahap run.

Pemakaian:
  hb("runner-start"); hb("scenario:B5", "detection/q5_km")  # fail-soft, selalu lanjut
  HB_DATASET          env: owner/fase-b-hb-heartbeat (default diturunkan oleh wrapper)
  FASE_B_HB_DISABLED  "1" = matikan (cetak saja)

Panggilan pertama per sesi MENCIPTAKAN dataset bila belum ada (create gagal jika
sudah ada -- diabaikan, lanjut version). Import aman di script yang berjalan
lokal (tanpa kaggle/CLI: hanya cetak).
"""
import json
import os
import subprocess
import tempfile
import time
from datetime import datetime, timezone

_T0 = time.time()


def hb(stage: str, detail: str = "") -> None:
    """Catat tahap -- tidak pernah raise."""
    payload = {
        "stage": stage,
        "detail": detail,
        "t": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "elapsed_s": round(time.time() - _T0, 1),
    }
    print(f"[hb] {stage}" + (f" | {detail}" if detail else ""), flush=True)
    ds = os.environ.get("HB_DATASET", "")
    if not ds or os.environ.get("FASE_B_HB_DISABLED") == "1":
        return
    try:
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "heartbeat.json"), "w") as f:
                json.dump(payload, f, indent=2)
            with open(os.path.join(td, "dataset-metadata.json"), "w") as f:
                # `licenses` WAJIB utk `datasets create` (tanpa: "Key licenses not
                # found in data"); `datasets version` sendiri hanya butuh {id,title}.
                json.dump({"id": ds, "title": ds.split("/")[-1],
                           "licenses": [{"name": "Other"}]}, f)
            msg = f"hb {stage}"[:95].replace("'", "")
            # [2026-10-18] Pola LAMA `create || version` = BUNUH-HDIRI: `datasets
            # create` pada dataset yg sudah ada exit 0 ("title already in use"
            # TAPI rc=0) -> `version` tak pernah jalan -> hb senyap (insiden run
            # B1-B24: semua [hb] scenario:* tercetak tapi dataset diam). Pola
            # benar: version dulu (dataset sudah ada), create sbg cadangan pertama
            # kali. Sama persis dgn _hb() wrapper fase_b_run.py.
            r = subprocess.run(
                f"kaggle datasets version -p {td} -m '{msg}' -r zip -q || "
                f"kaggle datasets create -p {td} -r zip -q",
                shell=True, capture_output=True, text=True, timeout=180,
            )
            if r.returncode != 0:
                print(f"[hb] version gagal rc={r.returncode}: "
                      f"{(r.stderr or r.stdout).strip()[:200]}", flush=True)
    except Exception as e:  # noqa: BLE001 -- heartbeat harus selalu fail-soft
        print(f"[hb] gagal version {ds}: {type(e).__name__}: {e}", flush=True)
