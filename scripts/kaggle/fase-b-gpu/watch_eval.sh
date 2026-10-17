#!/usr/bin/env bash
# Sistem pantau kernel evaluasi Fase B -- aturan resmi user (2026-10-17):
#   QUEUED > 10 MENIT  -> kaggle kernels delete + push ulang (antrean macet jangan
#                         didiamkan; terbukti 17 Okt: entry bisa nyangkut ~100 menit
#                         sementara antrean sehat cuma ~2 menit).
#   RUNNING            -> reset timer; snapshot heartbeat ke log tiap siklus.
#   ERROR / COMPLETE   -> dump log kernel ke file lalu EXIT (diagnosa manual dulu;
#                         jangan auto-repush -- bisa loop bakar kuota).
#
# Pemakaian (dari root repo):
#   KAGGLE_CONFIG_DIR="$HOME/.kaggle-akun2" nohup scripts/kaggle/fase-b-gpu/watch_eval.sh \
#       nxtirfan/fase-b-gguf-eval scripts/kaggle/fase-b-gpu/push-vendored.sh \
#       >>/tmp/fase-b-watch.log 2>&1 &
# Log: /tmp/fase-b-watch.log ; log kernel terakhir: /tmp/fase-b-watch-logs.txt
set -u
SLUG=${1:?argumen 1: slug kernel, mis. nxtirfan/fase-b-gguf-eval}
PUSH=${2:?argumen 2: path skrip push, mis. scripts/kaggle/fase-b-gpu/push-vendored.sh}
LIMIT=${WATCH_QUEUED_LIMIT:-600}          # detik; > ini -> cancel & push ulang
CFG=${KAGGLE_CONFIG_DIR:-$HOME/.kaggle}
STATE=/tmp/fase-b-watch.state
HBDS="${SLUG%%/*}/fase-b-hb-heartbeat"
rm -f "$STATE"

log() { echo "$(date -u +%H:%M:%SZ) $*"; }
log "watcher mulai: slug=$SLUG push=$PUSH limit=${LIMIT}s cfg=$CFG"

while true; do
  st=$(KAGGLE_CONFIG_DIR="$CFG" kaggle kernels status "$SLUG" 2>&1 \
       | grep -o 'KernelWorkerStatus\.[A-Z]*' | head -1 | cut -d. -f2)
  case "$st" in
    QUEUED)
      [ -f "$STATE" ] || { date -u +%s > "$STATE"; log "QUEUED -- mulai hitung"; st_age=0; }
      age=$(( $(date -u +%s) - $(cat "$STATE") ))
      log "QUEUED ${age}s"
      if [ "$age" -gt "$LIMIT" ]; then
        log "QUEUED ${age}s > ${LIMIT}s -> CANCEL & PUSH ULANG"
        KAGGLE_CONFIG_DIR="$CFG" kaggle kernels delete "$SLUG" -y >/dev/null 2>&1 || true
        sleep 15
        KAGGLE_CONFIG_DIR="$CFG" "$PUSH" || log "PUSH GAGAL (cek manual)"
        date -u +%s > "$STATE"        # reset timer utk antrean baru
      fi
      ;;
    RUNNING)
      [ -f "$STATE" ] && rm -f "$STATE"
      rm -rf /tmp/fase-b-hb; mkdir -p /tmp/fase-b-hb
      if KAGGLE_CONFIG_DIR="$CFG" kaggle datasets download -d "$HBDS" -p /tmp/fase-b-hb -q >/dev/null 2>&1; then
        hb=$(python3 -c "
import glob, json, zipfile
zs = glob.glob('/tmp/fase-b-hb/*.zip')
if zs:
    with zipfile.ZipFile(zs[0]) as z: d = json.loads(z.read('heartbeat.json'))
    print(d.get('stage',''), '|', d.get('detail','')[:60], '|', d.get('t',''))
" 2>/dev/null)
        log "RUNNING hb: ${hb:-hb kosong}"
      else
        log "RUNNING hb: download gagal"
      fi
      ;;
    ERROR|COMPLETE|CANCELLED)
      log "TERMINAL: $st -> dump log kernel"
      KAGGLE_CONFIG_DIR="$CFG" kaggle kernels logs "$SLUG" > /tmp/fase-b-watch-logs.txt 2>&1 || true
      log "log di /tmp/fase-b-watch-logs.txt -- watcher berhenti"
      exit 0
      ;;
    *)  # kosong/aneh (propagasi pasca-push): jangan reset timer
      log "status: '${st:-kosong}'"
      ;;
  esac
  sleep 60
done
