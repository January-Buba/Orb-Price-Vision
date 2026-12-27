import hashlib
import json
import os
import tempfile
from pathlib import Path

base=Path(os.environ["LOCALAPPDATA"])
HOME=Path(os.environ.get("ORB_PRICE_VISION_HOME") or base/"OrbPriceVision")
HOME.mkdir(parents=True, exist_ok=True)


def key(value):
    return hashlib.sha256(value.encode()).hexdigest()[:20]


def write(path, data):
    text = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8") as file:
        tmp = Path(file.name)
        file.write(text)
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def read(path, default):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(value, type(default)):
            return value
    except (OSError, ValueError):
        pass
    return default
