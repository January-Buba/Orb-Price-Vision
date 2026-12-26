from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
root=Path(__file__).resolve().parent.parent
with ZipFile(root/"dist/OrbPriceVision-Source.zip","w",compression=ZIP_DEFLATED) as z:
    files=[f for f in root.iterdir() if f.is_file() and (f.suffix in (".ps1",".bat",".md",".txt",".in") or f.name in (".gitignore","LICENSE"))]
    for folder in ["src","assets","installer","scripts",".github","screenshots"]:
        files.extend(p for p in (root/folder).rglob("*") if p.is_file() and p.suffix in (".py",".ps1",".ico",".iss",".yml",".png",".tsv",".txt"))
    files.append(root/"assets/stash_layouts.json")
    for p in sorted(files):
        z.write(p,"OrbPriceVision/"+p.relative_to(root).as_posix())
