import pytest

from testkit.harness import world


@pytest.fixture
def make_world(tmp_path):
    """`async with make_world(faults=..., at=...) as w:`"""
    return lambda **kw: world(tmp_path / "test.db", **kw)


@pytest.fixture
async def w(make_world):
    async with make_world() as running:
        yield running
