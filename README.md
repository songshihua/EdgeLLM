# EdgeLLM

在 **Jetson Orin Nano Super 8 GB** 上用 llama.cpp 和 Qwen 跑通本地对话，测量首字延迟、吞吐与功耗，再把检索和人工复核接入车间工单演示。

## 先试一次离线检索

安装 Git 和 Python 3.10+。下面的示例只用 Python 标准库，无需开发板和模型权重。Linux 可将 `python` 换成 `python3`。

```bash
git clone https://github.com/songshihua/EdgeLLM.git
cd EdgeLLM
python QwenEdge/lab.py rag "设备 J7 的服务端口是多少？" --search-only
```

首条结果应引用 `operations.md`，其中的示例端口为 `18080`。想看完整工单流程，可在仓库根目录运行 `python JetsonPro/09_fielddesk/start.py`，打开[本地值班台](http://127.0.0.1:9181)，输入终端显示的复核令牌。演示使用虚构数据，按 Ctrl+C 退出。

## 在 Jetson 上运行模型

在装有 CUDA Toolkit、CMake、Git、g++、curl 和 Python 的开发板上克隆仓库。进入 `EdgeLLM/QwenEdge`，先检查环境。首次运行需要下载约 491 MB 的 Q4 权重并编译 llama.cpp b6500。

```bash
bash 01_environment/check.sh
python3 lab.py fetch q4
python3 lab.py verify q4
bash 02_build/build.sh cuda
python3 lab.py serve q4
```

保持服务运行，在第二个终端进入同一目录，执行 `python3 lab.py chat "用一句话解释 KV 缓存。"`。从 Windows 传输代码或权重请看 [SSH 配置](scripts/README.md)和 [QwenEdge 部署手册](QwenEdge/README.md)。

## 学习路线

|目标|入口|
|---|---|
|安排六周实验|[学习计划](docs/Jetson端侧推理学习计划.md) · [可选视觉资源](assets/README.md)|
|了解板卡并编译引擎|[01 环境实测](docs/01-Jetson环境实测.md) · [02 编译 llama.cpp](docs/02-在Jetson上编译llama.cpp.md)|
|管理权重并发起请求|[03 权重选择](docs/03-Qwen权重选择与管理.md) · [04 多轮对话](docs/04-Jetson部署和多轮对话.md) · [流式输出与 TTFT](docs/04进阶-HTTP流式输出与TTFT.md)|
|实测量化、缓存、并发、RAG 和功耗|[QwenEdge 13 章实验](QwenEdge/README.md) · [Windows 流程样例](QwenEdge/examples/windows/README.md)|
|评估模型并搭建工单系统|[05–09 进阶教程](docs/05-09-Jetson进阶教程.md) · [JetsonPro](JetsonPro/README.md) · [对照数据](JetsonPro/examples/README.md)|

## 本地测试

在仓库根目录执行。两个测试套件均无需模型。

```bash
cd QwenEdge
python -m unittest discover -s tests -v
cd ../JetsonPro
python -m unittest discover -s 09_fielddesk -v
```

仓库保留[模型版本与校验清单](QwenEdge/03_models/models.json)。权重、引擎、原始日志、数据库和本机配置由各自环境管理。公开示例中的 Windows 测量值仅用于复盘，请在目标板上重新测量。
