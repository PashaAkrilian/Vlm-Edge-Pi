"""
Time Budget Manager — mencegah Kaggle kill proses di tengah jalan.

Masalah:
  Kaggle GPU/TPU punya batas waktu keras ~12 jam. Kalau evaluasi jalan >12 jam,
  Kaggle langsung KILL proses TANPA peringatan dan TIDAK ada grace period.
  JSONL yang sedang ditulis bisa corrupt (terpotong di tengah baris).

Solusi:
  TimeBudget class memantau elapsed time dan memberi SINYAL (bukan hard stop)
  ke pipeline untuk:
  1. HENTI inferensi baru setelah budget tersisa < margin (mis. 30 menit)
  2. FLUSH checkpoint ke Kaggle Dataset sebelum terlambat
  3. LOG estimasi sisa waktu agar operator tahu kapan harus re-run

Kenapa sinyal, bukan hard stop:
  - Hard stop (raise exception) bisa meninggalkan state setengah-tertulis
  - Sinyal membiarkan pipeline menyelesaikan sample YANG SEDANG DIPROSES
    (sudah mulai inferensi) lalu berhenti dengan bersih

Cara pakai:
    from time_budget import TimeBudget

    budget = TimeBudget(total_hours=11.5)  # 11.5 jam, sisa 30 menit = margin
    while budget.has_time():
        # ... inferensi ...
        budget.tick()

    # Kalau loop selesai normal, budget habis sendiri
    # Kalau budget.time_remaining() < margin, pipeline harus stop
"""

from __future__ import annotations

import time
from dataclasses import dataclass


@dataclass
class BudgetStatus:
    """Status time budget."""
    elapsed_s: float
    remaining_s: float
    remaining_pct: float
    has_time: bool
    should_flush: bool
    estimated_samples_remaining: int | None = None


class TimeBudget:
    """Monitor waktu untuk mencegah Kaggle timeout.

    total_hours: total waktu yang dialokasikan (default 11.5 jam = 12 jam - 30 menit margin)
    flush_margin_minutes: berapa menit sebelum habis → mulai flush (default: 15 menit)
    """

    def __init__(
        self,
        total_hours: float = 11.5,
        flush_margin_minutes: float = 15.0,
    ):
        self.total_seconds = total_hours * 3600
        self.flush_margin_s = flush_margin_minutes * 60
        self.t_start = time.time()
        self._tick_count = 0
        self._last_estimate: float | None = None

    def elapsed(self) -> float:
        """Detik sejak dimulai."""
        return time.time() - self.t_start

    def remaining(self) -> float:
        """Detik tersisa (bisa negatif kalau sudah lewat batas)."""
        return self.total_seconds - self.elapsed()

    def remaining_pct(self) -> float:
        """Persentase waktu tersisa (0.0 - 1.0, bisa negatif)."""
        return max(0.0, self.remaining() / self.total_seconds)

    def has_time(self) -> bool:
        """Masih ada waktu untuk inferensi baru?"""
        return self.remaining() > self.flush_margin_s

    def should_flush(self) -> bool:
        """Harus flush checkpoint sekarang? (tersisa < flush_margin)"""
        return 0 < self.remaining() <= self.flush_margin_s

    def should_stop(self) -> bool:
        """Sudah melewati batas waktu?"""
        return self.remaining() <= 0

    def tick(self) -> None:
        """Panggil setiap selesai proses satu sample untuk update estimasi."""
        self._tick_count += 1

    def estimate_remaining_samples(self, samples_per_second: float) -> int:
        """Estimasi jumlah sample yang masih bisa diproses."""
        r = self.remaining()
        if r <= 0 or samples_per_second <= 0:
            return 0
        return int(r * samples_per_second)

    def samples_per_second(self) -> float:
        """Hitung kecepatan inferensi saat ini (sample/detik)."""
        if self._tick_count == 0 or self.elapsed() == 0:
            return 0.0
        return self._tick_count / self.elapsed()

    def status(self) -> BudgetStatus:
        """Status lengkap."""
        remaining = self.remaining()
        return BudgetStatus(
            elapsed_s=round(self.elapsed(), 1),
            remaining_s=round(remaining, 1),
            remaining_pct=round(self.remaining_pct(), 4),
            has_time=self.has_time(),
            should_flush=self.should_flush(),
            estimated_samples_remaining=self.estimate_remaining_samples(
                self.samples_per_second()
            ),
        )

    def format_status(self) -> str:
        """Status dalam format string yang mudah dibaca."""
        s = self.status()
        elapsed_h = s.elapsed_s / 3600
        remaining_h = s.remaining_s / 3600
        sps = self.samples_per_second()

        lines = [
            f"⏱  Time Budget: {elapsed_h:.1f}h / {self.total_seconds / 3600:.1f}h "
            f"(tersisa {remaining_h:.1f}h = {s.remaining_pct * 100:.0f}%)",
            f"   Kecepatan: {sps:.3f} sample/detik",
        ]

        if s.estimated_samples_remaining is not None:
            lines.append(f"   Estimasi sisa: ~{s.estimated_samples_remaining} sample lagi")

        if self.should_flush():
            lines.append("   ⚠️  HARUS FLUSH SEKARANG (sisa < margin)")
        elif self.should_stop():
            lines.append("   🛑  WAKTU HABIS — proses harus berhenti")

        return "\n".join(lines)


class AdaptiveBatchSizer:
    """Sesuaikan batch upload berdasarkan sisa waktu.

    Strategi:
    - Masih banyak waktu → upload tiap 50 sample (hemat API calls)
    - Sisa sedikit → upload tiap 10 sample (minim risiko kehilangan data)
    - Sisa sangat sedikit → upload tiap 5 sample (safety mode)
    """

    def __init__(self, budget: TimeBudget):
        self.budget = budget

    def batch_size(self) -> int:
        """Batch size adaptif berdasarkan sisa waktu."""
        remaining_pct = self.budget.remaining_pct()
        if remaining_pct > 0.5:
            return 50  # 50%+ waktu tersisa: upload tiap 50
        elif remaining_pct > 0.2:
            return 20  # 20-50%: upload tiap 20
        elif remaining_pct > 0.05:
            return 10  # 5-20%: upload tiap 10
        else:
            return 5   # <5%: safety mode, upload tiap 5
