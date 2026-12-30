# 08 · 流式测量、前缀复用和并发

**目标**　回答用户要等多久才看到第一段内容，以及服务在多人使用时能输出多少 token。

**自动做两轮 A/B**　在 A 启动 `python3 lab.py serve q4 --slots 1`，在 B 执行 `python3 08_serving/ab.py`。它会交换测试先后顺序并在 `runs/*-ab-*/ab.md` 写入等待时间、吞吐、缓存命中量以及日志中的 GPU 卸载信息。若只验证流程可以传 `--repeat 2 --rounds 1 --tokens 16`。保持两个终端使用相同的 `EDGE_RUNS`，运行期间不要发送其他请求。以下是手动逐组测量的方法。

A 启动 `python3 lab.py serve q4 --ctx 2048 --slots 1`。B 执行：

```bash
python3 lab.py load --repeat 20 --tokens 64 --blocks 12 --tag plain
python3 lab.py load --repeat 20 --tokens 64 --blocks 12 --reuse --tag reused
python3 lab.py report
```

两组都先预热一次。第二组允许跨请求复用共同前缀，末尾请求序号不同。检查 `samples.json` 中的 `cache_n`、`prompt_n` 和首段延迟。缓存命中依赖分配到的槽与历史，复用结果只代表共同前缀较长的场景。原生 `/completion` 使用固定输出数量并忽略 EOS，便于比较，不用这些内容评质量。

- `ttft_ms` 从客户端发请求到收到首段非空文本，包含排队和传输。一个文本块可能包含多个 token。
- `total_ms` 到流式响应结束。P50、P95 用最近秩。正式对比建议重跑 3 轮，每轮至少 20 次，避免从少量样本估算尾部。
- `decode_tps` 采用服务端生成计时。`throughput` 是全部正式请求输出 token 总数除以并发批次墙钟时间，含排队与预填充。不可将各请求速度直接相加。

**多用户**　先用同一服务跑第一行，再在 A 停服并重启 `python3 lab.py serve q4 --ctx 4096 --slots 2`，然后跑第二行。这样每槽预算约 2048。

```bash
python3 lab.py load --clients 2 --repeat 20 --tag queue
python3 lab.py load --clients 2 --repeat 20 --tag two_slots
```

最后再固定两槽，把客户端数从 1 提到 2、4。选择一个你能接受的 P95 上限，找出仍满足它的最高吞吐。不要对手机热点开放推理端口。如需在电脑调用，另开 PowerShell 执行 `ssh -N -L 127.0.0.1:18080:127.0.0.1:8080 Jetson-Orin-Nano`，客户端只连电脑的 18080。正式测速仍在板端完成。
