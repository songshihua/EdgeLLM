"""Paired regression checks. Never score an HTTP failure as abstention."""
import argparse
import collections
import csv
import hashlib
import json
import platform
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "09_fielddesk"))
import router


def score(rows):
    right = sum(r["gold"] == r["team"] for r in rows)
    unsafe = [r["id"] for r in rows if r["gold"] == "REVIEW" and r["team"] in ("NET","VISION","MECH")]
    counts = collections.Counter(r["team"] for r in rows)
    f1 = {}
    for t in router.TEAMS:
        tp = sum(r["gold"] == r["team"] == t for r in rows)
        n = sum(r["gold"] == t for r in rows)
        if n:
            f1[t] = round(2*tp/(n+counts[t]), 4)
    return dict(n=len(rows), right=right, accuracy=round(right/len(rows), 4),
                invalid=counts["INVALID"], wrong_dispatch=unsafe, f1=f1,
                macro_f1=round(sum(f1.values())/len(f1), 4))


def run(a):
    name = router.model()
    with a.cases.open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    assert rows and len(set(r["id"] for r in rows)) == len(rows)
    assert all(r["gold"] in router.TEAMS and r["note"] for r in rows)
    print(name, len(rows), flush=True)
    router.predict("示例预热", name, not a.free)
    for r in rows:
        r.update(router.predict(r["note"], name, not a.free))
        if r["model"] != name:
            raise RuntimeError("模型标识变化，请重新评估")
    if router.model() != name:
        raise RuntimeError("服务被替换")
    result = dict(model=name, platform=platform.platform(), constrained=not a.free,
                  dataset=hashlib.sha256(a.cases.read_bytes()).hexdigest(),
                  contract=hashlib.sha256(Path(router.__file__).read_bytes()).hexdigest(),
                  summary=score(rows), slices={s:score([r for r in rows if r["slice"]==s])
                           for s in sorted(set(r["slice"] for r in rows))}, rows=rows)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("x", encoding="utf8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    print(result["summary"], a.out)


def compare(a):
    x,y = [json.loads(p.read_text(encoding="utf8")) for p in (a.base,a.new)]
    if any(x[k]!=y[k] for k in ("dataset","contract")):
        raise SystemExit("语料或代码不同，请先统一版本")
    if x["constrained"]!=y["constrained"]:
        print("注意：输出约束不同，只做提示协议实验")
    lost, gained = [], []
    for b,c in zip(x["rows"],y["rows"],strict=True):
        assert b["id"]==c["id"] and b["gold"]==c["gold"]
        if b["team"]!=c["team"]:
            print(b["id"], b["gold"], b["team"], "->", c["team"], b["note"])
            if b["team"]==b["gold"]:
                lost.append(b["id"])
            if c["team"]==b["gold"]:
                gained.append(b["id"])
    s=score(y["rows"])
    print("退化", lost, "修复", gained, "候选", s)
    if s["invalid"] or s["wrong_dispatch"] or s["macro_f1"]<a.floor or len(lost)>a.loss:
        raise SystemExit(2)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(required=True)
    q=sub.add_parser("run")
    q.add_argument("out", type=Path)
    q.add_argument("--cases", type=Path, default=HERE/"cases.tsv")
    q.add_argument("--free", action="store_true")
    q.set_defaults(func=run)
    q=sub.add_parser("compare")
    q.add_argument("base",type=Path)
    q.add_argument("new",type=Path)
    q.add_argument("--floor",type=float,default=.85)
    q.add_argument("--loss",type=int,default=1)
    q.set_defaults(func=compare)
    args=p.parse_args()
    args.func(args)
