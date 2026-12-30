import csv
import json
import math
import statistics
import subprocess
import time
import hashlib
import platform
from concurrent.futures import ThreadPoolExecutor
from .core import ROOT, RUNS, exe, meta, model, new_run, save, valid_tag
from .server import chat, info, stream


def bench(a):
    out = new_run("bench")
    cmd = [exe("bench"), "-m", str(model(a.model, True)), "-o", "json", "-r", str(a.repeat),
           "-p", str(a.prompt), "-n", str(a.tokens), "-t", str(a.threads), "-ngl", a.layers,
           "-b", str(a.batch), "-ub", str(a.ubatch), "-fa", str(int(a.fa)),
           "-ctk", a.kv, "-ctv", a.kv, "-d", str(a.depth)]
    if a.kv != "f16" and not a.fa:
        raise ValueError("量化 KV 需要 --fa")
    if a.ubatch > a.batch:
        raise ValueError("ubatch 超过 batch")
    save(out / "config.json", meta(a, cmd))
    print("保存到", out, flush=True)
    with (out / "stderr.log").open("w", encoding="utf8") as log:
        result = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=log, encoding="utf8")
    (out / "raw.json").write_text(result.stdout, encoding="utf8")
    if result.returncode:
        raise RuntimeError((out / "stderr.log").read_text(errors="replace")[-800:])
    rows = json.loads(result.stdout)
    if not rows:
        raise RuntimeError("llama-bench 没有返回样本")
    for r in rows:
        print(f"ngl={r['n_gpu_layers']:>2} pp={r['n_prompt']} tg={r['n_gen']} "
              f"{r['avg_ts']:.2f} ± {r['stddev_ts']:.2f} token/s")
    if any(r["n_gpu_layers"] > 0 and "CUDA" not in r["backends"].upper() for r in rows):
        print("警告：请求了 GPU 卸载但基准未报告 CUDA 后端。不要计为 CUDA 加速。")
    return out


def pct(data, p):
    return sorted(data)[max(0, math.ceil(len(data)*p)-1)]


def loadtest(a):
    label = info()
    out = new_run("load-" + valid_tag(a.tag))
    prefix = "设备 A 的采样值为 32，请比较连续观测值。" * a.blocks
    def one(index):
        return stream(prefix + f"\n第{index:04d}次请求，请分析这一组观察值。\n", a.tokens, a.reuse)
    one(0)
    with ThreadPoolExecutor(max_workers=a.clients) as pool:
        t = time.perf_counter()
        rows = list(pool.map(one, range(1, a.repeat+1)))
        wall = time.perf_counter() - t
    if info() != label:
        raise RuntimeError("服务配置在测量途中发生变化")
    ttft = [r["ttft_ms"] for r in rows]
    draft = sum(r["draft_n"] for r in rows)
    summary = dict(label=label, options=vars(a), ttft_p50=round(pct(ttft, .5), 2),
                   machine=platform.machine(), prompt_sha256=hashlib.sha256(prefix.encode()).hexdigest(),
                   ttft_p95=round(pct(ttft, .95), 2), e2e_p95=round(pct([r["total_ms"] for r in rows], .95), 2),
                   decode_median=round(statistics.median(r["decode_tps"] for r in rows), 2),
                   throughput=round(sum(r["tokens"] for r in rows)/wall, 2),
                   acceptance=round(sum(r["accepted"] for r in rows)/draft, 4) if draft else None)
    save(out / "samples.json", rows)
    save(out / "summary.json", summary)
    print(out, json.dumps(summary, ensure_ascii=False, indent=2))
    return out, summary


def evaluate(a):
    label = info()
    out = new_run("eval-" + valid_tag(a.tag))
    source = (ROOT / "09_quality/cases.json").read_bytes()
    cases = json.loads(source)
    results = []
    for task in cases:
        reply = chat(task["q"], 64, "严格按题目要求输出答案，不要解释，不要添加标点。")
        ok = reply.strip().casefold() in [s.casefold() for s in task["answers"]]
        results.append({**task, "output": reply, "pass": ok})
        print("✓" if ok else "×", task["q"], "->", repr(reply), flush=True)
        save(out / "cases.json", results)
    if info() != label:
        raise RuntimeError("服务配置发生变化")
    score = sum(int(r["pass"]) for r in results)
    save(out / "summary.json", dict(label=label, correct=score, total=len(results), options=vars(a),
                                   dataset_sha256=hashlib.sha256(source).hexdigest()))
    print(f"{score}/{len(results)}", out)


def report():
    lines = ["# 本机推理记录", "", "保留每次运行。只比较相同负载、设备、功耗模式和测试版本的记录。",
             "", "## 内核基准（token/s）", "",
             "|运行|权重|ngl|线程|批/微批|FA|K/V|历史深度|PP/TG|均值 ± 标准差|",
             "|---|---|---|---|---|---|---|---|---|---|"]
    catalog = []
    services = []
    for d in sorted(RUNS.glob("*")):
        if (d / "raw.json").exists():
            cfg = json.loads((d / "config.json").read_text(encoding="utf8"))
            a = cfg["options"]
            try:
                rows = json.loads((d / "raw.json").read_text(encoding="utf8"))
            except ValueError:
                print("跳过未完成的基准", d)
                continue
            for r in rows:
                test = f"pp{r['n_prompt']}" if r["n_prompt"] else f"tg{r['n_gen']}"
                lines.append(f"|{d.name}|{a['model']}|{r['n_gpu_layers']}|{a['threads']}|"
                             f"{a['batch']}/{a['ubatch']}|{a['fa']}|{a['kv']}|{a['depth']}|"
                             f"{test}|{r['avg_ts']:.2f} ± {r['stddev_ts']:.2f}|")
                catalog.append([d.name, a["model"], r["n_gpu_layers"], a["threads"], a["batch"],
                                a["ubatch"], a["fa"], a["kv"], a["depth"], test, r["avg_ts"], r["stddev_ts"]])
        if (d / "summary.json").exists():
            s = json.loads((d / "summary.json").read_text(encoding="utf8"))
            a = s["options"]
            if "correct" in s:
                services.append(f"|{d.name}|{s['label']}|答对 {s['correct']}/{s['total']}|—|—|—|—|—|")
            else:
                task = f"{a['clients']} 并发 / {a['repeat']} 次 / {a['blocks']} 段 / 输出 {a['tokens']} / 复用 {a['reuse']}"
                services.append(f"|{d.name}|{s['label']}|{task}|{s['ttft_p50']} / {s['ttft_p95']}|"
                                f"{s['e2e_p95']}|{s['decode_median']}|{s['throughput']}|{s['acceptance']}|")
    lines += ["", "## 接口实测", "", "|运行|服务配置|负载或结果|首段 P50 / P95 ms|总延迟 P95 ms|解码中位 tok/s|整体 tok/s|草稿接受率|",
              "|---|---|---|---|---|---|---|---|", *services, "",
              "首段按第一段非空文本计时。少于 20 次时 P95 仅供调试。None 表示无草稿统计。"]
    RUNS.mkdir(parents=True, exist_ok=True)
    (RUNS / "report.md").write_text("\n".join(lines)+"\n", encoding="utf8")
    with (RUNS / "bench.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow("run model ngl threads batch ubatch fa kv depth test avg_ts stddev_ts".split())
        w.writerows(catalog)
    print(RUNS / "report.md")
