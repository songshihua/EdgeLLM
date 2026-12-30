#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
m=${1:-q4}
r=${REPEAT:-3}
bench() { python3 lab.py bench "$m" --repeat "$r" "$@"; }
case "${2:-threads}" in
  threads) for t in 2 4 6; do bench --threads "$t"; done ;;
  batch) for u in 64 128 256 512; do bench --prompt 512 --ubatch "$u"; done ;;
  depth) for d in 0 512 1024; do bench --depth "$d"; done ;;
  kv) bench --depth 512
      bench --depth 512 --fa
      bench --depth 512 --fa --kv q8_0 ;;
  *) echo '用法：bash 07_tuning/sweep.sh q4 threads|batch|depth|kv'; exit 2 ;;
esac
python3 lab.py report
