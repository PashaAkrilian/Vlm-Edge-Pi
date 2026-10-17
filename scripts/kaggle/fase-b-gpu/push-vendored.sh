#!/usr/bin/env bash
# Push kernel fase-b-gpu dgn KODE scripts/ di-vendor sbg scripts.zip.
#
# [2026-10-17] Kenapa: repo GitHub PashaAkrilian/Vlm-Edge-Pi PRIVATE; kernel
# Kaggle tanpa kredensial GitHub -> `git clone` anonim gagal ("could not read
# Username for 'https://github.com'"). Evaluasi tak boleh bergantung pada
# akses GitHub dari IP Kaggle. CATATAN: `kaggle kernels push` TIDAK meng-upload
# subdirektori (terbukti: staging scripts/ mentah tak sampai ke kernel) ->
# scripts/ dikompres jadi scripts.zip (file top-level) lalu wrapper mengekstrak
# sendiri di runtime. Tahapan:
#   1. fase_b_run.py        <- salinan WORKING TREE (membawa default akun, mis. nxtirfan)
#   2. kernel-metadata.json <- salinan kernel-metadata.gpu.json (id/title akun target)
#   3. scripts.zip          <- `git archive HEAD scripts` (kode ter-commit; reproduktif)
# lalu `kaggle kernels push -p $DIR`.
#
# Pemakaian (dari root repo):
#   KAGGLE_CONFIG_DIR=~/.kaggle-akun2 ./scripts/kaggle/fase-b-gpu/push-vendored.sh
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
D=$(mktemp -d)
T=$(mktemp -d)
trap 'rm -rf "$D" "$T"' EXIT
cp scripts/kaggle/fase-b-gpu/fase_b_run.py "$D"/
cp scripts/kaggle/fase-b-gpu/kernel-metadata.gpu.json "$D"/kernel-metadata.json
git archive HEAD scripts | tar -x -C "$T"
python3 - "$T" "$D/scripts.zip" <<'EOF'
import sys, zipfile
from pathlib import Path
root, out = Path(sys.argv[1]), sys.argv[2]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
    n = 0
    for p in sorted((root / "scripts").rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            zf.write(p, p.relative_to(root))
            n += 1
print(f"scripts.zip: {n} file")
EOF
echo "Staged di $D: $(ls "$D" | tr '\n' ' ') ($(du -sh "$D" | cut -f1))"
kaggle kernels push -p "$D"
