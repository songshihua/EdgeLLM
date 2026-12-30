"""USB teaching console. The local log stops before interactive input."""
from pathlib import Path
import json
import os
import secrets
import shlex
import subprocess
import time

from connection import WORK as here, PROJECT, ssh_command
here.mkdir(exist_ok=True)
source=(PROJECT / "04_chat/api_lab.py").read_text(encoding="utf8")
tag=secrets.token_hex(4)
bootstrap=r"""
import sys,os,json,platform,subprocess,socket,signal,time
from pathlib import Path
os.chdir(Path.home()/"QwenEdge")
if platform.machine()!="aarch64":
    sys.exit("Expected aarch64")
print(platform.node(),platform.machine(),Path.cwd())
os.environ["PYTHONUTF8"]="1"
os.environ["EDGE_BACKEND"]="cuda"
os.environ["EDGE_PORT"]="8080"
os.environ.pop("EDGE_BIN",None)
from edge import server,core
src=json.loads(sys.stdin.buffer.readline())
compile(src,"api_lab.py","exec")
script=Path("04_chat/api_lab.py")
if script.exists() and script.read_text(encoding="utf8")!=src:
    script=Path("04_chat/api_lab-TAG.py")
if not script.exists():
    with script.open("x",encoding="utf8") as f:
        f.write(src)
print("练习文件",script)
with socket.socket() as s:
    occupied=s.connect_ex(("127.0.0.1",8080))==0
proc=None
try:
    if occupied:
        name=server.info()
        if not name.startswith("edge-q4-"):
            sys.exit("8080 上不是本项目的 Q4，未改动。")
        print("复用已有 Q4，退出本窗口后原服务仍会运行。")
    else:
        out=core.new_run("api-server")
        print("启动临时 Q4，退出本窗口会关闭这份临时服务。",out)
        with (out/"launch.log").open("w") as f:
            proc=subprocess.Popen([sys.executable,"-u","lab.py","serve","q4","--ctx","2048","--layers","99","--threads","4"],
                    stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
        for i in range(180):
            if proc.poll() is not None:
                sys.exit("服务启动失败")
            try:
                if server.info().startswith("edge-q4-"):
                    break
            except (RuntimeError,OSError,IndexError,KeyError):
                pass
            time.sleep(.5)
        else:
            sys.exit("服务尚未就绪")
    sys.exit(subprocess.call([sys.executable,"-u",str(script),"demo","--bridge"]))
finally:
    if proc is not None and proc.poll() is None:
        proc.send_signal(signal.SIGINT)
        try:
            proc.wait(timeout=12)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid,signal.SIGKILL)
            proc.wait()
""".replace("TAG",tag)
compile(bootstrap,"jetson","exec")
print("04 进阶 · HTTP / SSE / TTFT | 在 SSH 提示处输入开发板密码。",flush=True)
print("演示后会进入流式多轮对话，输入 /exit 退出。",flush=True)
cmd = ssh_command("python3 -u -c " + shlex.quote(bootstrap))
with (here/f"lesson04-http-{tag}.log").open("x",encoding="utf8") as log:
    p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    p.stdin.write((json.dumps(source,ensure_ascii=False)+"\n").encode("utf8"))
    p.stdin.flush()
    active=False
    for raw in p.stdout:
        msg=raw.decode(errors="replace").rstrip()
        if msg=="::CHAT_READY::":
            active=True
            print("::CHAT_READY::",file=log,flush=True)
        elif msg=="::READ_LINE::":
            try:
                q=input("你 > ")
            except (KeyboardInterrupt,EOFError):
                q="/exit"
            p.stdin.write((q+"\n").encode())
            p.stdin.flush()
        elif msg.startswith("::TEXT::"):
            chunk=json.loads(msg[8:])
            print(chunk,end="",flush=True)
            if not active:
                print(chunk,file=log,end="",flush=True)
        else:
            print(msg,flush=True)
            if not active:
                print(msg,file=log,flush=True)
    code=p.wait()
    print("SSH_EXIT",code,file=log)
    if code:
        print("SSH_EXIT",code,flush=True)
        time.sleep(10)

raise SystemExit(code)
