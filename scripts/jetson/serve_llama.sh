#!/usr/bin/env bash
# Jalankan llama-server untuk model GGUF di Jetson Nano (CPU-only).
#
# Parameter sesuai docs/panduan/persiapan-deploy-jetson.md §6 supaya setiap
# konfigurasi diukur dengan cara yang sama: -t 4, konteks kecil, KV cache q8_0.
#
# Pakai:
#   MODEL=~/deploy/gguf-tuned-person/<berkas>.gguf \
#   MMPROJ=~/deploy/gguf-tuned-person/<mmproj>.gguf \
#   scripts/jetson/serve_llama.sh
set -euo pipefail

LLAMA_SERVER_BIN="${LLAMA_SERVER_BIN:-$HOME/llama.cpp/build/bin/llama-server}"
MODEL="${MODEL:?set MODEL ke berkas .gguf}"
MMPROJ="${MMPROJ:?set MMPROJ ke berkas mmproj .gguf}"
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8080}"
CTX="${CTX:-8192}"
THREADS="${THREADS:-4}"

exec "$LLAMA_SERVER_BIN" \
  -m "$MODEL" \
  -mm "$MMPROJ" \
  --host "$HOST" --port "$PORT" \
  -c "$CTX" \
  -t "$THREADS" \
  --cache-type-k q8_0 \
  --special \
  -np 1 \
  --no-webui
