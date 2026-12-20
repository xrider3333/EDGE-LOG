# AUGUR-SOURCE: claude
"""MISC GAPDN 1.0R - MISC_GAPDN_1_0 with the names under the short-sale restriction IN.

Provenance: chat 34 STRATEGY HUNT, super dive 2026-12-19; prereg C:/EdgeLog/manager/prereg/superdive1219-gapdn.md
(addendum A, cell r2-B). Everything - the in-play list, the gap rule, the 09:35 entry, the ATR buy stop, the
closing-print exit, the pinned side panel, the measured costs, $100,000 a basket - is MISC_GAPDN_1_0.py's, imported
rather than copied. The ONE difference: a name that opened 10%+ under its prior close is taken too.

WHY IT IS A SEPARATE FILE AND NOT A KNOB. A stock that falls 10% from its prior close trades under SEC Rule 201 for the
rest of that session and the next: a short sale may only execute ABOVE the national best bid. The parent's fill (the
09:35 print less a half spread = selling at the bid) is not available on those names; the real fill is a resting sell
one tick above the bid, which earns the spread when it fills and MISSES the names that drop without an uptick - the
winners. This file's numbers are therefore an UPPER reading on those names (in-sample they are 40% of the names
taken, 1,112 of 2,809, and earn about the same per name as the rest: 22 bp against 19 bp net at a 1 ATR stop). A
search must never switch between the two fill models, so the choice is a file, not a knob. Trade it only after a
paper line shows the restricted names fill.

In-sample (2016-01-26 .. 2025-06-30, measured costs, one basket a session): stop 1 ATR 12.2 R a year (t 3.2); stop 2
ATR 8.8 R a year (t 4.2). The year 2025-07-01 .. 2026-06-30 has never been read for this rule.
"""
import os
from importlib import util as _u

_sp = _u.spec_from_file_location(
    "MISC_GAPDN_1_0", os.path.join(os.path.dirname(os.path.abspath(__file__)), "MISC_GAPDN_1_0.py"))
_p = _u.module_from_spec(_sp); _sp.loader.exec_module(_p)

STRATEGY_NAME = "MISC GAPDN 1.0R · the gap-down short with short-sale-restricted names in"
DESCRIPTION = ("MISC GAPDN 1.0 (short the day's in-play stocks that opened 3%+ and 2+ ATR lower, 09:35 to the close, "
               "ATR buy stop, $100k a basket) with names that opened 10%+ down taken too. Those names can only be "
               "shorted above the bid, so this file's fills on them are an upper reading.")

_AUGUR_MARKET = dict(_p._AUGUR_MARKET)
_AUGUR_PARENT = "MISC_GAPDN_1_0.py"

DEFAULT_PARAMS = {k: dict(v) for k, v in _p.DEFAULT_PARAMS.items()}
PARAM_GRID_PRESETS = {k: dict(v) for k, v in _p.PARAM_GRID_PRESETS.items()}
PNL_UNITS = _p.PNL_UNITS


def run_backtest(opens, highs, lows, closes, volumes=None, day_id=None, index=None,
                 stop_atr: float = 1.0, gap_atr: float = 2.0, gap_min_pct: float = 3.0,
                 return_trades: bool = False, _stop_event=None, _pause_event=None, return_levels: bool = False,
                 **_ignore):
    return _p.run_backtest(opens, highs, lows, closes, volumes=volumes, day_id=day_id, index=index,
                           stop_atr=stop_atr, gap_atr=gap_atr, gap_min_pct=gap_min_pct, restricted_in=True,
                           return_trades=return_trades, _stop_event=_stop_event, _pause_event=_pause_event,
                           return_levels=return_levels)


mark_open_trades = _p.mark_open_trades
