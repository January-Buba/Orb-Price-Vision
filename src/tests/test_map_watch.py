from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
import game_log
import map_watch
import preferences


def test_recognised_lines_with_slips_and_wraps():
    lines=["Мрачный лес","Уровень монстров: 80","Монстры имеют 85% повьшение шанса","критическоrо удара",
           "+15% к бонусу критического урона монстров","-4% максимум сопротивлений игроков 1","Монстры бронироваиы 7","12 345"]
    assert map_watch.read_lines(lines)=={"crit":"85%/15%","max-res":"4%","armoured":""}
    lines=["Monsters deal 20% of Damage as","Extra Lightning","Area has patches of Shocked Ground"]
    assert map_watch.read_lines(lines)=={"lightning":"20%","shocked":""}
    assert map_watch.read_lines(["Life 1200/1200","Chaos Orb","The Copper Citadel",""])=={}


def test_pieces_of_one_row_are_joined():
    words=[("85% повышение",300,12,90,16),("Монстры имеют",100,10,90,20),("шанса",100,40,50,20)]
    assert map_watch.rows(words)==["Монстры имеют 85% повышение","шанса"]


def test_many_partial_readings_make_one_list():
    tally=map_watch.Tally()
    for mods in ({"crit":"85%","life":"20%"},{"crit":"35%","speed":"12%"},{},{"crit":"85%","life":"","speed":"12%"}):
        tally.add(mods)
    assert tally.mods()=={"crit":"85%","life":"20%","speed":"12%"}
    for _ in range(map_watch.FORGET):
        tally.add({"crit":"85%"})
    assert tally.mods()=={"crit":"85%"}                 # the rest is really gone
    tally.add({"cold":"15%","fire":"15%","crit":"9%"})
    assert tally.mods()=={"crit":"85%"}                 # one odd reading changes nothing
    tally.add({"cold":"15%","fire":"15%","crit":"9%"})
    assert set(tally.mods())=={"cold","fire","crit"}    # another map starts afresh


def test_only_the_marked_area_is_captured():
    app=SimpleNamespace(root=SimpleNamespace(after=lambda *a:1))
    watch=map_watch.MapWatch(app)
    area=(1,100,50,2560,1440)
    box=map_watch.pixels([.75,.1,.25,.3],2560,1440)
    with patch.object(map_watch.ImageGrab,"grab",return_value=Image.new("RGB",(640,432))) as grab, \
         patch.object(map_watch.sc,"ocr_image_boxes",return_value=[("Монстры бронированы",5,5,200,20)]):
        with patch.object(map_watch,"game_rect",return_value=None):
            watch.work(area,box,0)
        grab.assert_not_called()
        with patch.object(map_watch,"game_rect",return_value=area):
            watch.work(area,box,0)
    assert grab.call_args.kwargs["bbox"]==(2020,194,2660,626)
    assert [watch.results.get() for _ in range(2)]==[(0,{}),(0,{"armoured":""})]


def test_panel_does_not_depend_on_auto_scan():
    app=SimpleNamespace(session=game_log.Session(),root=SimpleNamespace(after=lambda *a:1),cfg={"map_area":[.7,.1,.2,.3],"map_mods":True},show_current=lambda:None,
                        _scanning=True,_stash_scanning=False)
    watch=map_watch.MapWatch(app)
    watch.results.put((0,{"crit":"85%"}))
    with patch.object(map_watch,"game_rect",return_value=(1,0,0,1920,1080)), patch.object(watch,"draw") as draw:
        watch.tick()
    draw.assert_called_once()
    assert watch.tally.mods()=={"crit":"85%"}


def test_panel_stays_inside_the_game_window():
    moved=[]
    win=SimpleNamespace(winfo_reqwidth=lambda:260,winfo_reqheight=lambda:180,geometry=moved.append)
    area=(1,-1920,100,1920,1080)
    assert map_watch.MapWatch.place(win,area,500,300)==(500,300)
    assert map_watch.MapWatch.place(win,area,-50,5000)==(0,900)
    assert moved==["+-1420+400","+-1920+1000"]
    assert preferences.clean({"map_pos":[.5,0]})["map_pos"]==[.5,0]
    for bad in ([.5],[-1,0],["a",0],[float("nan"),0]):
        assert preferences.clean({"map_pos":bad})["map_pos"]==[]


def test_alt_shows_the_icon_that_drags_the_panel():
    app=SimpleNamespace(session=game_log.Session(),root=SimpleNamespace(after=lambda *a:1),cfg={"map_area":[.7,.1,.2,.3],"map_mods":True,"map_pos":[]},
                        show_current=lambda:None,_scanning=True,_stash_scanning=False)
    watch=map_watch.MapWatch(app)
    area=(1,100,50,2000,1000)
    with patch.object(map_watch,"game_rect",return_value=area), patch.object(watch,"draw"), \
         patch.object(map_watch.desktop,"alt_held",side_effect=(True,False)), patch.object(watch.knob,"tick") as tick:
        watch.tick()
        watch.tick()
        watch.moving=True   # the whole panel can be dragged already
        watch.tick()
    assert [c.args[0] for c in tick.call_args_list]==[True,False,False]

    def window(width):
        win=SimpleNamespace(at=[],on={},config=lambda **k:None,winfo_reqwidth=lambda:width,winfo_width=lambda:width,winfo_reqheight=lambda:20,
                            winfo_height=lambda:20,winfo_rootx=lambda:600,winfo_rooty=lambda:250,destroy=lambda:None)
        win.geometry,win.bind=win.at.append,win.on.__setitem__
        return win
    win,icon=window(200),window(30)
    watch.win,watch.game,watch.knob.win=win,area,icon
    watch.knob.hold(icon)
    mouse=lambda x,y:SimpleNamespace(x_root=x,y_root=y)
    with patch.object(preferences,"save") as save:
        icon.on["<ButtonPress-1>"](mouse(790,260))
        icon.on["<B1-Motion>"](mouse(890,360))
        icon.on["<ButtonRelease-1>"](mouse(890,360))
        assert win.at[-1]=="+700+350" and icon.at[-1]=="+870+350"
        assert app.cfg["map_pos"]==[.3,.3] and watch.knob.grip is None
        icon.on["<ButtonPress-1>"](mouse(790,260))
        watch.win=None   # the panel went away under the mouse
        icon.on["<ButtonRelease-1>"](mouse(800,300))
    save.assert_called_once()
    assert watch.knob.grip is None


def test_hidden_panel_keeps_reading():
    app=SimpleNamespace(session=game_log.Session(),root=SimpleNamespace(after=lambda *a:1),cfg={"map_area":[.7,.1,.2,.3],"map_mods":True},show_current=lambda:None,
                        _scanning=True,_stash_scanning=False)
    watch=map_watch.MapWatch(app)
    watch.toggle()
    watch.results.put((0,{"crit":"85%"}))
    with patch.object(map_watch,"game_rect",return_value=(1,0,0,1920,1080)), patch.object(watch,"draw") as draw:
        watch.tick()
        draw.assert_not_called()
        assert watch.tally.mods()=={"crit":"85%"}
        watch.toggle()
        watch.tick()
        draw.assert_called_once()


def test_saved_area_is_checked():
    good=[.75,.1,.25,.3]
    assert preferences.clean({"map_area":good})["map_area"]==good
    for bad in ([.9,.1,.25,.3],[.1,.1,0,.3],[1,2],["a",0,1,1],[True,0,.1,.1],[float("nan"),0,.1,.1],"x"):
        assert preferences.clean({"map_area":bad})["map_area"]==[]
