"""
Implementasi `scenario_registry.jsonl` -- layer checkpoint KEDUA, di atas manifest
per-sampel (`checkpoint.py`/`kaggle_checkpoint.py`). Skema resmi: `docs/riset/skema-evaluasi.md` §2.2.
Desain: `docs/riset/desain-penelitian.md` §12.4 ("Protokol Checkpoint Level-Skenario").

Manifest per-sampel menangani resume DI DALAM 1 skenario (crash di tengah 300 gambar).
Registry ini menangani skip-jika-selesai ANTAR skenario (mis. orchestrator Fase A
diinterupsi setelah scenario A7 selesai tapi sebelum A8 mulai -- run ulang harus lanjut
dari A8, bukan ulang dari A1). Sebelumnya HANYA didesain di dokumen (2026-09-07),
BELUM ada kode sampai modul ini ditulis (2026-09-10).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class ScenarioRegistry:
    """JSONL append-only. Baris PALING BAWAH dgn `scenario_id` sama yang dianggap
    valid/terbaru (konsisten dgn §2.2) -- jadi status bisa di-update (mis.
    in_progress -> done) cukup dgn append baris baru, TANPA rewrite file."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._latest: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        with open(self.path, encoding="utf-8") as f:
            for line_no, line in enumerate(f, start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    print(f"[scenario_registry] WARNING: baris {line_no} rusak, diabaikan.")
                    continue
                self._latest[row["scenario_id"]] = row  # baris bawah menang, sesuai desain

    def status(self, scenario_id: str) -> str | None:
        """None kalau skenario belum pernah tercatat sama sekali."""
        row = self._latest.get(scenario_id)
        return row["status"] if row else None

    def is_done(self, scenario_id: str) -> bool:
        return self.status(scenario_id) == "done"

    def _append(
        self,
        scenario_id: str,
        phase: str,
        status: str,
        params: dict[str, Any],
        output_path: str = "",
        summary: dict[str, Any] | None = None,
    ) -> None:
        row = {
            "scenario_id": scenario_id,
            "phase": phase,
            "status": status,
            "params": params,
            "output_path": output_path,
            "summary": summary,
            "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        self._latest[scenario_id] = row

    def mark_in_progress(
        self, scenario_id: str, phase: str, params: dict[str, Any], output_path: str
    ) -> None:
        self._append(scenario_id, phase, "in_progress", params, output_path)

    def mark_done(
        self,
        scenario_id: str,
        phase: str,
        params: dict[str, Any],
        output_path: str,
        summary: dict[str, Any],
    ) -> None:
        self._append(scenario_id, phase, "done", params, output_path, summary)

    def mark_not_implemented(
        self, scenario_id: str, phase: str, params: dict[str, Any], reason: str
    ) -> None:
        """Status KHUSUS -- BEDA dari 'model tidak mampu task ini' (temuan ilmiah,
        dicatat sbg task coverage rendah di Tabel A1, desain-penelitian.md §12.1). Ini
        murni gap ENGINEERING (adapter/dataset loader belum ditulis) -- JANGAN pernah
        dilaporkan sbg hasil task-coverage di skripsi, itu klaim yang salah/menyesatkan.
        `status="not_implemented"` sengaja BUKAN nilai enum resmi Schema.md §2.2
        (cuma "in_progress"|"done") -- perluasan disengaja, didokumentasikan di sini
        supaya reader kode tidak bingung kenapa ada nilai ke-3."""
        self._append(scenario_id, phase, "not_implemented", params, "", {"reason": reason})

    def summary_table(self) -> list[dict[str, Any]]:
        """Semua baris TERBARU (bukan histori penuh) -- utk laporan status cepat."""
        return list(self._latest.values())

    def summary_table_by_id(self) -> dict[str, dict[str, Any]]:
        """[BARU 2026-09-13] Sama dgn summary_table() tapi di-index scenario_id --
        dipakai run_fase_a.py utk cek `summary.n_samples` (deteksi skenario "done"
        TAPI belum penuh N_SAMPLES, lihat `--resume-incomplete` di situ)."""
        return dict(self._latest)

    # ─── Sync Kaggle (opsional, §12.4 poin 5) ──────────────────────
    # Pola SAMA dgn kaggle_checkpoint.py::KaggleCheckpoint (subprocess `kaggle
    # datasets download/version`, dataset-metadata.json wajib ditulis -- lihat fix
    # 2026-09-08 di file itu) TAPI disederhanakan: registry ini kecil (puluhan baris,
    # bukan ribuan sample) jadi upload SETIAP kali 1 skenario selesai (bukan di-batch
    # per-N seperti checkpoint sample), dan TIDAK subclass KaggleCheckpoint krn field
    # kuncinya beda (`scenario_id` vs `sample_id`) -- reimplementasi ringan, bukan
    # dipaksa reuse yang malah bikin coupling salah.

    def download_from_kaggle(self, dataset_slug: str) -> bool:
        """Fail-soft: return False kalau gagal (dataset belum ada dll), TIDAK raise --
        registry lokal (kalau ada) tetap dipakai apa adanya."""
        try:
            result = subprocess.run(
                f"kaggle datasets download -d {dataset_slug} --path /tmp/scenario_dl "
                f"--force --quiet",
                shell=True, capture_output=True, text=True, timeout=120,
            )
            if result.returncode != 0:
                print(f"[scenario_registry] Download gagal (mungkin belum ada): "
                      f"{result.stderr.strip()[:200]}")
                return False
            zip_dir = Path("/tmp/scenario_dl")
            for zf in zip_dir.glob("*.zip"):
                subprocess.run(f"unzip -o {zf} -d {zip_dir}", shell=True, check=True)
            for jf in zip_dir.rglob("*.jsonl"):
                if jf.stat().st_size > 0:
                    shutil.copy2(jf, self.path)
                    self._latest.clear()
                    self._load()
                    print(f"[scenario_registry] Downloaded: {len(self._latest)} skenario tercatat")
                    return True
            return False
        except Exception as e:
            print(f"[scenario_registry] Download gagal ({type(e).__name__}: {e})")
            return False

    def upload_to_kaggle(self, dataset_slug: str) -> bool:
        if not self.path.exists() or self.path.stat().st_size == 0:
            return False
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                dst = Path(tmpdir) / self.path.name
                shutil.copy2(self.path, dst)
                metadata = Path(tmpdir) / "dataset-metadata.json"
                metadata.write_text(json.dumps({
                    "id": dataset_slug, "title": dataset_slug.split("/")[-1],
                }))
                result = subprocess.run(
                    f"kaggle datasets version -p {tmpdir} "
                    f"-m 'registry {len(self._latest)} skenario' -r zip --quiet",
                    shell=True, capture_output=True, text=True, timeout=300,
                )
                if result.returncode != 0:
                    print(f"[scenario_registry] Upload gagal: {result.stderr.strip()[:200]}")
                    return False
                print(f"[scenario_registry] ✅ Upload: {len(self._latest)} skenario → {dataset_slug}")
                return True
        except Exception as e:
            print(f"[scenario_registry] Upload gagal ({type(e).__name__}: {e})")
            return False
