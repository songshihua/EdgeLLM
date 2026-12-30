# 13 · 进阶实验，投机解码能否加速端侧 Qwen

**假设**　小模型先提议若干 token，大模型验证。如果一次验证能通过足够多的 token，才可能抵消草稿生成的时间。Jetson 上两个模型竞争共享资源，存在变慢的可能。

本实验额外下载约 1.12 GB。先检查内存，关闭其他服务，保留单槽。固定目标模型为 Qwen2.5-1.5B-Instruct Q4_K_M，草稿为 Qwen2.5-0.5B-Instruct Q4_K_M。

```bash
python3 lab.py fetch big
# A，先建立直接生成基线
python3 lab.py serve big --ctx 2048
# B
python3 lab.py load --tokens 96 --repeat 20 --tag direct
python3 lab.py eval --tag direct
```

在 A 停止服务，换以下命令。在 B 重新测量。每次只改变草稿长度，然后尝试 2、8。

```bash
# A
python3 lab.py serve big --ctx 2048 --draft 4
# B
python3 lab.py load --tokens 96 --repeat 20 --tag draft4
python3 lab.py eval --tag draft4
python3 lab.py report
```

检查 `samples.json` 的 draft_n 与 accepted，接受率为累计接受数除以累计提议数。若没有草稿计数，检查启动日志是否真启用了草稿，不能把空值当成 0%。若引擎拒绝词表兼容性、后端不支持或内存不足，保留错误并停止该组，不绕过检查。不要混用 Qwen3 草稿。

对比吞吐、首段、功耗及逐题结果。当前压测提示有重复前缀和固定生成长度，换成自己的真实业务请求后再判断能否上线。使用 12 章的 compare.py 计算同负载差异。
