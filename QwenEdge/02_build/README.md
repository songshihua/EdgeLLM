# 02 · 为 Orin 编译 llama.cpp

**目标**　在目标板本地编译，不把 Windows 的 exe 或 x86_64 库带上板。建议稳定供电和散热，保持终端连接。

```bash
sudo apt update
sudo apt install -y git curl ca-certificates cmake build-essential python3
cmake --version
bash 02_build/build.sh cuda
cat vendor/build-cuda/revision.txt
vendor/build-cuda/bin/llama-server --version
grep -E 'GGML_CUDA:|CMAKE_CUDA_ARCHITECTURES:' vendor/build-cuda/CMakeCache.txt
```

脚本只构建 server、bench、quantize 三个目标及其依赖。默认编译并行数 2。`GGML_CUDA=ON` 启用 NVIDIA 后端，`CMAKE_CUDA_ARCHITECTURES=87` 面向 [Orin 的计算能力 8.7](https://developer.nvidia.com/cuda/gpus)。保留整个 build 目录，二进制依赖旁边的共享库。参考 [上游构建说明](https://github.com/ggml-org/llama.cpp/blob/b6500/docs/build.md)。

**常见问题**

- 编译出现 `Killed`，先查 `free -h`、`dmesg | tail` 是否内存不足，再执行 `JOBS=1 bash 02_build/build.sh cuda`，已有产物可复用。
- 拉取不完整时先查看 `git -C vendor/llama.cpp status`。如果不是指定版本，把旧源码另存后再跑，不要在本目录强制重置个人改动。
- 有 CUDA 运行库但缺少工具链时，先执行下列 CPU 备用方案。要恢复 GPU，完成 CUDA 编译并在新终端取消 `EDGE_BACKEND` 覆盖。

```bash
bash 02_build/build.sh cpu
export EDGE_BACKEND=cpu
python3 lab.py fetch q4
python3 lab.py bench q4 --layers 0
```

**验收**　版本对应 a7a98e0。配置文件显示 CUDA 已启用只是第一步，还要在 04 核实模型层真正卸载到了 GPU。
