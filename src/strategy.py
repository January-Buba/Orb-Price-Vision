"""Run the bundled MIT planners offline. Only pass JSON and local RGB pixels."""
import base64
from threading import Lock, local
from opv_metrics import measure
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


_buffers = local()
_lock = Lock()
_cache = {}


def execute(op,data,pixels=b""):
    with measure(op) as status:
        msg=json.dumps(dict(data,op=op),allow_nan=False).encode()
        key=(msg,hash(pixels),len(pixels))
        # Comparing goals alternates routes for the same board. Keep one
        # result per supported goal, with no frame bytes in the cache.
        slot=op
        if op=="temple" and data.get("goal") in ("rush","farm","money","snake"):
            slot=(op,data["goal"])
        with _lock:
            entry=_cache.get(slot)
        if entry and entry[0]==key:
            status["hit"]=True
            return json.loads(entry[1])
        result=_run(op,msg,pixels)
        parsed=json.loads(result)
        if op in ("battle","temple","scan","army"):
            with _lock:
                _cache[slot]=(key,result)
        return parsed


def _run(op,msg,pixels):
    import ctypes as c
    # Reuse a private buffer per worker. Small boolean and price requests
    # do not need the large workspace allocated for full scans and plans.
    size=4096 if op in ("header","range") else 262144
    out=getattr(_buffers,"out",None)
    if out is None or len(out)<size:
        out=_buffers.out=c.create_string_buffer(size)
    n=engine()(msg,len(msg),pixels,len(pixels),out,len(out))
    if n<1:
        raise ValueError(f"{op} engine error {n}")
    return out[:n]


def battle(teams,siege=None,reserve=()):
    return execute("battle",{"siege":siege,"reserve":[{"t":s.troop,"n":s.count} for s in reserve],"teams":[[{"t":s.troop,"n":s.count} if s else None for s in side] for side in teams]})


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
    if frame.width>3200 or frame.height>1600:
        # Downsample the original directly, without copying a full 4K frame first.
        ratio=min(3200/frame.width,1600/frame.height)
        frame=frame.resize((max(1,round(frame.width*ratio)),max(1,round(frame.height*ratio))),
                           Image.Resampling.BICUBIC,reducing_gap=2.0)
    if frame.mode!="RGB":frame=frame.convert("RGB")
    return execute("scan",dict(w=frame.width,h=frame.height,icons=list(icons()),rgb=True),frame.tobytes()+marks())


def route(seen):
    return execute("temple",seen)
