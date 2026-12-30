# 01 · 确认运行的是 Jetson

**目标**　先建立设备记录，避免把笔记本的性能当作开发板数据。以后每次更换系统或供电模式都重新记录。

```bash
cd ~/QwenEdge
hostname
uname -m
bash 01_environment/check.sh
ls -lt runs/device-*
sudo nvpmodel -q
```

应看到 `aarch64` 和实际板卡型号。记录 L4T 版本、可用内存、根分区空间、CUDA 编译器和当前供电模式。`nvidia-jetpack` 元包有时未安装，此时以 L4T 和实际工具为准。`tegrastats` 在这里仅短暂采样。

**为什么检查内存**　Orin 上 CPU 与 GPU 共享系统内存。进程常驻、权重、KV、计算缓冲区都会占空间。不能仅凭 8 GB 和模型文件大小决定能否运行。先从单进程、2048 上下文开始。可先预留约 8 GB 磁盘给基础实验，完整量化和多个模型建议另留 12 GB 以上，实际以编译和下载为准。

```bash
free -h
df -h .
command -v nvcc || ls /usr/local/cuda/bin/nvcc
cat /etc/nv_tegra_release
```

如果没有 `nvcc`，先查 [NVIDIA JetPack 安装说明](https://docs.nvidia.com/jetson/jetpack/install-setup/index.html)，补齐与板端 JetPack 对应的 CUDA Toolkit。不要安装桌面独显驱动。临时可走 02 的 CPU 路线验证代码。

**练习**　在空闲状态和模型加载后各运行一次 `free -h` 和 `tegrastats --interval 1000`，按 Ctrl+C 退出。记录 available 与 RAM 的变化，不把整个系统的 RAM 数当成单个进程显存。
