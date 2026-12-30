# 05 · 把预填充和解码分开测

先在终端 A 停止已有服务。记录功耗模式和空闲温度。初次运行用短测试，正式测量增加重复次数。

```bash
bash 05_baseline/first_run.sh
python3 lab.py bench q4 --layers 0,12,99 --prompt 512 --tokens 128 --repeat 5
python3 lab.py report
cat runs/report.md
```

|指标|实际测量|最值得比较的变量|
|---|---|---|
|pp512|处理一段 512 token 提示的吞吐，单位 token/s|批大小、GPU 层数、注意力内核|
|tg128|独立的逐 token 生成吞吐，单位 token/s|权重带宽、历史长度、卸载比例|
|标准差|同一配置多次测量间的波动|负载、散热、频率稳定性|

`llama-bench` 使用合成 token 驱动真实权重。PP 和 TG 在此处为独立测试，不能把两行结果当成同一条对话。原始每轮数据在 `runs/*-bench-*/raw.json` 中，命令在同目录 `config.json`。参考 [上游 bench 说明](https://github.com/ggml-org/llama.cpp/blob/b6500/tools/llama-bench/README.md)。

**练习**　固定线程 4、批 512、微批 128，比较 0、12、99 三档。用 `TG99 / TG0` 算生成加速比。`--layers 0` 是同一程序下不卸载模型层的对照；严格纯 CPU 对照可另跑 02 的 CPU 构建。查看 raw.json 的后端和运行日志，不要只看请求值。

若平均值差距小于波动幅度，交换测试顺序再测。最终以第 08 章的请求级指标判断体验。
