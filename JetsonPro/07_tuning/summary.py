"""Join measured quality with latency. Do not silently rank unmeasured builds."""
import csv
import json
import sys
from pathlib import Path

folder=Path(sys.argv[1])
out=csv.writer(sys.stdout)
out.writerow(["name","macro_f1","wrong_dispatch","invalid","p95_ready_ms","p95_total_ms",
              "attainment","good_rps","screen"])
for path in sorted(folder.glob("*/build.json")):
    def read(file):
        p=path.with_name(file+".json")
        return json.loads(p.read_text(encoding="utf8"))["summary"] if p.exists() else {}
    q=read("quality")
    l=read("latency")
    errors=len(q["wrong_dispatch"]) if q else ""
    screen="missing"
    if q and l:
        screen="pass" if (q["macro_f1"]>=.85 and not errors and not q["invalid"]
                          and l["attainment"]>=.95 and l["n"]>=100) else "hold"
    out.writerow([path.parent.name,q.get("macro_f1"),errors,q.get("invalid"),l.get("ready_ms_p95"),
                  l.get("total_ms_p95"),l.get("attainment"),l.get("good_rps"),screen])
