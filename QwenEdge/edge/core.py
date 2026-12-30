import hashlib
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STORE = Path(os.getenv("EDGE_MODELS", ROOT / "models")).resolve()
RUNS = Path(os.getenv("EDGE_RUNS", ROOT / "runs")).resolve()
BACKEND = os.getenv("EDGE_BACKEND", "cuda")
BIN = Path(os.getenv("EDGE_BIN", ROOT / "vendor" / ("build-" + BACKEND) / "bin")).resolve()
CAT = json.loads((ROOT / "03_models/models.json").read_text(encoding="utf8"))
LOCAL = {"self4": "self-Q4_K_M.gguf", "self8": "self-Q8_0.gguf"}
NAMES = list(CAT) + list(LOCAL)
LAYERS = 0 if BACKEND == "cpu" else 99


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


def new_run(kind):
    RUNS.mkdir(parents=True, exist_ok=True)
    path = RUNS / (time.strftime("%Y%m%d-%H%M%S") + f"-{kind}-{time.time_ns() % 1000000:06d}")
    path.mkdir()
    return path


def exe(tool):
    p = BIN / ("llama-" + tool + (".exe" if os.name == "nt" else ""))
    if not p.is_file():
        raise SystemExit(f"缺少 {p}，先执行 02_build/build.sh 并检查 EDGE_BACKEND")
    return str(p)


def digest(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(4 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def model(key, verify=False):
    if key not in NAMES:
        raise SystemExit("未知模型 " + key)
    if key in LOCAL:
        p = STORE / LOCAL[key]
        if not p.is_file() or not p.with_suffix(".json").exists():
            raise SystemExit("请先执行 python3 lab.py quantize")
        info = json.loads(p.with_suffix(".json").read_text(encoding="utf8"))
    else:
        info = CAT[key]
        p = STORE / info["file"]
    if not p.is_file():
        raise SystemExit(f"缺少 {p.name}，请执行 python3 lab.py fetch {key}")
    with p.open("rb") as f:
        if p.stat().st_size != info["size"] or f.read(4) != b"GGUF":
            raise SystemExit(f"{p} 大小或文件头错误，请移到别处再下载")
    if verify and digest(p) != info["sha256"]:
        raise SystemExit(f"SHA-256 校验失败，停止使用 {p}")
    return p


def fetch(key):
    item = CAT[key]
    STORE.mkdir(parents=True, exist_ok=True)
    dst = STORE / item["file"]
    temp = dst.with_suffix(".gguf.part")
    if not dst.exists():
        start = temp.stat().st_size if temp.exists() else 0
        if shutil.disk_usage(STORE).free < item["size"] - start + (100 << 20):
            raise SystemExit("空间不足，建议清理或设置 EDGE_MODELS")
        base = os.getenv("EDGE_HF", "https://huggingface.co").rstrip("/")
        url = f"{base}/{item['repo']}/resolve/{item['rev']}/{item['file']}"
        if start < item["size"]:
            print(f"{key} | {item['size']/1e6:.1f} MB | 已有 {start/1e6:.1f} MB", flush=True)
            subprocess.run(["curl", "-fL", "--retry", "3", "--connect-timeout", "20",
                            "-C", "-", "-o", str(temp), url], check=True)
        if temp.stat().st_size != item["size"] or digest(temp) != item["sha256"]:
            raise SystemExit(f"校验失败，保留 {temp}，请核对来源及长度后再继续")
        temp.replace(dst)
        print("校验通过", model(key))
    else:
        print("校验通过", model(key, verify=True))


def quantize(target):
    src = model("fp16", True)
    STORE.mkdir(exist_ok=True)
    p = STORE / LOCAL[target]
    if p.exists() or p.with_suffix(".json").exists():
        raise SystemExit(f"不覆盖已有的 {p.name}，请先备份它和旁边的 JSON")
    tmp = p.with_suffix(".part.gguf")
    kind = "Q4_K_M" if target == "self4" else "Q8_0"
    cmd = [exe("quantize"), str(src), str(tmp), kind, "2"]
    subprocess.run(cmd, check=True)
    with tmp.open("rb") as f:
        if f.read(4) != b"GGUF":
            raise ValueError("量化输出无效")
    tmp.replace(p)
    save(p.with_suffix(".json"), dict(sha256=digest(p), size=p.stat().st_size,
         source=CAT["fp16"]["sha256"], command=cmd))
    print(f"{src.stat().st_size/1e6:.1f} MB -> {p.stat().st_size/1e6:.1f} MB")


def meta(args, cmd):
    rev = BIN.parent / "revision.txt"
    return dict(command=shlex.join(cmd), options=vars(args), backend=BACKEND,
                host=platform.platform(), revision=rev.read_text().strip() if rev.exists() else "external",
                started=time.strftime("%Y-%m-%dT%H:%M:%S%z"))


def valid_tag(tag):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", tag):
        raise ValueError("实验名只能含英文、数字、_、-，长度 1~48")
    return tag
