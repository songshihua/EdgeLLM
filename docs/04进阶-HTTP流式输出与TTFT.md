# 04 进阶 · 让 Qwen 边生成边显示，并量出第一段正文出现的时间

本次使用 Jetson 上已启动的 Qwen2.5-0.5B-Instruct Q4_K_M，单槽，2048 上下文，CUDA 推理。客户端和服务端都在板上。Windows 用 USB SSH 收取显示内容。[演示脚本](../scripts/lessons/lesson04_http.py) · [完整客户端代码](../QwenEdge/04_chat/api_lab.py)

## 先分清两个输入位置

- 窗口中显示 `你 >` 时，输入自然语言、`/history`、`/clear`、`/exit`。进阶窗口复用了旧窗口的推理服务。关闭进阶对话不会关闭原服务，原教学窗口执行 `/exit` 则会停止服务。
- 看到 `jetson@jetson.local:...$` 时才能输入本课的 Linux 命令。可在另一个 Windows PowerShell 用 `ssh -o HostName=192.168.55.1 Jetson-Orin-Nano` 经 USB 登录，或用 VS Code 远程终端。以下命令均在板端执行。
- 今后如果没有服务，在终端 A 运行 `cd ~/QwenEdge && python3 lab.py serve q4 --ctx 2048 --layers 99 --threads 4` 并保持开启。后续步骤在终端 B 执行。原版 `lab.py chat` 保留整段返回模式，新脚本提供流式模式。

## 1. 检查本地服务

```bash
cd ~/QwenEdge
BASE=http://127.0.0.1:8080
curl -fsS "$BASE/health"
echo
curl -fsS "$BASE/v1/models" | python3 -m json.tool
```

`GET /health` 返回 HTTP 200 和 `{"status":"ok"}`，表明服务已就绪。`GET /v1/models` 查看 `data[0].id`。本次模型别名为 `edge-q4-g99-c2048-s1-b512-u128-t4-f16-fa0-d0`。部署时已选择权重，请求里的模型标识不会帮你加载另一个 GGUF。`127.0.0.1` 始终指执行命令的那台设备，电脑和板子的回环地址彼此独立。

## 2. 先看完整返回的 HTTP 请求

以下两条 curl 使用 llama.cpp 的默认已加载模型，保持同样的问题与推理参数。第 1 步定义的 BASE 变量需要在同一个 Shell 中使用。

```bash
curl -sS "$BASE/v1/chat/completions" \
  -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"system","content":"你是中文技术助手。用简洁的中文回答问题。"},{"role":"user","content":"请用一句话解释什么是大语言模型。"}],"max_tokens":96,"temperature":0,"seed":42,"cache_prompt":false,"stream":false}' \
  | python3 -m json.tool
```

`-d` 让 curl 发送 POST，`-H` 告诉服务端请求体采用 JSON。`messages` 保存本轮输入和需要附带的历史。`max_tokens` 是新 token 上限，生成可能提前停止。`temperature=0` 在本实验中选择贪心解码，`cache_prompt=false` 关闭跨请求的提示词复用。

关注三个字段。`choices[0].message.content` 是完整答案，`finish_reason` 为 stop 表示正常停止、length 通常表示达到上限。`usage` 是 token 计数。这次普通请求有 34 个输入 token 和 23 个输出 token，共 57 个。输入也包含系统指令和聊天模板。

## 3. 让同一个请求以流式返回

```bash
curl -sS -N "$BASE/v1/chat/completions" \
  -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"system","content":"你是中文技术助手。用简洁的中文回答问题。"},{"role":"user","content":"请用一句话解释什么是大语言模型。"}],"max_tokens":96,"temperature":0,"seed":42,"cache_prompt":false,"stream":true}'
```

`stream=true` 让服务端通过 Server-Sent Events（SSE）逐段发回数据。`-N` 关闭 curl 输出缓冲。不要用 `python3 -m json.tool` 解析整条 SSE 流。每个 `data:` 事件需要单独处理。下表只提取真实演示中的关键字段。

|距发请求的时间|delta 数据|如何处理|
|---|---|---|
|40.22 ms|role=assistant，content=null|没有正文，继续等|
|40.36 ms|content=大|记录首段时间，马上显示|
|62.48 ms|content=语言|追加到已有答案|
|392.83 ms 左右|[DONE]|本次响应完成|

一个片段可能包含多个汉字，也可能为空。内容块的数量不能代替 token 总数。流式的直接好处是尽早可见；单次普通请求和流式请求受到预热和运行状态影响，不据此宣称推理吞吐提升。

## 4. 用 Python 提取增量并计时

下面是对照源码学习的简化实验。完整脚本会额外检查错误、终止标记和空响应。仅使用 Python 标准库。

```bash
python3 - <<'PY'
import json, time, urllib.request
body = {"messages":[{"role":"user","content":"用一句话介绍 Jetson。"}],
        "max_tokens":96,"temperature":0,"stream":True,"cache_prompt":False}
req = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions",
    data=json.dumps(body).encode(), headers={"Content-Type":"application/json"})
http = urllib.request.build_opener(urllib.request.ProxyHandler({}))
first = None
t0 = time.perf_counter()
with http.open(req, timeout=120) as r:
    for line in r:
        if not line.startswith(b"data:"):
            continue
        data = line[5:].strip()
        if data == b"[DONE]":
            break
        if not data:
            continue
        choices = json.loads(data).get("choices") or []
        if not choices:
            continue
        text = choices[0].get("delta",{}).get("content") or ""
        if first is None and text.strip():
            first = time.perf_counter()
        print(text, end="", flush=True)
    end = time.perf_counter()
if first is None:
    raise SystemExit("没有收到可见正文")
print(f"\n首段 {(first-t0)*1000:.2f} ms，完整响应 {(end-t0)*1000:.2f} ms")
PY
```

本课的 TTFT 操作定义为从发起 HTTP 请求到客户端解析出第一段非空白正文的时间。它包含本地连接、排队、输入处理、首段生成与传输解析。它不包含模型首次加载、键盘输入、USB 传给 Windows 以及终端绘制。发出 HTTP 响应头或第一个字节的时间可能更早。精确的模型内部首 token 完成时间还需要引擎侧埋点。

## 5. 用项目脚本做可重复实验

```bash
cd ~/QwenEdge
python3 04_chat/api_lab.py plain
python3 04_chat/api_lab.py stream
python3 04_chat/api_lab.py bench --repeat 20
python3 04_chat/api_lab.py chat
```

最后一条进入交互，输入 `/exit` 回到 Shell。想复现全部步骤可执行 `python3 04_chat/api_lab.py demo`。此客户端需要已运行的服务。

### 本次真实数据

先发一次预热请求，再串行测 20 次。每次重复使用相同问题，关闭提示前缀复用。计时期间不将回答逐段打印。P50 用中位数，P95 用升序第 19 个值。20 次足以练习，评估长期尾延迟建议增加样本并做多轮测量。

|指标|P50|P95|
|---|---:|---:|
|首段正文|38.78 ms|39.05 ms|
|完整流式响应|380.64 ms|381.24 ms|

```bash
cd ~/QwenEdge
cat runs/20261229-213016-ttft-205072/ttft.json
head -n 24 runs/20261229-213016-ttft-205072/samples.json
head -n 40 runs/20261229-213016-http04-692976/stream.json
```

普通请求完整 JSON 用时 470.30 ms；单次流式演示完整响应为 392.83 ms，首段为 40.36 ms。两次请求的运行顺序和测量方式不同，不能用这两个单样本估算加速比。最后 20 次的 P50 和 P95 是另一组观测。

### 动手实验：只改变输入前缀长度

```bash
q='请只回答设备编号。设备编号为 J7。'
prefix=$(python3 -c 'print("设备处于稳定运行状态。" * 60)')
python3 04_chat/api_lab.py bench --question "$q" --tokens 16 --repeat 20
python3 04_chat/api_lab.py bench --question "$prefix$q" --tokens 16 --repeat 20
```

测量时不要从其他窗口发请求。记下两次打印的结果目录及 P50/P95。预计长输入需要更多预填充工作，用实测判断等待时间如何变化。`--tokens 16` 只规定上限，输出长度仍然可能不同。`bench` 会保存测试问题，避免使用个人敏感信息。

[固定版本 llama.cpp HTTP 接口](https://github.com/ggml-org/llama.cpp/blob/b6500/tools/server/README.md) · [NVIDIA 推理指标](https://docs.nvidia.com/nim/benchmarking/llm/metrics)
