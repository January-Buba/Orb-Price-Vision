import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import updates


@pytest.mark.parametrize("status,body,expected", [
    (200, b'{"tag_name":"v3.0.0"}', None),
    (200, b'{"tag_name":"v3.0.2"}', "v3.0.2"),
    (503, b'', "v3.0.1"),
    (200, b'{}', "v3.0.1"),
    (200, b'{', "v3.0.1"),
])
def test_refresh_after_release_change(status, body, expected):
    app = SimpleNamespace(cfg={"network": True}, new_release="v3.0.1",
                          root=Mock(), preview=SimpleNamespace(next_snapshot=42))
    with patch.object(updates, "VERSION", "3.0.0"), \
         patch.object(updates.http.client, "HTTPSConnection") as connection, \
         patch.object(updates.threading, "Thread") as thread, \
         patch.object(updates, "badge") as badge:
        response = connection.return_value.getresponse.return_value
        response.status = status
        response.read.return_value = body
        thread.side_effect = lambda target, daemon: SimpleNamespace(start=target)
        updates.check(app)
        app.root.after.call_args.args[1]()
        assert not app.checking_release
        assert app.new_release == expected
        if expected != "v3.0.1":
            badge.assert_called_once_with(app)
            assert app.preview.next_snapshot == 0
        else:
            badge.assert_not_called()
        connection.return_value.close.assert_called_once()
