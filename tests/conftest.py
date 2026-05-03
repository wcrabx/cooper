import pytest
import os
from pathlib import Path


@pytest.fixture
def cooper_root(tmp_path, monkeypatch):
    monkeypatch.setenv("COOPER_ROOT", str(tmp_path))
    return tmp_path
