import json
import logging
import os
import threading
import urllib.request

import router


def deliver(ticket):
    # Only explicitly approved fields cross this boundary.
    payload={k:ticket[k] for k in ("event","asset","code","team","comment")}
    port=int(os.getenv("ERP_PORT","9182"))
    req=urllib.request.Request(f"http://127.0.0.1:{port}/orders",json.dumps(payload).encode(),
                               {"Content-Type":"application/json","Idempotency-Key":payload["event"],
                                "Authorization":"Bearer "+os.environ["ERP_KEY"]})
    with router.HTTP.open(req,timeout=5) as resp:
        ack=json.load(resp)
    if ack.get("event")!=payload["event"] or not isinstance(ack.get("receipt"),str) or not ack["receipt"]:
        raise ValueError("bad receipt")
    return ack["receipt"]


def step(store,kind,mode):
    job=store.claim(kind)
    if not job:
        return False
    try:
        ticket=job["ticket"]
        result=router.analyze(ticket,mode) if kind=="infer" else deliver(ticket)
    except Exception as e:
        label=type(e).__name__+" "+str(getattr(e,"code",""))
        store.finish(job,error=label)
    else:
        store.finish(job,result)
    return True


def start(store,mode,stop):
    def loop(kind):
        while not stop.is_set():
            try:
                if not step(store,kind,mode):
                    stop.wait(.4)
            except Exception:
                logging.exception("worker %s",kind)
                stop.wait(2)
    threads=[threading.Thread(target=loop,args=(k,),daemon=True) for k in ("infer","send")]
    for th in threads:
        th.start()
    return threads
