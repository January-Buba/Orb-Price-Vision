"""Read release metadata and stable version tags. Never execute or download an update."""
import http.client
import json
import re
import threading
from queue import SimpleQueue
import webbrowser

VERSION="3.0.0"
REPO="January-Buba/Orb-Price-Vision"

def newer(data):
    if not isinstance(data,dict) or data.get("draft") or data.get("prerelease"):
        return
    tag=data.get("tag_name")
    if not isinstance(tag,str) or not re.fullmatch(r"v?\d{1,6}\.\d{1,6}\.\d{1,6}",tag):
        return
    if tuple(map(int,tag.lstrip("v").split(".")))>tuple(map(int,VERSION.split("."))):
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
        if response.status==200:
            return newer(json.loads(response.read(512*1024)))
    finally:
        connection.close()
    return None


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

def check(app):
    """Run on the Tk thread. A release check is subject to the network switch."""
    if getattr(app,"release_timer",None):
        app.root.after_cancel(app.release_timer)
    app.release_timer=app.root.after(6*3600*1000,lambda:check(app))
    if not app.cfg["network"]:
        if getattr(app,"new_release",None):
            app.new_release=None
            badge(app)
        return
    if getattr(app,"checking_release",False):return
    app.checking_release=True
    queue=SimpleQueue()
    def worker():
        try:
            queue.put(latest())
        except (OSError,ValueError,http.client.HTTPException):
            queue.put(None)
    def finish():
        if queue.empty():
            app.root.after(250,finish)
            return
        app.checking_release=False
        tag=queue.get()
        if tag and app.cfg["network"]:
            app.new_release=tag
            if getattr(app,"preview",None):app.preview.next_snapshot=0
            badge(app)
    threading.Thread(target=worker,daemon=True).start()
    app.root.after(250,finish)
