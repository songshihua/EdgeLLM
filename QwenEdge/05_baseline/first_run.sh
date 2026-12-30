#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 lab.py verify q4
python3 lab.py bench q4 --layers 0,99 --prompt 128 --tokens 32 --repeat 3
python3 lab.py report
echo "查看 runs/report.md，并核对本轮 stderr.log 是否识别 CUDA。"
