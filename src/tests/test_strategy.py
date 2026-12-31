from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PIL import Image,ImageDraw
import strategy
import temple
import workshop
import army_field


def test_temple():
    state=temple.empty()
    state["board"][49]="architect"
    state["hand"]=[{"k":"path"}]*2
    result=strategy.route(state)
    assert result["aims"][0]["what"]=="architect"
    assert [s["i"] for s in result["steps"]]==[67,58]
    state["hand"]=[{"k":"key"}]
    state["lit"]=[75]
    assert strategy.route(state)["steps"][0]["i"]==75
    state["board"][75]="key"
    state["hand"]=[]
    assert strategy.route(state)["aims"][0]["what"]=="key"


def test_scanner():
    img=Image.new("RGB",(2560,1440))
    assert strategy.scan(img.copy()) is None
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
    s=strategy.scan(img)
    assert s and s["board"][76]=="path" and s["board"][49]=="architect"
    assert s["hand"][0]["k"]=="garrison"
    assert len(s["spots"])==81


def test_simulation():
    units=workshop.data()["troops"]
    side=[army_field.Stack(u,0,0,n) for u,n in zip(units,[702,134,786,173,997,305,27,1037])]
    result=strategy.battle([side,side[::-1]])
    assert sorted(result["order"])==list(range(8))
    assert 0<=result["win"]<=1 and result["played"]>=160


def test_dynamo_needs_facing_corridor():
    state=temple.empty()
    for i in [67,58,49]:
        state["board"][i]="path"
    state["hand"]=[{"k":"generator"}]
    state["exits"]["49"]=6
    assert 48 not in strategy.route(state)["valid"][0]
    state["exits"]["49"]=14
    assert 48 in strategy.route(state)["valid"][0]


def test_snake_turns_at_edge():
    state=temple.empty()
    state.update(goal="snake",hand=[{"k":"path"}]*6)
    result=strategy.route(state)
    assert [s["i"] for s in result["steps"]]==[75,74,73,72,63,54]
    assert temple.next_goal("money")=="snake"
    assert temple.next_goal("snake")=="rush"


def test_future_snake():
    state=temple.empty()
    state.update(hand=[{"k":"path"}]*6)
    assert not strategy.route(state)["future"]
    state["goal"]="snake"
    result=strategy.route(state)
    path=[76]+[step["i"] for step in result["steps"]]
    assert len(result["future"])==18
    for i in result["future"]:
        assert i not in path
        assert [j for j in path if abs(j//9-i//9)+abs(j%9-i%9)==1]==[path[-1]]
        path.append(i)


def test_reserve_and_guard():
    side=[army_field.Stack(u,0,0,100) for u in list(workshop.data()["troops"])[:8]]
    reserve=[army_field.Stack(side[0].troop,0,0,1500)]
    result=strategy.battle([side,side[::-1]],6,reserve)
    for plan in result["plans"]:
        assert plan["order"][6]==-2
        assert 0<=plan["guard_win"]<=plan["win"] and "engine_loss" not in plan
        assert all(-2<=n<=8 for n in plan["order"])
    guard=next(p for p in result["plans"] if p["mode"]=="guard")
    assert guard["order"][2]>=0
    assert guard["guard_win"]>=result["guard_win"]
    normal=strategy.battle([side,side])
    assert all(p["mode"]!="guard" and p["guard_win"] is None for p in normal["plans"])


def test_old_siege_settings_ignored():
    import preferences
    cfg=preferences.clean({"siege_model":{"hp":500,"damage":20},"auto_mission":True})
    assert "siege_model" not in cfg and cfg["auto_mission"]


def test_rush_cycle():
    s=dict(temple.empty(),goal="rush",hand=[{"k":"path"}]*4)
    assert not strategy.route(s)["steps"]
    s["board"][74]="architect"
    first=strategy.route(s)
    assert [a["what"] for a in first["aims"]]==["architect"]
    assert [step["i"] for step in first["steps"]]==[75]
    s["board"][75]="path"
    assert not strategy.route(s)["steps"]
    s["board"][78]="key"
    plan=strategy.route(s)
    assert [a["what"] for a in plan["aims"]]==["key"]
    assert plan["steps"][0]["i"]==77
    s["board"][77]="path"
    linked=strategy.route(s)
    assert [a["what"] for a in linked["aims"]]==["key","atziri"]
    assert "Атзири" in temple.objective(lambda r,e:r,s,linked)
    s["board"][78]=None
    reset=strategy.route(s)
    assert [a["what"] for a in reset["aims"]]==["architect"]
    assert not reset["steps"]


def test_rush_h2_bridge_from_live_console():
    s=dict(temple.empty(),goal="rush")
    for i,mask in {11:14,12:10,13:15,22:7,31:15,40:15,49:15,58:15,67:15,76:15}.items():
        s["board"][i]="path"
        s["exits"][str(i)]=mask
    s["board"][16]="architect"
    s["board"][32]="thaumaturge"
    s["board"][41]="alchemy"
    s["hand"]=[dict(k="path",exits=3)]+[dict(k=k) for k in
        ("commander","garrison","spymaster","golem","sacrificial")]
    plan=strategy.route(s)
    assert [m["i"] for m in plan["steps"]]==[14,15]
    assert [m["progress"][0]["after"] for m in plan["steps"]]==[1,0]
    assert plan["steps"][-1]["trail"][-3:]==[14,15,16]
    for goal in ("farm","money"):
        assert not strategy.route(dict(s,goal=goal))["aims"]
    s["hand"]=s["hand"][:1]
    assert not strategy.route(s)["steps"]
