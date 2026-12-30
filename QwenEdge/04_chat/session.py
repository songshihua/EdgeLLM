"""Lesson 04. Temporary local inference server plus a three-turn terminal chat."""
import argparse
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from edge import core, server


def ask(history, user):
    reply = server.chat(user, 128, history=history)
    history.extend([{"role": "user", "content": user},
                    {"role": "assistant", "content": reply}])
    del history[:-6]
    return reply


def demo():
    print("第 3 步 · 用三轮中文对话和一次追问检验上下文")
    history = []
    for q in ["本次实验设备编号为 J7。请只回复收到。",
              "刚才的设备编号是什么？请只输出编号。",
              "现在把设备编号改为 K9。请只输出新的编号。"]:
        print(f"第 {len(history)//2+1} 轮，附带 {len(history)} 条历史消息。你 > {q}")
        print("Qwen >", ask(history, q))
    print("追问（没有在问题中提供编号） > 现在设备编号是什么？只回答编号。")
    print("Qwen >", ask(history, "现在设备编号是什么？只回答编号。"))
    if "J7" not in history[1]["content"].upper() or "K9" not in history[-1]["content"].upper():
        print("模型未完全通过编号测试，核对上面的实际输出。")
    else:
        print("对话检查通过：能复述 J7，并在修改后回答 K9。")
    history.clear()
    print("示例历史已清空。接下来是你的独立会话。")


def interact(bridge):
    history = []
    print("第 4 步 · 自由对话   /history 查看最近三轮   /clear 清空   /exit 退出")
    if bridge:
        print("::CHAT_READY::", flush=True)
    while True:
        if bridge:
            print("::READ_LINE::", flush=True)
        q = input("" if bridge else "你 > ").strip()
        if not q:
            continue
        if q == "/exit":
            break
        if q == "/clear":
            history.clear()
            print("已清空历史。")
        elif q == "/history":
            if not history:
                print("当前没有历史消息。")
            for m in history:
                print(m["role"], ">", m["content"])
        else:
            try:
                print("Qwen >", ask(history, q))
            except (RuntimeError, OSError) as e:
                print("本轮未完成，请尝试 /clear 或缩短问题。", str(e)[:220])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("model", nargs="?", default="q4", choices=["q4", "q8"])
    ap.add_argument("--bridge", action="store_true", help=argparse.SUPPRESS)
    opts = ap.parse_args()
    port = int(os.getenv("EDGE_PORT", "8080"))
    with socket.socket() as sock:
        if sock.connect_ex(("127.0.0.1",port)) == 0:
            with socket.socket() as other:
                other.bind(("127.0.0.1",0))
                port = other.getsockname()[1]
            print("默认端口正被占用，本次临时使用", port)
    os.environ["EDGE_PORT"] = str(port)
    print("第 1 步 · 启动本地推理服务，仅监听 127.0.0.1:" + str(port))
    args = ["lab.py","serve",opts.model,"--ctx","2048","--layers","99","--threads","4"]
    print("python3", *args, flush=True)
    log = core.new_run("lesson04")/"launch.log"
    print("启动日志", log)
    with log.open("w",encoding="utf8") as f:
        proc = subprocess.Popen([sys.executable,"-u",*args],cwd=ROOT,
                                stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,
                                start_new_session=True)
        try:
            limit = time.monotonic()+150
            while proc.poll() is None and time.monotonic() < limit:
                try:
                    name = server.info()
                    if name.startswith("edge-"+opts.model+"-"):
                        with server.request("/health") as r:
                            if r.status == 200:
                                break
                except (ValueError, OSError, RuntimeError, KeyError, IndexError):
                    pass
                time.sleep(0.5)
            else:
                print(log.read_text(encoding="utf8", errors="replace")[-1800:])
                raise SystemExit("服务启动失败，请检查启动日志")
            print("第 2 步 · /health 正常，当前模型", name)
            for line in log.read_text(encoding="utf8",errors="replace").splitlines():
                if any(k in line for k in ["offloaded ", "general.name ", "KV buffer size", "model buffer size", "server is listening"]):
                    print(line)
            demo()
            interact(opts.bridge)
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:
                    proc.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid,signal.SIGKILL)
                    proc.wait()
            print("本次会话服务已退出。")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        pass
