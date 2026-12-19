from pathlib import Path

import pytest

from splitmate.service import SplitMate


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "test.db"


@pytest.fixture
def svc(db_path: Path):
    with SplitMate(db_path) as app:
        yield app


@pytest.fixture
def make_members(svc: SplitMate):
    def factory(*names: str) -> dict[str, int]:
        return {n: svc.add_member(n).id for n in names}
    return factory
