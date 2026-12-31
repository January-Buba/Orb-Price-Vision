from types import SimpleNamespace
from unittest.mock import Mock, patch
import pytest
import strategy
import temple
import overlay
import preview_desktop


def test_routes_on_scanned_layout():
    state=temple.empty()
    for i,mask in {11:14,12:10,13:15,20:9,22:7,31:15,40:15,49:15,58:15,67:15,76:15}.items():
        state["board"][i]="path"
        state["exits"][str(i)]=mask
    state["board"][16]="architect"
    state["board"][29]="spymaster"
    state["tier"][29]=3
    state["board"][42]="key"
    state["hand"]=[dict(k="path",exits=7),dict(k="thaumaturge"),dict(k="alchemy"),
                   dict(k="garrison"),dict(k="sacrificial"),dict(k="path",exits=3)]
    for goal in temple.GOALS:
        plan=strategy.route(dict(state,goal=goal))
        built={i for i,k in enumerate(state["board"]) if k}
        assert plan["steps"]
        for step in plan["steps"]:
            assert step["i"] not in built
            built.add(step["i"])
            trail=step["trail"]
            assert trail and trail[0]==76 and set(trail)<=built
            for a,b in zip(trail,trail[1:]):
                assert abs(a%9-b%9)+abs(a//9-b//9)==1
        if goal=="rush":
            assert plan["steps"][0]["trail"][-1]==42
        if goal=="snake":
            assert plan["steps"][0]["i"] in (75,77)
            assert "D9" in temple.objective(lambda r,e:r,dict(state,goal=goal),plan)


def test_temple_uncertainty_hides_trail():
    canvas=Mock()
    temple.draw_route(canvas,{"goal":"rush","unsure":1},{"goal":"rush","steps":[{"trail":[76,67]}]},100,100,1)
    canvas.create_line.assert_not_called()
    assert "Тупик" in temple.risk(lambda a,b:a,{"dead_end":True})


@pytest.mark.parametrize("status,did,expected",[("online",True,"Цены обновлены"),
    ("partial",True,"частично"),("offline",True,"Нет связи"),("online",False,"Недавно")])
def test_refresh_without_popup(status,did,expected):
    client=Mock(enabled=True,_refreshing=False,fetched_at=1,status=status)
    client.refresh.return_value=(SimpleNamespace(fetched_at=2,rates={},categories={}),did)
    app=Mock(ninja=client,page=0,tr=lambda a,b:a)
    app.root.after=lambda delay,fn,*args:fn(*args)
    with patch.object(overlay.threading,"Thread",side_effect=lambda target,daemon:SimpleNamespace(start=target)):
        overlay.Overlay.refresh_prices(app)
    assert expected in overlay.Overlay.price_feedback(app)
    with patch.object(overlay.time,"monotonic",return_value=app._price_notice[1]+1):
        assert not overlay.Overlay.price_feedback(app)
    app.show.assert_not_called()
    app.tray.notify.assert_not_called()


def test_connect_button_dispatch():
    app=Mock()
    preview_desktop.dispatch(app,"connect")
    app.connect.assert_called_once_with()
