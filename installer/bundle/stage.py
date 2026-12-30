"""Stage the x64, CPython 3.12 folder build from unpacked Windows dependencies."""
from pathlib import Path
import shutil
import sys

project = Path(__file__).resolve().parents[2]
deps, release, out = map(Path, sys.argv[1:])
runtime = out / "runtime"
ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pdb", ".pytest_cache")


def tree(src, dest):
    shutil.copytree(src, dest, dirs_exist_ok=True, ignore=ignore)


def files(src, pattern, dest):
    dest.mkdir(parents=True, exist_ok=True)
    for file in src.glob(pattern):
        if file.is_file():
            shutil.copyfile(file, dest / file.name)


for name in ("README.md", "LICENSE", "LICENSE.ru.md", "NOTICES.txt"):
    files(project, name, out)
tree(project / "assets", out / "assets")
files(project / "src", "*.py", out / "app")
files(project / "installer/bundle", "orb_start.py", out / "app")
files(project / "installer/bundle", "START.txt", out)
files(release, "orb_scan.dll", out / "native")
files(release, "orb-desktop.exe", out)
files(release, "WebView2Loader.dll", out)
py = deps / "python"
for folder in (py / "Lib").iterdir():
    if folder.is_dir() and folder.name not in {"__pycache__", "test", "idlelib", "ensurepip", "site-packages"}:
        tree(folder, runtime / "Lib" / folder.name)
files(py / "Lib", "*.py", runtime / "Lib")
files(py, "*.dll", runtime)
files(py, "LICENSE_PYTHON.txt", runtime)
files(py / "DLLs", "*.pyd", runtime / "DLLs")
for name in ("bzip2", "libexpat", "libffi", "liblzma", "libsqlite", "libzlib", "openssl", "python", "tk", "vc14_runtime"):
    package = deps / name
    if not package.is_dir():
        raise FileNotFoundError(package)
    files(package / "Library/bin", "*.dll", runtime)
    licenses = package / "info/licenses"
    if licenses.exists():
        tree(licenses, out / "licenses" / package.name)
for folder in ("tcl8.6", "tk8.6", "tcl8"):
    tree(deps / "tk/Library/lib" / folder, runtime / folder)
(runtime / "python312._pth").write_text(".\nDLLs\nLib\nLib/site-packages\n../app\n", encoding="ascii")
