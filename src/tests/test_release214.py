from pathlib import Path
import sys
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import updates
import remove_orb

def test_stable_only():
    with patch.object(updates,"VERSION","2.1.4"):
        assert updates.newer({"tag_name":"v2.1.10"})=="v2.1.10"
        for tag in ("v2.1.4","v2.1.3","v2.2.0-beta","v3.0.0/other",None):
            assert not updates.newer({"tag_name":tag})
        for flag in ("prerelease","draft"):
            assert not updates.newer({"tag_name":"v3.0.0",flag:True})

def test_offline_never_checks():
    app=Mock(cfg={"network":False},release_timer=None)
    with patch.object(updates.threading,"Thread") as thread:
        updates.check(app)
        thread.assert_not_called()

def test_remove_fixture():
    remove_orb.self_test({remove_orb.EXE:"bad"})

def test_refuse_arbitrary_root(tmp_path):
    import pytest
    with pytest.raises(ValueError):
        remove_orb.remove_profile(tmp_path)
    assert tmp_path.is_dir()



def test_private_tags():
    with patch.object(updates,"VERSION","2.1.4"):
        assert updates.tag_version(["v2.1.4","v2.1.5","v2.1.12","v3.0.0-test"])=="v2.1.12"
        assert not updates.tag_version(["v2.1.4","v2.1.3"])
