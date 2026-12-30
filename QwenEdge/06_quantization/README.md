# 06 · 自己量化同一份模型

**问题**　减少模型搬运量能否同时改善解码速度和可用性？先做下载量更小的官方 Q4/Q8 比较，再做同源量化。不要从 Q4 反向生成 FP16。

```bash
python3 lab.py fetch q8
for m in q4 q8; do
  python3 lab.py bench "$m" --repeat 5
done
```

**从同一份 FP16 开始**　额外下载约 1.27 GB，并预留两份量化输出和临时空间。关闭正在运行的模型服务。

```bash
python3 lab.py fetch fp16
python3 lab.py quantize self8
python3 lab.py quantize self4
python3 lab.py verify fp16 self8 self4
du -h models/*.gguf
for m in fp16 self8 self4; do
  python3 lab.py bench "$m" --repeat 5 --prompt 256 --tokens 64
done
python3 lab.py report
```

`quantize` 调用 `llama-quantize`，使用 2 个 CPU 线程。脚本保留源文件、输出校验和与命令。它不会覆盖已有产物。官方文件和自己量化的同名位宽可能因工具版本、量化策略不同出现差异，分开记录。

**补上质量维度**　A 启动 `python3 lab.py serve self4`。B 执行 `python3 lab.py eval --tag self4`。停止 A，依次换 self8、fp16，在每次切换后重新评测。打开逐题 JSON，记录哪几题从对变错。

**结果表**　每行填入文件大小、相对 FP16 压缩比、PP、TG、正确题数以及 11 章的 RAM 峰值。压缩比等于源文件字节数除以目标字节数。若 Q4 更慢，先核对 CUDA 实际卸载、热状态和批量，不能凭文件大小推断吞吐。
