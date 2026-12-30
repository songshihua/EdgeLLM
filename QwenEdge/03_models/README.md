# 03 · 选择和校验 Qwen 权重

```bash
python3 lab.py list
python3 lab.py fetch q4
python3 lab.py verify q4
```

首次从 GitHub 克隆或通过 `--code-only` 同步后，需要在板端下载 `q4`。如果同步时已带上权重，`fetch` 只会校验已有文件。下表按十进制 MB 计。

|键|权重|大小|用途|
|---|---|---:|---|
|q4|Qwen2.5-0.5B-Instruct Q4_K_M|491.4 MB|先验证完整推理链路|
|q8|同模型 Q8_0|675.7 MB|研究权重量化|
|fp16|同模型 FP16|1266.4 MB|高精度基线、本地量化输入|
|big|Qwen2.5-1.5B-Instruct Q4_K_M|1117.3 MB|比较参数规模，作为投机解码目标|
|q3|Qwen3-0.6B Q8_0|639.4 MB|另一代架构和聊天模板，q3 是代号，不代表三比特|

```bash
# 按需选择，以下命令会消耗额外流量
python3 lab.py fetch q8
python3 lab.py verify q4 q8
du -h models/*.gguf
cat 03_models/models.json
```

GGUF 将权重、词表和元数据封装在同一文件中。Q4_K_M 为混合量化方案，文件大小不会严格等于参数数乘四位。`models.json` 固定了官方文件名、修订号、精确字节数和 SHA-256。下载用临时 `.part` 文件，网络中断可重跑。若服务器不支持续传，或校验失败，将对应临时文件改名再试。已下载文件只做核验。

**离线传送其他模型**　在项目所在电脑运行 `python lab.py fetch big`，再用 `scp models/qwen2.5-1.5b-instruct-q4_k_m.gguf Jetson-Orin-Nano:QwenEdge/models/`。回到板端执行 `python3 lab.py verify big`。已有同名文件先备份。若选了其他同步目录，请替换路径。

**来源**　[Qwen2.5 0.5B](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/tree/main) · [Qwen2.5 1.5B](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/tree/main) · [Qwen3 0.6B](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/tree/main)。只在有可信内部镜像时设置 `EDGE_HF`，不改变清单中的校验值。
