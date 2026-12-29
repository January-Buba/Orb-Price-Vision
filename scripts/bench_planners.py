import sys,time,statistics,json,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import strategy, temple, army_field as a, workshop
from PIL import Image,ImageDraw
units=workshop.data()["troops"]
side=[a.Stack(u,0,0,n) for u,n in zip(units,[702,134,786,173,997,305,27,1037])]
state=temple.empty()
state["board"][49]="architect"
state["hand"]=[{"k":"path"}]*2
img=Image.new("RGB",(2560,1440))
h=img.height
sx,sy=.04836*h,.04142*h
x,y=1280-4*sx,.6484*h
def mark(k,cx,cy):
    icon=strategy.icon(k).resize((55,55))
    img.paste(icon,(round(cx-27.5),round(cy-27.5)),icon)
mark("atziri",x+9*sx,y-9*sy)
mark("architect",x+3*sx,y-3*sy)
mark("garrison",h*.2624,h*.4862)
ImageDraw.Draw(img).rectangle((x-32,y-30,x+32,y+30),(105,78,35))
for name,fn in [("battle",lambda:strategy.battle([side,side[::-1]])),("route",lambda:strategy.route(state)),("scan",lambda:strategy.scan(img))]:
    times=[]
    for i in range(8):
        start=time.perf_counter()
        result=fn()
        times.append(round((time.perf_counter()-start)*1000,3))
        if not i:first=result
        assert first==result
    print(name,times[0],statistics.median(times[1:]),hashlib.sha256(json.dumps(first,sort_keys=True).encode()).hexdigest()[:12])
