"""
Generator Tabel A1 & A2a Fase A (desain-penelitian.md §12.1) dari hasil mentah.

Kenapa ini ada: 20 skenario x ratusan sampel tidak boleh diringkas dengan
menyalin angka manual ke Markdown -- sekali salah ketik, angka skripsi salah dan
tidak ada yang tahu. Script ini membaca langsung `scenario_registry.jsonl` +
file `<ID>_<model>_<task>.jsonl` hasil run, lalu mencetak tabel Markdown siap
tempel. Metrik dihitung ulang lewat `metrics.aggregate_f1()` yang SAMA dengan
yang dipakai run_eval.py -- bukan mengambil angka `summary` yang tersimpan di
registry, supaya kalau definisi metrik berubah, tabel ikut berubah otomatis dan
tidak ada dua sumber kebenaran.

Cara pakai:
    python scripts/analysis/fase_a_tables.py --results-dir /tmp/fase_a_prog
    python scripts/analysis/fase_a_tables.py --results-dir ... --json out.json

⚠️ YANG TIDAK BISA DIISI OTOMATIS (sengaja ditandai, bukan ditebak):
kolom "Ukuran (GB)" dan "RAM Puncak (GB)" di Tabel A2a tidak ada di JSONL hasil
Fase A -- record per-sampel cuma menyimpan latensi & hasil matching. Keduanya
dicetak sebagai `?` supaya jelas belum terukur, BUKAN diisi angka perkiraan.
Tabel A2b (U(x), Pareto, ranking) juga TIDAK dibuat di sini karena butuh kedua
kolom itu; lihat scripts/analysis/pareto.py saat datanya sudah ada.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

from metrics import aggregate_f1  # noqa: E402

# Nama tampilan sesuai baris tabel di desain-penelitian.md §12.1 -- urutannya juga
# sengaja disamakan supaya hasil cetak bisa ditempel menggantikan blok tabel
# yang ada tanpa menyusun ulang baris.
MODEL_DISPLAY = {
    "rex-omni": "Rex-Omni-3B",
    "qwen2.5-vl": "Qwen2.5-VL-3B-Instruct",
    "yolo-world": "YOLO-World S",
    "locateanything": "LocateAnything-3B",
    "internvl2": "InternVL2-2B",
    # ⚠️ [2026-09-27] InternVL3 WAJIB terdaftar di sini. Kalau tidak, barisnya
    # DIBUANG DIAM-DIAM dari tabel (bukan error) -- tabel terlihat lengkap padahal
    # satu model hilang. Nama kunci harus sama persis dgn MODEL_REGISTRY di
    # run_eval.py & MODELS di scenario_matrix.py.
    "internvl3": "InternVL3-2B",
}
TASK_DISPLAY = {
    "detection": "Detection (F1@IoU0.5)",
    "pointing": "Pointing (F1, point-in-mask)",
    "visual_prompting": "Visual Prompting (F1@IoU0.5)",
    "ocr": "OCR (F1@IoU0.5 box)",
}
TASKS = list(TASK_DISPLAY)
N_TARGET = 300  # N per task (§7)


def load_results(results_dir: Path) -> dict[tuple[str, str], dict]:
    """-> {(model, task): {...}} untuk tiap skenario yang ada di registry."""
    reg_path = results_dir / "scenario_registry.jsonl"
    if not reg_path.exists():
        raise SystemExit(f"Registry tidak ditemukan: {reg_path}")

    latest: dict[str, dict] = {}
    for line in reg_path.read_text().splitlines():
        if line.strip():
            row = json.loads(line)
            latest[row["scenario_id"]] = row

    out: dict[tuple[str, str], dict] = {}
    for sid, row in latest.items():
        p = row["params"]
        model, task = p["model"], p["task"]
        # ⚠️ [2026-09-27] Skenario domain A25-A40 (VisDrone dst.) juga ber-task
        # "detection". Tanpa saringan ini, barisnya MENIMPA deteksi COCO model yang
        # sama di kunci (model, task) -- Tabel A1 berubah diam-diam. Tabel A1/A2a
        # khusus COCO; domain diringkas fase_a_komparasi.py (Tabel A3).
        if p.get("dataset", "coco") != "coco":
            continue
        jsonl = results_dir / f"{sid}_{model}_{task}.jsonl"

        records, latencies, n_error = [], [], 0
        if jsonl.exists():
            for line in jsonl.read_text().splitlines():
                if not line.strip():
                    continue
                rec = json.loads(line)
                # ⚠️ Record gagal JUGA punya key "match" (berisi nol semua, sesuai
                # Schema.md §5.3) -- jadi `if "match" in rec` TIDAK cukup untuk
                # memisahkan hasil terukur dari kegagalan. Ketahuan dari Fase A
                # kernel v9: A19 yolo-world/visual_prompting berisi 300 record
                # `load_error` tapi terbaca sebagai "F1=0.0000 dari 300 sampel",
                # seolah-olah model sudah diukur dan hasilnya nol.
                if rec.get("status") == "load_error":
                    n_error += 1
                elif "match" in rec:
                    records.append(rec)
                    if rec.get("latency_s") is not None:
                        latencies.append(rec["latency_s"])

        out[(model, task)] = {
            "scenario_id": sid,
            "status": row["status"],
            # Dibedakan tegas: "model-nya memang tidak mampu" (temuan ilmiah Task
            # Coverage) vs "kode kita belum ditulis" (utang teknis). Keduanya sama2
            # menghasilkan sel kosong, tapi artinya berlawanan -- lihat run_fase_a.py.
            "unsupported": bool(row.get("task_unsupported_by_model")),
            "n": len(records),
            "n_error": n_error,
            "f1": aggregate_f1(records)["f1_at_iou0.5"] if records else None,
            "latency_median_ms": statistics.median(latencies) * 1000 if latencies else None,
        }
    return out


def _cell(r: dict | None) -> str:
    if r is None or r["status"] == "not_implemented":
        return "_(belum dijalankan)_"
    if r["unsupported"]:
        return "— ᵃ"
    if r["f1"] is None:
        # Tidak ada satu pun sampel berhasil. Sebutkan berapa yang error supaya
        # bedanya jelas antara "belum jalan" dan "jalan tapi gagal semua".
        return f"_(gagal semua, {r['n_error']} error)_" if r["n_error"] else "_(gagal, 0 hasil)_"
    # Skenario yang berhenti sebelum N=300 (mis. kena hard cap waktu per skenario)
    # WAJIB kelihatan di tabel -- angka dari 236 sampel tidak setara dgn 300.
    suffix = "" if r["n"] >= N_TARGET else f" ᵇ(n={r['n']})"
    # Sebagian sampel error tetap harus terlihat -- F1 dari 280 sampel dengan 20
    # error bukan hal yang sama dengan F1 dari 300 sampel bersih.
    if r["n_error"]:
        suffix += f" ᶜ({r['n_error']} error)"
    return f"{r['f1']:.4f}{suffix}"


def render_a1(res: dict[tuple[str, str], dict]) -> str:
    lines = [
        f"| Model | {' | '.join(TASK_DISPLAY[t] for t in TASKS)} | Task Coverage |",
        "|---|" + "---|" * (len(TASKS) + 1),
    ]
    for model, display in MODEL_DISPLAY.items():
        cells, covered = [], 0
        for task in TASKS:
            r = res.get((model, task))
            cells.append(_cell(r))
            if r and r["f1"] is not None and not r["unsupported"]:
                covered += 1
        lines.append(f"| {display} | {' | '.join(cells)} | {covered}/{len(TASKS)} |")
    return "\n".join(lines)


def render_a2a(res: dict[tuple[str, str], dict]) -> str:
    lines = [
        "| Model | Task Coverage | Akurasi rata² (task tercakup) | Latensi Median (ms) "
        "| Ukuran (GB) | RAM Puncak (GB)* | GGUF-deployable? |",
        "|---|---|---|---|---|---|---|",
    ]
    for model, display in MODEL_DISPLAY.items():
        f1s, lats, covered = [], [], 0
        for task in TASKS:
            r = res.get((model, task))
            if r and r["f1"] is not None and not r["unsupported"]:
                covered += 1
                f1s.append(r["f1"])
            if r and r["latency_median_ms"] is not None:
                lats.append(r["latency_median_ms"])
        acc = f"{statistics.mean(f1s):.4f}" if f1s else "—"
        lat = f"{statistics.median(lats):.0f}" if lats else "—"
        # LocateAnything: satu2nya nilai yang memang sudah diputuskan sejak §2.1
        # (Parallel Box Decoding -> tidak bisa dikonversi GGUF), bukan hasil ukur.
        gguf = "❌ (§2.1, Parallel Box Decoding)" if model == "locateanything" else "?"
        lines.append(f"| {display} | {covered}/{len(TASKS)} | {acc} | {lat} | ? | ? | {gguf} |")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--results-dir", required=True, type=Path,
                    help="Folder berisi scenario_registry.jsonl + <ID>_<model>_<task>.jsonl")
    ap.add_argument("--json", type=Path, help="Simpan angka mentah ke file JSON")
    args = ap.parse_args()

    res = load_results(args.results_dir)

    print("**Tabel A1: Matriks Akurasi & Task Coverage** (6 model × 4 task, N=300/task, §7)\n")
    print(render_a1(res))
    print("\nᵃ Model tidak mampu menghasilkan output untuk task ini (keterbatasan "
          "arsitektur, bukan implementasi) — dicatat sebagai temuan *task coverage*, §2.1.")
    print("ᵇ Skenario berhenti sebelum N=300 (budget waktu per skenario habis) — "
          "angka belum setara, wajib dilengkapi sebelum dipakai final.")
    print("ᶜ Sebagian sampel gagal diproses (gambar rusak/OOM/error model) dan "
          "TIDAK ikut dihitung — jumlahnya disebut apa adanya.\n")

    print("\n**Tabel A2a: Ringkasan Metrik Mentah**\n")
    print(render_a2a(res))
    print("\n`?` = belum diukur di Fase A (bukan nol, bukan perkiraan): Ukuran & RAM Puncak "
          "tidak direkam di JSONL per-sampel.")
    print("`*RAM Puncak diukur FP16/native — informasional saja di Fase A (§9 poin 5), "
          "bukan gate kelayakan.`")

    incomplete = [(m, t, r) for (m, t), r in res.items()
                  if r["status"] != "not_implemented" and not r["unsupported"]
                  and 0 < r["n"] < N_TARGET]
    all_failed = [(m, t, r) for (m, t), r in res.items()
                  if r["status"] != "not_implemented" and not r["unsupported"]
                  and r["n"] == 0 and r["n_error"] > 0]
    pending = [(m, t) for (m, t), r in res.items() if r["status"] == "not_implemented"]
    if incomplete or pending or all_failed:
        print("\n⚠️ BELUM SIAP FINAL:")
        for m, t, r in sorted(all_failed):
            print(f"   - {r['scenario_id']} {m}/{t}: {r['n_error']} sampel GAGAL SEMUA, "
                  f"0 terukur -> cek field `traceback` di JSONL-nya, JANGAN dibaca "
                  f"sebagai 'F1 = 0'")
        for m, t, r in sorted(incomplete):
            print(f"   - {r['scenario_id']} {m}/{t}: {r['n']}/{N_TARGET} sampel "
                  f"-> jalankan ulang dgn `--resume-incomplete`")
        for m, t in sorted(pending):
            print(f"   - {m}/{t}: belum dijalankan sama sekali")

    if args.json:
        args.json.write_text(json.dumps(
            {f"{m}/{t}": r for (m, t), r in sorted(res.items())}, indent=2))
        print(f"\nAngka mentah disimpan: {args.json}")


if __name__ == "__main__":
    main()
