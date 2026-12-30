# 11 · Jetson 资源与能耗采样

只在开发板上执行。A 启动模型，B 先检查 `tegrastats` 能输出数据，再包裹一次固定工作负载。手动运行监控时用 Ctrl+C 停止。

```bash
sudo nvpmodel -q
tegrastats --interval 500
# 停止上面的手动监控后继续
python3 11_power/monitor.py python3 lab.py load --tokens 64 --repeat 20 --tag power4
ls -dt runs/*-power-* | head
```

查看输出目录的 `tegrastats.log`、`samples.csv` 和 `power.json`。监控脚本只终止自己启动的进程。RAM 指整机已用，GR3D 为 GPU 活跃时间比例，不能用单一采样点认定持续满载。不同 JetPack 的可见传感器不同。没有 VDD_IN 时只报可读字段，切勿把单独 GPU 供电轨当成整板输入。

**估算**　有至少三个完整的 VDD_IN 样本时，脚本取各行斜线前的瞬时毫瓦读数，按平均功率乘墙钟秒数除以 1000 估算总焦耳。默认包含预热一次及客户端开销。若 20 次正式请求和 1 次预热都固定输出 64 token，则整轮约耗 `approx_board_j / (21 × 64)` J/token。这不是 GPU 单独能耗，短任务的采样偏差尤其明显。

同一模式下比较 F16 KV 与 Q8 KV。保持散热、后台应用、供电和输入不变，记录是否发生温度或频率漂移。权限不足或没有有效采样时，先单独排查工具，不要将整套模型脚本以 root 身份运行。[NVIDIA tegrastats 参考](https://docs.nvidia.com/jetson/archives/r36.4.3/DeveloperGuide/AT/JetsonLinuxDevelopmentTools/TegrastatsUtility.html)。
