from types import SimpleNamespace
from unittest.mock import patch
import game_log
import map_info
import map_watch


def line(area,seed):
    return f'2026/12/23 21:58:43 594663984 2caa05ff [DEBUG Client 18344] Generating level 79 area "{area}" with seed {seed}\r\n'.encode()


def test_areas_from_a_growing_log(tmp_path):
    path=tmp_path/"logs"/"Client.txt"
    path.parent.mkdir()
    path.write_bytes(line("HideoutCanal",1)+line("MapHive",7))
    def append(data):
        with open(path,"ab") as f:
            f.write(data)
    log=game_log.AreaLog()
    with patch.object(game_log.desktop,"program_path",return_value=str(tmp_path/"PathOfExile.exe")) as find:
        assert log.poll(5)==("MapHive",7)
        whole=line("MapMire",8)
        append(whole[:90])
        assert log.poll(5)==("MapHive",7)          # half a line is not an area yet
        append(whole[90:]+b"other\r\n")
        assert log.poll(5)==("MapMire",8)
        append(b"2026/12/23 21:58:43 594663984 775ae813 [INFO Client 18344] #Name: "+line("MapFake",9))
        assert log.poll(5)==("MapMire",8)          # chat cannot fake a map
        path.write_bytes(line("G1_town",1))        # the log was cleaned
        assert log.poll(5)==("G1_town",1)
        assert find.call_count==1
        with patch.object(game_log,"TAIL",200):
            path.write_bytes(b"x"*5000+b"\r\n"+line("MapHive",9))
            assert log.poll(5)==("MapHive",9)
    with patch.object(game_log.desktop,"program_path",side_effect=OSError), patch.object(game_log.logging,"exception"):
        assert log.poll(6) is None                 # another window: nothing is known about it


def test_warning_only_for_chosen_bosses_that_are_there():
    zekoa="boss-zekoa-the-headcrusher"
    cfg={"map_levels":{}}
    assert map_info.bosses(("MapRiverside",7),cfg)=={zekoa:""}
    assert map_info.bosses(("MapRupture",7),cfg)=={zekoa:""}
    assert map_info.bosses(("MapRiverside_NoBoss",7),cfg)=={}
    assert map_info.bosses(None,cfg)==map_info.bosses(("MapNecropolis",7),cfg)=={}
    assert map_info.bosses(("MapNecropolis",7),{"map_levels":{"boss-tycho-the-black-praetor":3}})
    assert map_info.bosses(("MapRiverside",7),{"map_levels":{zekoa:0}})=={}
    assert game_log.is_map(("Conquerors_Docks_Endgame",7)) and game_log.is_map(("Delirium_Act1Town",7)) and not game_log.is_map(("G_Endgame_Town",1))


def test_list_follows_the_map():
    app=SimpleNamespace(root=SimpleNamespace(after=lambda *a:1),show_current=lambda:None,cfg={"map_levels":{}})
    watch=map_watch.MapWatch(app)
    watch.add({"crit":"85%"})                      # without a log nothing changes
    assert not watch.outside()
    first,second,home=("MapHive",7),("MapHive",8),("HideoutCanal",1)
    watch.enter(first)
    assert watch.tally.mods()=={}
    watch.add({"crit":"85%"})
    watch.waystone({"cold":"15%"})                 # a stone found inside a map is not the next map
    watch.enter(home)
    assert watch.outside() and watch.tally.mods()=={"crit":"85%"}
    watch.enter(first)                             # back through a portal
    assert watch.tally.mods()=={"crit":"85%"}
    watch.enter(home)
    watch.waystone({"fire":"20%"})
    watch.enter(second)                            # same map, new run
    assert watch.tally.mods()=={"fire":"20%"}
    watch.forget()
    watch.enter(home)
    watch.enter(second)
    assert watch.tally.mods()=={}                  # cleared by hand stays cleared
    epoch=watch.epoch
    watch.enter(None)
    assert not watch.outside() and watch.epoch>epoch


def test_session_automatic_without_mod_region(tmp_path):
    path=tmp_path/"logs"/"Client.txt"
    path.parent.mkdir()
    login=b"2026/12/23 21:58:43 594663984 4f3e48c6 [INFO Client 18344] Connected to fra.login.pathofexile2.com\r\n"
    path.write_bytes(line("MapHive",7).replace(b"18344",b"12345"))
    app=SimpleNamespace(root=SimpleNamespace(after=lambda *a:1),show_current=lambda:None,
                        cfg={"map_area":[],"map_mods":False},session=game_log.Session())
    watch=map_watch.MapWatch(app)
    def tick(data):
        with path.open("ab") as f:
            f.write(data)
        watch.log_due=0
        watch.tick()
        return app.session.values()[1]
    with patch.object(game_log.desktop,"program_path",return_value=str(tmp_path/"game.exe")), \
         patch.object(game_log.desktop,"game_pid",return_value=18344), \
         patch.object(game_log.desktop,"game_window",return_value=5):
        assert tick(b"")=="—"
        assert app.session.started is None
        assert tick(login)=="—"
        assert app.session.started is None
        assert tick(login+line("HideoutSacrifice",1))=="—"
        assert tick(line("MapHive",7))=="#1"
        assert tick(line("HideoutSacrifice",1)+line("MapHive",7))=="#1"
        assert tick(line("MapHive",8))=="#2"
        assert tick(line("MapHive",7))=="#1"
        app.session.started-=3600
        assert tick(login[:50])=="#1"
        assert tick(login[50:]+line("HideoutSacrifice",1))=="—"
        assert app.session.values()[0].startswith("00:00:")
        assert tick(line("ExpeditionLogBook_Prairie",99))=="#1"
        app.session.advance()
        assert tick(line("MapSump",101))=="#2"
        assert tick(line("MapSump",102))=="#3"
        assert tick(login)=="—"
        assert app.session.started is None
        assert tick(line("MapHive",7))=="#1"
        watch.poll_game(None)
        assert app.session.started is None
        assert app.session.values()==("00:00:00","—")
