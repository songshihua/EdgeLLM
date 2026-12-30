"""Create a fresh source-only course archive in the current directory."""
from pathlib import Path
import zipfile

root=Path(__file__).resolve().parent
excluded={"var","runs","__pycache__","node_modules","venv"}
with zipfile.ZipFile("JetsonPro-course.zip","x",compression=zipfile.ZIP_DEFLATED) as z:
    for f in sorted(root.rglob("*")):
        rel=f.relative_to(root)
        if f.is_symlink() or any(x.startswith(".") or x in excluded for x in rel.parts):
            continue
        if f.is_file() and f.suffix in {".md",".py",".sh",".html",".js",".css",".cjs",".json",".txt",".tsv",".sql",".service"}:
            z.write(f,rel.as_posix())
    print(len(z.namelist()),"files")
