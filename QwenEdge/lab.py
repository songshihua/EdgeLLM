#!/usr/bin/env python3
"""QwenEdge: Python 3.8+，仅使用标准库。"""
import argparse
import json
import subprocess
import sys

from edge import core, experiments, server


def pos(value):
    n = int(value)
    if n < 1:
        raise argparse.ArgumentTypeError("要求正整数")
    return n


def layers(value):
    if not all(s.isdigit() for s in value.split(",")):
        raise argparse.ArgumentTypeError("示例 0,12,99")
    return value


def parse():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="列出固定版本权重")
    for cmd in ("fetch", "verify"):
        s = sub.add_parser(cmd)
        s.add_argument("models", nargs="+", choices=list(core.CAT) if cmd == "fetch" else core.NAMES)
    s = sub.add_parser("quantize")
    s.add_argument("target", choices=list(core.LOCAL))
    for cmd in ("bench", "serve"):
        s = sub.add_parser(cmd)
        s.add_argument("model", choices=core.NAMES, nargs="?", default="q4")
        s.add_argument("--threads", type=pos, default=4)
        s.add_argument("--layers", type=layers if cmd == "bench" else int, default=str(core.LAYERS))
        s.add_argument("--batch", type=pos, default=512)
        s.add_argument("--ubatch", type=pos, default=128)
        s.add_argument("--fa", action="store_true")
        s.add_argument("--kv", choices=["f16", "q8_0", "q4_0"], default="f16")
        if cmd == "bench":
            s.add_argument("--prompt", type=pos, default=256)
            s.add_argument("--tokens", type=pos, default=64)
            s.add_argument("--repeat", type=pos, default=3)
            s.add_argument("--depth", type=int, default=0)
        else:
            s.add_argument("--ctx", type=pos, default=2048)
            s.add_argument("--slots", type=pos, default=1)
            s.add_argument("--draft", type=int, choices=[0, 2, 4, 8], default=0)
    s = sub.add_parser("chat")
    s.add_argument("question", nargs="?")
    s.add_argument("--tokens", type=pos, default=128)
    s = sub.add_parser("rag")
    s.add_argument("question")
    s.add_argument("--search-only", action="store_true")
    for cmd in ("load", "eval"):
        s = sub.add_parser(cmd)
        s.add_argument("--tag", default="trial")
        if cmd == "load":
            s.add_argument("--repeat", type=pos, default=5)
            s.add_argument("--clients", type=pos, default=1)
            s.add_argument("--tokens", type=pos, default=64)
            s.add_argument("--blocks", type=pos, default=8)
            s.add_argument("--reuse", action="store_true")
    sub.add_parser("report")
    sub.add_parser("status")
    return p.parse_args()


def main():
    a = parse()
    if a.cmd == "list":
        for k, v in core.CAT.items():
            print(f"{k:6} {v['size']/1e6:7.1f} MB {v['file']}")
    elif a.cmd in ("fetch", "verify"):
        for k in a.models:
            if a.cmd == "fetch":
                core.fetch(k)
            else:
                print("OK", core.model(k, True))
    elif a.cmd == "quantize":
        core.quantize(a.target)
    elif a.cmd == "bench":
        if a.depth < 0:
            raise ValueError("depth 不能小于 0")
        experiments.bench(a)
    elif a.cmd == "serve":
        server.serve(a)
    elif a.cmd == "chat":
        if a.question:
            print(server.chat(a.question, a.tokens))
            return
        messages = []
        print("输入 /clear 清空历史，/exit 退出。保留最近 3 轮。")
        while True:
            q = input("你 > ").strip()
            if q == "/exit":
                break
            if q == "/clear":
                messages.clear()
            elif q:
                ans = server.chat(q, a.tokens, history=messages)
                print("Qwen >", ans)
                messages += [dict(role="user", content=q), dict(role="assistant", content=ans)]
                messages = messages[-6:]
    elif a.cmd == "rag":
        from edge.retrieval import answer
        print(answer(a.question, a.search_only))
    elif a.cmd == "status":
        print(server.info())
    elif a.cmd == "eval":
        experiments.evaluate(a)
    elif a.cmd == "load":
        experiments.loadtest(a)
    elif a.cmd == "report":
        experiments.report()


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        sys.exit(130)
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as e:
        sys.exit(f"失败：{e}")
