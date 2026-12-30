# QwenEdge · 在 Jetson Orin Nano Super 上部署和优化语言模型

**一台 8 GB 开发板能否在本地读懂设备手册，给出可核对的答案，并在并发和功耗约束下保持交互速度？** 本项目通过 llama.cpp 的 CUDA 后端在 Jetson 上运行 Qwen。实验使用 Linux 命令行，无需桌面、摄像头、云端推理 API 或 Python 第三方包。也可以先在 Windows 上做离线测试，再通过 SSH 把代码传到开发板。

## 准备项目

仓库包含脚本、[模型清单](03_models/models.json)和少量示例数据。GGUF 权重需另行下载。建议先在仓库根目录运行以下命令，无需连接开发板或安装模型。

```powershell
cd QwenEdge
python -m unittest discover -s tests -v
python lab.py list
python lab.py rag '设备 J7 的服务端口是多少？' --search-only
python sync.py --check --code-only
```

检索结果的首条记录应来自 `operations.md`，包含端口 `18080`。最后一条命令仅检查传输包。

### 从电脑同步到 Jetson

电脑需安装 Python 3.8+ 和 OpenSSH 客户端。在 `~/.ssh/config` 中配置 `Jetson-Orin-Nano` 别名，也可以给 `sync.py` 加上 `--host jetson@jetson.local` 并按实际情况替换用户名和主机名。确认 SSH 能连接开发板后，继续在电脑的 `QwenEdge` 目录执行以下命令。

```powershell
python sync.py --code-only
ssh Jetson-Orin-Nano
```

脚本只在开发板上创建新目录。若已有 `~/QwenEdge`，可加 `--folder QwenEdge2` 并调整下文路径。SSH 密码只在本机提示时输入。

如果开发板无法下载权重，可在电脑运行 `python lab.py fetch q4`，再用 `python sync.py` 代替上面的同步命令。默认传输包附带约 491 MB 的 Q4 权重，解包时约需 1 GB 可用空间，另留引擎编译空间。同步结束后脚本会在板端核验 SHA-256。

如果已经在开发板上克隆 EdgeLLM，可跳过同步步骤。以下各章的 `~/QwenEdge` 对应仓库中的 `QwenEdge` 子目录，例如 `~/EdgeLLM/QwenEdge`。

## 首次运行 · 以下均在 Jetson 上执行

建议从两个 SSH 终端操作，两个窗口都先进入 `~/QwenEdge`。在 VS Code Remote-SSH 中打开该文件夹也可以。先完成 [01 环境检查](01_environment/README.md)，缺少 CUDA 编译器时不要直接继续。

```bash
cd ~/QwenEdge
bash 01_environment/check.sh
sudo apt update
sudo apt install -y build-essential git cmake curl ca-certificates python3
bash 02_build/build.sh cuda
python3 lab.py fetch q4
python3 lab.py verify q4
bash 05_baseline/first_run.sh
python3 lab.py serve q4
```

最后一条命令会一直占用终端 A。等出现监听提示，在终端 B 操作：

```bash
cd ~/QwenEdge
python3 lab.py status
python3 lab.py chat '用两句话解释推理时为什么需要 KV 缓存。'
python3 lab.py rag '设备 J7 的服务端口是多少？'
python3 08_serving/ab.py --repeat 2 --rounds 1 --tokens 16
python3 lab.py eval --tag first
python3 lab.py report
cat runs/report.md
```

验收第一轮时，核对 A 的日志中有 CUDA 设备和实际卸载层数，B 能收到模型生成的文字，`runs/` 下有按时间戳区分的样本。`status` 中的 g99 表示请求值，不能单独证明 GPU 已工作。结束时在 A 按 Ctrl+C。跑独立内核基准时先停服务，避免同一份权重重复占内存。下载其他模型前先看 `python3 lab.py list`。

## 学习路径

|章节|要回答的问题|可交付成果|
|---|---|---|
|[01 环境](01_environment/README.md)|这块板的 JetPack、内存、功耗模式如何？|设备档案|
|[02 编译](02_build/README.md)|如何为 Orin 的 SM 8.7 构建推理引擎？|可重建的 CUDA 二进制|
|[03 模型](03_models/README.md)|哪些 GGUF 文件属于同一个模型？|锁定版本、校验权重|
|[04 推理](04_chat/README.md)|一次请求如何从文字变成生成结果？|多轮终端对话、HTTP 请求|
|[05 基线](05_baseline/README.md)|慢在读提示还是逐个生成？|CPU / GPU 层数对比|
|[06 量化](06_quantization/README.md)|位宽降低节省多少空间，质量如何变化？|用 FP16 自制 Q8 和 Q4|
|[07 调参](07_tuning/README.md)|线程、微批、历史长度、KV 类型有什么影响？|单变量扫描结果|
|[08 服务](08_serving/README.md)|缓存复用与多用户如何影响尾延迟？|逐请求 JSON、吞吐与延迟|
|[09 质量](09_quality/README.md)|小模型会在哪些任务上退化？|逐题对照、错误类型|
|[10 应用](10_rag/README.md)|如何离线检索自己的设备资料？|可追溯的中文问答工具|
|[11 功耗](11_power/README.md)|速度提升是否值得功耗代价？|温度、整板功耗、能耗估算|
|[12 报告](12_report/README.md)|该把哪个配置部署到设备上？|可重算的 Markdown 与 CSV|
|[13 进阶](13_speculative/README.md)|小模型当草稿能否真的加速大模型？|直接生成和投机解码 A/B 实验|

建议第一天完成 01–05，第二阶段围绕同一份 0.5B 权重做 06–09，第三阶段交付 10–12，再决定是否做 13。各章命令都在项目根目录执行。所有编号文件夹均有操作手册。

## 项目约定

- `lab.py` 是统一入口，`edge/` 是 Python 实现。`python3 lab.py -h`、`python3 lab.py serve -h` 可查全部参数。Linux 上建议 Python 3.8 或更高。
- `EDGE_BACKEND=cuda` 为默认，`EDGE_BACKEND=cpu` 选择单独构建的 CPU 引擎。`EDGE_BIN` 可指定已有 b6500 的 bin 目录。`EDGE_PORT` 默认 8080。自定义变量需在相关终端分别设置。
- `EDGE_MODELS` 与 `EDGE_RUNS` 可设置为 SSD 上的绝对路径。不要混放不同机器的结果。原始提示和模型输出可能进入日志，仅使用可公开的练习数据。
- [Windows 实测样例](examples/windows/README.md)仅作流程参考。板端功耗、速度和最优配置由你实际测量。`python3 -m unittest discover -s tests -v` 可离线运行逻辑测试。
- 本项目锁定 [llama.cpp b6500](https://github.com/ggml-org/llama.cpp/releases/tag/b6500) 的命令接口以便复现。仅加载可信 GGUF，HTTP 只绑定本机回环。升级时先核对参数和服务返回格式，重新测量。各权重的授权及再分发条款见对应模型卡。
