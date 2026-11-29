import json
import os

from api import fs_usage as fu


class _Q:
    def stream(self):
        yield from (1, 2, 3)


class _Empty:
    def stream(self):
        return iter(())


class _B:
    def __init__(self, n):
        self._write_pbs = [0] * n

    def commit(self):
        return "ok"


class _D:
    def get(self):
        return "doc"


def test_counts_and_flush(tmp_path, monkeypatch):
    monkeypatch.setenv("EDGELOG_FS_USAGE_DIR", str(tmp_path))
    before = fu.snapshot()
    assert list(fu._wrap_stream(_Q.stream)(_Q())) == [1, 2, 3]
    list(fu._wrap_stream(_Empty.stream)(_Empty()))          # empty query still bills 1 read
    fu._wrap_doc_get(_D.get)(_D())
    assert fu._wrap_commit(_B.commit)(_B(4)) == "ok"
    after = fu.snapshot()
    assert after["reads"] - before["reads"] == 5
    assert after["writes"] - before["writes"] == 4
    fu.flush()
    rows = [json.loads(x) for f in os.listdir(str(tmp_path))
            for x in open(os.path.join(str(tmp_path), f)).read().splitlines()]
    assert sum(r["reads"] for r in rows) >= 5 and sum(r["writes"] for r in rows) >= 4
    assert all(r["caller"] for r in rows)
    assert fu.flush() is None                               # nothing new -> no line


def test_listener_counts_changes(monkeypatch):
    seen = []

    class _R:
        def on_snapshot(self, cb):
            cb(["a", "b"], ["c1", "c2"], None)
            return "watch"

    before = fu.snapshot()["listen_reads"]
    assert fu._wrap_on_snapshot(_R.on_snapshot)(_R(), lambda d, c, t: seen.append(len(c))) == "watch"
    assert seen == [2] and fu.snapshot()["listen_reads"] - before == 2


def test_real_sdk_patched():
    import api  # noqa: F401
    from google.cloud.firestore_v1 import batch, query
    fu.enable()
    fu.install()
    assert hasattr(query.Query.stream, "__wrapped__") and hasattr(batch.WriteBatch.commit, "__wrapped__")


def test_sections_are_additive_and_per_thread(tmp_path, monkeypatch):
    """A section adds a sub-tally for its own thread and changes neither the caller nor the totals."""
    import json
    import threading
    from api import fs_usage as fu
    monkeypatch.setenv("EDGELOG_FS_USAGE_DIR", str(tmp_path))
    monkeypatch.setenv("EDGELOG_FS_BREAKER", "0")
    fu.flush()
    before, name = fu.snapshot(), fu.caller_name()
    go, done = threading.Event(), threading.Event()

    def other():
        go.wait(5)
        fu.count("writes", 7)              # another thread, outside any section
        done.set()
    th = threading.Thread(target=other)
    th.start()
    with fu.section("paper_sync"):
        fu.count("writes", 400)
        go.set()
        done.wait(5)
        with fu.section("inner"):
            fu.count("reads", 3)
        fu.count("reads", 2)
    th.join()
    fu.count("reads", 1)
    assert fu.caller_name() == name
    assert fu.snapshot()["writes"] - before["writes"] == 407
    rec = fu.flush()
    assert rec["caller"] == name and rec["writes"] == 407 and rec["reads"] == 6
    assert rec["sections"] == {"paper_sync": {"writes": 400, "reads": 2}, "inner": {"reads": 3}}
    row = json.loads(open(tmp_path / (rec["day"] + ".jsonl"), encoding="utf-8").read().splitlines()[-1])
    assert row["sections"]["paper_sync"]["writes"] == 400
    fu.count("reads", 1)
    assert "sections" not in fu.flush()


def test_unclaimed_reads_are_named_by_target():
    from api import fs_usage as U

    class Doc:
        def __init__(self, path):
            self.path = path

    class Coll:
        id = "backtests"

    class Query:
        _parent = Coll()

    assert U._target(Doc("users/u1/meta/nt_bridge")) == "meta/nt_bridge"
    assert U._target(Doc("users/u1/backtests/abc")) == "backtests"
    assert U._target(Query()) == "backtests" and U._target(Coll()) == "backtests"
    assert U._target(object()) is None
    before = dict(U._sect.get("~backtests", {}))
    U.count("reads", 3, Query())
    assert U._sect["~backtests"]["reads"] == before.get("reads", 0) + 3
    with U.section("paper_sync"):                     # a section still wins over the target
        U.count("reads", 2, Query())
    assert U._sect["~backtests"]["reads"] == before.get("reads", 0) + 3
