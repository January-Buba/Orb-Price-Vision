"""Which area the player is in, from the game's own log file on this PC.

The log also holds chat. Only the lines about a new area are used, nothing is kept or sent."""
import logging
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


class AreaLog:
    """The seed tells two runs of the same map apart; a return through a portal keeps it."""
    def __init__(self):
        self.hwnd=self.path=self.area=None
        self.offset=0
        self.rest=b""

    def poll(self,hwnd):
        """(area id, seed) of the latest area, None while it is unknown."""
        try:
            if hwnd!=self.hwnd:
                self.__init__()
                self.hwnd=hwnd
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
        for found in AREA.finditer(data):
            self.area=found[1].decode("ascii","replace"),int(found[2])
        self.rest=data[data.rfind(b"\n")+1:]  # a line that is still being written
