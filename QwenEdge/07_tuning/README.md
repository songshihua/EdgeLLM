# 07 · 一次改变一个变量

每组实验前停止聊天服务，确认同一个功耗模式。先选一组运行，完成后检查报告。`REPEAT=5` 只影响这次脚本。

```bash
REPEAT=5 bash 07_tuning/sweep.sh q4 threads
bash 07_tuning/sweep.sh q4 batch
bash 07_tuning/sweep.sh q4 depth
bash 07_tuning/sweep.sh q4 kv
```

|组|变化范围|如何解释|
|---|---|---|
|threads|2、4、6|CPU 调度和同步有开销，用最小且稳定的线程数|
|batch|逻辑批 512，微批 64、128、256、512|微批控制一次实际处理的 token 数，主要观察 PP 和峰值内存|
|depth|预先填入 0、512、1024 个 token|历史越长，每次生成可能要读取更多 KV；看 TG 曲线|
|kv|普通 F16、开启 FA 的 F16、开启 FA 的 Q8|先比较前两者隔离 Flash Attention，再比较后两者隔离缓存量化|

**区别**　权重量化改变模型参数存储；KV 量化改变每层历史键值的存储。常规注意力的 KV 缓存量级约为 `2 × 层数 × KV 头数 × 每头维度 × 上下文 token 数 × 每元素字节数`，实际还涉及块元数据和对齐。`--ctx` 影响预留容量，`--depth` 改变基准的已用历史，两者不能互换。

```bash
python3 lab.py serve q4 --ctx 4096 --fa --kv q8_0
# 在 B 运行
python3 lab.py load --blocks 40 --tokens 64 --repeat 5 --tag longkv
```

核对启动日志中 KV 类型和缓冲区大小。若 FA 或量化 V 缓存不受当前后端支持，记录错误并退回默认 F16。不要将失败的实验标为零性能。挑两组候选，在 08 和 09 复测。
