# 05　模型量化 · 先读懂手上的 GGUF

**本周交付**　用三种证据解释选型：张量实际占用、同源压缩实验、量化后新增的业务错误。先用已有的 Q4 和 Q8，第二轮才需要下载 FP16。Linux 命令从 ~/JetsonPro 执行。

## 1　先预测，再拆文件

如果每个参数都从 8 bit 变成 4 bit，文件会接近减半。拿本机的两份文件验证。脚本逐项跳过词表等元数据，读取维度、类型和数据偏移，不把模型加载进 GPU。

~~~bash
cd ~/JetsonPro
python3 05_quant/inspect_gguf.py q4 q8
~~~

|本机真实文件|总字节|输出层|词嵌入|全文件平均 bit/存储元素|
|---|---:|---|---|---:|
|官方 Q4_K_M|491400032|Q8_0|Q5_0|6.238|
|官方 Q8_0|675710816|Q8_0|Q8_0|8.578|

节省量为 `1 − 491400032 ÷ 675710816 = 27.28%`。两份各有 291 个张量，头部与对齐区到首个张量为 5,947,744 字节。Q4 文件中有 133 个 Q5_0、13 个 Q8_0、12 个 Q4_K、12 个 Q6_K 和 121 个 F32 张量。只看个数会误判。单独一个 output.weight 就占 144,643,072 字节。脚本按相邻偏移作差，含填充。分母是文件内存储的 630,167,424 个元素，不能直接拿产品名中的 0.5B 做除数，也不要用这个数推断训练时是否共享参数。

**动手**　用输出中的 Q4 文件各类型占用求和，再加 header，应等于文件字节数。然后把占用最大的两类与权重加载后的 RAM 峰值对照。文件大小只描述静态存储。

## 2　量化误差如何进入答案

以教学用对称量化为例，块内上界取 7，缩放系数 s = max(|w|)/7，四舍五入并截断到 [-7,7]，再乘 s。对 [0.12, −0.38, 0.81, 3.50]，s 为 0.5，整数为 [0, −1, 2, 7]，恢复成 [0, −0.5, 1, 3.5]。大离群值挤压了小权重的分辨率。把 3.50 换成 0.84 再算一遍。实际 K 系列有分块尺度、不同类型与张量分配策略，以上只说明舍入误差。

一层线性变换的输出偏差约为 ΔW·x。即使两列权重的误差相同，若现场输入总是让某一列对应的激活较大，那一列就更值得保护。重要性矩阵用校准数据记录激活统计，帮助量化工具选择近似值。它不能替你验证下游分类是否正确。

## 3　做同源对照

在板上先检查磁盘。FP16 约 1.27 GB，另需自制两份、校准输出和编译临时空间。建议至少留出 5 GB 再做完整实验。以下为旧课程命令，若已完成量化，从 verify 开始，避免重复生成。

~~~bash
cd ~/QwenEdge
df -h .
python3 lab.py fetch fp16
python3 lab.py quantize self8
python3 lab.py quantize self4
python3 lab.py verify fp16 self8 self4
cd ~/JetsonPro
python3 05_quant/inspect_gguf.py fp16 self8 self4
python3 07_tuning/sweep.py runs/same-source --models fp16 self8 self4 --count 10 --policy
~~~

同一份 FP16、同一 tokenizer 和提示、相同线程和上下文。保存 QwenEdge/models 下的自制 JSON、每个候选的 build.json、质量和延迟原始记录。检查日志实际卸载层数。FP16 若放不下，记录失败原因；若改为少卸载，速度对照需单列。严禁从现有 Q4 再量化来冒充同源实验。

## 4　加入领域校准，检验是否改善

关闭服务。运行脚本会在**原有 CUDA 构建目录**额外编译 llama-imatrix。使用基础项目默认目录，EDGE_MODELS 如有设置须为绝对路径。

~~~bash
cd ~/JetsonPro
bash 05_quant/imatrix.sh
python3 05_quant/inspect_gguf.py runs/imatrix01/domain.gguf
grep -Ei 'chunk|importance|imatrix|warning' runs/imatrix01/{collect,quant}.log | tail -20
~~~

检查实际处理的 chunk 数、矩阵是否非空、量化工具是否读取了矩阵。b6500 的收集程序要求输入至少有两倍上下文的 token，本课 `-c 128` 至少需要 256 token。附带八段交接记录只用于走通工具。正式对比应将现场授权且去标识的**历史**记录分层采样，按语言、故障类型、长短、班次覆盖，并混入通用文本。先抽 32 个有效片段，再扩到 128 个，检查边际收益。按事件簇和时间隔离评测集，重复模板先去重。文件名或工单内不能带答案标签泄漏。

~~~bash
# 终端 A，保持运行。模型别名要能追溯到本次输出。
cd ~/JetsonPro
../QwenEdge/vendor/build-cuda/bin/llama-server -m runs/imatrix01/domain.gguf \
  -a domain01 -ngl 99 -t 4 -c 2048 -np 1 -b 512 -ub 128 \
  --host 127.0.0.1 --port 8080 --metrics --no-webui
~~~

~~~bash
# 终端 B
cd ~/JetsonPro
python3 06_quality/evaluate.py run runs/imatrix01/quality.json
python3 06_quality/policy.py runs/imatrix01/policy.json
python3 06_quality/evaluate.py compare runs/same-source/self4-*/quality.json runs/imatrix01/quality.json
~~~

比较对象为自制 self4。若两组结果完全相同，先查日志、输出摘要和张量类型，再扩大评测集。退出码 2 表示触发课堂阈值。只改善平均分却新增了多故障误派，暂缓发布。若 Q4、Q8、FP16 都答错同一批题，优先排查任务定义、提示词和模型容量。下一步读[06](../06_quality/README.md)。

**资料**　[固定版本量化工具](https://github.com/ggml-org/llama.cpp/tree/b6500/tools/quantize) · [重要性矩阵](https://github.com/ggml-org/llama.cpp/tree/b6500/tools/imatrix) · [GGUF 格式](https://github.com/ggml-org/ggml/blob/master/docs/gguf.md)。
