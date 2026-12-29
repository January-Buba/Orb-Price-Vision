"""Read release metadata and stable version tags. Never execute or download an update."""
import http.client
import json
import os
import subprocess
from pathlib import Path
import re
import threading
from queue import SimpleQueue
import webbrowser

VERSION="2.10.0"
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

def private_latest():
    # Let Git use its own login, with interactive prompts disabled. Read only tag names.
    git=Path(os.environ["ProgramFiles"])/"Git"/"cmd"/"git.exe"
    if not git.is_file():
        return
    env=dict(os.environ,GIT_TERMINAL_PROMPT="0",GCM_INTERACTIVE="never")
    env.pop("GIT_ASKPASS",None)
    result=subprocess.run([str(git),"-c","credential.interactive=false","ls-remote","--tags","--refs",
                           f"https://github.com/{REPO}.git","refs/tags/v*"],cwd=git.parent,
                          env=env,stdin=subprocess.DEVNULL,stderr=subprocess.DEVNULL,stdout=subprocess.PIPE,
                          timeout=15,creationflags=subprocess.CREATE_NO_WINDOW)
    if not result.returncode:
        return tag_version(line.split("\trefs/tags/")[-1] for line in result.stdout.decode("utf8","replace").splitlines())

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
    return private_latest()

def badge(app):
    tag=getattr(app,"new_release",None)
    text=app.tr("Обновить до ","Update to ")+tag if tag else "v"+VERSION+"    •    Windows x64"
    app.version_badge.config(text=text,fg=app.update_color if tag else app.version_color,
        cursor="hand2")
    path=f"tag/{tag}" if tag else "latest"
    app.version_badge.bind("<Button-1>",lambda e:webbrowser.open(f"https://github.com/{REPO}/releases/{path}"))

def check(app):
    """Run on the Tk thread. A release check is subject to the network switch."""
    if getattr(app,"release_timer",None):
        app.root.after_cancel(app.release_timer)
    app.release_timer=app.root.after(6*3600*1000,lambda:check(app))
    if not app.cfg["network"]:
        return
    queue=SimpleQueue()
    def worker():
        try:
            queue.put(latest())
        except (OSError,ValueError,http.client.HTTPException,subprocess.SubprocessError):
            queue.put(None)
    def finish():
        if queue.empty():
            app.root.after(250,finish)
            return
        tag=queue.get()
        if tag and app.cfg["network"]:
            app.new_release=tag
            badge(app)
    threading.Thread(target=worker,daemon=True).start()
    app.root.after(250,finish)
