# 12 · 从结果选择一套部署参数

```bash
python3 lab.py report
cat runs/report.md
ls -dt runs/*-load-*
# 选择 08 的 plain 与 reused 实验，各取最近一次
A=$(ls -dt runs/*-load-plain-* | head -1)
B=$(ls -dt runs/*-load-reused-* | head -1)
python3 12_report/compare.py "$A" "$B"
```

只有完成 08 中对应的两组实验才能直接使用上面的变量。比较工具会拒绝客户端数、请求数、输入块数或输出上限不相同的记录。变化率为 `(B/A − 1) × 100%`。首段和总延迟越低越好，吞吐通常越高越好。工具不替你判断硬件、温度或提示内容是否可比。

**交付一份部署记录**　将下表复制到自己创建的 `runs/decision.md`，不要手改会重新生成的 report.md。填入设备档案文件名、工作负载、软件版本与运行目录。

|候选|严格得分|首段 P95 ms|总延迟 P95 ms|生成 tok/s|峰值 RAM MB|J/token|结论|
|---|---|---|---|---|---|---|---|
|Q4 基线||||||||
|优化配置||||||||
|较大模型||||||||

先剔除答错关键题、运行不稳定或内存不足的候选。再根据应用选择最低等待时间或最低能耗。确认最终命令可从新终端复现，并保留一条可退回的基线。`runs/bench.csv` 可导入表格。功耗测量单独存在 power.json，按当次控制台给出的目录对应。

在 Windows 电脑回收记录可运行 `scp -r Jetson-Orin-Nano:QwenEdge/runs .\jetson-results`，注意多次下载时另起目录。
