# AUGUR-SOURCE: claude-review
"""
NOISE 1.1 N304S -- the #304 / #422 NOISE core with a TIGHTER protective stop (1.0 / 1.25 / 1.5 in place of 1.75).

Hunt noise1220 r1, amendment 1 (2026-12-20). The stop was tuned when every trade was one fixed contract. At a fixed
1% risk a tighter stop also sets the size, so it was read again: engine trades 2016-07-14..2025-06-30, no size tilt,
every book rescaled to a 25% drawdown: stop 1.25 = 36.9 %/yr against 34.5 for 1.75 (+2.4), bootstrap 93%, +1.3 when
stops fill 1 point worse. Small, and NOT confirmed with the 1.75x size tilt on, so this file carries no tilt.

Same file as NOISE_1_1_N304.py (243 cells, out-of-set cells refused, never clamped) with the stop range moved from
1.5-2.0 to 1.0-1.5 and the 5-minute bar. The old stop 1.75 is outside the set on purpose: this run judges the tight
stop family; the comparison with 1.75 is made outside, on the same folds. Judge it at Fixed 1% risk and at equal
drawdown; the tighter stop always shows a higher raw return because it trades bigger.
"""
import importlib.util as _ilu
import os as _os

import numpy as _np

_HERE = _os.path.dirname(_os.path.abspath(__file__))


def _load(fn, alias):
    sp = _ilu.spec_from_file_location(alias, _os.path.join(_HERE, fn))
    m = _ilu.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


_base = _load("NOISE_1_0.py", "_n10_for_noise_1_1_n304s")

STRATEGY_NAME = "NOISE 1.1 crown core, tighter stop"
DESCRIPTION = "The NOISE crown core (run 304), one contract, with the protective stop searched at 1.0 / 1.25 / 1.5 instead of 1.75 and the other four knobs one step either side."

_AUGUR_MARKET = {"instrument": "NQ", "timeframe": "5m"}
_AUGUR_PARENT = "NOISE_1_0.py"

_FROZEN = {'exit_mode': 'vwap', 'side': 'Both', 'window': 'all_day', 'flat_eod': True, 'skip_holidays': False, 'stop_mode': 'bandwidth', 'confirm_bars': 1, 'daytype_mode': 'skip_bot_short', 'daytype_lo': 0.2, 'daytype_hi': 0.8}

_CENTER = {'lookback': 40, 'band_mult_long': 0.75, 'band_mult_short': 1.5, 'stop_k': 1.25, 'vol_skip_pct': 95.0}

_ADMISSIBLE = {'lookback': [36, 40, 44], 'band_mult_long': [0.5, 0.75, 1.0], 'band_mult_short': [1.25, 1.5, 1.75], 'stop_k': [1.0, 1.25, 1.5], 'vol_skip_pct': [92.5, 95.0, 97.5]}

DEFAULT_PARAMS = {
    "lookback": {"default": 40, "min": 36, "max": 44, "step": 4, "type": "int", "label": "Noise lookback (sessions)"},
    "band_mult_long": {"default": 0.75, "min": 0.5, "max": 1.0, "step": 0.25, "type": "float", "label": "Upper band width (x noise)"},
    "band_mult_short": {"default": 1.5, "min": 1.25, "max": 1.75, "step": 0.25, "type": "float", "label": "Lower band width (x noise)"},
    "stop_k": {"default": 1.25, "min": 1.0, "max": 1.5, "step": 0.25, "type": "float", "label": "Protective stop size"},
    "vol_skip_pct": {"default": 95.0, "min": 92.5, "max": 97.5, "step": 2.5, "type": "float", "label": "Skip entries above prior-day volatility percentile"},
}

PARAM_GRID_PRESETS = {"Short  (the fenced 243-cell neighbourhood)": dict(_ADMISSIBLE)}


def _in_set(p):
    for k, allowed in _ADMISSIBLE.items():
        if not any(abs(float(p[k]) - float(a)) < 1e-9 for a in allowed):
            return False
    return True


def run_backtest(opens, highs, lows, closes, volumes=None, day_id=None, index=None,
                 return_trades=False, _stop_event=None, _pause_event=None, return_levels=False, **kw):
    p = {k: kw.get(k, v) for k, v in _CENTER.items()}
    if not _in_set(p):
        return None          # outside the pre-registered set - refused, never clamped
    for k in ("lookback", "confirm_bars"):
        if k in p:
            p[k] = int(round(float(p[k])))
    call = dict(_FROZEN)
    call.update(p)
    if return_trades and return_levels:
        call["return_levels"] = True       # board 293 (12-12): NOISE_1_0's initial stop per trade (logging only)
    return _base.run_backtest(opens, highs, lows, closes, volumes=volumes, day_id=day_id,
                              return_trades=return_trades, _stop_event=_stop_event,
                              _pause_event=_pause_event, **call)
