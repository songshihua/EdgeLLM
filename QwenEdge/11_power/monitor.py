"""用 tegrastats 环绕一条实验命令，记录整板功耗、内存及热状态。"""
import csv
import json
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from edge.core import new_run, save


def parse(text):
    def get(pattern):
        m = re.search(pattern, text)
        return float(m.group(1)) if m else None
    return dict(ram_mb=get(r"\bRAM\s+(\d+)/"), gpu_pct=get(r"GR3D_FREQ\s+(\d+)%"),
                gpu_c=get(r"(?i)\bgpu@(-?[\d.]+)C"),
                cpu_c=get(r"(?i)\bcpu@(-?[\d.]+)C"),
                input_mw=get(r"\bVDD_IN\s+([\d.]+)(?:mW)?/"))


def summarize(rows, wall):
    result = {"elapsed_s": round(wall,3), "samples":len(rows)}
    for k in ["ram_mb", "gpu_pct", "gpu_c", "cpu_c", "input_mw"]:
        values = [r[k] for r in rows if r[k] is not None]
        if values:
            result[k] = {"mean": round(statistics.mean(values),2), "peak":max(values)}
    if len(rows) >= 3 and all(r["input_mw"] is not None for r in rows):
        result["approx_board_j"] = round(statistics.mean(r["input_mw"] for r in rows)*wall/1000, 3)
    return result


def main():
    if len(sys.argv) < 2 or not shutil.which("tegrastats"):
        sys.exit("请在 Jetson 执行 python3 11_power/monitor.py python3 lab.py load --repeat 20")
    out = new_run("power")
    print(out, flush=True)
    with (out/"tegrastats.log").open("w") as raw:
        ts = subprocess.Popen(["tegrastats","--interval","500"], stdout=raw, stderr=subprocess.STDOUT)
        start = time.monotonic()
        try:
            rc = subprocess.call(sys.argv[1:])
        finally:
            elapsed = time.monotonic()-start
            if ts.poll() is None:
                ts.terminate()
                try:
                    ts.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    ts.kill()
                    ts.wait()
    rows = [parse(t) for t in (out/"tegrastats.log").read_text(errors="replace").splitlines() if "RAM " in t]
    if rows:
        with (out/"samples.csv").open("w",newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
    else:
        print("没有有效采样，请检查 tegrastats.log 和权限，或延长测试")
    result = dict(command=sys.argv[1:], returncode=rc, **summarize(rows, elapsed))
    save(out/"power.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return rc or (0 if rows else 1)


if __name__ == "__main__":
    sys.exit(main())
