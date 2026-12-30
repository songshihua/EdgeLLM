"""Replay the real application policy against a separate system test set."""
import csv
import json
import sys
from pathlib import Path

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/"09_fielddesk"))
import router

with (here/"end_to_end.tsv").open(encoding="utf8") as f:
    cases=list(csv.DictReader(f,delimiter="\t"))
name=router.model()
for row in cases:
    result=router.analyze(row,"live")
    if result["model"] not in ("skipped",name):
        raise RuntimeError("服务模型已变化")
    row["rule"]=result["source"]["team"] if result["source"] else "REVIEW"
    row["hybrid"]=result["suggest"]
    row["trace"]=result
summary={}
for mode in ("rule","hybrid"):
    bad=[r["id"] for r in cases if r[mode]!="REVIEW" and r[mode]!=r["gold"]]
    manual=[r["id"] for r in cases if r[mode]=="REVIEW" and r["gold"]!="REVIEW"]
    good=sum(r[mode]!="REVIEW" and r[mode]==r["gold"] for r in cases)
    summary[mode]=dict(wrong=bad,extra_review=manual,useful=good,cost=10*len(bad)+len(manual))
print(summary)
out=Path(sys.argv[1])
out.parent.mkdir(exist_ok=True,parents=True)
with out.open("x",encoding="utf8") as f:
    json.dump(dict(model=name,summary=summary,cases=cases),f,ensure_ascii=False,indent=2)
