import os

# Fix the reference date BEFORE crafttrack.config is imported -> reproducible due-date maths.
os.environ.setdefault("CRAFTTRACK_TODAY", "2026-12-10")

import pytest  # noqa: E402

from crafttrack import db, seed  # noqa: E402
from crafttrack.dialogue import DialogueManager  # noqa: E402
from crafttrack.nlu import NLU  # noqa: E402


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "test.db")
    seed.seed(c)
    yield c
    c.close()


@pytest.fixture(scope="session")
def shared_nlu(tmp_path_factory):
    c = db.connect(tmp_path_factory.mktemp("nlu") / "nlu.db")
    seed.seed(c)
    return NLU(c)


@pytest.fixture
def dm(conn, shared_nlu):
    shared_nlu.extractor.conn = conn
    return DialogueManager(conn, session_id="test", nlu=shared_nlu)


def say(dm, *turns):
    """Run several user turns and return the list of replies."""
    return [dm.handle(t) for t in turns]
