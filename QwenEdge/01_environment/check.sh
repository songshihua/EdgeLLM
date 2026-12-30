#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
mkdir -p runs
{
  date -Is
  uname -a
  head -n 3 /etc/os-release
  if [[ -f /etc/nv_tegra_release ]]; then head -n 1 /etc/nv_tegra_release; fi
  if [[ -r /proc/device-tree/model ]]; then tr -d '\0' </proc/device-tree/model; echo; fi
  dpkg-query -W nvidia-jetpack nvidia-l4t-core 2>/dev/null || true
  python3 --version
  free -h
  df -h .
  export PATH="/usr/local/cuda/bin:$PATH"
  for tool in cmake git g++ curl nvcc; do
    if command -v "$tool" >/dev/null; then "$tool" --version | head -n 5; else echo "MISSING $tool"; fi
  done
  if command -v nvpmodel >/dev/null; then nvpmodel -q || echo '可手动执行 sudo nvpmodel -q'; fi
  if command -v tegrastats >/dev/null; then timeout 3s tegrastats --interval 1000 || true; fi
} 2>&1 | tee "runs/device-$(date +%Y%m%d-%H%M%S).txt"
