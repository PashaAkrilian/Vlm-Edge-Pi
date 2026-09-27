#!/usr/bin/env python3
"""
Pemeriksa pra-push untuk skrip kernel Kaggle: cari NAMA YANG TIDAK TERDEFINISI.

KENAPA ADA (2026-09-27): kernel `model-footprint-gpu` v1 mati dengan
`NameError: name 'datetime' is not defined` **setelah** dijadwalkan & dialokasikan
GPU — helper `log()` disalin dari kernel lain tapi `from datetime import ...`-nya
tidak ikut. Pemeriksaan manual sebelumnya sempat mengecek kunci CONFIG dan nama
fungsi, tapi TIDAK mengecek impor, jadi lolos.

Skrip kernel tidak bisa dijalankan lokal (butuh /kaggle, GPU, bobot model), jadi
kesalahan sesepele impor hilang baru ketahuan setelah membuang menit-menit GPU.
Pemeriksa statis ini menutup celah itu tanpa perlu menjalankan apa pun.

Cakupan & batasnya (jujur): ini pendekatan AST sederhana, bukan pengganti pyflakes.
Ia menangkap kasus paling sering (nama modul/fungsi/konstanta yang dipakai tapi tak
pernah didefinisikan atau diimpor). Ia TIDAK melacak lingkup bersarang secara penuh,
sehingga bisa saja melewatkan kasus rumit — anggap lolosnya sbg "tidak ada kesalahan
kasar", bukan jaminan benar.

Pakai:
    python scripts/analysis/check_kernel_scripts.py scripts/kaggle/*/run_*.py
"""

from __future__ import annotations

import ast
import builtins
import sys
from pathlib import Path

BUILTINS = set(dir(builtins)) | {"__name__", "__file__", "__doc__"}


def _defined_names(tree: ast.AST) -> set[str]:
    """Nama yang tersedia di lingkup modul: impor, def/class, assignment, for, with."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                names.add((a.asname or a.name).split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            for a in node.names:
                names.add(a.asname or a.name)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            if not isinstance(node, ast.Lambda):
                names.add(node.name)
            # parameter & variabel lokal fungsi dianggap terdefinisi. [2026-09-27]
            # Lambda ikut: pola `lambda p=path: Image.open(p)` di loader dataset
            # sempat terbaca "nama 'p' tidak terdefinisi" (positif palsu).
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                for arg in list(node.args.args) + list(node.args.kwonlyargs):
                    names.add(arg.arg)
                if node.args.vararg:
                    names.add(node.args.vararg.arg)
                if node.args.kwarg:
                    names.add(node.args.kwarg.arg)
        elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.For,
                               ast.AsyncFor, ast.comprehension, ast.withitem,
                               ast.ExceptHandler, ast.NamedExpr)):
            target = getattr(node, "target", None) or getattr(node, "optional_vars", None)
            targets = getattr(node, "targets", None) or ([target] if target else [])
            if isinstance(node, ast.ExceptHandler) and node.name:
                names.add(node.name)
            for t in targets:
                for sub in ast.walk(t) if t is not None else []:
                    if isinstance(sub, ast.Name):
                        names.add(sub.id)
    return names


def check(path: Path) -> list[str]:
    src = path.read_text(encoding="utf-8")
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return [f"SyntaxError baris {e.lineno}: {e.msg}"]

    defined = _defined_names(tree) | BUILTINS
    problems = []
    seen = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            if node.id not in defined and node.id not in seen:
                seen.add(node.id)
                problems.append(f"baris {node.lineno}: nama '{node.id}' dipakai tapi tidak terdefinisi/diimpor")
    return problems


def main() -> int:
    paths = [Path(p) for p in sys.argv[1:]]
    if not paths:
        print(__doc__)
        return 2
    total = 0
    for p in paths:
        if not p.exists():
            print(f"✗ {p}: tidak ada"); total += 1; continue
        probs = check(p)
        if probs:
            print(f"✗ {p}")
            for x in probs:
                print(f"    {x}")
            total += len(probs)
        else:
            print(f"✓ {p}")
    print(f"\n{'TIDAK ADA MASALAH' if total == 0 else f'{total} MASALAH — perbaiki sebelum push kernel'}")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
