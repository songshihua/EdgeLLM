import contextlib
import json
import os
import sqlite3
import uuid
import shutil
import threading
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import app
import erp
import router
import store
import worker


@contextlib.contextmanager
def serving(server):
    with server:
        th=threading.Thread(target=server.serve_forever,kwargs=dict(poll_interval=.03))
        th.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            th.join()


class Flow(unittest.TestCase):
    def setUp(self):
        self.base=Path(__file__).resolve().parent/"var"/("test-"+uuid.uuid4().hex)
        self.base.mkdir(parents=True)
        self.addCleanup(shutil.rmtree,self.base)
        self.s=store.Store(self.base/"local.db",limit=1)
        self.obj=dict(event="shift-1",asset="CAM-01",code="E11",note="相片模糊")
        env=patch.dict(os.environ,dict(DEVICE_KEY="d"*20,REVIEW_KEY="r"*20,ERP_KEY="e"*20))
        env.start()
        self.addCleanup(env.stop)

    def add(self):
        return self.s.ingest(self.obj,"device")

    def act(self,cmd,v):
        self.s.act(1,cmd,dict(version=v,team="VISION",comment="checked"),"reviewer")

    def test_parallel_ingest(self):
        with ThreadPoolExecutor(5) as pool:
            rows=list(pool.map(lambda _:self.add(),range(10)))
        self.assertEqual(1,sum(not x["duplicate"] for x in rows))
        self.assertEqual({"queued":1},self.s.board()["states"])

    def test_conflict_and_capacity(self):
        self.add()
        for delta,status in [({"code":"E10"},409),({"event":"new"},429),({"asset":"?"},400)]:
            with self.assertRaises(store.Problem) as problem:
                self.s.ingest({**self.obj,**delta},"device")
            self.assertEqual(status,problem.exception.status)

    def test_lease_recovery_after_restart(self):
        self.add()
        late=self.s.claim("infer",lease=-1)
        new=store.Store(self.s.path)
        now=new.claim("infer")
        self.assertFalse(self.s.finish(late,error="stale"))
        self.assertTrue(new.finish(now,router.analyze(self.obj,"demo")))
        self.assertEqual(self.s.inspect(1)["state"],"review")

    def test_dismiss_has_no_outbox(self):
        self.add()
        worker.step(self.s,"infer","demo")
        self.act("dismiss",2)
        self.assertEqual(self.s.inspect(1)["state"],"closed")
        self.assertIsNone(self.s.claim("send"))
        with self.assertRaises(store.Problem):
            self.act("approve",3)

    def test_offline_takeover(self):
        self.add()
        old=self.s.claim("infer")
        self.act("manual",1)
        self.assertFalse(self.s.finish(old,error="late"))
        self.assertEqual("REVIEW",self.s.inspect(1)["analysis"]["suggest"])

    def test_missing_source(self):
        answer=router.analyze(dict(self.obj,code="E99"),"live")
        self.assertEqual("no_source",answer["reason"])

    def test_family_and_conflict(self):
        self.assertEqual("MECH",router.analyze(dict(self.obj,asset="BELT-01"),"demo")["suggest"])
        with patch.object(router,"model",return_value="q4"),patch.object(router,"predict",return_value=dict(team="NET",model="q4")):
            self.assertEqual("REVIEW",router.analyze(self.obj,"live")["suggest"])

    def test_dead_retry(self):
        self.add()
        with patch.object(router,"model",side_effect=TimeoutError):
            for i in range(3):
                with self.s.db() as db:
                    db.execute("UPDATE jobs SET due=0")
                worker.step(self.s,"infer","live")
        self.assertEqual({"dead":1},self.s.board()["jobs"])
        self.act("retry",1)
        worker.step(self.s,"infer","demo")
        self.assertEqual(3,self.s.inspect(1)["version"])

    def test_approval_and_lost_ack(self):
        self.add()
        with self.assertRaises(store.Problem):
            self.act("approve",1)
        worker.step(self.s,"infer","demo")
        self.act("approve",2)
        with self.assertRaises(store.Problem):
            self.act("approve",2)
        with serving(erp.make_receiver(self.base/"erp.db",0)) as port:
            os.environ["ERP_PORT"]=str(port)
            # Remote commit, then simulate a lost response before local commit.
            receipt=worker.deliver(self.s.inspect(1))
            worker.step(self.s,"send","demo")
            self.assertEqual(receipt,self.s.inspect(1)["receipt"])
            with self.assertRaises(urllib.error.HTTPError) as conflict:
                worker.deliver(dict(self.s.inspect(1),team="NET"))
            self.assertEqual(conflict.exception.code,409)
        self.act("close",4)
        self.assertEqual("closed",self.s.inspect(1)["state"])
        self.assertEqual(["ingest","infer","approve","send","close"],[r["action"] for r in self.s.inspect(1)["history"]])

    def test_api(self):
        with serving(app.make_server(self.s,0,"demo")) as port:
            def call(path,key="",data=None):
                req=urllib.request.Request(f"http://127.0.0.1:{port}"+path,
                      json.dumps(data).encode() if data else None,
                      {"Authorization":"Bearer "+key,"Content-Type":"application/json"})
                try:
                    with router.HTTP.open(req,timeout=4) as resp:
                        return resp.status,resp.read()
                except urllib.error.HTTPError as exc:
                    return exc.code,exc.read()
            self.assertIn(b"desk.js",call("/")[1])
            self.assertEqual(401,call("/api/tickets")[0])
            self.assertEqual(403,call("/api/tickets","d"*20)[0])
            self.assertEqual(202,call("/api/events","d"*20,self.obj)[0])
            self.assertEqual(200,call("/api/events","d"*20,self.obj)[0])
            self.assertEqual(200,call("/api/tickets/1","r"*20)[0])
            self.assertIn(b"queued",call("/metrics","r"*20)[1])


if __name__=="__main__":
    unittest.main()
