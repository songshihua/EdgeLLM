# 04 · 启动本地推理服务并对话

**终端 A**　加载 Qwen，保持窗口开启。

```bash
python3 lab.py serve q4 --ctx 2048 --layers 99 --threads 4
```

`--layers 99` 请求尽量卸载全部层。核对启动输出，寻找 CUDA 设备名称、实际 offloaded 层数、KV buffer 和 compute buffer。只要日志显示 offloaded 为零，就先回到 02 排查。显存不够先降低上下文或把层数降至 12。端口冲突时两个终端都先执行 `export EDGE_PORT=18080`。

**终端 B**　直接在板端请求，无需开放服务到手机热点。

```bash
cd ~/QwenEdge
python3 lab.py status
python3 lab.py chat '请给出两个减少大模型首字等待时间的办法。'
python3 lab.py chat
```

交互模式下先问“我把设备编号设为 J7”，再问“它的编号是什么”。输入 `/clear` 清空历史，`/exit` 退出。客户端保留最近三轮，每次重新发给服务；长对话有可能超过上下文上限。模板由模型元数据和服务端处理。Qwen3 测试会追加 `/no_think` 提示，仍需检查实际响应。

**拆解原始 HTTP 请求**

```bash
curl -sS http://127.0.0.1:${EDGE_PORT:-8080}/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"只输出数字，2+3等于几？"}],"temperature":0,"max_tokens":32}' | python3 -m json.tool
```

对照 `choices` 和 `usage`，区分输入 token 数和输出 token 数。模型执行先把提示分词、做并行预填充，再循环产生新 token。输出上限限定新生成长度，不等于总上下文。修改 `--tokens 16` 与 `--tokens 128` 观察回答是否被截断。

**结束**　在 A 按 Ctrl+C 停止服务。接口详情见 [固定版本服务端文档](https://github.com/ggml-org/llama.cpp/blob/b6500/tools/server/README.md)。
