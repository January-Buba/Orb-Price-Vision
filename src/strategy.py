"""Run the bundled MIT planners offline. Only pass JSON and local RGBA pixels."""
import base64
import io
import json
from functools import lru_cache
from PIL import Image
from lexicon import ASSETS


@lru_cache(None)
def engine():
    import ctypes as c
    from native_scan import NATIVE
    fn=c.CDLL(str(NATIVE/"orb_scan.dll")).engine_v1
    fn.argtypes=(c.c_char_p,c.c_size_t,c.c_char_p,c.c_size_t,c.c_void_p,c.c_size_t)
    fn.restype=c.c_int
    return fn


def execute(op,data,pixels=b""):
    import ctypes as c
    msg=json.dumps(dict(data,op=op),allow_nan=False).encode()
    out=c.create_string_buffer(262144)
    n=engine()(msg,len(msg),pixels,len(pixels),out,len(out))
    if n<1:
        raise ValueError(f"{op} engine error {n}")
    return json.loads(out[:n])


def battle(teams):
    return execute("battle",{"teams":[[{"t":s.troop,"n":s.count} if s else None for s in side] for side in teams]})


@lru_cache(None)
def icons():
    return json.loads((ASSETS/"temple-icons.json").read_text(encoding="utf8"))


def icon(key):
    img=Image.open(io.BytesIO(base64.b64decode(icons()[key]))).convert("RGBA")
    size=min(img.size)
    return img.crop((0,0,size,size))


@lru_cache(None)
def marks():
    return b"".join(icon(k).resize((20,20),Image.Resampling.BOX).tobytes() for k in icons())


def scan(frame):
    frame.thumbnail((3200,1600))
    return execute("scan",dict(w=frame.width,h=frame.height,icons=list(icons())),frame.convert("RGBA").tobytes()+marks())


def route(seen):
    return execute("temple",seen)
