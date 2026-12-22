import sys
import time
import statistics
from pathlib import Path
sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
from item_parser import parse_item
from screen_scan import match_lines
from stash_scan import detect_slots
from PIL import Image,ImageDraw

item="Item Class: Currency\nRarity: Currency\nChaos Orb\n--------\nStack Size: 7/20"
img=Image.new("RGB",(1920,1080),(18,16,14))
d=ImageDraw.Draw(img)
for i in range(24):
    x=40+i%8*60
    y=160+i//8*63
    d.rectangle((x,y,x+51,y+50),fill=(8,10,38))
def benchmark(fn,n):
    fn()
    samples=[]
    for i in range(7):
        start=time.perf_counter()
        for j in range(n):
            fn()
        samples.append((time.perf_counter()-start)*1000/n)
    return round(statistics.median(samples),4)
print("parse ms",benchmark(lambda:parse_item(item),3000))
print("detect ms",benchmark(lambda:detect_slots(img.copy()),1))
