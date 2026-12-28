from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app import main
from app.db import store


@pytest.fixture
def client(tmp_path, monkeypatch) -> Iterator[TestClient]:
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "test.sqlite3")
    with TestClient(main.app) as test_client:
        yield test_client
