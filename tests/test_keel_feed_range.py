"""The live NQ feed asks Yahoo for a month: short NQ=F requests came back empty on 2026-12-30."""
import sys
import types

import pytest

from tools import keel_intraday as K


def test_feed_asks_for_one_month_of_5m_bars(monkeypatch):
    asked = []

    class Ticker:
        def __init__(self, t):
            self.t = t

        def history(self, **k):
            asked.append((self.t, k))
            return None
    monkeypatch.setitem(sys.modules, "yfinance", types.SimpleNamespace(Ticker=Ticker))
    with pytest.raises(ValueError, match="no NQ=F bars"):      # an empty answer still says so
        K.fetch_yahoo_nq(now_s=1798664700)
    assert asked == [("NQ=F", {"period": "1mo", "interval": "5m"})]
