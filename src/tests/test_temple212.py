from copy import deepcopy
import pytest
import storage
import strategy
import temple
import temple_plans as plans


def snake():
    return dict(temple.empty(),goal="snake",hand=[{"k":"path"}]*6,
                stages=[[{"k":"path"}]*6 for _ in range(3)])


def test_four_hands_one_chain():
    state=snake()
    original=deepcopy(state)
    result=strategy.route(state)
    stages=plans.forecast(state,result)
    assert state==original and len(stages)==3
    cells=[76]
    for stage in [result]+stages:
        assert len(stage["steps"])==6
        for step in stage["steps"]:
            i=step["i"]
            assert i not in cells
            assert [j for j in cells if abs(i%9-j%9)+abs(i//9-j//9)==1]==[cells[-1]]
            cells.append(i)


def test_impossible_hand_stops_forecast():
    state=snake()
    state["stages"][0]=[{"k":"path","exits":0}]
    result=strategy.route(state)
    stages=plans.forecast(state,result)
    assert len(stages)==1 and not stages[0]["steps"]
    state["unsure"]=1
    assert not plans.forecast(state,result)


def test_blocked_cells_and_upgrade():
    state=dict(temple.empty(),hand=[{"k":"generator"}],goal="farm")
    state["board"][67]="path"
    state["exits"]["67"]=6
    result=strategy.route(state)
    reasons=result["blocked"][0]
    assert reasons[66]=="outlet" and reasons[67]=="occupied" and reasons[0]=="isolated"
    assert reasons[68]==""
    assert result["before"]["rooms"]==0 and result["after"]["linked"]==1
    assert result["after"]["bonus"]!=result["before"]["bonus"]
    assert temple.restriction(lambda ru,en:ru,state,result,0,66)


def test_snapshot_roundtrip_and_preview(tmp_path,monkeypatch):
    monkeypatch.setattr(storage,"HOME",tmp_path)
    state=snake()
    state["hand"]=state["hand"][:1]
    draft=temple.next_preview(state,strategy.route(state))
    assert len(draft["stages"])==2 and len(draft["hand"])==6
    assert draft["snake_tip"]==75
    draft.update(prices={"temp":1},spots=[[1,1]])
    plans.save("После поворота",draft)
    restored=plans.restore("После поворота")
    assert restored==plans.snapshot(draft) and "prices" not in restored and "spots" not in restored
    assert strategy.route(restored)["steps"][0]["i"]==74
    for _ in range(18):
        restored=temple.next_preview(restored,strategy.route(restored))
        assert restored is not None
    assert not restored["hand"] and not restored["stages"]
    plans.save("Другой",state)
    assert len(plans.layouts())==2
    for changes in ({"board":[]},{"unclear":[999]},{"tier":[-1]*81},{"hand":[{"k":"?"}]},{"snake_tip":100}):
        with pytest.raises(ValueError):plans.snapshot(dict(draft,**changes))


def test_autoscan_only_visible_console(monkeypatch):
    from unittest.mock import Mock
    from types import SimpleNamespace
    import live_scan as live
    import preferences
    cfg=preferences.clean({})
    assert not cfg["auto_temple"]
    cfg["auto_temple"]=True
    app=SimpleNamespace(cfg=cfg,ninja=SimpleNamespace(_cache=None),root=Mock(),
                        _busy=False,_stash_scanning=False,_scanning=False)
    app.root.winfo_ismapped.return_value=False
    scanner=live.LiveScan(app)
    scanner.view=Mock()
    area=(1,0,0,1920,1080)
    monkeypatch.setattr(live,"game_rect",lambda:area)
    monkeypatch.setattr(live.desktop,"alt_held",lambda:False)
    worker=Mock()
    monkeypatch.setattr(live.threading,"Thread",worker)
    draw=Mock()
    monkeypatch.setattr(temple,"draw",draw)
    scanner.tick()
    worker.return_value.start.assert_called_once()
    state=snake()
    result=("temple",state,strategy.route(state))
    for _ in range(2):
        scanner.pending.put((scanner.epoch,result))
        scanner.tick()
    assert draw.call_count==1 and scanner.shown==result
    scanner.pause()
    scanner.pending.put((scanner.epoch,result))
    scanner.tick()
    assert draw.call_count==1 and scanner.shown is None
    scanner.pending.put((scanner.epoch,None))
    scanner.tick()
    scanner.pending.put((scanner.epoch,result))
    scanner.tick()
    assert draw.call_count==2
    scanner.pending.put((scanner.epoch,None))
    scanner.tick()
    assert scanner.shown is None


def test_snake_opening_restricts_choices_and_preserves_other_modes():
    state=snake()
    state["hand"]=[{"k":"path"}]
    plan=strategy.route(state)
    assert {c["i"] for c in plan["choices"][0]}=={75,77}
    assert plan["blocked"][0][67]=="snake_start"
    state["hand"]=[{"k":"path","exits":4}]
    assert not strategy.route(state)["steps"]
    state["board"][49]="architect"
    for goal in ("rush","farm","money"):
        state["goal"]=goal
        assert strategy.route(state)["steps"][0]["i"]==67


def test_snake_mirrored_start_and_continuation():
    state=snake()
    state["hand"][0]["exits"]=8
    state["hand"]=state["hand"][:1]
    result=strategy.route(state)
    assert result["steps"][0]["i"]==77
    state["board"][77]="path"
    state["hand"]=[{"k":"path"}]*5
    assert [s["i"] for s in strategy.route(state)["steps"]]==[78,79,80,71,62]


def test_snake_ignores_existing_middle_spine_and_continues_side():
    state=snake()
    for i in range(13,76,9):
        state["board"][i]="path"
    state["hand"]=[{"k":"synthflesh"},{"k":"path","exits":12},{"k":"commander"},
                   {"k":"alchemy"},{"k":"golem"},{"k":"armoury"}]
    plan=strategy.route(state)
    assert {i for cells in plan["valid"] for i in cells}=={75,77}
    assert plan["steps"][0]["i"] in (75,77)
    for start,next_cell in ((75,74),(77,78)):
        current=deepcopy(state)
        current["board"][start]="path"
        current["hand"]=[{"k":"path"}]*3
        assert strategy.route(current)["steps"][0]["i"]==next_cell


def test_lab_uses_game_mask_not_adjacent_transcendent_rooms():
    s=temple.empty()
    s.update(goal="money",hand=[dict(k="synthflesh")])
    for i in [13,22,31,32,40,49,58,67]:
        s["board"][i]="path"
    for i,k in {3:"alchemy",4:"armoury",5:"synthflesh",6:"transcendent",11:"commander",
                12:"armoury",14:"transcendent",20:"garrison",21:"armoury",23:"golem",
                33:"architect",34:"key",39:"golem"}.items():
        s["board"][i]=k
    cells={30,41,48,50,57,59,66,68,75,77}
    assert set(strategy.route(s)["valid"][0])==cells
    s.update(lit=sorted(cells),selected_card=0)
    plan=strategy.route(s)
    assert plan["steps"][0]["i"] in cells
    assert plan["blocked"][0][15]=="unlit"
    s["hand"].insert(0,dict(k="path"))
    s.update(selected_card=1,lit=[50])
    plan=strategy.route(s)
    assert plan["steps"][0]["n"]==1 and plan["steps"][0]["i"]==50
    assert plan["valid"][1]==[50] and len(plan["valid"][0])>1
    assert "selected_card" not in temple.next_preview(s,plan)
    s["lit"]=[]
    assert not strategy.route(s)["steps"]
