"""在已启动的单槽服务上做配对前缀实验，保存独立结论与样本。"""
import argparse
import json
import platform
import re
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from edge import core, experiments, server
from lab import pos


def check_gpu(label):
    for folder in sorted(core.RUNS.glob("*-server-*"), reverse=True):
        if not (folder / "config.json").exists():
            continue
        cfg = json.loads((folder / "config.json").read_text(encoding="utf8"))
        if cfg.get("alias") == label:
            text = (folder / "server.log").read_text(encoding="utf8", errors="replace")
            offload = re.search(r"offloaded (\d+)/(\d+) layers to GPU", text)
            if offload and int(offload.group(1)) > 0 and "CUDA" in text:
                return f"{offload.group(0)}，日志 {folder.name}"
            break
    return "未证实 GPU 卸载，不能将本轮记作 CUDA 性能"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat", type=pos, default=20)
    parser.add_argument("--rounds", type=pos, default=2)
    parser.add_argument("--tokens", type=pos, default=64)
    parser.add_argument("--blocks", type=pos, default=12)
    a = parser.parse_args()
    name = server.info()
    if "-s1-" not in name:
        sys.exit("请使用本项目的 serve --slots 1 启动服务")
    evidence = check_gpu(name)
    print(evidence, flush=True)
    out = core.new_run("ab")
    lines = ["# 共享前缀 A/B 实验", "", f"{name} · {platform.machine()} · {evidence}", "",
             f"同一单槽服务，每组预热一次，{a.repeat} 次正式请求，{a.blocks} 段输入，每次生成 {a.tokens} token。",
             "", "|轮次|复用|首段 P50 ms|首段 P95 ms|整体 tok/s|缓存 token 中位数|数据|",
             "|---|---|---|---|---|---|---|"]
    trials = []
    for i in range(a.rounds):
        for reuse in ([False,True] if i%2 == 0 else [True,False]):
            cfg = argparse.Namespace(cmd="load", tag=f"pair{i+1}-"+("reuse" if reuse else "fresh"),
                                     tokens=a.tokens, blocks=a.blocks, repeat=a.repeat, clients=1, reuse=reuse)
            folder, stats = experiments.loadtest(cfg)
            if name != stats["label"]:
                sys.exit("模型配置发生变化，本次对比作废")
            samples = json.loads((folder/"samples.json").read_text(encoding="utf8"))
            cache = [s["cache_n"] for s in samples if s["cache_n"] is not None]
            hit = statistics.median(cache) if cache else "未知"
            trials.append(dict(folder=folder.name, **stats))
            core.save(out/"pairs.json", trials)
            lines.append(f"|{i+1}|{reuse}|{stats['ttft_p50']}|{stats['ttft_p95']}|"
                         f"{stats['throughput']}|{hit}|[样本](../{folder.name}/samples.json)|")
    plain, warm = [statistics.median(s["ttft_p50"] for s in trials if s["options"]["reuse"] == flag)
                   for flag in (False,True)]
    if plain:
        lines += ["", f"以每组首段 P50 的中位数比较，复用组相对无复用组改变 {(warm/plain-1)*100:+.1f}%。"
                  "负值代表等待变短。该结果仅覆盖本次共享前缀负载。"]
    if a.repeat < 20:
        lines += ["", "每组不足 20 次，只用于功能检查。"]
    (out/"ab.md").write_text("\n".join(lines)+"\n", encoding="utf8")
    experiments.report()
    print(out/"ab.md")


if __name__ == "__main__":
    main()
