"""04 进阶：本机 HTTP、SSE 流式对话和客户端首段延迟。Python 3.8+。"""
import argparse
import json
import math
import os
import statistics
import sys
import time
import urllib.request
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from edge import core, server

QUESTION = "请用一句话解释什么是大语言模型。"
BASE = "http://127.0.0.1:" + str(int(os.getenv("EDGE_PORT", "8080")))
ROUTE = "/v1/chat/completions"
SYSTEM = "你是中文技术助手。用简洁的中文回答问题。"


def payload(name, question, history, stream, tokens):
    return {"model": name, "messages": [
        {"role": "system", "content": SYSTEM}, *history,
        {"role": "user", "content": question}],
        "stream": stream, "temperature": 0, "seed": 42,
        "cache_prompt": False, "max_tokens": tokens}


def parse_sse(response, start, emit=None, trace=None, clock=time.perf_counter):
    """b6500 每个 SSE 事件由一行 data: 和空行组成。"""
    first = None
    parts = []
    reason = None
    done = False
    for line in response:
        if not line.startswith(b"data:"):
            continue
        raw = line[5:].strip()
        if raw == b"[DONE]":
            done = True
            break
        if not raw:
            continue
        event = json.loads(raw)
        if "error" in event:
            raise RuntimeError(str(event["error"]))
        choices = event.get("choices", [])
        choice = choices[0] if choices else {}
        piece = (choice.get("delta") or {}).get("content") or ""
        reason = choice.get("finish_reason") or reason
        stamp = clock()
        if trace is not None:
            trace.append({"elapsed_ms": (stamp-start)*1000, "event": event})
        if not piece:
            continue
        if first is None and piece.strip():
            first = stamp
        parts.append(piece)
        if emit:
            emit(piece)
    end = clock()
    if not done or first is None:
        raise RuntimeError("流提前断开或没有非空正文，本轮不参与统计")
    return "".join(parts), {"ttft_ms": round(1000*(first-start), 3),
                            "total_ms": round(1000*(end-start), 3),
                            "parts": len(parts), "finish": reason}


def send(body, emit=None, trace=None):
    data = json.dumps(body, ensure_ascii=False).encode("utf8")
    req = urllib.request.Request(BASE + ROUTE, data=data, headers={"Content-Type":"application/json"})
    # 排除获取模型名和序列化的耗时。计入本机 HTTP 连接、排队、推理与客户端解析。
    start = time.perf_counter()
    with server.HTTP.open(req, timeout=120) as r:
        if body["stream"]:
            return parse_sse(r, start, emit, trace)
        obj = json.load(r)
        elapsed = 1000*(time.perf_counter()-start)
        return obj, round(elapsed, 3)


def render(text, bridge):
    if bridge:
        print("::TEXT::"+json.dumps(text, ensure_ascii=False), flush=True)
    else:
        print(text, end="", flush=True)


def stream_once(body, bridge=False, trace=None):
    print("Qwen 正在回答", flush=True)
    answer, stats = send(body, lambda s: render(s,bridge), trace)
    print(f"\n首段 {stats['ttft_ms']:.2f} ms，完整响应 {stats['total_ms']:.2f} ms，"
          f"非空内容块 {stats['parts']}，结束原因 {stats['finish']}", flush=True)
    return answer, stats


def bench(body, count):
    if count < 1:
        raise ValueError("重复次数应为正整数")
    out = core.new_run("ttft")
    core.save(out / "request.json", body)
    print("第 3 步 · 预热 1 次后串行测量，计时期间不向终端打印回答。", flush=True)
    send(body)
    rows = []
    for i in range(count):
        _, row = send(body)
        rows.append(row)
        print(f"{i+1:02d}/{count}  TTFT {row['ttft_ms']:8.2f} ms   总计 {row['total_ms']:8.2f} ms",flush=True)
    core.save(out / "samples.json", rows)
    summary = {"model":body["model"], "count":count, "url":BASE+ROUTE, "warmup":1}
    for key in ("ttft_ms","total_ms"):
        values = sorted(r[key] for r in rows)
        summary[key] = {"p50":round(statistics.median(values),3),
                        "p95":values[math.ceil(count*.95)-1]}
        print(f"{key}   P50 {summary[key]['p50']:.2f} ms   P95 {summary[key]['p95']:.2f} ms")
    if count < 20:
        print("少于 20 次，P95 仅供调试。")
    core.save(out / "ttft.json",summary)
    print("结果目录",out,flush=True)


def chat(name, a):
    hist = []
    print("自由对话 · 每轮显示 TTFT。/history 看最近三轮，/clear 清空，/exit 退出。")
    if a.bridge:
        print("::CHAT_READY::",flush=True)
    while True:
        if a.bridge:
            print("::READ_LINE::",flush=True)
        q = input("" if a.bridge else "你 > ").strip()
        if q == "/exit":
            return
        if q == "/clear":
            hist.clear()
            print("历史已清空。")
        elif q == "/history":
            if not hist:
                print("当前没有历史消息。")
            for msg in hist:
                print(msg["role"], ">", msg["content"])
        elif q:
            try:
                text, _ = stream_once(payload(name,q,hist,True,a.tokens),a.bridge)
                hist += [{"role":"user","content":q},{"role":"assistant","content":text}]
                hist = hist[-6:]
            except (OSError, ValueError, RuntimeError) as exc:
                print("本轮未保存。请检查服务，或 /clear 清空过长历史。", str(exc)[:120])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["plain","stream","bench","chat","demo"])
    p.add_argument("--question",default=QUESTION)
    p.add_argument("--tokens",type=int,default=96)
    p.add_argument("--repeat",type=int,default=20)
    p.add_argument("--bridge",action="store_true",help=argparse.SUPPRESS)
    a = p.parse_args()
    if not 1 <= a.tokens <= 2048:
        p.error("--tokens 应在 1 到 2048 之间")
    with server.request("/health") as r:
        print("GET /health", r.status, r.read().decode())
    name = server.info()
    print("GET /v1/models →",name)
    print("POST", BASE + ROUTE)
    body = payload(name,a.question,[],False,a.tokens)
    if a.action in ("plain","demo"):
        print("第 1 步 · 普通请求。请求体如下。")
        print(json.dumps(body,ensure_ascii=False,indent=2))
        obj, elapsed = send(body)
        print(json.dumps(obj,ensure_ascii=False,indent=2))
        print(f"收到完整 JSON 用时 {elapsed:.2f} ms，无法从这次响应直接测出 TTFT。")
    body["stream"] = True
    if a.action in ("stream","demo"):
        print("第 2 步 · 同一个问题，将 stream 设为 true。")
        trace = []
        _, stats = stream_once(body,a.bridge,trace)
        print("回看开头的 SSE 事件（最多三条）")
        for item in trace[:3]:
            print(f"+{item['elapsed_ms']:.2f} ms  data: "+json.dumps(item["event"],ensure_ascii=False))
        print("data: [DONE]")
        if a.action == "demo":
            folder = core.new_run("http04")
            core.save(folder/"plain.json",obj)
            core.save(folder/"stream.json",trace)
            core.save(folder/"timing.json",dict(plain_ms=elapsed,**stats))
            print("固定示例目录",folder)
    if a.action in ("bench","demo"):
        bench(body,a.repeat)
    if a.action in ("chat","demo"):
        chat(name,a)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        pass
    except urllib.error.HTTPError as exc:
        sys.exit(f"HTTP {exc.code} {exc.read(400).decode(errors='replace')}")
    except (ValueError, OSError, RuntimeError) as exc:
        sys.exit(f"检查板端服务和 EDGE_PORT：{exc}")
