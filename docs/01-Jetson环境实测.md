# 01 · 在 Jetson 上读懂第一份环境记录

本课记录了 2026-12-29 19:50（板端时间）的一次实测。读数来自一块 Jetson Orin Nano Super，复现时请以自己设备的输出为准。

[章节操作手册](../QwenEdge/01_environment/README.md) · [学习计划](Jetson端侧推理学习计划.md)

这次传输使用 USB 网络，整包与 Qwen2.5-0.5B-Instruct Q4_K_M 权重的 SHA-256 校验通过，板端单元测试通过。尚未编译 llama.cpp 或加载模型。后面的功耗和内存读数代表上传后短暂采样，不代表推理负载。

## 1. 生成并查看环境记录

按 [QwenEdge 手册](../QwenEdge/README.md) 将项目放到板端的 `~/QwenEdge`。从 Windows 登录时，按 [SSH 配置说明](../scripts/README.md) 配置别名后执行 `ssh Jetson-Orin-Nano`，也可以直接使用自己的账户和地址，例如 `ssh jetson@jetson.local`。在板端执行以下命令，生成一份本机记录。

```bash
cd ~/QwenEdge
pwd
hostname
uname -m
bash 01_environment/check.sh
ls -lt runs/device-*.txt
cat "$(ls -t runs/device-*.txt | head -n 1)"
```

核对主机名、处理器架构 `aarch64` 和板卡型号 Orin Nano Super。本次的 Ubuntu 22.04.5 LTS 是系统发行版，L4T 36.4.3 是板端系统软件版本，CUDA 12.6.85 是 nvcc 编译器版本。三者记录不同的东西。没有通过元包查到确切 JetPack 版本。

## 2. 分清内存、硬盘和模型文件

仓库不含权重。如果只同步了代码，在板端联网执行 `python3 lab.py fetch q4` 后再检查模型。以下命令使用默认模型目录。

```bash
free -h
df -h .
du -h models/*.gguf
python3 lab.py verify q4
```

|观察对象|第一轮读数|下一次观察什么|
|---|---|---|
|Mem 行|total 7.4 GiB，free 2.0 GiB，available 4.7 GiB|服务启动后 available 下降多少|
|Swap|已用 0 B|压力升高后有没有开始交换|
|NVMe 根分区|105 G，检查时约剩 12 G|编译产物和下载下一份模型前的剩余空间|
|GGUF|491400032 字节|它只表示权重文件大小，不能代替加载后的实测内存|

看 `available` 估计还能给新程序使用多少内存，`free` 只显示当前闲置量。文件缓存有一部分可回收。运行 `man free` 可以在板端查看本机工具对各列的定义，按 q 退出。

## 3. 读 GPU 和电源采样

```bash
/usr/local/cuda/bin/nvcc --version
nvpmodel -q
timeout 10s tegrastats --interval 1000
```

功耗模式 MAXN_SUPER，模式编号 2。两条采样的 GR3D_FREQ 都是 6%，GPU 温度分别为 43.656°C 和 43.343°C。VDD_IN 斜线前的两次读数为 5391、5308 mW，即约 5.39、5.31 W。模式编号 2 不能读成 2 W。只观察，不更改功耗模式。

## 4. 自测与下一步

先自己说出三个数：可用内存、可用磁盘、GPU 活跃比例。再试着回答，为什么 491 MB 的模型文件不能据此断定服务只占 491 MB 内存？

将来在第 04 章加载模型后，另开一条 SSH 连接执行 `cd ~/QwenEdge && bash 01_environment/check.sh`，比较新旧两份记录。重点观察权重、KV 缓存和计算缓冲区带来的整体内存变化。不要将系统内存差额视为精确的 GPU 单进程占用。

已检测到 CMake 3.22.1、Git 2.34.1、g++ 11.4.0、curl 7.81.0、Python 3.10.12、nvcc 12.6.85。完成自测再进入 [第 02 课](02-在Jetson上编译llama.cpp.md)。编译前确认网络与磁盘，内存有限时可选单任务编译 `JOBS=1 bash 02_build/build.sh cuda`。本次未修改系统依赖和电源设置。
