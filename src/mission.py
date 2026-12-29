"""Read the two army panels on an Atlas mission, relative to their count plaques."""
from collections import Counter
import numpy as np
from army_field import Stack,templates,digits,glyph


def number(g):
    votes=Counter()
    for threshold in range(85,201,5):
        used=(g>threshold).any(0)
        cuts=np.flatnonzero(np.diff(np.r_[False,used,False]))
        text=""
        for l,r in cuts.reshape(-1,2):
            if r-l>g.shape[0]*.78:
                break
            v=glyph(g[:,l:r],threshold)
            score=(digits()@v).reshape(-1,10).max(0)
            if score.max()<.43:
                break
            text+=str(score.argmax())
        else:
            if text and len(text)<=4 and text[0]!="0":
                votes[int(text)]+=1
    if votes:
        value,n=votes.most_common(1)[0]
        if n>=3 and n*2>sum(votes.values()):
            return value


def grids(gray):
    # The upper rule of a plaque is pale, followed by a near-black row.
    p=np.pad((gray>120)&(np.roll(gray,-1,0)<55),((0,0),(1,1)))
    ys,xs=np.where(np.diff(p))
    rows={}
    for y,x,w in zip(ys[::2],xs[::2],xs[1::2]-xs[::2]):
        if .013*len(gray)<=w<=.042*len(gray):
            rows.setdefault(int(y),[]).append(int(x+w//2))
    for y,centers in rows.items():
        for j in range(len(centers)-3):
            xs=centers[j:j+4]
            pitch=(xs[-1]-xs[0])/3
            if not .045*len(gray)<pitch<.12*len(gray):continue
            if max(abs(np.diff(xs)-pitch))>2:continue
            y2=round(y+.86*pitch)
            for bottom in range(y2-2,y2+3):
                if all(any(abs(x-u)<=2 for u in rows.get(bottom,())) for x in xs):
                    yield xs,y,bottom,pitch
                    break


def card_reader(img,gray):
    troops,data=templates()
    refs=np.frombuffer(data[12000:12000+len(troops)*28*16*3],np.uint8).reshape(-1,16,28,3)
    v,u=np.indices((16,28))
    mask=(u>=2)&(u<26)&(v>0)&(v<14)&((v>=9)|(u>=10))
    refs=refs[:,mask].reshape(len(troops),-1).astype(float)
    refs-=refs.mean(1,keepdims=True)
    refs/=np.maximum(1,np.linalg.norm(refs,axis=1,keepdims=True))
    def card(x,row,p):
        width=round(.933*p)
        crop=img.crop((x-width//2,row-round(.62*width),x+width//2,row-round(.05*width)))
        vec=np.asarray(crop.convert("RGB").resize((28,16)))[mask].flatten().astype(float)
        vec-=vec.mean()
        scores=refs@vec/max(1,np.linalg.norm(vec))
        second,best=np.argsort(scores)[-2:]
        if scores[best]<.68 or scores[best]-scores[second]<.055:return
        radius=round(.155*p)
        count=number(gray[row+2:row+round(.162*p),x-radius:x+radius+1])
        return Stack(troops[best],x,row,count)
    return card


def fortress(groups):
    for xs,y,b,p in groups:
        paired=any(abs(u[0]-xs[0]-4.54*p)<.09*p and abs(v-y)<=2 for u,v,_,_ in groups)
        # With fewer than eight reserves the right grid is incomplete.
        commanders=sum(abs(u[0]-xs[0])<=2 and abs((v-y)/p-n*2.22)<.08
                       for n in (1,2,3) for u,v,_,_ in groups)
        if paired or commanders>=2:return xs,y,b,p


def reserve(img,groups=None,strict=False):
    gray=np.asarray(img.convert("L"))
    if groups is None:groups=list(grids(gray))
    left=fortress(groups)
    if not left:return None
    cols,y,b,p=left
    xs=next((u for u,v,_,_ in groups if abs(u[0]-cols[0]-4.54*p)<.09*p and abs(v-y)<=2),
            [round(x+4.54*p) for x in cols])
    if xs[-1]+.45*p>img.width:return None
    read=card_reader(img,gray)
    roster={}
    for row in range(y,img.height-round(.17*p),b-y):
        for x in xs:
            unit=read(x,row,p)
            if strict:
                # Reject partially read stacks rather than replacing a known roster.
                rim=gray[row,x-round(.115*p):x+round(.115*p)]
                if unit and (not unit.count or unit.troop["id"] in roster):return None
                if not unit and (rim>120).mean()>.75:return None
            if unit and unit.count:
                roster[unit.troop["id"]]=unit.count
    return roster if roster else None


def scan(img,groups=None):
    gray=np.asarray(img.convert("L"))
    if groups is None:groups=list(grids(gray))
    if len(groups)<2 or fortress(groups):return
    card=card_reader(img,gray)
    def read(group):
        xs,y,b,p=group
        cards=[card(x,row,p) for row in (y,b) for x in xs]
        return cards if all(cards) else None
    enemy=min(groups,key=lambda g:g[1])
    own=max(groups,key=lambda g:g[1])
    xs,y,b,p=enemy
    if own[1]<img.height*.65 or own[1]-b<2*p:return
    foes,mine=read(enemy),read(own)
    if not foes or not mine:return
    # Gold requirement text below the second row, beside the weapon icon.
    mid=round(sum(xs)/4+.14*p)
    box=(round(mid-.5*p),round(b+.92*p),round(mid+1.25*p),round(b+1.16*p))
    r,g,blue=np.asarray(img.crop(box).convert("RGB"),int).T
    siege=((r>130)&(r>=g)&(g>.65*r)&(r-blue>35)).mean()>.035
    return (mine,foes[4:]+foes[:4]),6 if siege else None,(round(xs[-1]+.42*p),round(y-1.22*p))


def visible(area,teams,grab):
    """Check the four pale plaque rims above enemy counts in a single narrow strip."""
    _,ox,oy,_,_=area
    cards=teams[1][4:8]
    pitch=(cards[-1].x-cards[0].x)/3
    radius=max(3,round(.12*pitch))
    left=cards[0].x-radius
    y=oy+cards[0].y
    strip=grab(bbox=(ox+left,y,ox+cards[-1].x+radius,y+2),
               all_screens=True,include_layered_windows=False)
    gray=np.asarray(strip.convert("L"))
    edge=(gray[0]>120)&(gray[1]<55)
    return sum(edge[c.x-left-radius:c.x-left+radius].mean()>.75 for c in cards)>=3
