"""LEARN ONCE FOR ALL KEEL LINES OF ONE PAPER PASS (board 417, step 1, 2026-12-30).

ml_keel.keel_walk has two halves: the LEARNING (a rolling refit, then each member's raw score of
every trade) and the SIZING (trust, shade, tilts), which is arithmetic. The versions v4 to v12 differ
only in the sizing, so the seven NOISE #243 lines and the two ENGU-Q #309 lines of the evening pass
did the very same learning seven times and twice.

Inside `with shared_learning():` the raw scores are kept under a hash of the CONTENT of everything the
learning reads: the trades, their feature rows, the price bars up to the last of those trades, the
seed, the target, the members and the refit constants. A line whose inputs differ in one bit learns by
itself. Outside the block (every backtest, sweep, validate and live path) nothing here does anything.
Any doubt (an input that cannot be hashed) means: learn, share nothing."""
import contextlib
import hashlib
import threading

import numpy as np

_LOCAL = threading.local()
KEEP = 16                 # learnings held at once (one pass has 5 different ones); the oldest goes first
_BARS = ("open", "high", "low", "close")


def active():
    return getattr(_LOCAL, "store", None) is not None


@contextlib.contextmanager
def shared_learning():
    """Share equal learning between the keel_walk calls made inside, on this thread only."""
    outer = getattr(_LOCAL, "store", None)
    _LOCAL.store = {} if outer is None else outer
    try:
        yield
    finally:
        _LOCAL.store = outer


def _feed(h, name, a):
    a = np.ascontiguousarray(a)
    if a.dtype.hasobject:
        raise TypeError(name)
    h.update(f"|{name}:{a.dtype.str}:{a.shape};".encode())
    h.update(a.tobytes())


def key(arrays, X, E, Xi, P, settings):
    """The content key of one learning, or None (= learn alone). settings: a plain tuple of numbers and texts."""
    if not active():
        return None
    try:
        h = hashlib.sha256(repr(settings).encode())
        for name, a in (("X", X), ("E", E), ("Xi", Xi), ("P", P)):
            _feed(h, name, a)
        end = int(max(E.max(), Xi.max())) + 1
        for name in _BARS:
            _feed(h, name, np.asarray(arrays[name])[:end])
        _feed(h, "index", np.asarray(arrays["index"].asi8)[:end])
        return h.digest()
    except Exception:
        return None


def get(k):
    """(scores per trade, number of fits) of an equal learning in this block, or None."""
    return None if k is None or not active() else _LOCAL.store.get(k)


def put(k, scores, n_fits):
    if k is None or not active():
        return
    store = _LOCAL.store
    while len(store) >= KEEP:
        store.pop(next(iter(store)))
    store[k] = (tuple(None if z is None else dict(z) for z in scores), int(n_fits))
