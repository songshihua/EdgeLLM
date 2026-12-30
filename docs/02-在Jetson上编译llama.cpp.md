# 第 02 课 · 看懂一轮 Jetson CUDA 编译

下面的命令都在开发板的 Bash 里执行，项目根目录为 `~/QwenEdge`。实测使用了 [Windows 远程编译脚本](../scripts/lessons/lesson02.py)。直接在板端操作时，可以用 [构建脚本](../QwenEdge/02_build/build.sh) 复现编译，再手动运行一次短测试。

[第 01 课](01-Jetson环境实测.md) · [编译手册](../QwenEdge/02_build/README.md)

## 先做三道估算题

### 1. 已有 8 GB 内存，为什么新程序只能再用约 4.7 GiB？

规格标称容量、内核可管理内存和当前可用量是三个数。设备保留的区域与计量单位都会影响显示，不能只根据标称值倒推出精确预留。第一课实测 total 为 7.4 GiB，free 为 2.0 GiB，available 为 4.7 GiB。Linux 在需要时会回收部分文件缓存，所以不必只盯 free，也不能把全部 3.0 GiB 缓存算进预算。本轮编译开始前 available 为 4.6 GiB，运行状态会变化。

```bash
free -h
grep -E '^(MemTotal|MemAvailable|MemFree|Cached|SwapFree):' /proc/meminfo
```

[free 的手册](https://man7.org/linux/man-pages/man1/free.1.html)解释了 available 的估算口径。Swap 可以缓解部分内存压力，但将活跃数据换出会影响延迟，不能把它与 RAM 简单相加当作 GPU 预算。

### 2. 为什么 491 MB 不等于整个推理程序的内存？

磁盘上的 GGUF 文件约 491.4 MB（约 468.6 MiB）。加载权重后还需要 KV 缓存、计算缓冲、运行库和程序自身空间。Jetson 的 CPU、GPU 使用共享物理内存。文件映射、共享页面及分配方式也会影响系统读数，不要把几个进程的 RSS 和 GPU 报告直接相加。

从本次真实模型中读到 24 层、14 个查询头、2 个 KV 头、每头 64 维。注意 KV 计算要用 2，不能用 14。若 K 与 V 都用 FP16，每个元素为 2 字节，单槽下的理论值为：

```text
每个 token = 2 (K 和 V) × 24 层 × 2 个 KV 头 × 64 维 × 2 字节 = 12 KiB
2048 token 对应 24 MiB
4096 token 对应 48 MiB
8192 token 对应 96 MiB
```

这份权重的 Q4 描述权重的量化方案。KV 可以独立选用 FP16。第 04 章用不同的 `--ctx` 启动服务，搜索 `KV buffer size` 验证以上数字。引擎可能会提前预留容量，短对话也能看到分配后的数值。

### 3. 为什么压缩权重不保证等比例提速？

同一 0.5B 模型的官方 FP16 文件约 1266.4 MB，Q4_K_M 约 491.4 MB，文件缩小约 61%。单用户逐个生成 token 时，很多矩阵运算会反复读取权重。内存带宽成为瓶颈时，降低每次读取量可能缩短时间。混合量化、解量化开销、不同 CUDA 内核及缓存命中率都会影响实际速度。文件体积比约 2.58，不能直接据此推导生成加速比。

**这份 Qwen 的实际构成**　从本地 GGUF 文件头逐个读取 291 个张量描述符，并按 b6500 的 ggml.h 类型编号统计。Q5_0 有 133 个，F32 有 121 个，Q8_0 有 13 个，Q6_K 和 Q4_K 各 12 个。例如 `token_embd.weight` 和 `output.weight` 形状相同，前者为 Q5_0，后者为 Q8_0。归一化权重和部分偏置保留 F32。张量形状差异很大，不能将张量个数当成参数占比。第 04 章启动服务时可从日志复核各类型数量。

第 06 章固定模型、上下文、线程、GPU 层数与温度，分别记录 PP、TG 和质量。以实测 TG 比值回答是否加速。现在无需下载 FP16 权重。

## 跟着编译日志学习

如果还没开始编译，先按文末的[复现步骤](#今后如何复现)在板端启动。原始日志保留在实验设备上，以下命令读取你最近一次生成的日志。另开一个 SSH 终端，在相同的 Bash 会话中执行只读命令。`tail` 中按 Ctrl+C 只停止跟踪。

```bash
cd ~/QwenEdge
log=$(ls -t runs/lesson02-*.log | head -n 1)
tail -f "$log"
```

### 第 1 步：确认源码、机器和工具

```bash
cd ~/QwenEdge
uname -m
/usr/local/cuda/bin/nvcc --version
cmake --version
g++ --version | head -1
if [ -d vendor/llama.cpp/.git ]; then
  git -C vendor/llama.cpp rev-parse HEAD
else
  cat vendor/llama.cpp/.qwenedge-revision
  sha256sum vendor/llama.cpp-b6500.tar.gz
fi
```

本轮是 NVIDIA CUDA Toolkit 12.6.85、GCC 11.4.0、CMake 3.22.1。Git 直连失败后改用 [上游 b6500 源码包](https://github.com/ggml-org/llama.cpp/releases/tag/b6500)，提交号为 `a7a98e0fffed794396b3fbad4dcdbbc184963645`。主机与开发板均核对过压缩包摘要。无需再克隆一份。

### 第 2 步：配置与生成

下面的代码展示构建脚本所用参数。编译期间请勿重复执行。

```bash
export PATH="/usr/local/cuda/bin:$PATH"
cmake -S vendor/llama.cpp -B vendor/build-cuda \
  -DCMAKE_BUILD_TYPE=Release \
  -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF \
  -DLLAMA_BUILD_NUMBER=6500 -DLLAMA_BUILD_COMMIT=a7a98e0f \
  -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=87
```

|参数|作用|
|---|---|
|`-S` 和 `-B`|从源码目录读取构建说明，在单独目录输出构建文件、缓存和程序|
|`Release`|让编译器生成面向运行性能的代码|
|`LLAMA_CURL=OFF`|不用 llama.cpp 自带的联网下载功能，项目仍可独立调用 curl|
|`LLAMA_BUILD_TESTS=OFF`|本轮不编译上游测试集合；项目自己的 Python 单元测试不受影响|
|`LLAMA_BUILD_NUMBER/COMMIT`|源码包不含 .git，显式写入版本标识|
|`GGML_CUDA=ON`|构建 NVIDIA CUDA 后端，CPU 部分仍保留|
|`CMAKE_CUDA_ARCHITECTURES=87`|针对 Orin 的计算能力 8.7 生成设备代码，和 CUDA 工具链的 12.6 版本是两个概念|

[NVIDIA 计算能力表](https://developer.nvidia.com/cuda/gpus)列出了 Orin 对应的 8.7。[CUDA 后端构建文件](https://github.com/ggml-org/llama.cpp/blob/b6500/ggml/src/ggml-cuda/CMakeLists.txt)包含本版本的架构选择逻辑。

**只读练习**　用下面的命令从实际配置中找到三个证据：Release、CUDA ON、87。

```bash
grep -E '^(CMAKE_BUILD_TYPE|GGML_CUDA|CMAKE_CUDA_ARCHITECTURES|CMAKE_CUDA_COMPILER):' vendor/build-cuda/CMakeCache.txt
```

### 第 3 步：编译与链接

```bash
# 以下是脚本内对应的构建命令，供阅读
cmake --build vendor/build-cuda --config Release --parallel 2 \
  --target llama-server llama-bench llama-quantize
```

CMake 先确定依赖，Make 根据依赖调用编译器。`Building CXX object` 将 C++ 源码编译为目标文件，`Building CUDA object` 则涉及 nvcc 和 GPU 设备代码。`Linking ...` 将目标文件链接成库或可执行程序。`Built target` 只表示该目标完成。百分比可能随子目标重新计算，也不一定和耗时成正比。

`--parallel 2` 是最多同时跑两个构建任务。它和模型推理时的线程数、GPU 卸载层数、聊天并发槽位互相独立。CUDA 模板实例可能耗时较长，可在另一个终端只读观察：

```bash
free -h
ps -eo pid,pcpu,rss,comm --sort=-rss | head
tail -n 8 "$log"
```

远程编译脚本在首次构建失败后会自动改成一个并行任务重试一次。直接运行 `build.sh` 时，如遇内存不足，可手动设置 `JOBS=1` 重试。重跑前确认原任务已经停止。优先保留构建目录以便增量编译。ARM 指令集支持性探测出现 Failed 后如果继续走到 Generating done，说明这些是可选能力探测。真正中断应查第一条 error、fatal 或 Killed 及上下文。

### 第 4 步：拿什么证明确实能用 GPU？

```bash
cd ~/QwenEdge
cat vendor/build-cuda/revision.txt
ls -lh vendor/build-cuda/bin/llama-{server,bench,quantize}
vendor/build-cuda/bin/llama-server --version
vendor/build-cuda/bin/llama-server --list-devices
```

`llama-server` 负责本地 HTTP 推理，`llama-bench` 分开测试预填充与生成，`llama-quantize` 用于后面的权重量化。保留整个 bin 和库文件。配置缓存证明请求了 CUDA，设备列表证明引擎能发现 GPU，真实模型日志中的层卸载记录与成功生成才能进一步证明实际执行路径。

远程编译脚本最后会调用 `llama-bench` 对本地 Q4 权重执行一次 pp32、tg8 短测试，仅用于判断能否跑通。正式速度请到第 05 章重复测量。

## 本轮板端验收结果

2026-12-29 20:12:30 至 20:40:55，约 28 分 25 秒，含配置、编译、链接和短验证。两个并行任务完成，无需单任务重试。

|检查|观察到的结果|
|---|---|
|构建与退出|三个工具都显示 Built target，版本 6500 (a7a98e0f)，SSH_EXIT 0|
|设备|CUDA0: Orin，compute capability 8.7|
|实际权重|general.name = qwen2.5-0.5b-instruct，291 个张量|
|层卸载|24 层重复块 + 1 个输出层，共 25/25|
|模型缓冲|CUDA0 373.73 MiB，CPU_Mapped 89.26 MiB。即使全部可卸载层都已卸载，仍有 CPU 映射|
|本次上下文|32 个位置 × 12 KiB = 0.375 MiB，日志四舍五入为 0.38 MiB|
|单次短测|pp32 为 832.19 token/s，tg8 为 47.88 token/s。未做多次采样，不能据此判断稳定速度或相对 CPU 的加速倍数|
|结束状态|短测进程已退出，未启动常驻服务，根分区剩余约 12 GB|

**为什么表中出现 qwen2 1B？** [b6500 的分类逻辑](https://github.com/ggml-org/llama.cpp/blob/b6500/src/llama-model.cpp#L909-L917)对 24 层 Qwen2 仅在隐藏维度为 1024 时标为 0.5B，其他维度标为 1B。本文件维度为 896。看模型身份时优先查文件校验值与 general.name。结尾的 inf 来自未计时的内部统计行，速度取上方 bench 的 pp32、tg8 行。

**复习练习**　只读取日志，不会重新编译或运行模型。

```bash
cd ~/QwenEdge
log=$(ls -t runs/lesson02-*.log | head -n 1)
grep -E 'Using CUDA architectures:|Built target llama-|CUDA0: Orin|general.name|offloaded [0-9]+/|model buffer size|KV buffer size|pp32|tg8|LESSON02_OK' "$log"
```

先圈出配置成功、发现设备、真实层卸载这三类证据。思考：如果把上下文从 32 个位置增到 2048，缓存增加多少倍，模型权重本身需要跟着变大吗？

### 今后如何复现

先按[第 01 课](01-Jetson环境实测.md)检查依赖并准备 Q4 权重。以下命令在板端构建并执行相同的短测试，编译期间请保持此窗口开启。首次在线构建会从上游克隆 b6500。

```bash
cd ~/QwenEdge
mkdir -p runs
log="runs/lesson02-$(date +%Y%m%d-%H%M%S).log"
set -o pipefail
JOBS=2 bash 02_build/build.sh cuda 2>&1 | tee "$log" &&
  vendor/build-cuda/bin/llama-bench \
    -m models/qwen2.5-0.5b-instruct-q4_k_m.gguf \
    -ngl 99 -p 32 -n 8 -r 1 -t 4 -v 2>&1 | tee -a "$log"
export EDGE_BACKEND=cuda
```

默认已选择 cuda，只有曾经显式设过 CPU 模式才需要切回。若设置过 `EDGE_BIN`，它会优先指定可执行程序位置，可用 `unset EDGE_BIN` 恢复默认。远程脚本中的 `LESSON02_OK` 和 `SSH_EXIT` 标记只出现在对应的远程测试输出中。完成后可继续[第 03 课](03-Qwen权重选择与管理.md)。
