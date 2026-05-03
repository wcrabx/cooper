import sys

import pytest


def test_main_calls_app(monkeypatch):
    from cooper.main import main

    monkeypatch.setattr(sys, "argv", ["cooper", "--help"])
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code == 0
