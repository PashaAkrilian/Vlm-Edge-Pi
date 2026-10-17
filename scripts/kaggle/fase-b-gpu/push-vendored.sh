#!/usr/bin/env bash
# Push kernel fase-b-gpu dgn KODE scripts/ di-vendor ke kernel.
#
# [2026-10-17] Kenapa: repo GitHub PashaAkrilian/Vlm-Edge-Pi PRIVATE; kernel
# Kaggle tanpa kredensial GitHub -> `git clone` anonim gagal ("could not read
# Username for 'https://github.com'"). Evaluasi tak boleh bergantung pada
# akses GitHub dari IP Kaggle. Tahapan:
#   1. fase_b_run.py      <- salinan WORKING TREE (membawa default akun, mis. nxtirfan)
#   2. kernel-metadata.json <- salinan kernel-metadata.gpu.json (id/title akun target)
#   3. scripts/           <- `git archive HEAD` (kode ter-commit; reproduktif)
# lalu `kaggle kernels push -p $DIR`. Wrapper memakai kode di /kaggle/src/scripts
# (jalur "vendored"); klone GitHub tetap sbg fallback bila repo publik.
#
# Pemakaian (dari root repo):
#   KAGGLE_CONFIG_DIR=~/.kaggle-akun2 ./scripts/kaggle/fase-b-gpu/push-vendored.sh
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
D=$(mktemp -d)
trap 'rm -rf "$D"' EXIT
cp scripts/kaggle/fase-b-gpu/fase_b_run.py "$D"/
cp scripts/kaggle/fase-b-gpu/kernel-metadata.gpu.json "$D"/kernel-metadata.json
git archive HEAD scripts | tar -x -C "$D"
echo "Staged di $D: $(find "$D" -type f | wc -l) file, $(du -sh "$D" | cut -f1)"
kaggle kernels push -p "$D"
