#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mode=${1:-cuda}
case "$mode" in
  cuda) export PATH="/usr/local/cuda/bin:$PATH"
        command -v nvcc >/dev/null || { echo "找不到 nvcc，请检查 JetPack CUDA Toolkit，或改用 cpu"; exit 1; }
        flags=(-DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=87) ;;
  cpu) flags=(-DGGML_CUDA=OFF) ;;
  *) echo '用法: bash 02_build/build.sh cuda|cpu'; exit 2 ;;
esac
mkdir -p vendor runs
src=vendor/llama.cpp
archive=vendor/llama.cpp-b6500.tar.gz
expected=a7a98e0fffed794396b3fbad4dcdbbc184963645
echo "== 1/4  准备 b6500 源码 =="
if [[ ! -e "$src" && -f "$archive" ]]; then
  echo "f2a188b194f25178460eecda7a7619b34d0b53421588faa2e6f0287a96674f28  $archive" | sha256sum -c -
  tmp=$(mktemp -d vendor/llama-src.XXXXXXXX)
  tar --no-same-owner -xzf "$archive" --strip-components=1 -C "$tmp"
  test -s "$tmp/CMakeLists.txt"
  echo "$expected" > "$tmp/.qwenedge-revision"
  mv -Tn "$tmp" "$src"
fi
if [[ ! -e "$src" ]]; then
  git clone -b b6500 --depth 1 https://github.com/ggml-org/llama.cpp.git "$src"
fi
if [[ -d "$src/.git" ]]; then
  rev=$(git -C "$src" rev-parse HEAD)
elif [[ -f "$src/.qwenedge-revision" ]]; then
  rev=$(cat "$src/.qwenedge-revision")
else
  echo "无法确认已有源码版本，请先核查 $src"; exit 1
fi
[[ "$rev" == "$expected" ]] || { echo "源码不是预期 b6500，请另存旧目录后再试"; exit 1; }
echo "Revision $rev"
out="vendor/build-$mode"
echo "== 2/4  CMake 配置与生成，后端 $mode =="
cmake -S "$src" -B "$out" -DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF \
  -DLLAMA_BUILD_NUMBER=6500 -DLLAMA_BUILD_COMMIT="${rev:0:8}" "${flags[@]}"
echo "== 3/4  编译与链接，并行任务数 ${JOBS:-2} =="
cmake --build "$out" --config Release --parallel "${JOBS:-2}" --target llama-server llama-bench llama-quantize
echo "== 4/4  验证可执行文件与可见设备 =="
for tool in llama-server llama-bench llama-quantize; do test -x "$out/bin/$tool"; done
"$out/bin/llama-server" --version
"$out/bin/llama-server" --list-devices
echo "$rev" > "$out/revision.txt"
echo "已构建 $out/bin，下次使用 export EDGE_BACKEND=$mode"
