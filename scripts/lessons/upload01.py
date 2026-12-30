"""One SSH session for project transfer and lesson 01. Authentication stays in OpenSSH."""
import os
import secrets
import subprocess
import sys
import tarfile
from pathlib import Path

from connection import WORK as here, PROJECT, ssh_command
here.mkdir(exist_ok=True)
sys.path.insert(0, str(PROJECT))
from sync import pack
from edge.core import digest

uid = secrets.token_hex(5)
archive = here / ("lesson01-" + uid + ".tar")
log = here / ("lesson01-" + uid + ".txt")

command = r"""
set -eu
cd "$HOME"
echo "BOARD $(hostname) $(uname -m) $USER"
test "$(uname -m)" = aarch64 || { echo "Expected Jetson ARM64. Stopping."; exit 1; }
df -h .
test "$(df -Pk . | awk 'END{print $4}')" -gt 1150000 || { echo "Insufficient free disk space"; exit 2; }
stage=$(mktemp -d "$HOME/.qwen-transfer.XXXXXXXX")
echo "Staging at $stage"
trap 'rm -f -- "$stage/project.tar"; rmdir "$stage" 2>/dev/null || true' EXIT
echo "Transferring project. Please keep the hotspot and this window open."
cat > "$stage/project.tar"
echo "DIGEST  $stage/project.tar" | sha256sum -c -
mkdir "$stage/new"
tar --no-same-owner -xf "$stage/project.tar" -C "$stage/new"
cd "$stage/new"
python3 lab.py verify q4
dest="$HOME/QwenEdge"
if [ -e "$dest" ] || [ -L "$dest" ]; then dest="$HOME/QwenEdge-UNIQUE"; fi
mv -nT "$stage/new" "$dest"
test ! -e "$stage/new"
cd "$dest"
echo "UPLOADED $PWD"
python3 lab.py list
bash 01_environment/check.sh
python3 -m unittest discover -s tests
echo "LESSON01_OK $PWD"
"""

def main():
    with log.open("x", encoding="utf-8") as out:
        def show(msg):
            print(msg, flush=True)
            print(msg, file=out, flush=True)
        show("正在打包 QwenEdge 并核对模型，稍后请在此窗口的 SSH 提示处输入开发板密码。")
        try:
            if "--check-only" in sys.argv:
                data = (PROJECT / "01_environment/check.sh").read_text(encoding="utf8")
                archive.write_bytes(b"")
                cmd = ("echo BOARD; hostname; cd \"$HOME\"; " +
                       data[data.index("{\n"):].split(" | tee ")[0] +
                       "\necho 'END DEVICE CHECK'\n")
            else:
                pack(archive, True)
                with tarfile.open(archive) as tar:
                    show(f"Ready: {len(tar.getmembers())} files, {archive.stat().st_size / 1e6:.1f} MB")
                cmd = command.replace("DIGEST", digest(archive)).replace("UNIQUE", uid)
            with archive.open("rb") as source:
                proc = subprocess.Popen(ssh_command(cmd, usb="--usb" in sys.argv), stdin=source, stdout=subprocess.PIPE)
                for line in proc.stdout:
                    show(line.decode("utf-8", "replace").rstrip())
                rc = proc.wait()
                show(f"SSH_EXIT {rc}")
                return rc
        finally:
            archive.unlink(missing_ok=True)

if __name__ == "__main__":
    sys.exit(main())
