"""
Kaggle Dataset checkpoint — upload/download JSONL ke Kaggle Dataset privat.

Masalah yang diselesaikan:
  Kaggle memberi waktu 12 jam per kernel run. Kalau evaluasi butuh >12 jam,
  proses DI-KILL oleh Kaggle tanpa peringatan. File di /kaggle/working/ HILANG
  saat kernel selesai (baik normal maupun kill). Satu-satunya cara MEMPERTAHANKAN
  progres adalah upload ke Kaggle Dataset privat (persist lintas run).

Alur:
  1. Run pertama: download JSONL terakhir dari Kaggle Dataset (kalau ada) → resume
  2. Tiap N sampel: upload JSONL terbaru ke Kaggle Dataset
  3. Run kedua: download lagi → otomatis skip sample yang sudah selesai
  4. Ulangi sampai semua sampel selesai

Kaggle Dataset = versioned file storage. `kaggle datasets version` membuat versi
baru dari file yang sudah ada. Kita pakai satu file JSONL yang di-overwrite setiap
upload (bukan append ke versi berbeda) supaya download-nya sederhana.

Prasyarat:
  - Dataset privat sudah dibuat manual sekali: `kaggle datasets create -p /tmp/ckpt -r zip`
  - Kaggle Secrets: KAGGLE_USERNAME + KAGGLE_KEY (untuk API auth)

Fail-soft: semua operasi upload/download di-wrap try-except. Kalau Kaggle API
gagal, evaluasi TETAP jalan (cuma checkpoint tidak ter-upload, ambil manual).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any


class KaggleCheckpoint:
    """Checkpoint yang bisa upload/download ke/from Kaggle Dataset privat.

    Compatibel dengan ResumableCheckpoint interface (is_done, append, read_all),
    tapi dengan kemampuan sync ke Kaggle Dataset.
    """

    def __init__(
        self,
        output_path: str | Path,
        dataset_slug: str,
        on_batch=None,
        batch_size: int = 25,
        auto_sync: bool = True,
        max_seconds_between_uploads: float = 600.0,
    ):
        """
        Args:
            output_path: Path JSONL lokal (akan di-upload ke Kaggle Dataset)
            dataset_slug: Kaggle Dataset slug (e.g., "username/dataset-name")
            on_batch: Callback setiap batch_size sample (opsional)
            batch_size: Upload ke Kaggle setiap N sample
            auto_sync: Auto download saat init, auto upload saat batch
            max_seconds_between_uploads: Upload juga kalau sudah selama ini sejak
                upload terakhir, WALAU belum genap `batch_size` sample.

        ⚠️ [BARU 2026-09-13] Kenapa perlu batas WAKTU, bukan cuma batas jumlah:
        tiap record memang sudah di-`fsync` ke disk lokal, TAPI /kaggle/working
        DIHAPUS antar-run, jadi yang benar-benar aman cuma yang sudah ter-upload.
        Dengan batas jumlah saja, jendela kehilangan = batch_size x detik-per-sampel
        -- dan itu tidak terbatas: model lambat terukur nyata di Fase A (InternVL2
        36 dtk/sampel, LocateAnything 24 dtk/sampel) membuat 10 sampel = 4-6 menit,
        dan satu skenario yang jauh lebih lambat bisa berjam-jam tanpa satu pun
        upload. Batas waktu membuat kerugian maksimum saat kernel dibunuh PAKSA
        (SIGKILL, tanpa kesempatan menjalankan force_upload) terbatas pada
        `max_seconds_between_uploads`, berapa pun lambatnya model.
        """
        self.output_path = Path(output_path)
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        self.dataset_slug = dataset_slug
        self.on_batch = on_batch
        self.batch_size = batch_size
        self.auto_sync = auto_sync
        self.max_seconds_between_uploads = max_seconds_between_uploads
        self._done_ids: set[str] = set()
        self._since_last_batch = 0
        self._upload_count = 0
        self._last_upload_t = time.time()

        # Sync: download dari Kaggle dulu, lalu scan lokal
        if self.auto_sync:
            self._download_from_kaggle()

        self._done_ids = self._scan_done_ids()

    # ─── Kaggle Sync ──────────────────────────────────────────────

    def _download_from_kaggle(self) -> bool:
        """Download JSONL terbaru dari Kaggle Dataset privat.

        Return True kalau berhasil download, False kalau gagal (dataset
        belum ada, auth gagal, dll). FAIL-SOFT: evaluasi tetap jalan.

        ⚠️ [FIX 2026-09-14] SEBELUM fix ini, pencarian file JSONL TIDAK difilter
        nama -- `zip_path.rglob("*.jsonl")` lalu ambil file NON-KOSONG PERTAMA
        yang ditemukan, apa pun namanya, dan copy ke `self.output_path`. Dataset
        Kaggle ini dipakai BERSAMA oleh SEMUA ~20 skenario Fase A (satu dataset
        slug, `run_fase_a.py` mengoper slug yang sama ke tiap panggilan
        `run_eval.run()`) PLUS `scenario_registry.jsonl` -- begitu dataset berisi
        lebih dari 1 file (yang SELALU terjadi setelah skenario pertama), urutan
        `rglob()` (bergantung filesystem, TIDAK dijamin alfabetis atau konsisten
        antar sistem) menentukan file MANA yang ditimpakan ke skenario yang
        sedang restore -- bisa jadi file skenario LAIN, atau bahkan
        `scenario_registry.jsonl` itu sendiri (baris registry tidak punya
        `sample_id`, jadi `_scan_done_ids()` akan melihatnya sbg 0 sample done --
        gagal-aman dlm arti tidak salah resume, TAPI tetap menimpa file lokal yg
        sudah benar dgn isi yang salah total).

        Diverifikasi 2026-09-14: dicoba lokal, `rglob()` pada dataset yang sama
        BENAR mengembalikan `scenario_registry.jsonl` sebagai entri PERTAMA --
        TAPI pengecekan 18 file skenario yang sudah selesai (semua kernel run
        v1-v11) tidak menunjukkan SATU PUN baris tercemar (semua baris punya
        `sample_id` yang sesuai) -- jadi urutan di lingkungan Kaggle sungguhan
        ternyata TIDAK memicu kasus terburuk ini (atau ada faktor lain yang
        menyelamatkan). Tetap diperbaiki sebagai pengerasan wajib, BUKAN karena
        terbukti pernah merusak data -- bergantung pada urutan filesystem yang
        tidak dijamin adalah cacat terlepas dari apakah sudah pernah menggigit.

        Fix: filter eksplisit ke file yang NAMANYA cocok `self.output_path.name`
        -- benar SECARA STRUKTURAL utk skema shared-dataset ini, tidak lagi
        bergantung kebetulan urutan filesystem.
        """
        if not self.dataset_slug:
            return False

        try:
            result = subprocess.run(
                f"kaggle datasets download -d {self.dataset_slug} "
                f"--path /tmp/kaggle_dl --force --quiet",
                shell=True, capture_output=True, text=True, timeout=120,
            )
            if result.returncode != 0:
                print(f"[kaggle_dl] Download gagal (mungkin dataset belum ada): "
                      f"{result.stderr.strip()[:200]}")
                return False

            # Unzip
            zip_path = Path("/tmp/kaggle_dl")
            for zf in zip_path.glob("*.zip"):
                subprocess.run(f"unzip -o {zf} -d {zip_path}", shell=True, check=True)

            # Cari JSONL yang NAMANYA cocok -- dataset ini dibagi banyak
            # skenario sekaligus (lihat catatan di atas), jadi TIDAK boleh
            # mengambil file JSONL manapun yang ditemukan lebih dulu.
            for jf in zip_path.rglob(self.output_path.name):
                if jf.stat().st_size > 0:
                    shutil.copy2(jf, self.output_path)
                    n_lines = sum(1 for _ in open(self.output_path))
                    print(f"[kaggle_dl] Downloaded: {self.output_path.name} "
                          f"({n_lines} records, {jf.stat().st_size / 1024:.1f} KB)")
                    return True

            print(f"[kaggle_dl] Tidak ada file '{self.output_path.name}' di dataset "
                  f"(wajar kalau skenario ini belum pernah diupload sebelumnya)")
            return False

        except Exception as e:
            print(f"[kaggle_dl] Download gagal ({type(e).__name__}: {e})")
            return False

    def _upload_to_kaggle(self) -> bool:
        """Upload JSONL ke Kaggle Dataset privat (buat versi baru).

        Return True kalau berhasil, False kalau gagal. FAIL-SOFT.
        """
        # Timer di-reset di SINI (bukan cuma di force_upload) supaya pemicu
        # berbasis-WAKTU menghitung dari upload manapun yang terakhir terjadi,
        # termasuk upload rutin per-batch. Tanpa reset ini, sekali pemicu waktu
        # aktif maka SETIAP append berikutnya ikut memicu upload (timer-nya tidak
        # pernah maju) -- membanjiri API Kaggle tiap sample.
        # Di-set SEBELUM percobaan upload, bukan sesudah: kalau uploadnya GAGAL
        # (fail-soft), percobaan berikutnya tetap menunggu satu interval penuh
        # alih-alih dicoba ulang tiap sample.
        self._last_upload_t = time.time()
        if not self.dataset_slug:
            return False

        if not self.output_path.exists() or self.output_path.stat().st_size == 0:
            return False

        try:
            # Siapkan staging dir dengan satu file JSONL
            with tempfile.TemporaryDirectory() as tmpdir:
                dst = Path(tmpdir) / self.output_path.name
                shutil.copy2(self.output_path, dst)

                # ⚠️ [FIX 2026-09-08] `kaggle datasets version` BUTUH
                # dataset-metadata.json di folder upload untuk tahu dataset
                # mana yang di-update -- sebelumnya tidak pernah ditulis, jadi
                # SETIAP upload checkpoint gagal (terverifikasi run Fase 0
                # pertama 2026-09-08: "Upload gagal" berulang, stderr kosong
                # -- gejala khas CLI Kaggle gagal identifikasi target tanpa
                # metadata). Hasil akhir tetap ke-selamatkan run itu karena
                # `kaggle kernels output` bisa tarik /kaggle/working langsung,
                # tapi fitur resume-lintas-run (tujuan awal checkpoint ini)
                # TIDAK PERNAH benar-benar teruji sampai fix ini.
                metadata = Path(tmpdir) / "dataset-metadata.json"
                metadata.write_text(json.dumps({"id": self.dataset_slug, "title": self.dataset_slug.split("/")[-1]}))

                # Upload
                n_records = sum(1 for _ in open(self.output_path))
                result = subprocess.run(
                    f"kaggle datasets version -p {tmpdir} "
                    f"-m 'checkpoint {n_records} records' "
                    f"-r zip --quiet",
                    shell=True, capture_output=True, text=True, timeout=300,
                )

                if result.returncode != 0:
                    print(f"[kaggle_ul] Upload gagal: {result.stderr.strip()[:200]}")
                    return False

                self._upload_count += 1
                print(f"[kaggle_ul] ✅ Upload #{self._upload_count}: "
                      f"{n_records} records → {self.dataset_slug}")
                return True

        except Exception as e:
            print(f"[kaggle_ul] Upload gagal ({type(e).__name__}: {e})")
            return False

    # ─── Core Checkpoint (sama dengan ResumableCheckpoint) ─────────

    def _scan_done_ids(self) -> set[str]:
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
                    print(f"[checkpoint] WARNING: baris {line_no} rusak, diabaikan.")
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
        """Tulis satu hasil ke JSONL + auto-upload per batch."""
        if "sample_id" not in record:
            raise ValueError("record harus punya key 'sample_id'")
        sid = str(record["sample_id"])
        if sid in self._done_ids:
            return

        with open(self.output_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())

        self._done_ids.add(sid)
        self._since_last_batch += 1

        # Upload kalau sudah genap batch_size sample ATAU sudah terlalu lama sejak
        # upload terakhir (mana yang lebih dulu) -- lihat catatan di __init__.
        stale_s = time.time() - self._last_upload_t
        if self._since_last_batch >= self.batch_size or (
            self._since_last_batch > 0 and stale_s >= self.max_seconds_between_uploads
        ):
            if self._since_last_batch < self.batch_size:
                print(f"[kaggle_checkpoint] ⏱  Upload dipicu WAKTU ({stale_s / 60:.1f} "
                      f"menit sejak upload terakhir, baru {self._since_last_batch} "
                      f"sample) -- membatasi kerugian kalau kernel dibunuh paksa")
            self._upload_to_kaggle()
            self._since_last_batch = 0

            if self.on_batch:
                self.on_batch(len(self._done_ids))

    def read_all(self) -> list[dict[str, Any]]:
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

    def force_upload(self) -> bool:
        """Upload paksa (di akhir run, sebelum kernel killed)."""
        ok = self._upload_to_kaggle()
        self._since_last_batch = 0
        return ok

    def stats(self) -> dict[str, Any]:
        """Status checkpoint saat ini."""
        return {
            "total_records": len(self._done_ids),
            "file_exists": self.output_path.exists(),
            "file_size_kb": round(self.output_path.stat().st_size / 1024, 1)
                           if self.output_path.exists() else 0,
            "uploads_completed": self._upload_count,
            "dataset_slug": self.dataset_slug,
        }
