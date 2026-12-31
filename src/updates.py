"""Read release metadata and stable version tags. Never execute or download an update."""
import http.client
import json
import re
import threading
from queue import SimpleQueue
import webbrowser

VERSION="3.4.4"
REPO="January-Buba/Orb-Price-Vision"

def _stable_tag(data):
    if not isinstance(data,dict) or data.get("draft") or data.get("prerelease"):
        return
    tag=data.get("tag_name")
    if not isinstance(tag,str) or not re.fullmatch(r"v?\d{1,6}\.\d{1,6}\.\d{1,6}",tag):
        return
    return tag

def newer(data):
    tag=_stable_tag(data)
    if tag and tuple(map(int,tag.lstrip("v").split(".")))>tuple(map(int,VERSION.split("."))):
        return tag

def tag_version(tags):
    newer_tags=[t for t in tags if newer({"tag_name":t})]
    return max(newer_tags,key=lambda t:tuple(map(int,t.lstrip("v").split("."))),default=None)

def latest():
    connection=http.client.HTTPSConnection("api.github.com",timeout=8)
    try:
        connection.request("GET",f"/repos/{REPO}/releases/latest",
                           headers={"User-Agent":"OrbPriceVision/"+VERSION,"Accept":"application/vnd.github+json"})
        response=connection.getresponse()
        if response.status!=200:
            raise http.client.HTTPException(f"Release check returned {response.status}")
        data=json.loads(response.read(512*1024))
        if not _stable_tag(data):
            raise ValueError("Missing or invalid stable release tag")
        return newer(data)
    finally:
        connection.close()


def open_release(app):
    tag=newer({"tag_name":getattr(app,"new_release",None)})
    path=f"tag/{tag}" if tag else "latest"
    webbrowser.open(f"https://github.com/{REPO}/releases/{path}")

def badge(app):
    tag=getattr(app,"new_release",None)
    text=app.tr("Обновить до ","Update to ")+tag if tag else "v"+VERSION+"    •    Windows x64"
    app.version_badge.config(text=text,fg=app.update_color if tag else app.version_color,
        cursor="hand2")
    app.version_badge.bind("<Button-1>",lambda e:open_release(app))

def _set_release(app,tag):
    if getattr(app,"new_release",None)==tag:
        return
    app.new_release=tag
    if getattr(app,"preview",None):
        app.preview.next_snapshot=0
    badge(app)

def check(app):
    """Run on the Tk thread. A release check is subject to the network switch."""
    if getattr(app,"release_timer",None):
        app.root.after_cancel(app.release_timer)
    app.release_timer=app.root.after(6*3600*1000,lambda:check(app))
    if not app.cfg["network"]:
        _set_release(app,None)
        return
    if getattr(app,"checking_release",False):return
    app.checking_release=True
    queue=SimpleQueue()
    failed=object()  # None means a successful check found no update.
    def worker():
        try:
            tag=latest()
        except (OSError,ValueError,http.client.HTTPException):
            tag=failed
        queue.put(tag)
    def finish():
        if queue.empty():
            app.root.after(250,finish)
            return
        app.checking_release=False
        tag=queue.get()
        if tag is not failed and app.cfg["network"]:
            _set_release(app,tag)
    threading.Thread(target=worker,daemon=True).start()
    app.root.after(250,finish)
