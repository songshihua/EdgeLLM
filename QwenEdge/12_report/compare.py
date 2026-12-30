"""比较两个同负载的客户端测量目录。"""
import argparse
import json
from pathlib import Path


def read(path):
    return json.loads((path/"summary.json").read_text(encoding="utf8"))


def compare(left, right):
    for key in ["machine", "prompt_sha256"]:
        if left.get(key) != right.get(key):
            raise ValueError("架构或输入不一致：" + key)
    for key in ["cmd", "blocks", "tokens", "clients", "repeat"]:
        if left["options"].get(key) != right["options"].get(key):
            raise ValueError("负载不一致：" + key)
    if left["options"]["cmd"] != "load":
        raise ValueError("请选择两份 load 结果")
    print("A", left["label"], "reuse", left["options"]["reuse"])
    print("B", right["label"], "reuse", right["options"]["reuse"])
    for key in ["ttft_p50", "ttft_p95", "e2e_p95", "decode_median", "throughput"]:
        a,b = left[key],right[key]
        delta = f"{(b/a-1)*100:+.1f}%" if a else "N/A"
        print(f"{key:16} {a:10.2f} -> {b:10.2f}   {delta}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("left", type=Path)
    p.add_argument("right", type=Path)
    a = p.parse_args()
    compare(read(a.left), read(a.right))
