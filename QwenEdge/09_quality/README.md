# 09 · 速度优化要有质量门槛

用 [cases.json](cases.json) 的 12 条短题覆盖中文抽取、简单算术、判断、拒答、格式和中英文标签。每次评测前先核实正在运行的模型。

```bash
# A
python3 lab.py serve q4
# B
python3 lab.py status
python3 lab.py eval --tag q4
python3 lab.py report
ls -dt runs/*-eval-* | head
```

停止服务后换成 q8、self4、big 或 q3。首次测试其他模型需先 `python3 lab.py fetch big` 等。`--tag` 只是笔记，实际模型参数由服务返回的标识确定。Qwen3 代际不同，不能将它与 Qwen2.5 的差异全部归因于量化。

**评分**　固定 temperature 0、seed 42、最多输出 64 token。首尾空白与大小写不计，其他内容必须命中允许答案之一。`未知。` 与 `未知` 在严格匹配下不同。检查输出文件，将错误归入事实、计算、格式、超长或题目歧义。严格得分用来检查接口约束，不能代表通用能力。

**扩展实验**　复制一份原题备份。补充 20 个你实际需要的任务，例如从日志提取丢包率、将故障归类、明确拒绝无依据的问题。每题包含 `q` 和字符串数组 `answers`，不要把测试答案加入提示。所有组跑同一版题库，先定义哪些错答不可接受，再看速度。
