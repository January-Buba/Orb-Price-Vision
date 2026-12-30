from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED
root=Path(__file__).resolve().parent.parent
dest=Path(sys.argv[1]) if len(sys.argv)>1 else root/"dist"
with ZipFile(dest/"OrbPriceVision-Source.zip","w",compression=ZIP_DEFLATED) as z:
    files=[f for f in root.iterdir() if f.is_file() and (f.suffix in (".ps1",".bat",".md",".txt",".in") or f.name in (".gitignore","LICENSE"))]
    for folder in ["native","src","assets","installer","scripts",".github","screenshots"]:
        files.extend(p for p in (root/folder).rglob("*") if p.is_file() and p.suffix in (".sh",".c",".nsi",".sha256",".md",".toml",".lock",".rs",".cs",".js",".cjs",".py",".ps1",".ico",".webp",".iss",".yml",".png",".tsv",".txt",".json"))
    desktop=root/"desktop"
    files.extend(p for p in desktop.iterdir() if p.is_file())
    for folder in ("src","ui","icons"):
        files.extend(p for p in (desktop/folder).rglob("*") if p.is_file())
    for p in sorted(files):
        if {".pytest_cache", "__pycache__", "target", "node_modules"} & set(p.relative_to(root).parts):
            continue
        z.write(p,"OrbPriceVision/"+p.relative_to(root).as_posix())
