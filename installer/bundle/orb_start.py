"""Bootstrap the isolated, redistributable Windows runtime."""
import os
from pathlib import Path
import runpy
import sys
import traceback

if sys.stdout is not None:
    sys.stdout.reconfigure(errors="backslashreplace")

root = Path(sys.executable).parent
runtime = root / "runtime"
sys.frozen = True
sys._MEIPASS = str(root)
dlls = os.add_dll_directory(str(runtime))
os.environ["TCL_LIBRARY"] = str(runtime / "tcl8.6")
os.environ["TK_LIBRARY"] = str(runtime / "tk8.6")
try:
    runpy.run_module("main", run_name="__main__")
except Exception:
    home = Path(os.environ["LOCALAPPDATA"]) / "OrbPriceVision"
    home.mkdir(exist_ok=True)
    with (home / "vision.log").open("a", encoding="utf-8") as log:
        traceback.print_exc(file=log)
    raise
