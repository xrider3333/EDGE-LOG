"""augur_engine/keel_share.py (board 417, step 1): KEEL lines with the very same learning do it once per paper
pass, and no size changes by one bit."""
import numpy as np
import pytest

from augur_engine import keel_share as S
from augur_engine import ml_keel as K
from test_ml_keel_state import _ARRAYS, _TRADES as _ALL

_TRADES = _ALL[:120]          # four fits, enough for every path and quick

VERSIONS = ("v4", "v6", "v7", "v8", "v9", "v10", "v11", "v12")


@pytest.fixture(scope="module")
def feats():
    return K.keel_features(_ARRAYS)


@pytest.fixture
def fits(monkeypatch):
    n = []
    real = K._fit_members
    monkeypatch.setattr(K, "_fit_members", lambda *a, **k: n.append(1) or real(*a, **k))
    return n


def _same(a, b):
    assert set(a) == set(b)
    for k in a:
        if k in ("learning", "trades", "feature_names", "version", "n_fits"):
            continue
        for x, y in (zip(a[k].values(), b[k].values()) if isinstance(a[k], dict) else [(a[k], b[k])]):
            assert np.asarray(x).tobytes() == np.asarray(y).tobytes(), k
    assert (a["trades"], a["n_fits"], a["feature_names"]) == (b["trades"], b["n_fits"], b["feature_names"])


def _walk(feats, arrays=_ARRAYS, trades=_TRADES, version="v12", **kw):
    return K.keel_walk(arrays, trades, feats=feats, version=version, **kw)


def test_every_version_is_equal_to_the_last_bit_and_learns_once(feats, fits):
    alone = {v: _walk(feats, version=v) for v in VERSIONS}
    one = alone["v4"]["n_fits"]
    assert one == 4 and len(fits) == one * len(VERSIONS)
    assert {w["learning"] for w in alone.values()} == {"own"}
    del fits[:]
    with S.shared_learning():
        got = {v: _walk(feats, version=v) for v in VERSIONS}
    assert len(fits) == one
    assert [got[v]["learning"] for v in VERSIONS] == ["own"] + ["shared"] * (len(VERSIONS) - 1)
    for v in VERSIONS:
        _same(alone[v], got[v])


def _changed(what, feats):
    arrays, trades, F, kw = dict(_ARRAYS), list(_TRADES), feats, {}
    if what == "one result":
        e, x, p = trades[60]
        trades[60] = (e, x, float(np.nextafter(p, 1e9)))
    elif what == "one exit":
        e, x, p = trades[60]
        trades[60] = (e, x - 1 if x - 1 > e else x + 1, p)
    elif what == "one trade less":
        trades = trades[:-1]
    elif what == "one feature":
        F = (feats[0].copy(), feats[1])
        F[0][trades[60][0], 0] += 1e-9
    elif what == "one price":
        arrays["close"] = arrays["close"].copy()
        arrays["close"][100] += 0.25
    elif what == "seed":
        kw["seed"] = K.SEED + 1
    elif what == "members":
        kw["version"] = "v2"
    return F, dict(arrays=arrays, trades=trades, **kw)


@pytest.mark.parametrize("what", ["one result", "one exit", "one trade less", "one feature", "one price", "seed",
                                  "members"])
def test_one_difference_and_the_line_learns_by_itself(what, feats):
    F, kw = _changed(what, feats)
    alone = _walk(F, **kw)
    with S.shared_learning():
        _walk(feats)
        got = _walk(F, **kw)
        again = _walk(feats, version="v9")
    assert got["learning"] == "own" and again["learning"] == "shared"
    _same(alone, got)


def test_the_target_is_in_the_key(feats):
    alone = _walk(feats, version="v1")
    with S.shared_learning():
        _walk(feats, version="v2")                     # same members, other target
        got = _walk(feats, version="v1")
    assert got["learning"] == "own"
    _same(alone, got)


def test_the_refit_constants_are_in_the_key(feats, monkeypatch):
    with S.shared_learning():
        _walk(feats)
        for name in ("MIN_HISTORY", "REFIT_EVERY", "TAU"):
            with monkeypatch.context() as m:
                m.setattr(K, name, getattr(K, name) + 1)
                assert _walk(feats)["learning"] == "own", name


def test_every_different_learning_of_the_pass_fits_in():
    """ENGUQ_309_K is the first KEEL line of the pass and ENGUQ_309_K9 the last: all learnings between must fit."""
    from api.paper import PAPER_LEGS
    legs = [lg for lg in PAPER_LEGS if str((lg.get("gate") or {}).get("mode")).startswith("keel")]
    assert {"ENGUQ_309_K", "ENGUQ_309_K9", "NOISE_SBS_V90_K", "NOISE_SBS_V90_K11"} <= {lg["key"] for lg in legs}
    with S.shared_learning():
        got = {}
        for lg in legs:
            k = repr((lg["strategy"], lg["params"], lg["timeframe"])).encode()
            got[lg["key"]] = S.get(k) is not None
            if not got[lg["key"]]:
                S.put(k, [None], 0)
    assert got["ENGUQ_309_K9"] and got["NOISE_SBS_V90_K12"] and got["NOISE_SBS_V90_K11"]
    assert len(legs) < S.KEEP


def test_bars_after_the_last_trade_do_not_count(feats):
    arrays = dict(_ARRAYS)
    last = max(t[1] for t in _TRADES)
    assert last + 1 < len(arrays["close"])
    arrays["close"] = arrays["close"].copy()
    arrays["close"][last + 1:] += 5.0
    with S.shared_learning():
        _walk(feats)
        assert _walk(feats, arrays=arrays)["learning"] == "shared"


def test_nothing_is_kept_outside_the_block(feats):
    with S.shared_learning():
        _walk(feats)
        assert S.active()
    assert not S.active()
    assert _walk(feats)["learning"] == "own"
    with S.shared_learning():
        assert _walk(feats)["learning"] == "own"


def test_a_failed_learning_is_not_kept(feats, monkeypatch):
    real = K._predict_z
    with S.shared_learning():
        monkeypatch.setattr(K, "_predict_z", lambda *a: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            _walk(feats)
        monkeypatch.setattr(K, "_predict_z", real)
        assert _walk(feats)["learning"] == "own"


def test_what_cannot_be_hashed_learns_alone(feats):
    arrays = dict(_ARRAYS, close=np.array(list(_ARRAYS["close"]), dtype=object))
    with S.shared_learning():
        _walk(feats, arrays=arrays)
        assert _walk(feats, arrays=arrays)["learning"] == "own"


def test_only_a_few_learnings_are_held():
    with S.shared_learning():
        for i in range(S.KEEP + 3):
            S.put(bytes([i]), [None], 0)
        assert S.get(bytes([0])) is None and S.get(bytes([S.KEEP + 2])) == ((None,), 0)
        assert len(S._LOCAL.store) == S.KEEP


def test_the_paper_pass_shares_and_is_over_afterwards(monkeypatch):
    from api import paper
    seen = []

    def shadow(leg, today, **k):
        seen.append(S.active())
        raise KeyboardInterrupt

    monkeypatch.setattr(paper, "run_shadow", shadow)
    with pytest.raises(KeyboardInterrupt):
        paper._run_one_uid(None, "u", None, dry_run=True)
    assert seen == [True] and not S.active()
