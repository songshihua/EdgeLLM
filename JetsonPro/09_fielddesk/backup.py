"""Online, consistent SQLite backup to a new file."""
import sqlite3
import sys
from pathlib import Path

src,dst=map(Path,sys.argv[1:])
if not src.is_file():
    raise SystemExit("源数据库不存在")
dst.parent.mkdir(parents=True,exist_ok=True)
dst.touch(exist_ok=False)
a=sqlite3.connect(src.resolve().as_uri()+"?mode=ro",uri=True)
b=sqlite3.connect(dst)
try:
    a.backup(b)
    if b.execute("PRAGMA integrity_check").fetchall()!=[("ok",)] or b.execute("PRAGMA foreign_key_check").fetchall():
        raise SystemExit("备份验证失败")
    print("已验证",dst)
finally:
    a.close()
    b.close()
