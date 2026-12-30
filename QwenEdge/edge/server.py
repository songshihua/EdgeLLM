"""启动单机服务，流式测量客户端延迟，不经系统代理。"""
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from .core import exe, model, meta, new_run, save

HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def request(path, payload=None):
    url = "http://127.0.0.1:" + str(int(os.environ.get("EDGE_PORT", "8080"))) + path
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        return HTTP.open(req, timeout=180)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read(500).decode(errors='replace')}") from e
    except urllib.error.URLError as e:
        raise RuntimeError("本地推理服务不可用，请先启动 serve 并检查 EDGE_PORT") from e


def info():
    with request("/v1/models") as resp:
        return json.load(resp)["data"][0]["id"]


def serve(a):
    if a.draft and a.model != "big":
        raise ValueError("投机实验仅支持 big 主模型搭配 q4 草稿模型")
    if a.kv != "f16" and not a.fa:
        raise ValueError("量化 V 缓存请同时传 --fa")
    if a.ctx < 512 * a.slots or a.ubatch > a.batch:
        raise ValueError("每槽至少 512 token，ubatch 不得大于 batch")
    alias = f"edge-{a.model}-g{a.layers}-c{a.ctx}-s{a.slots}-b{a.batch}-u{a.ubatch}-t{a.threads}-{a.kv}-fa{int(a.fa)}-d{a.draft}"
    cmd = [exe("server"), "-m", str(model(a.model, True)), "-a", alias,
           "--host", "127.0.0.1", "--port", os.getenv("EDGE_PORT", "8080"), "--no-webui",
           "-ngl", str(a.layers), "-t", str(a.threads), "-c", str(a.ctx), "-np", str(a.slots),
           "-b", str(a.batch), "-ub", str(a.ubatch), "-ctk", a.kv, "-ctv", a.kv, "--metrics"]
    if a.fa:
        cmd += ["-fa"]
    if a.draft:
        cmd += ["-md", str(model("q4", True)), "-ngld", str(a.layers), "--draft-max", str(a.draft)]
    out = new_run("server")
    save(out / "config.json", {**meta(a, cmd), "alias": alias})
    print("日志目录", out, flush=True)
    print("模型", alias, flush=True)
    with (out / "server.log").open("w", encoding="utf8") as log:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf8", errors="replace")
        try:
            for line in proc.stdout:
                print(line, end="", flush=True)
                log.write(line)
                log.flush()
            if proc.wait():
                raise RuntimeError("服务退出，请查看 server.log 末尾")
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def chat(prompt, limit=128, system="你是端侧技术助手。用简明中文回答。", history=None):
    name = info()
    if name.startswith("edge-q3-"):
        prompt += " /no_think"
    messages = [{"role": "system", "content": system}, *(history or []),
                {"role": "user", "content": prompt}]
    payload = dict(model=name, messages=messages, temperature=0, seed=42,
                   cache_prompt=False, max_tokens=limit, stream=False)
    with request("/v1/chat/completions", payload) as r:
        result = json.load(r)
    return result["choices"][0]["message"]["content"].strip()


def stream(prompt, limit, reuse=False):
    # 固定长度的 native completion，避免回答长度和提前停止扰乱延迟对比。
    args = dict(prompt=prompt, n_predict=limit, stream=True, cache_prompt=reuse,
                temperature=0, seed=42, ignore_eos=True)
    start = time.perf_counter()
    first = None
    last = {}
    with request("/completion", args) as resp:
        for line in resp:
            if not line.startswith(b"data:"):
                continue
            raw = line[5:].strip()
            if raw == b"[DONE]":
                break
            event = json.loads(raw)
            if "error" in event:
                raise RuntimeError(event["error"])
            if first is None and event.get("content"):
                first = time.perf_counter()
            if event.get("stop"):
                last = event
    end = time.perf_counter()
    times = last.get("timings", {})
    if first is None or not times or last.get("truncated") or times.get("predicted_n") != limit:
        raise RuntimeError(f"输出不完整或发生截断，请增大 --ctx 或减少输入/输出。timings={times}")
    return dict(ttft_ms=round(1000*(first-start), 3), total_ms=round(1000*(end-start), 3),
                tokens=times["predicted_n"], prompt_n=times["prompt_n"],
                cache_n=times.get("cache_n"), decode_tps=times["predicted_per_second"],
                prompt_ms=times["prompt_ms"], draft_n=times.get("draft_n", 0),
                accepted=times.get("draft_n_accepted", 0))
