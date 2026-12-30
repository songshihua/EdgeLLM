# Jetson Orin Nano Super 端侧推理学习计划

每周约 6 小时，共 6 周。建议用 1 小时读原理、3 小时动手、2 小时测量和复盘。每周保留一条可复现的命令、一份结果和一句自己的结论。

**结课任务**　让 Jetson 离线回答自己的实验笔记问题，能展示引用原文，并用实测数据说明选了哪个模型、为什么选它。另做一个小型视觉实验，学会把 ONNX 模型部署到 TensorRT。

## 第 1 周　让模型在板上说出第一句话

先理解这条路径。Python 客户端把问题发送到本机 HTTP 服务，llama.cpp 从 GGUF 文件加载权重，把提示词转换为 token，处理输入，再逐个生成 token。CUDA 让 GPU 承担部分或全部可卸载的计算。

以下命令在 **Jetson 的 Linux 终端** 执行。请先按 [QwenEdge 手册](../QwenEdge/README.md) 同步项目，并在板端执行 python3 lab.py fetch q4 下载权重。若目录不同，请调整 cd 路径。电脑上 work 下的 Windows 可执行文件不适用于 Jetson。

### 第一次上机

```bash
cd ~/QwenEdge
bash 01_environment/check.sh
python3 lab.py list
python3 lab.py verify q4
```

打开 runs/device-*.txt，记下板卡型号、L4T/JetPack、CUDA、空闲内存、磁盘空间和功耗模式。Jetson 的 CPU 和 GPU 共享物理内存，权重文件大小只代表一部分开销。确认 git、cmake、g++ 和 nvcc 可用。只有缺权重时才需执行 `python3 lab.py fetch q4`。若缺 nvcc，先检查 CUDA Toolkit 和路径，可用下方 CPU 路线先学服务调用。

**终端 A**　首次构建需要联网获取脚本指定的 llama.cpp 版本，后续启动可跳过构建。编译时若内存紧张，在 bash 前加 `JOBS=1`。

```bash
cd ~/QwenEdge
bash 02_build/build.sh cuda
export EDGE_BACKEND=cuda
python3 lab.py serve q4 --layers 99 --ctx 2048 --slots 1
```

检查启动日志是否识别 CUDA 设备，记录实际卸载到 GPU 的层数。99 表示尽量多卸载，实际层数以日志为准。CPU 备用路线为 `bash 02_build/build.sh cpu`，然后运行 `EDGE_BACKEND=cpu python3 lab.py serve q4 --layers 0`。保留终端 A，待服务就绪后再打开终端 B。

**终端 B**　服务默认监听板端 127.0.0.1 的 8080 端口。

```bash
cd ~/QwenEdge
python3 lab.py status
python3 lab.py chat "用一句话解释什么是模型推理。"
python3 lab.py load --tag first --repeat 5 --clients 1
python3 lab.py report
```

**验收**　能看到模型配置、收到回答、找到 runs/report.md，并能在终端 A 按 Ctrl+C 停止后重新启动。5 次请求用于检查流程。若回答有误，保留为后续质量测试样例。

## 第 2 周　GPU 加速了哪一步

先关闭推理服务，避免两个进程争用资源。在 ~/QwenEdge 执行以下命令，另开一个终端运行 `tegrastats --interval 1000`，观察 RAM、GR3D_FREQ、温度及可用的功耗读数。

```bash
export EDGE_BACKEND=cuda
python3 lab.py bench q4 --layers 0,12,99 --prompt 256 --tokens 64 --repeat 5
python3 lab.py report
```

| 观察项 | 要回答的问题 |
|---|---|
| PP，提示词处理速度 | 一次读入一段文字有多快？ |
| TG，逐 token 生成速度 | 开始回答后，文字输出有多快？ |
| 实际卸载层数、RAM 和温度 | 速度的变化伴随了哪些资源变化？ |

**验收**　从 runs/bench.csv 分别计算 PP 和 TG 的加速比，即 99 档速度除以 0 档速度。0 档代表这个 CUDA 构建中设置 GPU 卸载层数为零。若需严格的纯 CPU 对照，另用 cpu 构建并设置 EDGE_BACKEND=cpu。解释为什么两段的加速比可能不同。

## 第 3 周　量化和模型大小怎么选

联网执行 `python3 lab.py fetch q8 big`，再执行 `python3 lab.py verify q4 q8 big`。先比较 q4 与 q8，保持同一 0.5B 模型。再比较 q4 与 big，保持 Q4_K_M 量化格式，改为 1.5B 模型。内存不足时先完成第一组。

终端 A 按第一周方法依次启动 q4、q8、big，一次只开一个服务。每次更换后，在终端 B 执行下列命令，并把 tag 改为对应模型名。

```bash
python3 lab.py status
python3 lab.py eval --tag q4
python3 lab.py load --tag q4 --repeat 30 --clients 1 --tokens 64 --blocks 8
python3 lab.py report
```

**验收**　按下表记录结果。eval 对照 09_quality/cases.json 做严格文本匹配，逐条查看失败样例，分清答错和格式不符。该分数只适用于这组题。选出一个适合交互问答的配置，写明为了它接受了什么代价。

| 配置 | 权重 MB | 系统 RAM 观测峰值 | 首段 P50 / P95 毫秒 | 解码 token/s | 答对数 / 总数 | 失败样例 |
|---|---:|---:|---:|---:|---:|---|
| 0.5B Q4 | | | | | | |
| 0.5B Q8 | | | | | | |
| 1.5B Q4 | | | | | | |

## 第 4 周　上下文、缓存和并发

KV 缓存保存已处理 token 的中间结果。输入越长、同时处理的会话越多，内存和调度越值得关注。固定第 3 周选定的模型和 GPU 层数，每组都用 `load --repeat 30 --tokens 64`，按下表补充参数和不同的 `--tag`。改 serve 参数时重启服务。

| 组别 | serve 参数 | load 参数 | 比较目的 |
|---|---|---|---|
| A | --ctx 2048 --slots 1 | --clients 1 --blocks 2 | 短输入基线 |
| B | --ctx 2048 --slots 1 | --clients 1 --blocks 8 | 与 A 比较输入长度 |
| C | --ctx 4096 --slots 2 | --clients 1 --blocks 8 | 为双并发保留相同的每槽上下文容量 |
| D | --ctx 4096 --slots 2 | --clients 2 --blocks 8 | 与 C 比较客户端并发数 |

**验收**　解释首段延迟与总吞吐量能否同时改善。首段延迟从发出请求算到收到第一段非空文字，P50 代表中位体验，P95 反映较慢请求。30 次适合初步比较，关键结论建议用 100 次以上复测。load 自动预热一次。为每组保留功耗模式、温度和 runs 下的原始数据，出现明显降频时冷却后复测。

## 第 5 周　用 TensorRT 部署视觉模型

按[视觉资源说明](../assets/README.md)准备文件，将 assets 目录复制到板端家目录。先做分类，完成后再挑战检测。先执行 `dpkg-query -W 'libnvinfer*'` 和 `/usr/src/tensorrt/bin/trtexec --help`，按板端版本确认工具路径和参数。以下示例适用于支持这些选项的版本。

```bash
cd ~/assets
TRT=/usr/src/tensorrt/bin/trtexec
"$TRT" --onnx=models/mobilenetv2-12.onnx --saveEngine=mobilenet-default.engine
"$TRT" --onnx=models/mobilenetv2-12.onnx --fp16 --saveEngine=mobilenet-fp16.engine
```

1. 查模型输入形状、RGB 通道顺序、缩放和归一化要求。用 ONNX Runtime 在电脑上对 images/dog.jpg 得到参考 Top-5，保留预处理后的输入张量。
2. 在板端用 TensorRT Python 接口加载两个引擎，对同一输入做推理，用 labels/imagenet.txt 还原类别。检查标签索引和 Top-5 差异。trtexec 默认基准输入不能验证照片分类结果。
3. 单独比较引擎延迟和包含读图、预处理、推理、后处理的总延迟。允许 FP16 后仍需核实实际性能。引擎应在目标板上构建。
4. 选做：用 models/yolox_nano.onnx 和 images/street.jpg 学习缩放填充、检测框解码、非极大值抑制和坐标还原。

**验收**　交付一张分类结果图或 Top-5 表、一份延迟对照表，并指出最耗时的环节。单张图仅用于检查流程，不能据此判断整体精度。

## 第 6 周　离线实验笔记助手

回到 ~/QwenEdge，启动选定的模型。先验证现有示例，再把自己的非敏感实验记录保存为 10_rag/notes 下的 Markdown 文件，按主题分段。

```bash
python3 lab.py rag "示例设备 J7 的离线问答端口是多少？" --search-only
python3 lab.py rag "示例设备 J7 的离线问答端口是多少？"
```

示例笔记中的答案是 18080，与当前服务默认端口 8080 分开理解。先检查 BM25 检索的两段原文是否包含答案，再核对回答和引用。准备 8 个有据可查的问题和 2 个资料外问题，对比直接 chat 和 rag，分别记录检索命中、回答正确、引用正确和资料不足时能否拒答。

**结课验收**　不调用云端模型，重启服务后可以再次演示。提交启动命令、性能对比表、10 道题的结果和一条失败案例分析。能说清失败发生在检索、生成还是性能环节，并提出下一项可验证的改进。

## 学习资料

- [NVIDIA JetPack 文档](https://docs.nvidia.com/jetson/jetpack/)　按板端版本查组件兼容性。
- [Jetson Linux 开发指南](https://docs.nvidia.com/jetson/archives/)　选对应 L4T 版本，查 tegrastats 和功耗模式。
- [llama.cpp b6500](https://github.com/ggml-org/llama.cpp/tree/b6500)　对应当前构建脚本，重点看 llama-bench 和 llama-server。
- [TensorRT 文档](https://docs.nvidia.com/deeplearning/tensorrt/)　重点看 trtexec、Python API 和性能测量。
