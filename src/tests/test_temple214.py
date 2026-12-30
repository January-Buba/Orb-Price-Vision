from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock
import temple
import strategy


def layout(goal="snake"):
    return dict(temple.empty(),goal=goal,hand=[dict(k="path")]*3)


def test_strategy_comparison():
    s=layout()
    original=deepcopy(s)
    plans=temple.compare_plans(s)
    assert list(plans)==["rush","farm","money"]
    assert s==original
    for goal,plan in plans.items():
        assert plan["steps"]==strategy.route(dict(s,goal=goal))["steps"]
        assert len(plan["after"]["bonus"])==12
    s["unsure"]=1
    assert not temple.compare_plans(s)


def test_lost_card_and_loop_warnings():
    s=layout("farm")
    s["hand"]=[dict(k="path",exits=2)]*2
    choice=strategy.route(s)["choices"][0][0]
    # The second road still has an outlet further west.
    assert not choice["lost"]
    s["board"][74]="mountain"
    choice=strategy.route(s)["choices"][0][0]
    assert choice["lost"]==[1]
    assert "№2" in temple.risk(lambda a,b:a,choice)
    s=layout("farm")
    s["board"][75]=s["board"][67]="path"
    choice=next(c for c in strategy.route(s)["choices"][0] if c["i"]==66)
    assert choice["joins"]==2 and temple.risk(lambda a,b:b,choice)


def test_overlay_does_not_link_unrelated_cells():
    s=layout()
    s["spots"]=[(i%9/9,i//9/9) for i in range(81)]
    canvas=Mock()
    plan=strategy.route(s)
    temple.draw_route(canvas,s,plan,1920,1080,1)
    assert canvas.create_line.call_count==len(plan["future"])+len(plan["steps"])
    assert canvas.create_line.call_args.kwargs["dash"]
    canvas.reset_mock()
    temple.draw_route(canvas,dict(s,goal="farm"),plan,1920,1080,1)
    assert not canvas.create_line.called


def test_auto_replan_preserves_hand_changes():
    app=SimpleNamespace(update_temple=Mock())
    s=layout()
    temple.sync_scan(app,s,strategy.route(s))
    app.temple_draft["more"]=[0]*81
    moved=deepcopy(s)
    moved["board"][75]="path"
    moved["hand"].pop()
    temple.sync_scan(app,moved,strategy.route(moved))
    assert app.update_temple.call_count==2
    assert app.temple_draft["board"][75]=="path"
    app.temple_draft["board"][12]="smithy"
    temple.sync_scan(app,s,strategy.route(s))
    assert app.update_temple.call_count==2 and app.temple_draft["board"][12]=="smithy"


def test_autoscan_preserves_only_manual_tier_changes():
    app = SimpleNamespace(update_temple=Mock())
    s = layout("farm")
    s["board"][67] = "garrison"
    s["tier"][67] = 2
    plan = strategy.route(s)
    temple.sync_scan(app, s, plan)
    app.temple_draft["more"] = plan["more"].copy()
    temple.sync_scan(app, s, plan)
    assert app.update_temple.call_count == 2
    app.temple_draft["more"] = plan["more"].copy()
    app.temple_draft["more"][67] += 1
    moved = deepcopy(s)
    moved["board"][75] = "path"
    temple.sync_scan(app, moved, strategy.route(moved))
    assert app.update_temple.call_count == 2
    assert app.temple_seen == moved
    assert strategy.route(app.temple_draft)["tier"][67] == 3


def test_preview_rejects_stale_move_after_manual_edit():
    s = layout("farm")
    plan = strategy.route(s)
    assert temple.next_preview(s, dict(plan, valid=[])) is None
    i = plan["steps"][0]["i"]
    s["board"][i] = "mountain"
    assert temple.next_preview(s, plan) is None
    assert s["board"][i] == "mountain"
