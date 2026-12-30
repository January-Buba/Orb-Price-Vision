"""Panel geometry and price matching on one captured frame."""
import numpy as np
from PIL import Image
import screen_scan as sc
import stash_scan as s

TITLES={"stash":("STASH","ТАЙНИК"),"inventory":("INVENTORY","ИНВЕНТАРЬ")}
# The Russian OCR engine mixes Latin and Cyrillic letters that look the same.
_LOOKALIKES=str.maketrans("АВЕКМНОРСТХ","ABEKMHOPCTX")


def _axis(profile, start, pitch, count):
    # Thin gold lines separate dark cells. Find a regular train of peaks.
    d=max(2,round(pitch*.07))
    contrast=profile-(np.roll(profile,d)+np.roll(profile,-d))/2
    contrast=np.maximum.reduce([np.roll(contrast,k) for k in (-1,0,1)])
    origins=np.arange(round(start-.7*pitch),round(start+.7*pitch))
    steps=np.arange(pitch*.96,pitch*1.04,.2)
    positions=np.rint(origins[:,None,None]+steps[None,:,None]*np.arange(1,count)).astype(int)
    scores=contrast[positions.clip(0,len(profile)-1)].clip(0,55)
    strength=scores.mean(2)
    i,j=np.unravel_index(strength.argmax(),strength.shape)
    if strength[i,j]<12 or (scores[i,j]>9).sum()<count*.56:
        return None
    peaks=positions[i,j]
    offsets=np.arange(-2,3)
    raw=profile[(peaks[:,None]+offsets).clip(0,len(profile)-1)]
    good=scores[i,j]>9
    step,origin=np.polyfit(np.arange(1,count)[good],(peaks+offsets[raw.argmax(1)])[good],1)
    return origin,step


def title_boxes(size):
    """Header plates of the left (stash) and right (inventory) panels, px."""
    w,h=size
    # Panels scale with height and are flush with the screen edges.
    return {name:(round(cx-.12*h),round(.043*h),round(cx+.12*h),round(.087*h))
            for name,cx in (("stash",.309*h),("inventory",w-.309*h))}


def title_matches(name,text):
    def plain(value):
        return "".join(ch for ch in value.upper().translate(_LOOKALIKES) if ch.isalpha())
    # Compare word by word, "Guild Stash" is a stash too.
    return any(sc._edit_distance(plain(word),plain(title))<=len(title)//5
               for word in text.split() for title in TITLES[name])


def window_titles(img):
    """Read both header plates: {"stash": (text, known), "inventory": ...}.

    known: True = this title, False = no such title, None = a gold plate
    is there but could not be read, so the grids have to decide."""
    if not hasattr(img,"crop"):
        return {name:("",False) for name in TITLES}
    found={}
    for name,box in title_boxes(img.size).items():
        crop=img.crop(box)
        text,known="",False
        try:
            # One size can come back empty on a clean title, so try a second.
            for height in (100,80):
                gray=crop.convert("L").resize((round(crop.width*height/crop.height),height),Image.Resampling.LANCZOS)
                text=" ".join(sc.ocr_image(gray.convert("RGB"))) or text
                known=title_matches(name,text)
                if known:
                    break
        except Exception as e:  # noqa: BLE001 - no OCR: the grids decide
            print(f"[title] {name} header OCR failed: {e!r}")
        if not known and sum(ch.isalpha() for ch in text)<4:
            r,g,b=np.asarray(crop,dtype=np.int16)[:,:,:3].transpose(2,0,1)
            if ((r>175)&(g>133)&(g>b+24)).mean()>.15:
                known=None
        found[name]=(text,known)
    return found


def ritual_grid(img):
    if not hasattr(img,"crop"):
        return
    w,h=img.size
    if min(w,h)<200:
        return
    # The golden Favours title is centred 2.15 cells above the grid.
    # Work with a scaled header to avoid language and aspect ratio assumptions.
    shrink=max(1,round(h/480))
    header=img.crop((0,0,min(w,round(.74*w)) if w>h*1.4 else w,round(h*.32)))
    r,g,b=np.asarray(header.reduce(shrink),dtype=np.int16)[:,:,:3].transpose(2,0,1)
    gold=(r>175)&(g>133)&(g>b+24)
    for x0,y0,x1,y1,area in sorted(s._label_components(s._binary_closing(gold,5)),key=lambda z:-z[4])[:6]:
        if (x1-x0)*shrink<h*.115 or x1-x0<2*(y1-y0):
            continue
        cx=(x0+x1)*shrink/2
        cy=(y0+y1)*shrink/2
        # Stash and other side panels have the same cells, but their plate is at the very top (.065h, Favours .14h).
        if w>h*1.4 and cy<.12*h:
            continue
        pitch=h*70/1440 if w>h*1.4 else min(w/14,h/14)
        if cx<5.4*pitch or cx+5.4*pitch>w:
            continue
        # The crop case also permits screenshots clipped around the window.
        pitches=[pitch] if w>h*1.4 else np.arange(.8*pitch,1.08*pitch,pitch*.05)
        for p in pitches:
            y=cy+2.15*p
            if y+9*p>=h:
                continue
            panel=np.asarray(img.getchannel('R'))
            rows=panel[:,round(cx-3*p):round(cx+5*p)].mean(1)
            ay=_axis(rows,y,p,10)
            if not ay:
                continue
            top,dy=ay
            cols=panel[round(top+.1*dy):round(top+9.9*dy)].mean(0)
            ax=_axis(cols,cx-6*dy,dy,12)
            if not ax:
                continue
            left,dx=ax
            if abs(dx-dy)>.035*dy or abs(left+6*dx-cx)>.45*dx:
                continue
            # The black tribute counter separates the roll and hourglass controls.
            strip=panel[round(top-1.1*dy):round(top-.38*dy),round(left+3*dx):round(left+9*dx)]
            if strip.size and np.mean(strip<30)>.60:
                return left,top,dx,dy


def stash_evidence(img):
    if not hasattr(img,"crop"):
        return True
    h=img.height
    a=np.asarray(img.crop((0,round(.11*h),round(.604*h),round(.71*h))))
    r,g,b=a[:,:,:3].transpose(2,0,1)
    # Check for genuine navy cell interiors, not just blue-grey scenery.
    blue=(r<15)&(g<16)&(b>21)&(b<54)
    dark=(r<14)&(g<14)&(b<14)
    return blue.mean()>.001 or dark.mean()>.31


def _add(slots,rect,name,score,lookup,count=1,unique=False):
    if not s.trusted_currency(name,score):
        return
    unit=lookup(name)
    if unit is None:
        return
    slots.append(dict(rect=rect,name=str(name),count=count,unit_value=unit,
                      total=unit*count,score=float(score),unique=unique,inferred=False))


def _summary(slots):
    items={}
    for slot in slots:
        entry=items.setdefault(slot["name"],dict(slot,count=0,total=0))
        entry["count"]+=slot["count"]
        entry["total"]+=slot["total"]
    return dict(matches=sorted(items.values(),key=lambda m:-m["total"]),slots=slots,
                total_value=sum(m["total"] for m in slots),unmatched_cells=0,
                occupied_cells=len(slots),unrecognized_rects=[])


def redemption_hit(crop,matrix,indices,w,h):
    """Compare visible artwork when a deferred reward has a bright seal."""
    if len(indices)<2:
        return
    a=np.asarray(crop.resize((32,32))).mean(2)
    y,x=np.indices(a.shape)
    visible=(x>2)&(x<29)&(y>2)&(y<29)&((x<32-15/w)|(y<32-15/h))
    if w==h==1:
        visible[:10,:12]=False
    templates=matrix[indices].reshape(-1,32,32,3).mean(3)
    masks=[visible]
    if w*h>1:
        # Empty sockets are drawn over the centre of individual cells.
        radius=((x+.5)*w%32-16)**2+((y+.5)*h%32-16)**2
        masks.append(visible & (radius>13**2))
    for mask in masks:
        target=a[mask]
        target-=target.mean()
        if target.std()<8:
            continue
        refs=templates[:,mask]
        refs-=refs.mean(1,keepdims=True)
        scores=(refs@target)/(np.linalg.norm(refs,axis=1)*np.linalg.norm(target)+1e-8)
        second,first=np.argsort(scores)[-2:]
        if scores[first]>=.76 and scores[first]-scores[second]>=.14:
            return indices[first],float(scores[first])


def ritual_prices(img,grid,names,matrix,meta,lookup):
    x,y,dx,dy=grid
    bounds=lambda i,j:(round(x+i*dx),round(y+j*dy))
    import native_scan
    rectangles=[(*bounds(i+.05,j+.05),*bounds(i+.95,j+.95)) for j in range(10) for i in range(12)]
    flags=native_scan.occupied(img,rectangles)
    occupied=set()
    for j in range(10):
        for i in range(12):
            if flags is not None:
                if flags[j*12+i]:
                    occupied.add((i,j))
                continue
            cell=np.asarray(img.crop(rectangles[j*12+i]))
            if (cell.max(axis=2)>30).mean()>.04 or (cell[:,:,2]>21).mean()>.25:
                occupied.add((i,j))
    footprints={(m.get("w",1),m.get("h",1)) for m in meta if m['category'].startswith("Unique")}
    single=[k for k,m in enumerate(meta) if not m['category'].startswith("Unique")]
    omens=[k for k in single if str(names[k]).startswith("Omen of ")]
    singles=[k for k,m in enumerate(meta) if (m.get("w",1),m.get("h",1))==(1,1)]
    choices=[]
    sealed=set()
    for i,j in occupied:
        corner=np.asarray(img.crop((*bounds(i+.58,j+.58),*bounds(i+1,j+1))))
        red,green,blue=corner[:,:,:3].T
        if ((red>150)&(green>100)&(blue<red*.72)).mean()>.12:
            sealed.add((i,j))
    # Batch crops by footprint. The template matrix is shared by all trials.
    for w,h in sorted(footprints|{(1,1)}):
        trials=[]
        for i,j in sorted(occupied):
            cells={(a,b) for a in range(i,i+w) for b in range(j,j+h)}
            if cells<=occupied:
                l,t=bounds(i,j)
                r,b=bounds(i+w,j+h)
                trials.append((cells,(l,t,r-l,b-t)))
        if not trials:
            continue
        crops=[img.crop((l+k,t+k,l+width-k,t+height-k))
               for _,(l,t,width,height) in trials for k in (0,1,2)]
        if sealed:
            ids=[k for k,m in enumerate(meta) if (m.get("w",1),m.get("h",1))==(w,h)]
            for idx,(cells,rect) in enumerate(trials):
                if max(cells) not in sealed:
                    continue
                hit=redemption_hit(crops[3*idx],matrix,ids,w,h)
                if hit:
                    k,score=hit
                    choices.append((score,cells,rect,names[k],meta[k]["category"].startswith("Unique")))
        if w==h==1 and single:
            single_names=[names[j] for j in single]
            subset=matrix[single]
            pairs=[(i,c) for i,cell in enumerate(crops[::3]) for c in s._cell_crops(cell)]
            scores=s._full_vectors([cell for _,cell in pairs]) @ subset.T
            best={}
            for (i,_),row in zip(pairs,scores):
                score=float(row.max())
                if score>best.get(i,(s.MATCH_THRESHOLD,None))[0]+.005:
                    candidates=[single_names[j] for j in np.flatnonzero(row>=score-.005)]
                    best[i]=(score,s._resolve_tier(candidates,crops[3*i]))
            for i,(score,name) in best.items():
                choices.append((score,*trials[i],name,False))
        threshold,margin=s._unique_bar((w,h),dy)
        if (w,h)==(1,2):
            threshold,margin=.48,.27
        hits=s._unique_best_batch(crops,names,meta,(w,h))
        for i,(cells,rect) in enumerate(trials):
            for hit in hits[i*3:i*3+3]:
                if not hit:
                    continue
                if hit[1]>=threshold and hit[1]-hit[2]>=margin:
                    choices.append((hit[1],cells,rect,hit[0],True))
                elif w*h>=4 and hit[1]>.84 and hit[1]-hit[2]>.10:
                    candidate=s.match_cell(crops[i*3],names,matrix,threshold=.83)
                    if candidate and candidate[0]==hit[0]:
                        choices.append((hit[1],cells,rect,hit[0],True))
                        break
    slots=[]
    for score,cells,rect,name,unique in sorted(choices,key=lambda a:-a[0]):
        if not cells<=occupied or not s.trusted_currency(name,score):
            continue
        occupied-=cells
        count=1
        if not name.startswith("Omen of ") and s._needs_count(name, unique, meta):
            l,t,w,h=rect
            count=s.read_stack_count(img.crop((l,t,l+w,t+h))) or 1
        _add(slots,rect,name,score,lookup,count,unique=unique)
    # Deferred items lose colour and carry a seal. Require agreement of
    # interior luminance and horizontal edges, ignoring borders and the seal.
    for w,h in sorted(footprints,key=lambda p:-p[0]*p[1]):
        if w*h<2:
            continue
        indices=[k for k,m in enumerate(meta) if (m.get("w"),m.get("h"))==(w,h)
                 and m["category"].startswith("Unique")]
        for i,j in sorted(occupied):
            cells={(a,b) for a in range(i,i+w) for b in range(j,j+h)}
            if not cells<=occupied:
                continue
            l,t=bounds(i,j)
            r,b=bounds(i+w,j+h)
            hit=dim_gear(img.crop((l,t,r,b)),names,matrix,indices)
            if hit:
                _add(slots,(l,t,r-l,b-t),*hit,lookup,unique=True)
                occupied-=cells
    # A seal hides part of a deferred accessory. Only try remaining cells,
    # after larger equipment has claimed all its tiles.
    accessories=[k for k in singles if meta[k]["category"]=="UniqueAccessories"]
    # Search only uncovered cells for dimmed or partly covered art.
    for i,j in sorted(occupied):
        l,t=bounds(i,j)
        r,b=bounds(i+1,j+1)
        rect=(l,t,r-l,b-t)
        hit=omen_hit(img,rect,names,matrix,omens) if omens else None
        if not hit and accessories:
            hit=dim_accessory(img.crop((l,t,r,b)),names,matrix,accessories,singles)
            if hit:
                _add(slots,rect,*hit,lookup,unique=True)
                continue
        if not hit and singles:
            for offset in (0,1,-1):
                crop=img.crop((l+offset,t+offset,r+offset,b+offset))
                ranked=art_score(crop,names,matrix,singles,18)
                if len(ranked)>1 and ranked[0][0]>.82 and ranked[0][0]-ranked[1][0]>.16:
                    hit=ranked[0][1],ranked[0][0]
                    break
        if hit:
            _add(slots,rect,hit[0],hit[1],lookup)
    return _summary(slots)


def dim_accessory(crop,names,matrix,accessories,singles):
    # Require agreement on edges and brightness, then reject lookalikes
    # from other categories before assigning a price.
    hit=dim_gear(crop,names,matrix,accessories)
    if hit:
        ranked=art_score(crop,names,matrix,singles,30)
        if ranked[0][1]==hit[0] and ranked[0][0]-ranked[1][0]>=.075:
            return hit


def dim_gear(crop,names,matrix,indices):
    if len(indices)<2:
        return
    rgb=np.asarray(crop.resize((32,32))).astype(np.float32)
    if (rgb.max(2)>115).mean()>.04:
        return
    shape=art_score(crop,names,matrix,indices,30)
    if shape[0][0]<.59 or shape[0][0]-shape[1][0]<.075:
        return
    def edges(a):
        return np.diff(a,axis=2)[:,2:26,2:-2].reshape(len(a),-1)
    target=edges(rgb[None,:,:,1])[0]
    templates=edges(matrix[indices].reshape(-1,32,32,3).mean(3))
    scores=(templates@target)/(np.linalg.norm(templates,axis=1)*np.linalg.norm(target)+1e-8)
    a,b=np.argsort(scores)[-2:]
    if scores[b]>.29 and scores[b]-scores[a]>.08 and names[indices[b]]==shape[0][1]:
        return shape[0][1],shape[0][0]


_art_cache={}

def art_score(crop,names,matrix,indices,bottom=25):
    # Preserve the central details of dimmed rewards. Exclude the count,
    # lower-right deferral emblem and bottom label from the comparison.
    a=np.asarray(crop.resize((32,32))).mean(2)
    mask=np.ones((32,32),bool)
    mask[:11,:14]=False
    mask[18:,19:]=False
    mask[bottom:]=False
    mask[:2]=mask[:,:2]=mask[:,-2:]=False
    v=a[mask]
    v=v-v.mean()
    key=(tuple(indices),bottom)
    cached=_art_cache.get(key)
    if cached is None or cached[0] is not matrix:
        templates=matrix[indices].reshape(-1,32,32,3).mean(3)[:,mask]
        templates-=templates.mean(1,keepdims=True)
        cached=(matrix,templates,np.linalg.norm(templates,axis=1))
        if len(_art_cache)>=6:
            _art_cache.clear()
        _art_cache[key]=cached
    _,templates,norms=cached
    scores=(templates@v)/(norms*np.linalg.norm(v)+1e-8)
    return sorted(((round(float(sc),4),str(names[j])) for j,sc in zip(indices,scores)),reverse=True)

def omen_hit(img,rect,names,matrix,indices):
    x,y,w,h=rect
    best={}
    for dx in (-1,0,1,2):
        for dy in (-1,0,1,2):
            crop=img.crop((x+dx,y+dy,x+w+dx,y+h+dy))
            for score,name in art_score(crop,names,matrix,indices)[:2]:
                best[name]=max(best.get(name,0),score)
    ranked=sorted(best.items(),key=lambda z:-z[1])
    if len(ranked)>1 and ranked[0][1]>.79 and ranked[0][1]-ranked[1][1]>.032:
        return ranked[0]


def fragment_prices(img,result,names,matrix,meta,lookup,pitch=None):
    """Recover especially wide and number-obscured cells on the fragments tab."""
    p=pitch or img.height*70/1440
    region=img.crop((0,0,min(img.width,round(12.5*p)),min(img.height,round(15*p))))
    boxes=s._label_components(s._binary_closing(s._navy_mask(region),5))
    slots=list(result["slots"]) if result else []
    by_name={name:j for j,name in enumerate(names)}
    for l,t,r,b,area in boxes:
        w,h=r-l,b-t
        if not .88*p<h<1.12*p or area<.36*w*h:
            continue
        rect=l,t,w,h
        crop=region.crop((l,t,r,b))
        count=s.read_stack_count(crop)
        if not count:
            continue
        if 1.86*p<w<2.14*p and "Head of the King" in by_name:
            name="Head of the King"
            try:
                with Image.open(s.ICONS_DIR/meta[by_name[name]]["file"]) as source:
                    art=source.convert("RGBA")
            except OSError:
                continue
            art.thumbnail((w,h),Image.Resampling.LANCZOS)
            bg=Image.new("RGBA",(w,h),(8,10,38,255))
            bg.alpha_composite(art,((w-art.width)//2,(h-art.height)//2))
            score=s._to_vector(bg.convert("RGB"))@s._to_vector(crop)
            if score<.82:
                continue
        elif .9*p<w<1.1*p and count>1 and "Call of the Shadows" in by_name and art_score(
                crop,names,matrix,[by_name["Call of the Shadows"]],bottom=18)[0][0]>.89:
            name="Call of the Shadows"
            score=art_score(crop,names,matrix,[by_name[name]],bottom=18)[0][0]
        elif .9*p<w<1.1*p and "Breach Splinter" in by_name:
            name="Breach Splinter"
            a=np.asarray(crop,dtype=np.int16)
            if ((a[:,:,0]>95)&(a[:,:,0]>a[:,:,1]*2)&(a[:,:,2]>45)).mean()<.015:
                continue
            score=float(matrix[by_name[name]]@s._to_vector(crop))
            if score<.61:
                continue
        else:
            continue
        if lookup(name) is None:
            continue
        slots=[m for m in slots if not m.get("rect") or s._rect_overlap(m["rect"],rect)<.45]
        _add(slots,rect,name,score,lookup,count)
    if not slots or (result and slots==result["slots"]):
        return result
    updated=_summary(slots)
    if result:
        updated["unrecognized_rects"]=[r for r in result["unrecognized_rects"]
             if not any(s._rect_overlap(r,m["rect"])>.45 for m in slots if m.get("rect"))]
        updated["unmatched_cells"]=len(updated["unrecognized_rects"])
    return updated

