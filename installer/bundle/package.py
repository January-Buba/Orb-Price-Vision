"""Generate one remover, then distribute the same directory in ZIP and Setup."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import zipfile

src = Path(sys.argv[1]).resolve()
out = Path(sys.argv[2]).resolve()
here = Path(__file__).resolve().parent
out.mkdir(parents=True, exist_ok=True)
os.chdir(out)
shutil.copyfile(here / "Vision.nsi", "Vision.nsi")
shutil.copyfile(here.parents[1] / "assets/vision.ico", "vision.ico")
payload = Path("payload")
shutil.copytree(src, payload, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
for item in ("OrbPriceVision.exe", "app/main.py", "native/orb_scan.dll", "runtime/python312.dll",
             "assets/vision.ico", "orb-desktop.exe", "WebView2Loader.dll"):
    if not (payload / item).is_file():
        raise FileNotFoundError(item)
paths = sorted(payload.rglob("*"))
dirs = [p for p in paths if p.is_dir()]
def target(p):
    return "$INSTDIR" if p == payload else "$INSTDIR\\" + str(p.relative_to(payload)).replace("/", "\\").replace("$", "$$")

# Reject redirected directories before removing anything. No recursive deletion.
with open("check.nsh", "w", encoding="utf-8-sig") as f:
    for p in [payload, *dirs]:
        print(f'''System::Call 'kernel32::GetFileAttributesW(w "{target(p)}") i.r0'
StrCmp $0 -1 +4
IntOp $0 $0 & 1024
StrCmp $0 0 +2
Abort "Unsafe directory"''', file=f)
with open("delete.nsh", "w", encoding="utf-8-sig") as f:
    for p in paths:
        if p.is_file() and p != payload / "OrbPriceVision.exe":
            print(f'Delete "{target(p)}"', file=f)
    for p in reversed(dirs):
        print(f'RMDir "{target(p)}"', file=f)
def run(*args):
    subprocess.run(args, check=True)

run("makensis", "-V2", "-DGENERATOR", "Vision.nsi")
run(*(["wine64"] if os.name != "nt" else []), str(out / "MakeRemoval.exe"))
shutil.move("Remove-OrbPriceVision.exe", payload)
with zipfile.ZipFile("OrbPriceVision-Portable-win-x64.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for p in sorted(payload.rglob("*")):
        if p.is_file():
            z.write(p, Path("OrbPriceVision") / p.relative_to(payload))
run("makensis", "-V2", "Vision.nsi")
