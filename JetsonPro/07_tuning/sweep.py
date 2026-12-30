"""Start a private b6500 server for each configuration and capture evidence."""
import argparse
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT.parent/"QwenEdge"),str(ROOT/"09_fielddesk")]
import router
from edge import core


def trial(folder, key, threads, ub, slots, fa, kv, a):
    alias = f"{key}-t{threads}-u{ub}-s{slots}-fa{int(fa)}-{kv}"
    dst=folder/alias
    dst.mkdir()
    gguf=core.model(key, True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=str(sock.getsockname()[1])
    os.environ["EDGE_PORT"]=port
    cmd=[core.exe("server"), "-m",str(gguf),"-a",alias,"--host","127.0.0.1","--port",port,
         "-c",str(2048*slots),"-np",str(slots),"-b","512","-ub",str(ub),"-t",str(threads),
         "-ctk",kv,"-ctv",kv,"-ngl",str(core.LAYERS),"--metrics","--no-webui"]
    if fa:
        cmd.append("-fa")
    core.save(dst/"build.json",dict(command=cmd,sha256=core.digest(gguf),backend=core.BACKEND,
              version=subprocess.run([cmd[0],"--version"],capture_output=True).stderr.decode(errors="replace")))
    with (dst/"server.log").open("wb") as log:
        proc=subprocess.Popen(cmd,stdout=log,stderr=log)
        try:
            for _ in range(180):
                if proc.poll() is not None:
                    raise SystemExit(f"启动失败，检查 {dst}/server.log")
                try:
                    if router.api("/health",timeout=1)["status"]=="ok" and router.model()==alias:
                        break
                except OSError:
                    pass
                time.sleep(.5)
            else:
                raise SystemExit("服务启动超时")
            if not a.skip_eval:
                subprocess.run([sys.executable,ROOT/"06_quality/evaluate.py","run",dst/"quality.json"],check=True)
            if a.policy:
                subprocess.run([sys.executable,ROOT/"06_quality/policy.py",dst/"policy.json"],check=True)
            if a.count:
                subprocess.run([sys.executable,ROOT/"08_serving/traffic.py",dst/"latency.json",
                                "--count",str(a.count),"--rate",str(a.rate)], check=True)
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(8)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("--models",nargs="+",default=["q4"])
    p.add_argument("--grid",action="store_true")
    p.add_argument("--skip-eval",action="store_true")
    p.add_argument("--policy",action="store_true")
    p.add_argument("--count",type=int,default=0)
    p.add_argument("--rate",type=float,default=1)
    a=p.parse_args()
    if a.count<0 or (not a.count and a.skip_eval and not a.policy):
        p.error("至少选择一项实验")
    a.folder.mkdir(parents=True)
    configs=[(4,128,1,False,"f16")]
    if a.grid:
        configs.extend([(2,128,1,False,"f16"),(4,256,1,False,"f16"),
                        (4,128,2,False,"f16"),(4,128,1,True,"f16"),(4,128,1,True,"q8_0")])
    for key in a.models:
        for config in configs:
            trial(a.folder,key,*config,a)
