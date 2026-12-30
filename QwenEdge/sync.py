"""在电脑执行。通过已配置的 SSH 别名上传到新目录，不覆盖开发板工作。"""
import argparse
import re
import secrets
import subprocess
import tarfile
from edge.core import ROOT, model


def pack(dest, include):
    with tarfile.open(dest, "w") as tar:
        for p in sorted(ROOT.rglob("*")):
            key = p.relative_to(ROOT)
            if not (re.fullmatch(r"\d\d_[a-z]+|edge|tests", key.parts[0])
                    or key.parts[:2] == ("examples", "windows")
                    or str(key) in ("lab.py", "sync.py", "README.md", ".gitignore")):
                continue
            if (p.is_file() and not p.is_symlink() and "__pycache__" not in key.parts
                    and p.suffix in (".sh", ".py", ".json", ".md", "")):
                tar.add(p, arcname=key.as_posix(), recursive=False)
        if include:
            p = model("q4", True)
            tar.add(p, arcname="models/"+p.name, recursive=False)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--host", default="Jetson-Orin-Nano", help="SSH 别名或 user@host")
    ap.add_argument("--code-only", action="store_true", help="仅传代码、教程、示例数据")
    ap.add_argument("--folder", default="QwenEdge")
    ap.add_argument("--check", action="store_true", help="只在电脑检查传输包")
    opt = ap.parse_args()
    if not re.fullmatch("QwenEdge[-_a-zA-Z0-9]*", opt.folder):
        ap.error("目录名需以 QwenEdge 开头，仅用英文、数字、- 或 _")
    dest = opt.folder
    host = opt.host
    if not re.fullmatch(r"(?:[\w.][\w.-]*@)?[\w][\w.-]*", host, re.ASCII):
        ap.error("请使用 SSH 别名、主机名、IPv4 地址或 user@host")
    name = "qwenedge-" + secrets.token_hex(8) + ".tar"
    pkg = ROOT / name
    if pkg.exists():
        raise SystemExit("临时文件名冲突，请重试")
    try:
        pack(pkg, not opt.code_only)
        with tarfile.open(pkg) as tar:
            files = tar.getnames()
            if not {"lab.py", "03_models/models.json", "README.md", "edge/core.py"}.issubset(files):
                raise SystemExit("传输清单不完整")
        print(f"{len(files)} files, {pkg.stat().st_size/1e6:.1f} MB -> {host}:~/{dest}", flush=True)
        if opt.check:
            raise SystemExit(0)
        subprocess.run(["scp", name, host+":"+name], cwd=ROOT, check=True)
        cmd = (f"set -eu; cd ~; trap 'rm -f -- {name}' EXIT; mkdir {dest} || "
               "{ echo 'Destination exists or not writable. Use --folder QwenEdge2'; exit 1; }; "
               f"tar -xf {name} -C {dest}; cd {dest}; python3 lab.py list")
        if not opt.code_only:
            cmd += "; python3 lab.py verify q4"
        subprocess.run(["ssh", host, cmd], check=True)
        print(f"下一步：ssh {host}   然后 cd ~/{dest}")
    finally:
        pkg.unlink(missing_ok=True)
