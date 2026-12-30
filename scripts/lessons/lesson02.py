"""Run lesson 02 on the board with a single interactive OpenSSH login."""
import hashlib
import os
import secrets
import shlex
import subprocess
from pathlib import Path

from connection import WORK as here, PROJECT, ssh_command
here.mkdir(exist_ok=True)
path = PROJECT / "02_build/build.sh"
archive = here / "b6500-source.tar.gz"
if not archive.is_file() or hashlib.sha256(archive.read_bytes()).hexdigest() != "f2a188b194f25178460eecda7a7619b34d0b53421588faa2e6f0287a96674f28":
    raise SystemExit("请按 scripts/README.md 准备 work/b6500-source.tar.gz")
tag = secrets.token_hex(4)
body = path.read_text(encoding="utf8")
lesson = r"""
set -euo pipefail
cd "$HOME/QwenEdge"
exec 2>&1
echo '【02】在 Jetson 编译 llama.cpp CUDA 推理引擎'
hostname; uname -m; date -Is; free -h; df -h .
test "$(uname -m)" = aarch64
export PATH=/usr/local/cuda/bin:$PATH
for tool in cmake make g++ git nvcc; do command -v "$tool"; done
nvcc --version
mkdir -p vendor runs
test "$(df -Pk . | awk 'END{print $4}')" -gt 3145728 || { echo 'Insufficient free space for this lab'; exit 2; }
echo '开始接收源码包，使用 USB 网络。'
pkg=$(mktemp vendor/llama-pkg.XXXXXXXX)
trap 'rm -f -- "$pkg"' EXIT
cat > "$pkg"
echo "f2a188b194f25178460eecda7a7619b34d0b53421588faa2e6f0287a96674f28  $pkg" | sha256sum -c -
mv -n "$pkg" vendor/llama.cpp-b6500.tar.gz
echo "f2a188b194f25178460eecda7a7619b34d0b53421588faa2e6f0287a96674f28  vendor/llama.cpp-b6500.tar.gz" | sha256sum -c -
old=$(sha256sum 02_build/build.sh | cut -d' ' -f1)
if [[ "$old" == 9e968cedd9307b71f0aa533218b27b76215703a0dc8a56cdb516702db1dd41ba ]]; then
  cp -n 02_build/build.sh runs/build-before-02-TAG.sh
  cat >02_build/build.sh <<'BUILD_END'
SCRIPT_BODY
BUILD_END
fi
echo "SCRIPT_HASH  02_build/build.sh" | sha256sum -c -
bash -n 02_build/build.sh
log=runs/lesson02-TAG.log
echo "板端日志 $PWD/$log"
cat > runs/lesson02-TAG.sh <<'END_TASK'
set -eo pipefail
export PATH=/usr/local/cuda/bin:$PATH
date -Is
if ! JOBS=2 bash 02_build/build.sh cuda; then
    echo '第一次编译失败，降低并行度后从已完成的部分继续。'
    JOBS=1 bash 02_build/build.sh cuda
fi
grep -E '^(GGML_CUDA:|CMAKE_CUDA_ARCHITECTURES:|CMAKE_BUILD_TYPE:|CMAKE_CUDA_COMPILER:)' vendor/build-cuda/CMakeCache.txt
ls -lh vendor/build-cuda/bin/llama-{server,bench,quantize}
vendor/build-cuda/bin/llama-server --list-devices 2>&1 | grep -i 'CUDA0'
echo '【验证】用真实 Q4 模型做一次很短的 GPU 运行检查，不作为性能基线。'
vendor/build-cuda/bin/llama-bench -m models/qwen2.5-0.5b-instruct-q4_k_m.gguf -ngl 99 -p 32 -n 8 -r 1 -t 4 -v
free -h
df -h .
date -Is
echo LESSON02_OK
END_TASK
nohup bash runs/lesson02-TAG.sh </dev/null >"$log" 2>&1 &
pid=$!
echo "编译进程 $pid"
tail -n +1 --pid="$pid" -f "$log"
wait "$pid"
"""
lesson = (lesson.replace("TAG", tag).replace("SCRIPT_HASH", hashlib.sha256(body.encode()).hexdigest())
          .replace("SCRIPT_BODY", body.rstrip("\n")))
print("02 · Jetson CUDA | 请在下方 SSH 提示输入开发板密码。请保留窗口、USB 连接和板端电源。",flush=True)
with archive.open("rb") as f, (here / f"lesson02-{tag}.log").open("x",encoding="utf8") as log:
    p = subprocess.Popen(ssh_command("bash -c "+shlex.quote(lesson)), stdin=f,stdout=subprocess.PIPE)
    for raw in p.stdout:
        line = raw.decode("utf8","replace").rstrip()
        print(line,flush=True)
        print(line,file=log,flush=True)
    rc = p.wait()
    print("SSH_EXIT",rc,file=log)
    print("SSH_EXIT",rc,flush=True)

raise SystemExit(rc)
