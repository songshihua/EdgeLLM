"""Show and record the standard QwenEdge fetch command's download progress."""
from pathlib import Path
import os
import subprocess
import sys
import time

from connection import WORK as here, PROJECT, ssh_command
here.mkdir(exist_ok=True)
project = PROJECT
os.environ["EDGE_HF"] = "https://huggingface.co"
os.environ["EDGE_MODELS"] = str(project / "models")
with (here / "lesson03-download.log").open("a",encoding="utf8") as log:
    def show(line):
        print(line, flush=True)
        print(line, file=log, flush=True)
    show("03 · 下载 Qwen2.5-0.5B-Instruct Q8_0 | 电脑端")
    show("python lab.py fetch q8")
    show("来源 Qwen/Qwen2.5-0.5B-Instruct-GGUF · 675710816 字节")
    show("写入 .gguf.part → 核对字节数与 SHA-256 → 转为 .gguf")
    p = subprocess.Popen([sys.executable, "-u", "-X", "utf8", "lab.py", "fetch", "q8"],
                         cwd=project, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace")
    stamp = 0
    for line in p.stdout:
        if line.strip() and (not line.lstrip()[0].isdigit() or time.monotonic()-stamp>=4 or line.startswith("100")):
            show(line.rstrip())
            stamp = time.monotonic()
    rc = p.wait()
    show(f"FETCH_EXIT {rc}")
    if rc == 0:
        show("电脑端已校验通过。下一步通过 USB 传送，等待 SSH 窗口。")
        time.sleep(6)
    sys.exit(rc)
