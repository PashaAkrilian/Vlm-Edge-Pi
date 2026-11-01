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
TUNING_CONDITIONS = ["q4_k_m_tuned"]  # Fase C: hanya Q4_K_M tuned (keputusan 2026-10-22)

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


# ── A-fix (2026-10-08): perbaikan validitas Fase A + domain navigasi BDD100K ──────────────────────────────────────────
# BUKAN bagian dari 40 skenario pra-registrasi (A1-A40, tidak diubah). Ini PENGUKURAN ULANG sebagian Fase A dengan penyimpanan
# lengkap (raw_output semua sampel, kotak berlabel di luar kategori, skor kotak) + penilaian ternormalisasi (label_norm.py) +
# konfigurasi InternVL3 yang diperbaiki (hasil kernel diagnostik), ditambah domain BDD100K bertingkat cuaca/waktu.
# Protokol lengkap (usulan, menunggu persetujuan user): docs/riset/desain-penelitian.md §14. Sampel uji = SAMA dgn Fase A
# (offset 0, N=300) agar skor ketat lama dan skor baru dibandingkan 1:1; blok VALIDASI/dev selalu disjoint dari blok uji.
AFIX_DOMAINS = ["coco", "brain_tumor", "ham10000", "carparts", "visdrone"]
# Blok validasi (dipakai HANYA utk memilih ambang τ YOLO-World; tidak pernah dinilai sebagai hasil uji):
AFIX_VAL_BLOCKS = {"coco": (1400, 150), "brain_tumor": (300, 50), "ham10000": (300, 50), "carparts": (300, 50),
                   "visdrone": (300, 50), "bdd100k": (50, 60)}   # (offset, n); bdd100k: offset PER STRATA, n total = 6 x 10
AFIX_BDD_N = 300   # 6 strata x 50 gambar
# Konfigurasi InternVL3 yang diperbaiki = hasil diagnosis (kernel diagnostik). {} = konfigurasi Fase A (belum diputuskan).
# [2026-10-11, diisi setelah kernel diag akun Irfan COMPLETE] Aturan §14.1 ayat 3 (pra-registrasi): D1 fp32
# (malformed 0.0 vs baseline 0.1058; latensi median 1.609 s < baseline 1.796 s; D3 6-ubin juga lolos ambang
# 0.0144 tapi latensinya 6.33 s -> seri dipatahkan latensi terendah). D4 parsial (162/208), D5-D6 tidak jalan.
AFIX_INTERNVL_KWARGS: dict[str, Any] = {"dtype": "fp32"}
AFIX_INTERNVL_COST_MULT = 0.90  # 1.609/1.796 = 0.896; dibulatkan 0.90 (lebih hemat dari Fase A)
AFIX_NORM_TIERS = ["official", "plural"]
# Perkiraan jam GPU per skenario = jumlah latensi TERUKUR Fase A (kecuali baris BDD: ekstrapolasi, ditandai est_measured=False).
_AFIX_EST = {("qwen2.5-vl", "detection", "coco"): 1.20, ("qwen2.5-vl", "detection", "brain_tumor"): 0.35,
             ("qwen2.5-vl", "detection", "ham10000"): 0.55, ("qwen2.5-vl", "detection", "carparts"): 2.65,
             ("qwen2.5-vl", "pointing", "coco"): 2.44, ("qwen2.5-vl", "detection", "visdrone"): 10.39,
             ("internvl3", "detection", "coco"): 0.43, ("internvl3", "pointing", "coco"): 0.42,
             ("internvl3", "detection", "brain_tumor"): 0.29, ("internvl3", "detection", "ham10000"): 0.23,
             ("internvl3", "detection", "carparts"): 0.91, ("internvl3", "detection", "visdrone"): 1.34}


def generate_scenario_matrix_afix() -> list[dict[str, Any]]:
    """A-fix -- urutan baris = prioritas nilai-per-biaya (yang murah & paling menentukan dulu); ID `F1..Fn`.
    Kunci opsional per baris yang dibaca run_fase_a.run_scenario: n_samples, offset, model_kwargs, save_raw, save_scores,
    norm_tiers. Baris ber-`costly=True` (Qwen x VisDrone ±10 j) dikecualikan dari penjadwalan otomatis kecuali diminta."""
    rows: list[dict[str, Any]] = []

    # Y -- YOLO-World dgn ambang sangat rendah + skor kotak: blok validasi (utk memilih τ) lalu blok uji. Murah (±3 menit/baris).
    for ds in AFIX_DOMAINS + ["bdd100k"]:
        off, n = AFIX_VAL_BLOCKS[ds]
        base = {"model": "yolo-world", "task": "detection", "dataset": ds, "group": "Y",
                "model_kwargs": {"confidence_threshold": 0.001}, "save_scores": True, "est_hours": 0.05, "est_measured": True}
        rows.append({**base, "split": "val", "offset": off, "n_samples": n if ds != "bdd100k" else 60})
        rows.append({**base, "split": "test", "offset": 0, "n_samples": 300})

    # Q -- Qwen2.5-VL: konfigurasi SAMA dgn Fase A; simpan semua keluaran mentah + penilaian ternormalisasi (cacat validitas label)
    q = {"model": "qwen2.5-vl", "group": "Q", "split": "test", "offset": 0, "n_samples": 300, "save_raw": True,
         "norm_tiers": list(AFIX_NORM_TIERS), "est_measured": True}
    for ds in ("coco", "brain_tumor", "ham10000", "carparts"):
        rows.append({**q, "task": "detection", "dataset": ds, "est_hours": _AFIX_EST[("qwen2.5-vl", "detection", ds)]})
    rows.append({**q, "task": "pointing", "dataset": "coco", "est_hours": _AFIX_EST[("qwen2.5-vl", "pointing", "coco")]})

    # I -- InternVL3: konfigurasi diperbaiki (AFIX_INTERNVL_KWARGS) + semua keluaran mentah (utk laju keluaran rusak)
    for ds in AFIX_DOMAINS:
        rows.append({"model": "internvl3", "task": "detection", "dataset": ds, "group": "I", "split": "test", "offset": 0,
                     "n_samples": 300, "save_raw": True, "model_kwargs": dict(AFIX_INTERNVL_KWARGS), "est_measured": True,
                     "est_hours": round(_AFIX_EST[("internvl3", "detection", ds)] * AFIX_INTERNVL_COST_MULT, 2)})
    rows.append({"model": "internvl3", "task": "pointing", "dataset": "coco", "group": "I", "split": "test", "offset": 0,
                 "n_samples": 300, "save_raw": True, "model_kwargs": dict(AFIX_INTERNVL_KWARGS), "est_measured": True,
                 "est_hours": round(_AFIX_EST[("internvl3", "pointing", "coco")] * AFIX_INTERNVL_COST_MULT, 2)})

    # B -- BDD100K bertingkat (6 strata x 50): keempat model; Rex-Omni = pemenang Fase A. Biaya = EKSTRAPOLASI (belum terukur).
    bdd = {"task": "detection", "dataset": "bdd100k", "group": "B", "split": "test", "offset": 0, "n_samples": AFIX_BDD_N,
           "est_measured": False}
    rows.append({**bdd, "model": "rex-omni", "est_hours": 0.9, "save_raw": True})
    rows.append({**bdd, "model": "internvl3", "est_hours": round(1.5 * AFIX_INTERNVL_COST_MULT, 2), "save_raw": True,
                 "model_kwargs": dict(AFIX_INTERNVL_KWARGS)})
    rows.append({**bdd, "model": "qwen2.5-vl", "est_hours": 3.0, "save_raw": True, "norm_tiers": list(AFIX_NORM_TIERS)})

    # Q (mahal) -- Qwen x VisDrone: ±10,4 j terukur di Fase A; hanya bila kuota longgar.
    rows.append({**q, "task": "detection", "dataset": "visdrone", "costly": True,
                 "est_hours": _AFIX_EST[("qwen2.5-vl", "detection", "visdrone")]})
    return _build(rows, "F")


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
    """Fase C -- Tabel C1 (§12.3, keputusan 2026-10-22): hanya Q4_K_M tuned x 4 task = 4 skenario.
    FP16 dan Q4_K_M untuned tidak dijalankan ulang: diambil dari Fase B (B1-B4 dan B13-B16)."""
    rows = [{"condition": "q4_k_m_tuned", "task": t} for t in TASKS]
    assert len(rows) == 4, f"Fase C harus 4 skenario, dapat {len(rows)}"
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
