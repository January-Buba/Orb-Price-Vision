"""Icon download: expired local CAs and incomplete sets. No network."""
from pathlib import Path
import io
import ssl
import sys
import time
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import price_sources
import stash_scan as ss


def test_tls_keeps_checks_and_drops_expired():
    context=price_sources.tls_context()
    assert context.verify_mode==ssl.CERT_REQUIRED and context.check_hostname
    assert all(ssl.cert_time_to_seconds(c["notAfter"])>time.time()-60 for c in context.get_ca_certs())


@pytest.fixture
def icons(monkeypatch,tmp_path):
    monkeypatch.setattr(ss,"ICONS_DIR",tmp_path)
    monkeypatch.setattr(ss,"MANIFEST_PATH",tmp_path/"manifest.json")
    monkeypatch.setattr(price_sources,"retry_until",0)
    state={"cdn":False,"api":True}
    def overview(url,**_):
        if not state["api"]:
            raise OSError("offline")
        if "type=Currency" in url:
            return {"items":[{"name":f"Orb {i}","image":f"https://assets.poe.ninja/{i}.webp"} for i in range(120)]},{}
        if "type=UniqueFlasks" in url:
            return {"lines":[{"name":"Flask","icon":"https://web.poecdn.com/flask.png"}]},{}
        return {"items":[],"lines":[]},{}
    def download(req,**_):
        if "poecdn" in req.full_url and not state["cdn"]:
            raise OSError("certificate has expired")
        return io.BytesIO(b"icon")
    monkeypatch.setattr(ss,"_http_json",overview)
    monkeypatch.setattr(ss.urllib.request,"urlopen",download)
    return state


def test_incomplete_set_is_retried(icons,monkeypatch):
    first=ss.ensure_icons("L")
    assert first["missing"]==1 and "Flask" not in first["items"]
    assert ss._manifest_fresh(first,"L")
    icons["cdn"]=True
    now=time.time()
    monkeypatch.setattr(ss.time,"time",lambda:now+ss.PARTIAL_TTL_SECONDS+5)
    second=ss.ensure_icons("L")
    assert second["missing"]==0 and "Flask" in second["items"]
    # Offline refresh a week later keeps the icons that are on disk.
    icons["api"]=False
    monkeypatch.setattr(ss.time,"time",lambda:now+ss.ICON_TTL_SECONDS*2)
    third=ss.ensure_icons("L")
    assert set(third["items"])==set(second["items"]) and third["missing"]
