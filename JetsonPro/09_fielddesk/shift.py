"""Read-only shift review of all recorded tickets, grouped by actual model."""
import collections
import json
import math
import sqlite3
import sys
import time
from pathlib import Path

db=sqlite3.connect(Path(sys.argv[1]).resolve().as_uri()+"?mode=ro",uri=True)
db.row_factory=sqlite3.Row
db.execute("BEGIN")
rows=db.execute("""SELECT t.*,min(CASE WHEN a.action='infer' THEN a.at END) analyzed,
                    min(CASE WHEN a.action='approve' THEN a.at END) approved,
                    min(CASE WHEN a.action='send' THEN a.at END) synced
                    FROM tickets t LEFT JOIN audit a ON a.ticket=t.id GROUP BY t.id""").fetchall()
print("states",dict(collections.Counter(t["state"] for t in rows)))
print("oldest pending seconds",round(max([time.time()-t["created"] for t in rows
                                         if t["state"] in ("queued","approved")]+[0])))
for stage,base in [("analyzed","created"),("approved","created"),("synced","approved")]:
    seconds=sorted(t[stage]-t[base] for t in rows if t[stage] and t[base])
    print(stage,"n",len(seconds),"p95 seconds",round(seconds[math.ceil(.95*len(seconds))-1],3) if seconds else None)
stats=collections.defaultdict(collections.Counter)
for row in rows:
    if row["analysis"]:
        a=json.loads(row["analysis"])
        s=stats[a["model"]]
        s["total"]+=1
        if a["suggest"]=="REVIEW":
            s["manual"]+=1
        elif row["team"]:
            s["judged"]+=1
            s["override"]+=int(row["team"]!=a["suggest"])
for name,counts in stats.items():
    print(name,dict(counts))
for row in db.execute("SELECT ticket,kind,error FROM jobs WHERE status='dead'"):
    print("dead",*row)
db.close()
