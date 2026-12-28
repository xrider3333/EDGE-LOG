"""THE PER-TRADE FIGURES of one stretch, written once (board 408). Stdlib only: tools/run_record.py loads this FILE
without the engine package, as it does augur_engine/drawdowns.py.

trade_stats(net, years) is what a chat record, a book run and a backfill all use, so one name is one formula:
  wins / losses   trades above / below zero (a trade of exactly 0 is in `trades` only)
  pf              gross win / gross loss
  win_rate        percent of ALL trades, 0 to 100
  avg_win_usd     average winning trade, positive
  avg_loss_usd    average losing trade, POSITIVE
  ev_r            average trade / average loss (the page's _reEvR)
  r_per_year      ev_r x trades / years
  sharpe          per TRADE, annualised by sqrt(trades a year) - never a daily one under this name
  sortino_trade   the same for the downside. A record's `sortino` is the DAILY one; two names, never mixed
A trade that was skipped (size 0) is not a trade: leave it out of `net` before calling."""
import math

FIELDS = ("wins", "losses", "pf", "win_rate", "avg_win_usd", "avg_loss_usd", "ev_r", "r_per_year", "sharpe",
          "sortino_trade")


def sharpe_from_pnls(pnls, years):
    """Annualized Sharpe of a per-trade NET-PnL list. None when too few trades, no
    span, or no dispersion - never a number standing in for a missing one.

    THE ONE DEFINITION (v73.7x). ml_gate._risk_adj used to carry its own copy for the
    GATE / TILT / HYBRID blocks - sample (n-1) deviation, and a downside term built from
    deviations-about-the-mean of the losing trades - so the same SORTINO row meant one
    thing on the RAW tab and another on the GATE tab. Both now come through here:
    population deviation, downside = squared shortfall below ZERO, annualised by
    sqrt(trades per year). Runs scored before this keep the scalars they saved."""
    p = [float(x) for x in (pnls or [])]
    n = len(p)
    if n < 3 or not years or years <= 0:
        return None
    mean = sum(p) / n
    sd = (sum((x - mean) ** 2 for x in p) / n) ** 0.5
    if sd <= 0:
        return None
    return (mean / sd) * ((n / years) ** 0.5)


def sortino_from_pnls(pnls, years):
    """Annualized Sortino - Sharpe with only DOWNSIDE dispersion in the denominator
    (squared shortfall below zero, over ALL n trades). See sharpe_from_pnls."""
    p = [float(x) for x in (pnls or [])]
    n = len(p)
    if n < 3 or not years or years <= 0:
        return None
    mean = sum(p) / n
    dd = (sum(min(0.0, x) ** 2 for x in p) / n) ** 0.5
    if dd <= 0:
        return None
    return (mean / dd) * ((n / years) ** 0.5)


def trade_stats(net, years):
    """(figures, why): every name of FIELDS in `figures`, None where the list cannot give it, and then the reason
    in `why`. ValueError on a trade that is not a finite number."""
    p = [float(x) for x in net]
    for i, x in enumerate(p):
        if not math.isfinite(x):
            raise ValueError("trade %d is not a finite number (%r)" % (i, x))
    n = len(p)
    f, why = dict.fromkeys(FIELDS), {}
    if not n:
        return f, dict.fromkeys(FIELDS, "no trades")
    win, los = [x for x in p if x > 0], [-x for x in p if x < 0]
    ok_years = bool(years and years > 0)
    f["wins"], f["losses"], f["win_rate"] = len(win), len(los), 100.0 * len(win) / n
    f["avg_win_usd"] = math.fsum(win) / len(win) if win else None
    if los:
        gl = math.fsum(los)
        f["pf"], f["avg_loss_usd"] = math.fsum(win) / gl, gl / len(los)
        f["ev_r"] = math.fsum(p) / n / f["avg_loss_usd"]
        f["r_per_year"] = f["ev_r"] * n / years if ok_years else None
    f["sharpe"], f["sortino_trade"] = sharpe_from_pnls(p, years), sortino_from_pnls(p, years)
    for k in FIELDS:
        if f[k] is None:
            why[k] = ("no winning trade" if k == "avg_win_usd" else
                      "no losing trade" if not los and k != "sharpe" else
                      "no length of the stretch" if not ok_years else
                      "fewer than 3 trades" if n < 3 else "every trade is the same size")
    return f, why
