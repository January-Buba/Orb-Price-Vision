from importlib.metadata import distributions
from pathlib import Path
import sys
import zipfile

root=Path(__file__).resolve().parent.parent
parts=["Orb Price Vision 2.1.4\nDerived from Exalt Eye v0.1-alpha. Modified UI, data, scanning and integrations.\n"+(root/"LICENSE").read_text(encoding="utf-8"),
       (root/"LICENSE.ru.md").read_text(encoding="utf-8"),
       "Russian item name pairs, unique base associations and English/Russian trade modifier templates from Kvan7/Exiled-Exchange-2 (a025aeb), additional names from PoE2DB. Orb of Annulment and currency icons from poe.ninja. Game data and artwork © Grinding Gear Games.\n"+(root/"assets/EE2-LICENSE.txt").read_text(),
       "Special stash tab positions and the map modifier panel idea and mod list from Lailloken/Exile-UI. Waystone modifier texts from Kvan7/Exiled-Exchange-2 and PoE2DB, map bosses from PoE2DB.\n"+(root/"assets/EXILE-UI-LICENSE.txt").read_text(),
       (Path(sys.base_prefix)/"LICENSE.txt").read_text(encoding="utf-8")]
parts.append("Army digit templates (MIT, Copyright (c) 2026 portlek) via Affixsmith. Affixsmith 0.35.0 army simulation and Temple Boss Rush planners and scanner (adapted, MIT), battlefield geometry, boss key and drop associations and market estimate methodology from ThirstyFishX/Affixsmith\n"+(root/"assets/Affixsmith-LICENSE.txt").read_text(encoding="utf8"))
parts.append((root/"assets/Affixsmith-DATA.txt").read_text(encoding="utf8"))
import os
import tomllib
cargo=root/"build/cargo"
if not (cargo/"bin/rustc.exe").exists():
    cargo=Path(os.environ.get("CARGO_HOME",Path.home()/".cargo"))
for crate in tomllib.loads((root/"native/Cargo.lock").read_text())["package"]:
    if crate["name"] in {"itoa","memchr","serde_core","serde_json","zmij"}:
        ident=crate["name"]+"-"+crate["version"]
        license_file=next((cargo/"registry/src").glob("*/"+ident+"/LICENSE-MIT"))
        parts.append(ident+"\n"+license_file.read_text(encoding="utf8"))
for package in distributions():
    name=package.metadata["Name"]
    if name.lower().startswith(("winrt","pillow","keyboard","numpy","pyinstaller","typing_extensions","setuptools","packaging")):
        parts.append(name+" "+package.version)
        for f in package.files or []:
            if f.name.lower().startswith(("license","copying","notice")):
                parts.append(Path(package.locate_file(f)).read_text(encoding="utf-8",errors="replace"))
for p in (Path(sys.base_prefix)/"tcl").glob("*/license.terms"):
    parts.append(p.read_text(encoding="utf8",errors="replace"))
(root/"NOTICES.txt").write_text("\n\n".join(parts),encoding="utf-8")
