"""Which area the player is in, from the game's own log file on this PC.

The log also holds chat. Only system lines about logins and areas are used, nothing is kept or sent."""
import logging
import time
import re
from pathlib import Path
import desktop

NAMES=("Client.txt","KakaoClient.txt")
TAIL=8_000_000  # the log can be hundreds of megabytes; the last area is near its end
# Matched from the start of the line, so nobody can fake it in chat.
AREA=re.compile(rb'^\S+ \S+ \d+ \w+ \[\w+ Client \d+\] Generating level \d+ area "([^"\r\n]+)" with seed (\d+)\r?\n',re.M)
MAPS=("Map","ExpeditionLogBook","ExpeditionSubArea","Breach","Ritual","Abyss_","Conquerors_","ChayulaLeague","Delirium_")


def is_map(area):
    return area[0].startswith(MAPS)


LOGIN=re.compile(rb'^\S+ \S+ \d+ \w+ \[\w+ Client \d+\] Connected to [\w.-]*login\.pathofexile2?\.com\b',re.M)


class Session:
    """Only this run. A portal back to an existing instance restores its number."""
    def __init__(self):
        self.stop()

    def reset(self):
        self.stop()
        self.started=time.monotonic()

    def stop(self):
        self.started=None
        self.paused=None
        self.maps={}
        self.number=0
        self.manual=False
        self.count=0

    def advance(self):
        if self.started is None:return
        self.count+=1
        self.number=self.count
        self.manual=True

    def enter(self,area):
        if area and is_map(area):
            if area not in self.maps:
                if not self.manual:
                    self.count+=1
                self.maps[area]=self.count
                self.manual=False
            self.number=self.maps[area]

    def toggle_pause(self):
        if self.started is None:return
        if self.paused is None:
            self.paused=time.monotonic()
        else:
            self.started+=time.monotonic()-self.paused
            self.paused=None

    def values(self):
        if self.started is None:return "00:00:00","—"
        now=time.monotonic() if self.paused is None else self.paused
        minutes,seconds=divmod(int(now-self.started),60)
        hours,minutes=divmod(minutes,60)
        return f"{hours:02}:{minutes:02}:{seconds:02}", f"#{self.number}" if self.number else "—"


class AreaLog:
    """The seed tells two runs of the same map apart; a return through a portal keeps it."""
    def __init__(self):
        self.hwnd=self.path=self.area=None
        self.generation=0
        self.pid=0
        self.offset=0
        self.rest=b""

    def poll(self,hwnd):
        """(area id, seed) of the latest area, None while it is unknown."""
        try:
            if hwnd!=self.hwnd or not self.path:
                self.__init__()
                self.hwnd=hwnd
                self.pid=desktop.game_pid(hwnd)
                folder=Path(desktop.program_path(hwnd)).parent/"logs"
                self.path=next((folder/name for name in NAMES if (folder/name).is_file()),None)
                logging.info("Game log: %s","found" if self.path else "not found")
            if self.path:
                self.read()
        except OSError:
            logging.exception("Game log")
            self.path=self.area=None
        return self.area

    def read(self):
        size=self.path.stat().st_size
        if size<self.offset:  # the player deleted or cleaned the log
            self.offset,self.rest=0,b""
        if size==self.offset:
            return
        # Not kept open, so the log can still be deleted while the program runs.
        with open(self.path,"rb") as f:
            if size-self.offset>TAIL:
                self.offset,self.rest=size-TAIL,b""
            f.seek(self.offset)
            data=self.rest+f.read(size-self.offset)
        self.offset=size
        # Only complete records, so a partially written login is not counted twice.
        end=data.rfind(b"\n")+1
        # A new client may still be on its login screen. Ignore the previous process.
        marker=f" Client {self.pid}]".encode()
        login=None
        for match in LOGIN.finditer(data,0,end):
            if not self.pid or marker in match[0]:
                login=match
        if login:
            self.generation+=1
            self.area=None
        for found in AREA.finditer(data,login.end() if login else 0):
            if not self.pid or marker in found[0]:
                self.area=found[1].decode("ascii","replace"),int(found[2])
        self.rest=data[end:]  # a line that is still being written
