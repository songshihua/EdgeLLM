"""Standalone mock receiver. Replay after a lost acknowledgement returns the same receipt."""
import json
import os
import sqlite3
import uuid
from pathlib import Path
from http.server import ThreadingHTTPServer

from app import Handler,Problem,secret


class Receiver(Handler):
    def route(self):
        self.auth()
        if self.command!="POST" or self.path!="/orders":
            raise Problem(404,"unknown endpoint")
        payload=self.body()
        event=payload.get("event")
        if not event or event!=self.headers.get("Idempotency-Key"):
            raise Problem(400,"missing event key")
        body=json.dumps(payload,sort_keys=True)
        con=sqlite3.connect(self.server.path)
        try:
            with con:
                con.execute("INSERT OR IGNORE INTO orders VALUES (?,?,?)",(event,uuid.uuid4().hex,body))
                receipt,stored=con.execute("SELECT receipt,body FROM orders WHERE event=?",(event,)).fetchone()
                if stored!=body:
                    raise Problem(409,"payload conflict")
        finally:
            con.close()
        self.reply(200,dict(event=event,receipt=receipt))


def make_receiver(path,port):
    path=Path(path)
    path.parent.mkdir(exist_ok=True,parents=True)
    db=sqlite3.connect(path)
    db.execute("CREATE TABLE IF NOT EXISTS orders(event TEXT PRIMARY KEY,receipt TEXT,body TEXT)")
    db.close()
    srv=ThreadingHTTPServer(("127.0.0.1",port),Receiver)
    srv.path=path
    srv.keys={"sender":secret("ERP_KEY")}
    return srv


if __name__=="__main__":
    with make_receiver(os.getenv("ERP_DB","var/erp.db"),int(os.getenv("ERP_PORT","9182"))) as srv:
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
