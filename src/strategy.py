"""Run the bundled MIT planners offline. Only pass JSON and local RGBA pixels."""
import base64
import io
import json
from functools import lru_cache
from PIL import Image
from lexicon import ASSETS


@lru_cache(None)
def source():
    return "\n".join((ASSETS/name).read_text(encoding="utf8") for name in ("strategy.js","strategy-api.js"))


def execute(name,*args,image=None):
    from py_mini_racer import MiniRacer
    with MiniRacer() as engine:
        engine.eval(source(),timeout_sec=3)
        if image is not None:
            data=image.convert("RGBA").tobytes()
            pixels=engine.eval(f"var pixels=new Uint8Array({len(data)});pixels")
            pixels.cast("B")[:]=data
            del pixels
        return engine.call(name,*args,timeout_sec=10)


def battle(teams):
    return execute("simulate",*[[{"t":s.troop,"n":s.count} if s else None for s in side] for side in teams])


@lru_cache(None)
def icons():
    return json.loads((ASSETS/"temple-icons.json").read_text(encoding="utf8"))


def icon(key):
    img=Image.open(io.BytesIO(base64.b64decode(icons()[key]))).convert("RGBA")
    size=min(img.size)
    return img.crop((0,0,size,size))


@lru_cache(None)
def marks():
    return [{"id":k,"size":img.width,"px":list(img.tobytes())} for k in icons() for img in [icon(k)]]


def scan(frame):
    frame.thumbnail((3200,1600))
    seen=execute("scanTemple",*frame.size,marks(),image=frame)
    if seen:
        seen["spots"]=[(x/frame.width,y/frame.height) for x,y in seen["spots"]]
    return seen


def route(seen):
    return execute("rush",seen)
