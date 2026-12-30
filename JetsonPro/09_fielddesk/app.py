"""Single-site lab gateway, local loopback only."""
import argparse
import hmac
import json
import logging
import os
import re
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from store import Store, Problem
import worker

HERE=Path(__file__).resolve().parent


def secret(key):
    value=os.environ.get(key,"")
    if not re.fullmatch(r"[A-Za-z0-9_-]{16,128}",value):
        raise SystemExit("请设置独立的随机凭证 "+key)
    return value


class Handler(BaseHTTPRequestHandler):
    timeout=10

    def reply(self,status,data,mime="application/json"):
        buf=data if isinstance(data,bytes) else json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type",mime+"; charset=utf-8")
        self.send_header("Content-Length",str(len(buf)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        if status==429:
            self.send_header("Retry-After","3")
        self.end_headers()
        self.wfile.write(buf)

    def body(self):
        if self.headers.get_content_type()!="application/json":
            raise Problem(415,"需要 JSON")
        size=int(self.headers.get("Content-Length","0"))
        if not 0<size<=16384:
            raise Problem(413,"请求大小无效")
        obj=json.loads(self.rfile.read(size))
        if type(obj)!=dict:
            raise Problem(400,"需要对象")
        return obj

    def route(self):
        target=urlsplit(self.path)
        path=target.path
        get=self.command=="GET"
        if get and path in ("/","/desk.js","/desk.css"):
            file="index.html" if path=="/" else path[1:]
            mime={"html":"text/html","js":"text/javascript","css":"text/css"}[file.split(".")[-1]]
            return self.reply(200,(HERE/"web"/file).read_bytes(),mime)
        if get and path=="/health":
            return self.reply(200,dict(alive=True,mode=self.server.mode))
        role=self.auth()
        s=self.server.store
        if not get and path=="/api/events":
            data=s.ingest(self.body(),role)
            return self.reply(200 if data["duplicate"] else 202,data)
        if role!="reviewer":
            raise Problem(403,"需要复核权限")
        if get and path=="/api/tickets":
            q=parse_qs(target.query)
            return self.reply(200,s.board(q.get("state",[""])[0],int(q.get("before",[2**63-1])[0])))
        if get and path=="/metrics":
            d=s.board()
            lines=[f'field_{key}{{value="{k}"}} {v}' for key in ("states","jobs") for k,v in d[key].items()]
            return self.reply(200,("\n".join(lines)+"\n").encode(),"text/plain")
        match=re.fullmatch(r"/api/tickets/([0-9]{1,18})(?:/(approve|retry|manual|close|dismiss))?",path)
        if match:
            t=int(match[1])
            if get and not match[2]:
                return self.reply(200,s.inspect(t))
            if not get and match[2]:
                return self.reply(200,s.act(t,match[2],self.body(),role))
        raise Problem(404,"接口不存在")

    def auth(self):
        raw=self.headers.get("Authorization","").encode()
        for role,key in self.server.keys.items():
            if hmac.compare_digest(raw,("Bearer "+key).encode()):
                return role
        raise Problem(401,"凭证无效")

    def handle_request(self):
        try:
            self.route()
        except Problem as e:
            self.reply(e.status,dict(error=str(e)))
        except (ValueError,OverflowError,RecursionError):
            self.reply(400,dict(error="参数无效"))
        except sqlite3.Error:
            logging.exception("database")
            self.reply(503,dict(error="存储暂不可用"))
        except (BrokenPipeError,ConnectionResetError,TimeoutError):
            pass
        except Exception:
            logging.exception("request")
            self.reply(500,dict(error="服务异常"))

    do_GET=do_POST=handle_request


def make_server(store,port,mode):
    keys=dict(device=secret("DEVICE_KEY"),reviewer=secret("REVIEW_KEY"))
    if len({*keys.values(),secret("ERP_KEY")})!=3:
        raise SystemExit("三种角色必须使用不同凭证")
    server=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    server.store,server.mode,server.keys=store,mode,keys
    return server


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--db",default="var/desk.db")
    p.add_argument("--port",type=int,default=9181)
    p.add_argument("--mode",choices=["demo","live"],default="demo")
    p.add_argument("--limit",type=int,default=64)
    a=p.parse_args()
    stop=threading.Event()
    with make_server(Store(a.db,a.limit),a.port,a.mode) as server:
        threads=worker.start(server.store,a.mode,stop)
        print(f"http://127.0.0.1:{a.port}  mode={a.mode}",flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()
            for th in threads:
                th.join(2)
