import pytest

from nm import installation, matter_store
from nm.shared import identifiers
from standins import matter_store as standin


@pytest.fixture
def folder(tmp_path):
    installation.make_store(tmp_path / "data")
    return tmp_path / "data"


@pytest.fixture
def key(folder):
    from nm.shared import locking
    return locking.find(folder / installation.KEY)


@pytest.fixture
def real(folder, key):
    store = matter_store.open_store(folder, key)
    yield store
    store.close()


@pytest.fixture(params=["the real store", "the stand-in", "PostgreSQL"])
def store(request):
    """Every card's tests run on both, which is how the two are known to agree (shared.md, section 8)."""
    if request.param == "PostgreSQL":
        key = request.getfixturevalue("key")
        one = matter_store.MatterStore(request.getfixturevalue("pg_stores").new("matters", key), key)
    else:
        one = standin.make() if request.param == "the stand-in" else request.getfixturevalue("real")
    yield matter_store.asked_by_card(one)
    one.close()


class Advocate:
    """Someone with an account, writing to a store."""

    def __init__(self, store):
        self.store, self.account = store, identifiers.new("user")
        self.revisions = {}

    def send(self, words="Can my client still sue?", matter="new", request=None, **more):
        revision = more.pop("expected_revision", self.revisions.get(matter, 0))
        sent = self.store.send(account=self.account, matter=matter, words=words, expected_revision=revision,
                               request=request or identifiers.new("request"), **more)
        self.revisions[sent["matter"]] = max(self.revisions.get(sent["matter"], 0), int(sent["entry"][1:]))
        return sent


@pytest.fixture
def advocate(store):
    return Advocate(store)


@pytest.fixture
def another(store):
    return Advocate(store)
