"""SQLite transactions cover local state and outbox, never model or network I/O."""
import contextlib
import json
import re
import sqlite3
import time
import uuid
from pathlib import Path


class Problem(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status=status


def field(obj,key,size,pattern=None):
    s=obj.get(key)
    if not isinstance(s,str) or not 1<=len(s.strip())<=size or (pattern and not re.fullmatch(pattern,s.strip())):
        raise Problem(400,"字段错误 "+key)
    return s.strip()


def audit(db,t,who,action,detail=""):
    db.execute("INSERT INTO audit(ticket,at,actor,action,detail) VALUES(?,?,?,?,?)",
               (t,time.time(),who,action,detail))


def fetch(db,t):
    row=db.execute("SELECT * FROM tickets WHERE id=?",(t,)).fetchone()
    if row is None:
        raise Problem(404,"工单不存在")
    obj=dict(row)
    if obj["analysis"]:
        obj["analysis"]=json.loads(obj["analysis"])
    return obj


class Store:
    def __init__(self,path,limit=64):
        self.path=Path(path)
        self.limit=limit
        self.path.parent.mkdir(exist_ok=True,parents=True)
        with self.db(False) as db:
            db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf8"))

    @contextlib.contextmanager
    def db(self,write=True):
        db=sqlite3.connect(self.path,timeout=3)
        db.row_factory=sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def ingest(self,obj,actor):
        event=field(obj,"event",64,r"[A-Za-z0-9_.-]+")
        asset=field(obj,"asset",20,r"(CAM|BELT|SCAN)-[0-9]{2,5}")
        code=field(obj,"code",8,r"E[0-9]{2,5}")
        note=field(obj,"note",300)
        with self.db() as db:
            old=db.execute("SELECT * FROM tickets WHERE event=?",(event,)).fetchone()
            if old:
                if (asset,code,note)!=(old["asset"],old["code"],old["note"]):
                    raise Problem(409,"同一事件号对应不同内容")
                return dict(id=old["id"],duplicate=True)
            n=db.execute("SELECT count(*) FROM jobs WHERE status IN ('waiting','busy')").fetchone()[0]
            if n>=self.limit:
                raise Problem(429,"待处理任务已达上限，请保留事件号稍后重试")
            t=db.execute("INSERT INTO tickets(event,asset,code,note,created,state) VALUES(?,?,?,?,?,'queued')",
                         (event,asset,code,note,time.time())).lastrowid
            db.execute("INSERT INTO jobs(ticket,kind) VALUES(?,'infer')",(t,))
            audit(db,t,actor,"ingest",event)
            return dict(id=t,duplicate=False)

    def inspect(self,t):
        with self.db(False) as db:
            obj=fetch(db,t)
            obj["history"]=[dict(r) for r in db.execute("SELECT * FROM audit WHERE ticket=? ORDER BY seq",(t,))]
            obj["jobs"]=[dict(r) for r in db.execute("SELECT kind,status,tries,error,due FROM jobs WHERE ticket=?",(t,))]
            return obj

    def board(self,stage="",before=9223372036854775807):
        with self.db(False) as db:
            items=db.execute("""SELECT id,asset,code,event,created,state,team FROM tickets
                              WHERE (?='' OR state=?) AND id<? ORDER BY id DESC LIMIT 50""",(stage,stage,before))
            return dict(items=[dict(r) for r in items],
                        states=dict(db.execute("SELECT state,count(*) FROM tickets GROUP BY state")),
                        jobs=dict(db.execute("SELECT status,count(*) FROM jobs GROUP BY status")),
                        manual=db.execute("SELECT count(*) FROM tickets WHERE state='review' AND analysis LIKE '%REVIEW%'").fetchone()[0])

    def act(self,t,cmd,obj,actor):
        with self.db() as db:
            row=fetch(db,t)
            if type(obj.get("version"))!=int or row["version"]!=obj["version"]:
                raise Problem(409,"版本过期，请刷新后重新核对")
            note=field(obj,"comment",240)
            if cmd=="approve" and row["state"]=="review":
                team=field(obj,"team",12,r"NET|MECH|VISION")
                db.execute("UPDATE tickets SET state='approved',team=?,comment=?,version=version+1 WHERE id=?",(team,note,t))
                db.execute("INSERT INTO jobs(ticket,kind) VALUES(?,'send')",(t,))
                note=team+" "+note
            elif cmd=="dismiss" and row["state"]=="review":
                db.execute("UPDATE tickets SET state='closed',comment=?,version=version+1 WHERE id=?",(note,t))
            elif cmd=="manual" and row["state"]=="queued":
                db.execute("UPDATE jobs SET status='done',token=NULL WHERE ticket=? AND kind='infer'",(t,))
                db.execute("UPDATE tickets SET state='review',analysis=?,version=version+1 WHERE id=?",
                           (json.dumps(dict(reason="manual",suggest="REVIEW",source=None,model="skipped")),t))
            elif cmd=="close" and row["state"]=="sent":
                db.execute("UPDATE tickets SET state='closed',version=version+1 WHERE id=?",(t,))
            elif cmd=="retry" and db.execute("""UPDATE jobs SET status='waiting',due=0,tries=0,error=NULL
                                               WHERE ticket=? AND status='dead'""",(t,)).rowcount:
                db.execute("UPDATE tickets SET version=version+1 WHERE id=?",(t,))
            else:
                raise Problem(409,"当前状态不允许该操作")
            audit(db,t,actor,cmd,note)
        return dict(id=t)

    def claim(self,kind,lease=60):
        with self.db() as db:
            now=time.time()
            j=db.execute("""SELECT * FROM jobs WHERE status IN ('waiting','busy') AND due<=?
                         AND kind=? ORDER BY due,ticket LIMIT 1""",(now,kind)).fetchone()
            if not j:
                return None
            t=j["ticket"]
            token=uuid.uuid4().hex
            db.execute("""UPDATE jobs SET token=?,status='busy',due=?,tries=tries+1
                       WHERE ticket=? AND kind=?""",(token,now+lease,t,kind))
            if j["status"]=="busy":
                audit(db,t,"worker","lease_expired",kind)
            return dict(token=token,kind=kind,tries=j["tries"]+1,ticket=fetch(db,t))

    def finish(self,j,result=None,error=None):
        t=j["ticket"]["id"]
        kind=j["kind"]
        with self.db() as db:
            params=(t,kind,j["token"])
            if not db.execute("SELECT 1 FROM jobs WHERE ticket=? AND kind=? AND token=? AND status='busy'",params).fetchone():
                return False
            if error:
                status="dead" if j["tries"]>=3 else "waiting"
                due=time.time()+2**j["tries"]
                db.execute("""UPDATE jobs SET status=?,due=?,error=?,token=NULL
                           WHERE ticket=? AND kind=? AND token=?""",(status,due,error,*params))
                audit(db,t,"worker",kind+"_"+status,error)
                return True
            if kind=="infer":
                db.execute("UPDATE tickets SET analysis=?,state='review',version=version+1 WHERE id=?",
                           (json.dumps(result,ensure_ascii=False),t))
                info=result["reason"]
            else:
                db.execute("UPDATE tickets SET receipt=?,state='sent',version=version+1 WHERE id=?",(result,t))
                info=result
            db.execute("UPDATE jobs SET status='done',token=NULL,error=NULL WHERE ticket=? AND kind=? AND token=?",params)
            audit(db,t,"worker",kind,info)
            return True
