#!/usr/bin/env bash
set -euo pipefail
# Run from JetsonPro. The built-in corpus only checks that the pipeline works.
project="$(cd ../QwenEdge && pwd)"
bin="$project/vendor/build-cuda/bin"
src="${EDGE_MODELS:-$project/models}/qwen2.5-0.5b-instruct-fp16.gguf"
data="${1:-05_quant/calibration.txt}"
dest="${2:-runs/imatrix01}"
test -s "$data"
(cd "$project" && python3 lab.py verify fp16)
cmake --build "$project/vendor/build-cuda" --target llama-imatrix --parallel 1
mkdir -p "$(dirname "$dest")"
mkdir "$dest"
sha256sum "$src" "$data" "$bin/llama-imatrix" "$bin/llama-quantize" > "$dest/inputs.sha256"
"$bin/llama-imatrix" -m "$src" -f "$data" -c 128 -ngl 99 -t 4 -o "$dest/importance.gguf" 2>&1 | tee "$dest/collect.log"
test -s "$dest/importance.gguf"
"$bin/llama-quantize" --imatrix "$dest/importance.gguf" "$src" "$dest/domain.gguf" Q4_K_M 2 2>&1 | tee "$dest/quant.log"
sha256sum "$dest/"*.gguf > "$dest/outputs.sha256"
