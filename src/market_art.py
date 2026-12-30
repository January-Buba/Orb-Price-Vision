"""Load visible rows only. Keep Tk images alive across sorting and filtering."""
from collections import OrderedDict
import threading
import time
from pathlib import Path
from PIL import Image,ImageTk
import stash_scan as icons


class MarketArt:
    def __init__(self):
        self.cache=OrderedDict()
        self.files={}
        self.version=None
        self.loader=None
        self.retry=0
        self.generation=0

    def populate(self,tree,rows,client):
        self.generation+=1
        gen=self.generation
        if client.enabled and time.monotonic()>self.retry and not (self.loader and self.loader.is_alive()):
            self.retry=time.monotonic()+300
            def prepare():
                try:
                    icons.ensure_icons(client.league,stop=client.stop)
                except Exception:
                    # Missing thumbnails must never block the market.
                    self.retry=time.monotonic()+60
            self.loader=threading.Thread(target=prepare,daemon=True)
            self.loader.start()

        last=None
        def visible():
            nonlocal last
            if self.generation!=gen or not tree.winfo_exists():
                return
            if not tree.winfo_ismapped():
                tree.after(700,visible)
                return
            try:
                version=icons.MANIFEST_PATH.stat().st_mtime_ns
            except OSError:
                version=None
            if version!=self.version:
                manifest=icons._load_manifest() or {}
                self.files={m.get("name",key).casefold():m["file"]
                            for key,m in manifest.get("items",{}).items() if m.get("file")}
                self.version=version
                self.cache.clear()
            if tree.winfo_ismapped() and self.files:
                start,end=tree.yview()
                if last==(start,end,version):
                    tree.after(130,visible)
                    return
                last=(start,end,version)
                window=range(max(0,int(start*len(rows))-1),min(len(rows),int(end*len(rows))+2))
                for i in window:
                    file=self.files.get(rows[i][0].casefold())
                    if not file or file!=Path(file).name:
                        continue
                    if file not in self.cache:
                        try:
                            with Image.open(icons.ICONS_DIR/file) as im:
                                im.thumbnail((30,30),Image.Resampling.LANCZOS)
                                self.cache[file]=ImageTk.PhotoImage(im.convert("RGBA"))
                        except (OSError,ValueError):
                            continue
                    self.cache.move_to_end(file)
                    tree.item(str(i),image=self.cache[file])
                while len(self.cache)>max(128,len(window)):
                    self.cache.popitem(last=False)
            tree.after(130,visible)
        tree.after_idle(visible)


def thumbnail(widget,name,size):
    """Use only the existing icon cache. Keep visible icons on their widgets."""
    if not name:
        return None
    try:
        version=icons.MANIFEST_PATH.stat().st_mtime_ns
        if getattr(thumbnail,"version",None)!=version:
            data=icons._load_manifest() or {}
            thumbnail.files={m.get("name",key).casefold():m["file"]
                             for key,m in data.get("items",{}).items() if m.get("file")}
            thumbnail.version=version
            thumbnail.cache={}
        file=thumbnail.files.get(name.casefold())
        if not file or Path(file).name!=file:
            return None
        key=(file,size,id(widget.tk))
        if key not in thumbnail.cache:
            with Image.open(icons.ICONS_DIR/file) as im:
                im.thumbnail((size,size),Image.Resampling.LANCZOS)
                if len(thumbnail.cache)>=256:
                    thumbnail.cache.clear()
                thumbnail.cache[key]=ImageTk.PhotoImage(im.convert("RGBA"),master=widget)
        return thumbnail.cache[key]
    except (OSError,ValueError):
        return None
