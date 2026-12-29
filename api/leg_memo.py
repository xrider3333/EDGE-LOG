"""SHARED WORK FOR ONE BAR (board 203, owner order 2026-12-18: no order over 1 second).

The three QQQ NOISE legs wrap ONE parent walk (NOISE_1_0.py) and ONE feature table
(augur_engine.ml_keel.keel_features) and differ only in the size they put on a trade, yet each
leg ran both from scratch, twice (the plain run and the decide-at-close probe), one leg after the
other on the box's single core: the third leg was decided 1.2-1.8 s after the bar end.

Inside `with shared_pass():` the result of those two functions is kept under a hash of EVERY input
they read (bars, volume, day ids, timestamps, every keyword), and a repeat call with the very same
inputs gets a private copy of it. Different inputs never share. Outside the block -- every
backtest, sweep, validate and step() -- nothing here does anything.

Any doubt (an input that cannot be hashed) simply runs the function, so this can cost time but
never change an answer (tests/test_leg_memo.py walks a tape and compares every leg's decision)."""
import contextlib
import functools
import hashlib
import pickle
import threading

import numpy as np

_LOCAL = threading.local()
_LOCK = threading.Lock()
_KEEL_FIELDS = ("open", "high", "low", "close", "day_id", "index")


class _NoKey(Exception):
    pass


def _feed(h, v):
    """Feed one input value into the hash, type and shape included. _NoKey when it cannot be."""
    if v is None or isinstance(v, (bool, int, float, str)):
        h.update(("%s:%r;" % (type(v).__name__, v)).encode())
        return
    if hasattr(v, "asi8") and hasattr(v, "tz"):          # DatetimeIndex
        h.update(("idx:%s:%s:%d;" % (v.tz, getattr(v, "unit", ""), len(v))).encode())
        h.update(np.ascontiguousarray(v.asi8).data)
        return
    if isinstance(v, np.generic):
        h.update(("np:%s:%r;" % (v.dtype, v.item())).encode())
        return
    if isinstance(v, np.ndarray):
        if v.dtype.hasobject:
            raise _NoKey()
        h.update(("arr:%s:%s;" % (v.dtype.str, v.shape)).encode())
        h.update(np.ascontiguousarray(v).data.cast("B") if v.size else b"")
        return
    if isinstance(v, (list, tuple)):
        h.update(("%s:%d;" % (type(v).__name__, len(v))).encode())
        for x in v:
            _feed(h, x)
        return
    raise _NoKey()


def _key(tag, items):
    h = hashlib.blake2b(digest_size=16)
    h.update(tag.encode())
    for name, v in items:
        h.update(("|%s=" % name).encode())
        _feed(h, v)
    return h.digest()


def _through(tag, items, run):
    """run(), or a private copy of an earlier identical call's result in this pass."""
    store = getattr(_LOCAL, "store", None)
    if store is None:
        return run()
    try:
        key = _key(tag, items)
    except Exception:
        return run()
    blob = store.get(key)
    if blob is not None:
        return pickle.loads(blob)
    res = run()
    try:
        store[key] = pickle.dumps(res, protocol=pickle.HIGHEST_PROTOCOL)
    except Exception:
        pass
    return res


def _wrap_keel(fn):
    @functools.wraps(fn)
    def keel_features(arrays):
        return _through("keel_features", [(k, arrays.get(k)) for k in _KEEL_FIELDS],
                        lambda: fn(arrays))
    keel_features._leg_memo = True
    return keel_features


def _wrap_fixed_tilts(fn):
    """ml_keel.fixed_tilt_sizes_v12 without the ~30 other feature columns (12-28, board 203). It
    reads ONE column of keel_features at the entry bars, sq60_on, which is _squeeze60 < 1 and
    nothing else; the whole table was built twice per bar for it, about a sixth of the pass. The sizing
    itself stays ml_keel's own code, handed that column through its `feats` argument.
    tests/test_leg_memo.py compares the two at every bar of a tape."""
    @functools.wraps(fn)
    def fixed_tilt_sizes_v12(arrays, entry_bars, feats=None):
        if feats is None and getattr(_LOCAL, "store", None) is not None:
            try:
                from augur_engine import ml_keel
                sq = _through("squeeze60", [(k, arrays.get(k)) for k in _KEEL_FIELDS],
                              lambda: ml_keel._squeeze60(arrays))
                feats = ((np.asarray(sq) < 1.0).astype(float).reshape(-1, 1), ["sq60_on"])
            except Exception:
                feats = None
        return fn(arrays, entry_bars, feats=feats)
    fixed_tilt_sizes_v12._leg_memo = True
    return fixed_tilt_sizes_v12


def _wrap_walk(fn, tag):
    """`fn` (a walk, or the squeeze it is sized by) behind the pass's store, by its own inputs."""
    @functools.wraps(fn)                     # keeps inspect.signature (the wrappers read it)
    def run_backtest(*args, **kwargs):
        items = [("a%d" % i, a) for i, a in enumerate(args)] + sorted(kwargs.items())
        return _through(tag, items, lambda: fn(*args, **kwargs))
    run_backtest._leg_memo = True
    return run_backtest


def _forest_one_row(m, xs):
    """ExtraTreesRegressor.predict for one row, tree by tree as sklearn's own single-job loop adds
    them (same float32 input, same order, same division), without its ~30 ms of per-tree
    wrappers. Raises on anything unexpected -- the caller then runs the model's own predict."""
    x = np.asarray(xs, dtype=np.float32)
    if x.shape != (1, int(m.n_features_in_)) or int(m.n_outputs_) != 1 \
            or not np.isfinite(x).all():
        raise ValueError("not a plain one-row regression")
    total = 0.0
    for est in m.estimators_:
        total += float(est.tree_.predict(x)[0, 0])
    return total / len(m.estimators_)


def _wrap_predict_z(fn):
    @functools.wraps(fn)
    def _predict_z(sc, members, x):
        if getattr(_LOCAL, "store", None) is None:
            return fn(sc, members, x)
        try:
            xs = sc.transform(x)
            zs = {}
            for nm, m, mu, sd in members:
                if nm == "logit":
                    d = m.decision_function(xs)[0]
                elif nm == "et":
                    d = _forest_one_row(m, xs)
                else:
                    d = m.predict(xs)[0]
                zs[nm] = float((d - mu) / sd)
            return zs
        except Exception:
            return fn(sc, members, x)
    _predict_z._leg_memo = True
    return _predict_z


WALK_FILE = "NOISE_1_0.py"
SQUEEZE = "_compression"                     # NOISE_1_1_SBS_V90_SQ.py: the 2nd-timeframe squeeze


def _modules(mod, depth=6):
    """([every NOISE_1_0.py module object a strategy file reaches through its own globals
    (_base / _p / _ct / _sq: each wrapper loads its own private copy of its parent)],
    [every module on the way that owns the squeeze function])."""
    seen, walks, squeezes, todo = set(), [], [], [(mod, 0)]
    while todo:
        m, d = todo.pop()
        if m is None or id(m) in seen or d > depth:
            continue
        seen.add(id(m))
        if str(getattr(m, "__file__", "") or "").replace("\\", "/").endswith("/" + WALK_FILE):
            walks.append(m)
            continue
        if callable(getattr(m, SQUEEZE, None)):
            squeezes.append(m)
        for name in ("_base", "_p", "_ct", "_parent", "_sq"):
            sub = getattr(m, name, None)
            if hasattr(sub, "run_backtest") and hasattr(sub, "__file__"):
                todo.append((sub, d + 1))
    return walks, squeezes


def prepare(strategies, log=None):
    """Put the pass-through wrappers on the functions the given strategy files share. Safe to
    call every bar (a wrapped function is left alone; a reloaded file is wrapped again)."""
    try:
        from augur_engine import ml_keel
        from augur_engine.strategies import load_strategy
        with _LOCK:
            if not getattr(ml_keel.keel_features, "_leg_memo", False):
                ml_keel.keel_features = _wrap_keel(ml_keel.keel_features)
            if not getattr(ml_keel._predict_z, "_leg_memo", False):
                ml_keel._predict_z = _wrap_predict_z(ml_keel._predict_z)
            if not getattr(ml_keel.fixed_tilt_sizes_v12, "_leg_memo", False):
                ml_keel.fixed_tilt_sizes_v12 = _wrap_fixed_tilts(ml_keel.fixed_tilt_sizes_v12)
            for s in strategies:
                try:
                    walks, squeezes = _modules(load_strategy(s))
                except Exception:
                    continue
                for m in squeezes:
                    f = getattr(m, SQUEEZE)
                    if not getattr(f, "_leg_memo", False):
                        setattr(m, SQUEEZE, _wrap_walk(f, "squeeze"))
                for m in walks:
                    if not getattr(m.run_backtest, "_leg_memo", False):
                        m.run_backtest = _wrap_walk(m.run_backtest, "walk:" + WALK_FILE)
    except Exception as e:
        if log is not None:
            log(f"[leg-memo] not in use ({type(e).__name__}: {e})")


@contextlib.contextmanager
def shared_pass():
    """Share identical work between the calls made inside this block, on this thread only."""
    outer = getattr(_LOCAL, "store", None)
    _LOCAL.store = {} if outer is None else outer
    try:
        yield
    finally:
        _LOCAL.store = outer
