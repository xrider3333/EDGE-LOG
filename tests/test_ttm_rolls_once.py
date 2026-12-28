"""The two TTM files that take the ES contract switches out themselves get real contract prices from the engine, never
prices that are adjusted already (found 2026-12-27: every switch came off twice, 17 of 251 trades were different)."""
import os
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from api import paper as P                               # noqa: E402
from augur_engine import rolls as R                      # noqa: E402
from augur_engine.strategies import load_strategy        # noqa: E402

FILES = ["TTMSQZ_3_0_ES30SSOF2R.py", "TTMSQZ_3_0_ES30SSOF2R347.py"]


def _arrays(source):
    days = pd.bdate_range("2016-02-29", "2016-03-18")
    idx = pd.DatetimeIndex([d + pd.Timedelta(minutes=570 + 30 * k) for d in days for k in range(13)]).tz_localize("US/Eastern")
    c = 2000.0 + np.cumsum(np.full(len(idx), 0.25))
    return dict(open=c.copy(), high=c + 1, low=c - 1, close=c, volume=np.ones(len(idx)), day_id=np.repeat(np.arange(len(days)), 13),
                index=idx, meta=dict(instrument="ES", source=source, timeframe="30m", name="ES 30m test"))


@pytest.mark.parametrize("name", FILES)
def test_the_engine_hands_over_real_contract_prices(name):
    mod, a = load_strategy(name), _arrays("db_noadj_rth")
    plan = R.plan_for(mod, a, mod.__file__, {"eod_cutoff": 5, "kc_mult": 1.5})
    assert plan["method"] == "raw" and not plan.get("adjust")
    assert np.array_equal(R.apply_plan(a, plan)["close"], a["close"])


@pytest.mark.parametrize("name", FILES)
def test_an_already_adjusted_price_file_is_refused(name):
    mod = load_strategy(name)
    with pytest.raises(R.RollGuardError, match="twice"):
        R.plan_for(mod, _arrays("db_adj_rth"), mod.__file__, {"eod_cutoff": 5, "kc_mult": 1.5})


def test_every_paper_leg_on_these_files_shows_contract_prices():
    legs = [l for l in P.PAPER_LEGS if l["strategy"] in FILES]
    assert sorted(l["key"] for l in legs) == ["TTM_299_SSOF2R", "TTM_299_SSOF2R5", "TTM_458_KEEL"]
    assert all(l.get("contract_px") and callable(load_strategy(l["strategy"]).roll_offsets) for l in legs)


def test_the_two_plain_paper_legs_show_the_size_the_file_traded():
    """The file folds its size (1, 1.5 or 2.25) into the points; without `size_contract` the row said 1 for every trade
    (14 October 2026: 36 points and 4,009 dollars). Money is the same either way."""
    legs = {l["key"]: l for l in P.PAPER_LEGS}
    for k in ("TTM_299_SSOF2R", "TTM_299_SSOF2R5"):
        assert legs[k].get("size_contract") and P._leg_accepts_return_levels(legs[k]["strategy"])
    cost, raw, s = legs["TTM_299_SSOF2R5"]["cost_pts"], 36.0, 2.25
    folded = s * raw - (s - 1.0) * cost - cost               # the file's fold, then the engine's one cost
    assert folded / s == pytest.approx(raw - cost)            # what run_shadow writes as pnl_pts beside size 2.25
