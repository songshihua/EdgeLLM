"""Show lesson 04 via USB SSH. Log only the fixed demonstration."""
import json
import os
import secrets
import shlex
import subprocess
import time
from pathlib import Path

from connection import WORK as here, PROJECT, ssh_command
here.mkdir(exist_ok=True)
script=(PROJECT / "04_chat/session.py").read_text(encoding="utf8")
tag=secrets.token_hex(4)
bootstrap=r"""
import json,os,sys,platform
from pathlib import Path
os.chdir(Path.home()/"QwenEdge")
print("Jetson", platform.node(),platform.machine(),Path.cwd())
if platform.machine()!="aarch64":
    raise SystemExit("unexpected platform")
src=json.loads(sys.stdin.buffer.readline())
compile(src,"session.py","exec")
tool=Path("04_chat/session.py")
if tool.exists() and tool.read_text(encoding="utf8")!=src:
    tool=Path("04_chat/session-TAG.py")
if not tool.exists():
    with tool.open("x",encoding="utf8") as f:
        f.write(src)
print("练习程序",tool)
os.environ["PYTHONUTF8"]="1"
os.environ["EDGE_BACKEND"]="cuda"
os.environ.pop("EDGE_BIN",None)
os.execv(sys.executable,[sys.executable,"-u",str(tool),"q4","--bridge"])
""".replace("TAG",tag)
print("04 · Jetson 多轮对话 | 请在 SSH 提示处输入开发板密码。",flush=True)
print("自由对话时输入 /exit 可退出并释放模型。",flush=True)
cmd = ssh_command("python3 -u -c " + shlex.quote(bootstrap))
with (here/f"lesson04-{tag}.log").open("x",encoding="utf8") as log:
    p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    p.stdin.write((json.dumps(script,ensure_ascii=False)+"\n").encode("utf8"))
    p.stdin.flush()
    active=False
    for raw in p.stdout:
        msg=raw.decode(errors="replace").rstrip()
        if not active:
            print(msg,file=log,flush=True)
        if msg=="::CHAT_READY::":
            active=True
        elif msg=="::READ_LINE::":
            try:
                text=input("你 > ")
            except (EOFError,KeyboardInterrupt):
                text="/exit"
            p.stdin.write((text+"\n").encode("utf8"))
            p.stdin.flush()
        else:
            print(msg,flush=True)
    rc=p.wait()
    print("SSH_EXIT",rc,file=log)
    if rc:
        print("连接已结束，状态码",rc,flush=True)
        time.sleep(8)

raise SystemExit(rc)
