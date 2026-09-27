"""
Generator matriks skenario untuk Fase A/B/C/D — formalisasi kode dari desain di
docs/riset/desain-penelitian.md §12 (Tabel A1/B1/C1/D1) + §12.4 (Protokol Checkpoint
Level-Skenario).

Pola diadaptasi dari notebook `spatial-spectral-gmm-landcove` (proyek user, klasifikasi
land cover via GMM) — bagian "Configuration & Scenario Matrix Setup": definisikan level
tiap faktor, `itertools.product()` untuk hasilkan semua kombinasi, beri ID berurutan.
BEDA dari notebook sumber:
  - Notebook sumber pakai pandas.DataFrame -- di sini pakai list[dict] murni (pandas
    TIDAK ada di requirements-local.txt, lihat komentar di file itu soal kenapa venv
    lokal sengaja minimal). `write_csv()` di bawah pakai modul stdlib `csv`, bukan
    pandas.to_csv().
  - Notebook sumber full-factorial (4 faktor disilang semua -> 24 kombinasi). Fase D di
    sini SENGAJA bukan full-factorial (jenis degradasi x level TIDAK disilang dgn jenis
    lain sekaligus) -- demi ekonomi kuota Kaggle, sama seperti keputusan kontrol resolusi
    B25-B28 (§12.2). Fase A/B/C juga bukan hasil itertools.product bebas -- levelnya
    sudah ditetapkan desain (5 model x 4 task, dst), generator ini cuma MENGOTOMATISASI
    penomoran ID + validasi jumlah, bukan mendesain ulang levelnya.

Dipakai oleh orchestrator (run_fase_a.py, run_fase_b.py, run_fase_c.py -- BELUM ada;
run_fase_b.py/run_fase_c.py sudah ada tapi belum pakai modul ini) untuk iterasi skenario
+ dicocokkan ke scenario_registry.jsonl (Schema.md §2.2) supaya skenario yang sudah
`status=done` di-skip otomatis saat run diulang/ditambah.
"""

from __future__ import annotations

import csv
import itertools
from pathlib import Path
from typing import Any

# ── Level tiap faktor (SUMBER KEBENARAN -- harus sinkron dgn desain-penelitian.md §6/§12) ──

# ⚠️ [FIX 2026-09-10] Key HARUS persis sama dgn run_eval.py::MODEL_REGISTRY (BUKAN
# adapter.name -- itu beda lagi, mis. "qwen2.5-vl-3b-instruct" di Qwen25VLAdapter.name
# vs "qwen2.5-vl" sbg key registry). Ditemukan 3 skema penamaan berbeda utk 5 model yang
# sama (scenario_matrix lama, MODEL_REGISTRY, adapter.name) saat membangun
# run_fase_a.py -- diselaraskan ke MODEL_REGISTRY krn itu yang benar-benar dipakai
# build_model() utk dispatch. Duplikasi literal (bukan import run_eval di sini) supaya
# TIDAK ada dependency scenario_matrix -> run_eval (arahnya harusnya sebaliknya, run_fase_a
# import scenario_matrix DAN run_eval, bukan salah satu import yang lain) -- konsistensi
# dijaga lewat test_scenario_matrix_model_names_match_registry() di test_harness_local.py,
# BUKAN via import langsung. JANGAN ubah salah satu tanpa cek yang lain + jalankan test.
MODELS = ["rex-omni", "qwen2.5-vl", "locateanything", "internvl2", "yolo-world",
          "internvl3"]
# ⚠️ URUTAN DAFTAR INI MENENTUKAN ID SKENARIO (itertools.product di bawah).
# "internvl3" SENGAJA ditaruh di AKHIR (bukan menggantikan posisi "locateanything")
# supaya A1-A20 yang datanya SUDAH TERKUMPUL tidak bergeser ID-nya; InternVL3
# dapat ID baru A21-A24. "locateanything" TETAP di daftar walau dipensiunkan dari
# set aktif -- menghapusnya akan menggeser A13-A20 dan merusak pemetaan data lama.
# Statusnya sebagai "limitasi terdokumentasi" diatur di level PELAPORAN, bukan kode.
TASKS = ["detection", "pointing", "visual_prompting", "ocr"]
# [BARU 2026-09-27] Domain tambahan utk Tabel A3 (keandalan lintas domain, metode
# Abdelkader 2026). URUTAN = urutan eksekusi & ID skenario A25-A40: domain CEPAT
# dulu (1 lesi/tumor per gambar), VisDrone (median 65 objek/gambar) TERAKHIR,
# supaya kalau kuota/waktu habis, hasil yang sudah ada sebanyak mungkin.
DOMAINS = ["brain_tumor", "ham10000", "carparts", "visdrone"]
# Model yang LOLOS gerbang kelayakan (Rex-Omni, Qwen2.5-VL, InternVL3) + YOLO-World
# sbg pembanding cost-of-language. LocateAnything (gugur, ±22 s/sampel) & InternVL2
# (diwakili InternVL3, selisih QC 0,0019) sengaja tidak ikut. Urutan: tercepat dulu.
DOMAIN_MODELS = ["yolo-world", "internvl3", "rex-omni", "qwen2.5-vl"]
QUANT_LEVELS = ["fp16", "q8_0", "q5_k_m", "q4_k_m", "q4_k_s", "q4_0"]
TUNING_CONDITIONS = ["fp16_untuned", "fp16_tuned", "q4_k_m_untuned", "q4_k_m_tuned"]

# Fase D -- lihat desain-penelitian.md §12.5 "Parameter Degradasi" utk justifikasi tiap
# nilai (motion_blur/gaussian_noise/low_light/jpeg_compression x mild/severe). Dict ini
# adalah SUMBER KEBENARAN yang dipakai degradation.py -- JANGAN diubah sepihak di salah
# satu file tanpa mengubah yang lain + §12.5.
DEGRADATION_PARAMS: dict[str, dict[str, Any]] = {
    "motion_blur": {"mild": {"kernel_size": 9}, "severe": {"kernel_size": 21}},
    "gaussian_noise": {"mild": {"sigma": 0.05 * 255}, "severe": {"sigma": 0.15 * 255}},
    "low_light": {"mild": {"brightness_factor": 0.6}, "severe": {"brightness_factor": 0.3}},
    "jpeg_compression": {"mild": {"quality": 50}, "severe": {"quality": 15}},
}
DEGRADATION_TYPES = list(DEGRADATION_PARAMS.keys())
DEGRADATION_LEVELS = ["mild", "severe"]


def _build(rows: list[dict[str, Any]], id_prefix: str) -> list[dict[str, Any]]:
    """Beri ID berurutan (mis. A1, A2, ...) ke tiap baris skenario."""
    for i, row in enumerate(rows, start=1):
        row["scenario_id"] = f"{id_prefix}{i}"
    return rows


def generate_scenario_matrix_a() -> list[dict[str, Any]]:
    """Fase A -- Tabel A1 (desain-penelitian.md §12.1): 6 model x 4 task = 24 skenario,
    ditambah A25-A40 domain lintas (Tabel A3) = 40 skenario.

    A21-A24 = InternVL3-2B, ditambah 2026-09-26 sbg pengganti LocateAnything-3B
    yang dipensiunkan (tidak GGUF-deployable). Lihat models/internvl3.py.

    A25-A40 [BARU 2026-09-27] = 4 domain x 4 model, task Detection saja. Domain COCO
    TIDAK diulang: skenario A1/A5/A17/A21 sudah deteksi COCO N=300 dgn protokol yang
    sama. Baris A1-A24 tidak diberi kunci `dataset` (= "coco", default di run_fase_a.py)
    supaya parameter & ID skenario lama yang datanya sudah terkumpul tidak berubah."""
    rows = [
        {"model": m, "task": t}
        for m, t in itertools.product(MODELS, TASKS)
    ]
    rows += [
        {"model": m, "task": "detection", "dataset": d}
        for d, m in itertools.product(DOMAINS, DOMAIN_MODELS)
    ]
    assert len(rows) == 40, f"Fase A harus 40 skenario (24 + 4 domain x 4 model), dapat {len(rows)}"
    return _build(rows, "A")


def generate_scenario_matrix_b(chosen_quant_level: str | None = None) -> list[dict[str, Any]]:
    """Fase B -- Tabel B1 (§12.2): 6 level x 4 task = 24 skenario (B1-B24, resolusi
    native) + Tabel B1b: 4 task x 1 level TERPILIH @ 640x640 = 4 skenario (B25-B28)
    + Tabel B1c: 4 task x 1 level TERPILIH dgn mmproj Q8_0 = 4 skenario (B29-B32).

    [BARU 2026-09-26] B29-B32 menguji KUANTISASI ENCODER VISUAL (`mmproj`). Sampai
    sekarang desain ini MENGUNCI mmproj di FP16 (§3.7.2) mengikuti praktik umum --
    tapi asumsi "encoder visual jangan dikuantisasi" itu hampir tidak pernah diuji
    di literatur, padahal dampaknya besar di perangkat 4 GB: mmproj Q8_0 resmi
    menghemat ~0,5 GB (mis. Qwen2.5-VL-3B: mmproj f16 1,34 GB -> Q8_0 0,84 GB),
    dan itu persis selisih antara MUAT dan TIDAK MUAT di Jetson Nano B01.
    Diuji HANYA pada level kuantisasi terpilih (bukan full-factorial 6 level x 2
    mmproj = 48 skenario) demi hemat kuota -- pola yang sama dengan B25-B28.

    `chosen_quant_level`: level kuantisasi hasil Fase B1-B24 (belum diketahui sebelum
    Fase B jalan) -- kalau None, B25-B28 tetap di-generate dgn placeholder "TBD" supaya
    struktur skenario_registry.jsonl konsisten dari awal (lihat §12.4 poin 4, "menambah
    skenario nanti tidak perlu reset"), TAPI baris itu belum bisa dieksekusi sampai
    dipanggil ulang dgn level yang benar setelah B1-B24 selesai.
    """
    core = [
        {"quant_level": q, "task": t, "resolution": "native"}
        for q, t in itertools.product(QUANT_LEVELS, TASKS)
    ]
    assert len(core) == 24, f"Fase B inti harus 24 skenario, dapat {len(core)}"

    level = chosen_quant_level or "TBD"
    resolution_control = [
        {"quant_level": level, "task": t, "resolution": "640x640"}
        for t in TASKS
    ]
    mmproj_control = [
        {"quant_level": level, "task": t, "resolution": "native", "mmproj_quant": "q8_0"}
        for t in TASKS
    ]
    # Baris core & resolution_control implisit mmproj=f16 (default desain lama);
    # ditulis eksplisit supaya pembacaan registry tidak ambigu.
    for r in core + resolution_control:
        r.setdefault("mmproj_quant", "f16")

    rows = core + resolution_control + mmproj_control
    assert len(rows) == 32, f"Fase B total harus 32 skenario, dapat {len(rows)}"
    return _build(rows, "B")


def generate_scenario_matrix_c() -> list[dict[str, Any]]:
    """Fase C -- Tabel C1 (§12.3): 4 kondisi (2x2 tuning x kuantisasi) x 4 task = 16."""
    rows = [
        {"condition": c, "task": t}
        for c, t in itertools.product(TUNING_CONDITIONS, TASKS)
    ]
    assert len(rows) == 16, f"Fase C harus 16 skenario, dapat {len(rows)}"
    return _build(rows, "C")


def generate_scenario_matrix_d() -> list[dict[str, Any]]:
    """Fase D -- Tabel D1 (§12.5): 1 clean + 4 jenis x 2 level = 9 skenario.

    BUKAN full-factorial (jenis degradasi TIDAK disilang satu sama lain dalam 1
    gambar) -- lihat catatan di docstring modul ini."""
    rows: list[dict[str, Any]] = [
        {"degradation_type": None, "degradation_level": None, "params": {}}
    ]
    for dtype, level in itertools.product(DEGRADATION_TYPES, DEGRADATION_LEVELS):
        rows.append({
            "degradation_type": dtype,
            "degradation_level": level,
            "params": DEGRADATION_PARAMS[dtype][level],
        })
    assert len(rows) == 9, f"Fase D harus 9 skenario, dapat {len(rows)}"
    return _build(rows, "D")


def generate_all(chosen_quant_level: str | None = None) -> dict[str, list[dict[str, Any]]]:
    """Semua 4 matriks skenario sekaligus (Fase 0 tidak diikutkan -- cuma 1 skenario
    tunggal, tidak perlu generator kombinatorial)."""
    return {
        "A": generate_scenario_matrix_a(),
        "B": generate_scenario_matrix_b(chosen_quant_level),
        "C": generate_scenario_matrix_c(),
        "D": generate_scenario_matrix_d(),
    }


def write_csv(rows: list[dict[str, Any]], path: str | Path) -> None:
    """Tulis matriks skenario ke CSV (stdlib `csv`, BUKAN pandas) -- utk dibuka manual
    di spreadsheet, mirror auto-backup CSV di notebook GMM sumber."""
    if not rows:
        return
    fieldnames = list(rows[0].keys())
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def print_summary(all_matrices: dict[str, list[dict[str, Any]]]) -> None:
    """Cetak ringkasan verifikasi jumlah skenario -- pola sama dgn Cell 5 notebook GMM
    sumber ("EXPERIMENTAL DESIGN MATRIX")."""
    print("====== SCENARIO DESIGN MATRIX (desain-penelitian.md §12) ======")
    total = 0
    for phase, rows in all_matrices.items():
        print(f"Fase {phase}: {len(rows)} skenario ({rows[0]['scenario_id']}-{rows[-1]['scenario_id']})")
        total += len(rows)
    print(f"Total (Fase A+B+C+D, Fase 0 terpisah): {total} skenario")
    print("-" * 40)


if __name__ == "__main__":
    matrices = generate_all()
    print_summary(matrices)
    for phase, rows in matrices.items():
        print(f"\n--- Fase {phase}, 3 baris pertama ---")
        for row in rows[:3]:
            print(row)
