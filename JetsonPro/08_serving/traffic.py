"""Open-loop client: fixed schedule, bounded in-flight requests, no implicit retries."""
import argparse
import json
import math
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"09_fielddesk"))
import router

clock=time.perf_counter


def request(i, blocks, due, a):
    body=dict(prompt=f"工位{i:06d}。"+"请核对上一班记录和故障发生时间。"*blocks+"简要描述故障。",
              n_predict=a.tokens,stream=True,ignore_eos=True,temperature=0,seed=42,cache_prompt=False)
    url="http://127.0.0.1:"+str(int(os.getenv("EDGE_PORT","8080")))+"/completion"
    req=urllib.request.Request(url,json.dumps(body).encode(),{"Content-Type":"application/json"})
    start=clock()
    row=dict(i=i,blocks=blocks,lag_ms=round(1000*(start-due),2))
    try:
        first=None
        last={}
        with router.HTTP.open(req,timeout=a.timeout) as r:
            for line in r:
                if not line.startswith(b"data:"):
                    continue
                data=line[5:].strip()
                if data==b"[DONE]":
                    break
                ev=json.loads(data)
                if "error" in ev:
                    raise ValueError("server_error")
                if first is None and (ev.get("content") or "").strip():
                    first=clock()
                if ev.get("stop"):
                    last=ev
        t=last.get("timings",{})
        if not first or last.get("truncated") or t.get("predicted_n")!=a.tokens:
            raise ValueError("incomplete")
        row.update(status="ok",ttft_ms=round(1000*(first-start),2),
                   ready_ms=round(1000*(first-due),2),total_ms=round(1000*(clock()-due),2),
                   pp=t.get("prompt_n"),decode_tps=t.get("predicted_per_second"))
    except Exception as exc:
        row.update(status=type(exc).__name__,error=str(exc)[:120])
    return row


def pct(values,q):
    return sorted(values)[math.ceil(q*len(values))-1] if values else None


def report(rows,a):
    ok=[r for r in rows if r["status"]=="ok"]
    good=sum(r["ready_ms"]<=a.first and r["total_ms"]<=a.total for r in ok)
    return dict(n=len(rows),ok=len(ok),dropped=sum(r["status"]=="dropped" for r in rows),
                good=good,attainment=round(good/len(rows),4),
                **{f"{k}_p{p}":pct([r[k] for r in ok],p/100)
                   for k in ("lag_ms","ttft_ms","ready_ms","total_ms") for p in (50,95,99)})


def drive(a):
    name=router.model()
    warm=request(-1,8,clock(),a)
    if warm["status"]!="ok":
        raise SystemExit(str(warm))
    pending=set()
    rows=[]
    with ThreadPoolExecutor(a.clients) as pool:
        start=clock()
        for i in range(a.count):
            due=start+i/a.rate
            blocks=64 if i%5==4 else 4
            time.sleep(max(0,due-clock()))
            done={f for f in pending if f.done()}
            rows.extend(f.result() for f in done)
            pending-=done
            if len(pending)>=a.clients:
                rows.append(dict(i=i,blocks=blocks,status="dropped"))
            else:
                pending.add(pool.submit(request,i,blocks,due,a))
        rows.extend(f.result() for f in pending)
    elapsed=clock()-start
    if router.model()!=name:
        raise RuntimeError("模型切换")
    summary=report(rows,a)
    summary["good_rps"]=round(summary["good"]/elapsed,3)
    out=dict(model=name,params=vars(a),wall_s=elapsed,summary=summary,
             by_length={n:report([r for r in rows if r["blocks"]==n],a)
                        for n in sorted({r["blocks"] for r in rows})},
             rows=sorted(rows,key=lambda r:r["i"]))
    path=Path(a.out)
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("x",encoding="utf8") as f:
        json.dump(out,f,ensure_ascii=False,indent=2)
    print(name,summary)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("out")
    p.add_argument("--count",type=int,default=30)
    p.add_argument("--clients",type=int,default=4)
    p.add_argument("--tokens",type=int,default=24)
    p.add_argument("--rate",type=float,default=1)
    p.add_argument("--first",type=int,default=800)
    p.add_argument("--total",type=int,default=3000)
    p.add_argument("--timeout",type=int,default=30)
    a=p.parse_args()
    if min(a.count,a.clients,a.tokens,a.rate,a.first,a.total,a.timeout)<=0:
        p.error("参数必须为正")
    drive(a)
