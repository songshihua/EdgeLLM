"""Transfer the verified Q8 to Jetson with OpenSSH. Record nonsecret progress."""
from pathlib import Path
import os
import secrets
import shlex
import subprocess
import sys
import time

from connection import WORK as here, PROJECT, ssh_command
here.mkdir(exist_ok=True)
project = PROJECT
sys.path.insert(0, str(project))
os.environ["EDGE_MODELS"] = str(project / "models")
from edge.core import model, CAT

tag = secrets.token_hex(4)
remote = r"""
import json, os, platform, shutil, subprocess, sys, time
from pathlib import Path
os.chdir(Path.home() / "QwenEdge")
os.environ["EDGE_MODELS"] = str(Path.cwd() / "models")
sys.path.insert(0, str(Path.cwd()))
from edge.core import model, CAT, STORE, digest

print("第 1 步 · 核实板端设备和权重清单", platform.node(), platform.machine(), Path.cwd())
if platform.machine() != "aarch64":
    sys.exit("意外的设备架构，终止")
expected=CAT["q8"]
if (expected["sha256"] != "EXPECTED_HASH" or expected["file"] != "EXPECTED_FILE"
        or expected["size"] != EXPECTED_SIZE or expected["rev"] != "EXPECTED_REV"):
    sys.exit("两端模型清单不一致")
size = expected["size"]
dst = STORE / expected["file"]
print("模型", expected["repo"], "版本", expected["rev"])
print("存储目录", STORE, "磁盘剩余 %.2f GiB" % (shutil.disk_usage(STORE).free/2**30))
print("第 2 步 · 已有 Q4 核验", model("q4", True))
if not dst.exists():
    if shutil.disk_usage(STORE).free < size + (128 << 20):
        sys.exit("空间不足，保留已有权重")
    part = STORE / (dst.name + ".RUN_ID.part")
    print("第 3 步 · 接收 Q8 到临时文件", part)
    got, step = 0, 5
    with part.open("xb") as f:
        while got < size:
            data = sys.stdin.buffer.read(min(2**20, size-got))
            if not data:
                sys.exit("传输中断，正式文件未变更")
            f.write(data)
            got += len(data)
            if got*100 >= size*step:
                print("USB %3d%%   %.1f / %.1f MB" % (step, got/1e6, size/1e6))
                step += 5
    if part.stat().st_size != size or digest(part) != expected["sha256"]:
        sys.exit("同步文件校验失败，保留临时文件")
    with part.open("rb") as f:
        if f.read(4) != b"GGUF":
            sys.exit("GGUF 标识错误")
    os.link(part, dst)
    part.unlink()
else:
    print("第 3 步 · Q8 文件已存在，只核对，不覆盖。")
print("第 4 步 · python3 lab.py verify q4 q8")
subprocess.run(["python3","lab.py","verify","q4","q8"], check=True)
folder = Path("runs") / "weights-03-RUN_ID"
folder.mkdir(parents=True,exist_ok=False)
with (folder/"SHA256SUMS").open("x",encoding="utf8") as sums:
    for name in ["q4","q8"]:
        p = model(name)
        rel = p.relative_to(Path.cwd()).as_posix()
        print(name, p.stat().st_size, "bytes", "%.2f MiB" % (p.stat().st_size/2**20), rel)
        sums.write(CAT[name]["sha256"]+"  "+rel+"\n")
(folder/"models.json").write_text(json.dumps({n:CAT[n] for n in ("q4","q8")},indent=2)+"\n",encoding="utf8")
print("第 5 步 · 留存版本与校验记录", folder)
subprocess.run(["sha256sum","-c", str(folder/"SHA256SUMS")], check=True)
tool=Path("03_models/inventory.py")
contents=INVENTORY_TEXT
if not tool.exists():
    with tool.open("x",encoding="utf8") as f:
        f.write(contents)
if tool.read_text(encoding="utf8")==contents:
    subprocess.run(["python3",str(tool)], check=True)
print("剩余磁盘空间 %.2f GiB" % (shutil.disk_usage(STORE).free/2**30))
print("LESSON03_OK", time.strftime("%F %T"))
"""
info = CAT["q8"]
remote = (remote.replace("EXPECTED_HASH",info["sha256"]).replace("EXPECTED_FILE",info["file"])
          .replace("EXPECTED_SIZE",str(info["size"])).replace("EXPECTED_REV",info["rev"]).replace("RUN_ID",tag))
remote = remote.replace("INVENTORY_TEXT", repr((project/"03_models/inventory.py").read_text(encoding="utf8")))
compile(remote, "remote", "exec")
if __name__ == "__main__":
    print("03 · 将 Q8 传到 Jetson。请在 SSH 提示处输入 jetson 账户的登录密码。", flush=True)
    path = model("q8", True)
    cmd = ssh_command("python3 -u -c " + shlex.quote(remote))
    with path.open("rb") as source, (here / f"lesson03-board-{tag}.log").open("x", encoding="utf8") as log:
        p = subprocess.Popen(cmd, stdin=source, stdout=subprocess.PIPE)
        for raw in p.stdout:
            line=raw.decode(errors="replace").rstrip()
            print(line,flush=True)
            print(line,file=log,flush=True)
        rc = p.wait()
        print("SSH_EXIT",rc,file=log)
        print("SSH_EXIT",rc,flush=True)
    time.sleep(6)
    sys.exit(rc)
