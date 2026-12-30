"""Optional Rust implementation, using a fixed C ABI and caller-owned arrays."""
import ctypes
import os
import sys
from pathlib import Path
from functools import lru_cache

NATIVE=Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parents[1]/"build"/"release"))/"native"


@lru_cache(maxsize=1)
def scanner():
    if os.environ.get("OPV_PYTHON_SCAN")=="1":
        return None
    try:
        fn=ctypes.CDLL(str(NATIVE/"orb_scan.dll")).scan_v1
        size=ctypes.c_size_t
        fn.argtypes=(ctypes.c_void_p,size,size,size,ctypes.c_void_p,size)
        fn.restype=ctypes.c_int
        return fn
    except (AttributeError,OSError):
        return None


def components(mask,k):
    fn=scanner()
    if fn is None:
        return None
    import numpy as np
    src=np.ascontiguousarray(mask,dtype=np.bool_)
    h,w=src.shape
    cap=min(65536,((w+2)//3)*((h+2)//3))
    out=np.empty((cap,5),np.uint32)
    count=fn(src.ctypes.data,w,h,k,out.ctypes.data,cap)
    if count<0:
        return None
    return list(map(tuple,out[:count].tolist()))

@lru_cache(maxsize=1)
def background_fn():
    fn=ctypes.CDLL(str(NATIVE/"orb_scan.dll")).background_v2
    size=ctypes.c_size_t
    fn.argtypes=(ctypes.c_void_p,size,size,size,ctypes.c_void_p,ctypes.c_uint8)
    fn.restype=ctypes.c_int
    return fn


def background(a,summed=False,navy=False):
    import numpy as np
    if scanner() is None or a.ndim!=3 or a.dtype!=np.uint8 or a.shape[2] not in (3,4):
        return None
    h,w,c=a.shape
    if h*w>16777216:
        return None
    pixels=np.ascontiguousarray(a)
    out=np.empty((h+1,w+1),np.int32) if summed else np.empty((h,w),np.bool_)
    try:
        if background_fn()(pixels.ctypes.data,w,h,c,out.ctypes.data,int(summed)+2*int(navy))==0:
            return out
    except (AttributeError,OSError):
        pass
    return None

@lru_cache(maxsize=1)
def occupied_fn():
    fn=ctypes.CDLL(str(NATIVE/"orb_scan.dll")).occupied_v1
    size,ptr=ctypes.c_size_t,ctypes.c_void_p
    fn.argtypes=(ptr,size,size,size,ptr,size,ptr)
    fn.restype=ctypes.c_int
    return fn


def occupied(img,rectangles):
    import numpy as np
    if not scanner() or img.mode not in ("RGB","RGBA") or not rectangles:
        return None
    boxes=np.asarray(rectangles,dtype=np.int64)
    if boxes.shape!=(len(rectangles),4):
        return None
    x,y=boxes[:,:2].min(0).tolist()
    r,b=boxes[:,2:].max(0).tolist()
    if not (0<r-x<=16384 and 0<b-y<=16384 and (r-x)*(b-y)<=16777216):
        return None
    local=np.ascontiguousarray(boxes-[x,y,x,y],dtype=np.uint32)
    pixels=np.ascontiguousarray(img.crop((x,y,r,b)))
    flags=np.empty(len(boxes),dtype=np.bool_)
    try:
        if occupied_fn()(pixels.ctypes.data,r-x,b-y,pixels.shape[2],local.ctypes.data,len(boxes),flags.ctypes.data)==0:
            return flags
    except (AttributeError,OSError):
        pass


@lru_cache(maxsize=1)
def _snap_fn():
    fn=ctypes.CDLL(str(NATIVE/"orb_scan.dll")).snap_v1
    ptr,size=ctypes.c_void_p,ctypes.c_size_t
    fn.argtypes=(ptr,size,size,ptr,size,ctypes.c_int)
    fn.restype=ctypes.c_int
    return fn


def snap(table,slots,radius):
    import numpy as np
    if scanner() is None or table.ndim!=2 or table.dtype!=np.int32 or not table.flags.c_contiguous:
        return None
    h,w=table.shape
    rows=np.array(slots,dtype=np.int32,order="C",copy=True)
    if rows.shape!=(len(slots),4) or min(h,w)<1:return None
    try:
        count=_snap_fn()(table.ctypes.data,w-1,h-1,rows.ctypes.data,len(rows),radius)
    except (AttributeError,OSError):
        return None
    return list(map(tuple,rows[:count].tolist())) if count>=0 else None
