"""
Interface adapter model, supaya run_eval.py tidak perlu tahu detail tiap model
(Rex-Omni, Qwen2.5-VL, YOLO-World, dst -- lihat metopen-design.md §2.1). Setiap
model baru cukup implementasi class ini sekali.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from PIL import Image


class TaskNotImplementedError(NotImplementedError):
    """[BARU 2026-09-12] Ditandai eksplisit (subclass NotImplementedError, bukan
    exception generik) -- supaya orchestrator (run_fase_a.py) bisa membedakan
    "adapter ini belum sempat ditulis utk task ini" (gap ENGINEERING, dicatat
    scenario_registry status="not_implemented") dari kegagalan lain saat eksekusi
    (mis. OOM, bug parsing -- itu genuine error, harus tetap crash/tercatat
    load_error, BUKAN disamarkan jadi "not_implemented")."""


class ModelAdapter(ABC):
    """Kontrak yang harus dipenuhi setiap adapter model."""

    name: str = "base"

    @abstractmethod
    def load(self) -> None:
        """Load model ke memori. Dipanggil sekali di awal run, BUKAN per-sample --
        harness akan crash cepat (fail-fast) di sini kalau model gagal dimuat,
        daripada gagal di tengah loop setelah buang waktu inferensi sampel lain."""

    @abstractmethod
    def predict_detection(
        self, image: Image.Image, categories: list[str]
    ) -> dict[str, Any]:
        """Jalankan task Detection. Return dict:
        {
          "raw_output": <str, output mentah model, untuk debugging/reproducibility>,
          "boxes": {category: [(x0,y0,x1,y1), ...], ...}  # piksel absolut, xyxy
                   -- HARUS kosong / key hilang untuk kategori yang gagal diparse,
                      BUKAN raise exception (kegagalan parse ditangani di metrics.py
                      lewat n_parse_failures, bukan dengan crash run_eval.py)
        }
        """

    def predict_pointing(
        self, image: Image.Image, categories: list[str]
    ) -> dict[str, Any]:
        """[BARU 2026-09-12] Jalankan task Pointing (Schema.md §4.2/§6.1 -- match
        point-in-mask, BUKAN IoU). Return dict:
        {
          "raw_output": <str, output mentah model>,
          "points": {category: [(x,y), ...], ...}  # piksel absolut relatif
                    gambar ASLI -- 1 titik per instance yang ditemukan model
        }
        Default: raise TaskNotImplementedError -- override di adapter yang sudah
        mendukung task ini (TIDAK @abstractmethod spy adapter LAMA yg cuma
        implementasi predict_detection tidak wajib diubah paksa)."""
        raise TaskNotImplementedError(
            f"{self.name} belum mengimplementasikan predict_pointing()"
        )

    def unload(self) -> None:
        """Opsional: bebaskan memori GPU/TPU eksplisit di antara model (dipanggil
        saat pipeline evaluasi ganti dari satu model ke model berikutnya)."""
        pass
