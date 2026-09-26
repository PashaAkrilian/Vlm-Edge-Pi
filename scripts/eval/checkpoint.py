"""
Protokol checkpoint/resume untuk run evaluasi (lihat docs/riset/desain-penelitian.md §8.2).

Desain: satu sumber kebenaran (JSONL append-only). Manifest "sample_id yang sudah
selesai" TIDAK disimpan terpisah -- diturunkan langsung dari isi file JSONL setiap
resume. Ini sengaja lebih sederhana dari desain awal (manifest terpisah): dua file
yang harus selalu sinkron adalah sumber bug klasik (mis. proses mati tepat setelah
tulis JSONL tapi sebelum update manifest -> makin tidak sinkron). Satu file yang
di-append per baris per sample sudah cukup jadi manifest sekaligus data.

Upload checkpoint berkala ke Kaggle Dataset privat (tiap ~25 sampel, lihat
desain-penelitian.md §8.2) SENGAJA tidak diimplementasikan di sini -- itu detail
spesifik lingkungan Kaggle, bukan bagian harness yang portable/testable secara
lokal. Kernel Kaggle nanti (scripts/kaggle/eval-calibration/) yang mewire hook
`on_batch` di bawah ke pemanggilan `kaggle datasets version`.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any


class ResumableCheckpoint:
    """Checkpoint append-only berbasis JSONL dengan dukungan resume.

    Setiap baris JSONL = satu hasil evaluasi untuk satu sample_id. Saat resume,
    baris yang sudah ada dibaca untuk tahu sample_id mana yang boleh dilewati --
    TIDAK ada inferensi ulang untuk sample yang sudah selesai.
    """

    def __init__(self, output_path: str | Path, on_batch: Callable[[int], None] | None = None,
                 batch_size: int = 25):
        self.output_path = Path(output_path)
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        self.on_batch = on_batch
        self.batch_size = batch_size
        self._done_ids: set[str] = self._scan_done_ids()
        self._since_last_batch = 0

    def _scan_done_ids(self) -> set[str]:
        """Baca JSONL yang sudah ada (kalau ada) untuk menentukan sample_id yang
        sudah selesai. Baris yang gagal di-parse (mis. file terpotong karena crash
        di tengah penulisan baris terakhir) DIABAIKAN, bukan bikin seluruh resume
        gagal -- konsisten dengan filosofi "jangan hilang progres karena crash"."""
        done: set[str] = set()
        if not self.output_path.exists():
            return done
        with open(self.output_path, encoding="utf-8") as f:
            for line_no, line in enumerate(f, start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    print(
                        f"[checkpoint] WARNING: baris {line_no} di {self.output_path} "
                        f"rusak (kemungkinan crash saat penulisan), diabaikan."
                    )
                    continue
                sid = record.get("sample_id")
                if sid is not None:
                    done.add(str(sid))
        return done

    @property
    def done_ids(self) -> set[str]:
        return self._done_ids

    def is_done(self, sample_id: str) -> bool:
        return str(sample_id) in self._done_ids

    def append(self, record: dict[str, Any]) -> None:
        """Tulis satu hasil ke JSONL. `record` WAJIB punya key 'sample_id'.

        Flush + fsync tiap baris (bukan buffered) -- ini eval berjalan berjam-jam
        di kernel Kaggle yang bisa mati kapan saja (limit waktu/koneksi putus);
        lebih baik I/O sedikit lebih lambat daripada kehilangan progres.
        """
        if "sample_id" not in record:
            raise ValueError("record harus punya key 'sample_id' untuk bisa di-resume")
        sid = str(record["sample_id"])
        if sid in self._done_ids:
            # Sudah pernah ditulis -- jangan duplikat (mis. kalau caller lupa cek is_done).
            return
        with open(self.output_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
        self._done_ids.add(sid)
        self._since_last_batch += 1
        if self.on_batch is not None and self._since_last_batch >= self.batch_size:
            self.on_batch(len(self._done_ids))
            self._since_last_batch = 0

    def read_all(self) -> list[dict[str, Any]]:
        """Baca semua record yang sudah tersimpan (untuk agregasi metrik akhir)."""
        records = []
        if not self.output_path.exists():
            return records
        with open(self.output_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return records


def atomic_write_json(path: str | Path, data: Any) -> None:
    """Tulis JSON secara atomik (write ke temp file lalu rename) -- dipakai untuk
    file ringkasan/summary yang ditulis ulang penuh tiap kali (bukan append-only),
    supaya tidak ada file setengah-tertulis kalau proses mati di tengah jalan."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, path)
    except BaseException:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise
