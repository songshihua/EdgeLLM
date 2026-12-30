"""List catalog weights and local quantizations. Read-only, no network or GPU."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from edge.core import CAT, LOCAL, STORE, model


def inventory(verify=False):
    print("模型目录", STORE)
    print("别名      清单 MiB   实际 MiB   状态 / 文件名")
    known = {k: v["file"] for k, v in CAT.items()}
    known.update(LOCAL)
    errors = 0
    for key, name in known.items():
        p = STORE / name
        if key in LOCAL and not p.exists() and not p.with_suffix(".json").exists():
            continue
        ref = CAT.get(key, {}).get("size")
        expected = f"{ref/2**20:.2f}" if ref else "-"
        observed = "-"
        partial = list(STORE.glob(name + "*.part"))
        if p.is_file():
            observed = f"{p.stat().st_size/2**20:.2f}"
            try:
                model(key, verify=verify)
                status = "SHA-256 通过" if verify else "文件头和长度通过"
            except (SystemExit, OSError, ValueError, KeyError) as error:
                status = f"待检查：{error}"
                errors += 1
        elif partial:
            status = "仅有临时文件"
        elif key in LOCAL:
            status = "有记录但缺少权重"
            errors += 1
        else:
            status = "未下载"
        print(f"{key:<7} {expected:>9} {observed:>10}   {status}  {name}")
    for p in sorted(STORE.glob("*")):
        if p.is_file() and p.name not in known.values():
            if p.name.endswith(".part") or p.name.endswith(".part.gguf"):
                print("临时文件，未计入正式模型", p.name, p.stat().st_size, "bytes")
            elif p.suffix == ".gguf":
                print("清单外的权重，未验证", p.name)
    return 1 if errors else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="校验已安装模型的 SHA-256")
    sys.exit(inventory(parser.parse_args().verify))
