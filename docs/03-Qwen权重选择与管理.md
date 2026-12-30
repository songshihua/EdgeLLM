# 第 03 课 · 管理 Jetson 的两份真实 Qwen 权重

**目标**　能够证明用的是哪份权重、它来自哪个版本、文件有没有损坏、下一次实验如何复现。今天只改变权重的量化方案，保留 Qwen2.5-0.5B-Instruct 和现有推理引擎。

[项目手册](../QwenEdge/03_models/README.md) · [模型清单](../QwenEdge/03_models/models.json) · [盘点工具](../QwenEdge/03_models/inventory.py)

## 1. 在 Linux 终端先认文件名

```bash
cd ~/QwenEdge
python3 lab.py list
ls -lh models/
df -h models
```

观察 `qwen2.5-0.5b-instruct-q8_0.gguf`。Qwen2.5 是模型系列，0.5B 表示参数规模级别，Instruct 表示做过指令微调，Q8_0 是这份文件选用的权重量化方案，GGUF 是 llama.cpp 能读取的模型文件格式。GGUF 还携带词表、架构信息等元数据。模型名称里没有写上下文和 KV 缓存的实际运行配置，那些在启动引擎时选择。

`lab.py list` 列出清单，`ls` 看磁盘上有什么，`df` 看分区还有多少空间。三者解决三个问题。`models` 保存模型，`03_models` 保存管理模型的规则和工具。

## 2. 选择模型前先确定想验证什么

|要验证的问题|对照组|其他条件|
|---|---|---|
|权重量化影响速度和质量吗？|q4 与 q8|同一 0.5B Instruct，同一来源版本|
|参数规模有影响吗？|q4 与 big|同一代 Instruct，均为 Q4_K_M，但规模不同|
|能否自主量化？|fp16 与 self4、self8|用同一份原始文件生成两个量化版本|
|是否要改用 Qwen3？|q3 与 q8|属于跨代综合对比，规模和模板也有差异|

`q3` 在本项目代表 Qwen3-0.6B Q8_0，别把别名当作三比特量化。当前主线只需要 q4 和 q8。模型更大、位宽更高都不能直接证明它更适合你的任务。

## 3. 学会从清单追到官方来源

```bash
python3 - <<'PY'
import json
from pathlib import Path
data = json.loads(Path("03_models/models.json").read_text())
for key in ["q4", "q8"]:
    m = data[key]
    print(key, m["file"])
    print("URL", "https://huggingface.co/"+m["repo"]+"/resolve/"+m["rev"]+"/"+m["file"])
    print("字节", m["size"], "SHA-256", m["sha256"])
print("同一仓库和版本", all(data["q4"][k] == data["q8"][k] for k in ("repo", "rev")))
PY
```

两者的仓库与版本相同，文件名、大小和 SHA-256 各自不同。保存的是具体 revision，避免仓库默认分支更新导致实验内容随之改变。官方 [Q4 文件](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/blob/main/qwen2.5-0.5b-instruct-q4_k_m.gguf) 与 [Q8 文件](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/blob/main/qwen2.5-0.5b-instruct-q8_0.gguf) 都有对应记录。

## 4. 下载和中断处理

```bash
# 在板端直接下载时使用。若已有完整文件，只复核，不重复下载。
python3 lab.py fetch q8
```

本次采用电脑下载并通过 USB 网络发给板子。两端只需合计从互联网下载一次。看到 curl 进度条开头约 1 KB 的 100% 后继续看数百 MiB 的那一行，大文件才是模型本体。下载到 `.gguf.part`，长度和 SHA-256 均匹配后改成正式文件名。下载意外中断时，在原下载位置重跑相同的 fetch，脚本会尝试断点续传。不要并发启动两份下载，不要手工把未校验的 .part 改成 .gguf。

板端直接下载和本次 USB 传输的临时文件名不同。USB 窗口如意外中断，不要把带有随机编号的临时文件交给模型加载器。

## 5. 校验与留档

```bash
cd ~/QwenEdge
python3 03_models/inventory.py
python3 03_models/inventory.py --verify
python3 lab.py verify q4 q8
stat -c '%n  %s bytes' models/*.gguf
```

快速模式看文件头与长度，完整模式还会顺序读取文件计算摘要，不加载 GPU。按清单验证可以排查下载截断、误改名、传输损坏等问题。校验参照必须来自可信的官方文件清单。正式实验记录还应包含模型版本、构建版本、命令行参数和样本。

|别名|精确大小|十进制 MB|二进制 MiB|
|---|---:|---:|---:|
|q4|491400032|491.40|468.64|
|q8|675710816|675.71|644.41|

差额 184310784 字节。相对 Q4，Q8 文件约大 37.5%。Q4_K_M 有多种实际张量精度，不能简单用 8 除以 4 来预测文件大小。也不要把文件增量直接当成 GPU 峰值内存增量。

### 同一模型的两个文件内部有什么变化？

本次直接读取了电脑上两份 GGUF v3 的元数据和张量描述符，二者的 `general.name` 都为 `qwen2.5-0.5b-instruct`。下面统计的是张量个数，每个张量的形状和元素总数可以不同，不能直接用个数估算空间占比。

|文件|F32|Q4_K|Q5_0|Q6_K|Q8_0|总计|
|---|---:|---:|---:|---:|---:|---:|
|q4|121|12|133|12|13|291|
|q8|121|0|0|0|170|291|

两份权重的 SHA-256 都应与各自的官方值一致，不能要求两个摘要彼此相等。下次若重新量化，请用项目的 `self4` 或 `self8` 标识区分自己的产物，保留原版用于对照。

### 本轮板端复查

板端于 2026-12-29 21:14:58 完成。Q4 和 Q8 均通过项目校验及 sha256sum 二次核验，剩余约 11.31 GiB 磁盘空间。[USB 上传脚本](../scripts/lessons/lesson03_board.py)将传输日志保存在电脑，版本快照与校验清单保存在 Jetson。使用该脚本后可在板端读取最近一份快照。如果直接在板端下载，执行上面的 `python3 lab.py verify q4 q8` 即可。

```bash
cd ~/QwenEdge
snapshot=$(ls -td runs/weights-03-*/ | head -n 1)
cat "${snapshot}models.json"
sha256sum -c "${snapshot}SHA256SUMS"
```

校验清单使用相对项目根目录的文件路径，因此在 `~/QwenEdge` 下执行。两行都显示 OK 即表示与本次留档一致。校验成功说明文件完整，无法由此判断生成速度或回答质量。

## 6. 选择哪一份运行

下一章每次只启动一个模型，保留其他配置不变。输入以下命令之一，在当前终端按 Ctrl+C 停止后再切换。模型别名切换不会改写原文件。

```bash
python3 lab.py serve q4 --ctx 2048 --threads 4 --layers 99
# 停止上一个服务后，换成下列命令
python3 lab.py serve q8 --ctx 2048 --threads 4 --layers 99
```

先不要比较效果，等到[第 04 课](04-Jetson部署和多轮对话.md)用完全相同的提示测试。如果 Q8 的速度比 Q4 低，但严格格式任务正确率更高，你打算给延迟和正确率分别设什么门槛？
