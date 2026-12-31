"""Local Temple snapshots and conditional plans for future hands."""
import copy
import storage
import strategy


def snapshot(s):
    from temple import GOALS,NAMES
    def require(ok):
        if not ok:raise ValueError("Invalid Temple layout")
    def integer(x,low,high):
        return type(x) is int and low<=x<=high
    def cards(hand):
        require(isinstance(hand,list) and len(hand)<=6)
        for card in hand:
            require(isinstance(card,dict) and isinstance(card.get("k"),str) and card["k"] in NAMES)
            require(integer(card.get("exits",15),0,15))
        return [{k:c[k] for k in ("k","exits") if k in c} for c in hand]
    require(isinstance(s,dict) and s.get("goal") in GOALS)
    out={"goal":s["goal"],"hand":cards(s.get("hand"))}
    for key in ("board","tier","more"):
        if key=="more" and key not in s:continue
        row=s.get(key)
        require(isinstance(row,list) and len(row)==81)
        if key=="board":
            require(all(x is None or isinstance(x,str) and x in NAMES for x in row))
            require(row[76]=="path")
        else:require(all(integer(x,-3 if key=="more" else 0,4) for x in row))
        out[key]=row.copy()
    for key in ("unclear","lit"):
        row=s.get(key)
        require(isinstance(row,list) and len(row)<=81 and all(integer(i,0,80) for i in row))
        out[key]=row.copy()
    require(integer(s.get("unsure"),0,6))
    out["unsure"]=s["unsure"]
    exits=s.get("exits")
    require(isinstance(exits,dict) and all(k in {str(i) for i in range(81)} and integer(v,0,15) for k,v in exits.items()))
    out["exits"]=exits.copy()
    hands=s.get("stages",[])
    require(isinstance(hands,list) and len(hands)<=3)
    if hands:out["stages"]=[cards(hand) for hand in hands]
    if "snake_tip" in s:
        require(integer(s["snake_tip"],0,80) and out["board"][s["snake_tip"]])
        out["snake_tip"]=s["snake_tip"]
    return out


def layouts():
    return storage.read(storage.HOME/"temple-plans.json",{})


def save(title,state):
    plans=layouts()
    if not title.strip() or len(title)>48:raise ValueError("Invalid name")
    plans[title.strip()]=snapshot(state)
    storage.write(storage.HOME/"temple-plans.json",plans)


def restore(title):
    return snapshot(layouts().get(title))


def forecast(state,result):
    """Simulate each hand on the prior board, always continuing at its actual tip."""
    if state["goal"]!="snake" or state["unclear"] or state["unsure"] or not result["steps"]:return []
    work=copy.deepcopy(state)
    stages=[]
    for hand in state.get("stages",[]):
        if not hand:break
        work["more"]=list(result["more"])
        for step in result["steps"]:
            i=step["i"]
            card=work["hand"][step["n"]]
            work["board"][i]=card["k"]
            work["exits"][str(i)]=card.get("exits",15)
            work["more"][i]=0
            work["snake_tip"]=i
        work["lit"]=[]
        work.pop("selected_card",None)
        work["hand"]=hand
        result=strategy.route(work)
        stages.append(result)
        if not result["steps"]:break
    return stages
