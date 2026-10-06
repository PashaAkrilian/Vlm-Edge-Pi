#!/usr/bin/env python3
"""Tampilkan sisa kuota GPU/TPU Kaggle MINGGUAN + waktu reset (API resmi: get_accelerator_quota_statistics, hanya-baca).  [2026-10-06]

Kenapa ada: kuota GPU 30 j/pekan dipakai bersama banyak pekerjaan; menebak sisanya menghasilkan push yang ditolak
("Maximum weekly GPU quota of 30.00 hours reached") di tengah rencana. Jalankan SEBELUM merencanakan eksekusi GPU/TPU.
Pakai (CLI kaggle terpasang lewat pipx):  /home/pasha/.local/share/pipx/venvs/kaggle/bin/python scripts/kaggle/kuota.py
"""
from datetime import timedelta

from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import ApiGetAcceleratorQuotaStatisticsRequest


def jam(td: timedelta) -> float:
    return td.total_seconds() / 3600


def main() -> None:
    api = KaggleApi()
    api.authenticate()
    with api.build_kaggle_client() as k:
        r = k.kernels.kernels_api_client.get_accelerator_quota_statistics(ApiGetAcceleratorQuotaStatisticsRequest())
    print(f"Reset kuota mingguan: {r.quota_refresh_time} (UTC)")
    for nama, q in (("GPU", r.gpu_quota), ("TPU", r.tpu_quota)):
        used, total, reserved = jam(q.time_used), jam(q.total_time_allowed), jam(q.time_reserved)
        print(f"{nama}: terpakai {used:.2f} j dari {total:.1f} j | dipesan sesi berjalan {reserved:.2f} j | "
              f"SISA {max(0.0, total - used - reserved):.2f} j")


if __name__ == "__main__":
    main()
