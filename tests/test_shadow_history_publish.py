"""tools/shadow_history_publish.py (board 446): every closed shadow trade of a box backup in one
document of its own, built by the box's own code, never replacing a fuller or newer one."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from api import qqq_exec as qe  # noqa: E402
from tools import fs_mirror as M  # noqa: E402
from tools import pull_box_ledgers as pb  # noqa: E402
from tools import shadow_history_publish as shp  # noqa: E402

COLS = "emitted_at,leg,event,side,ref_time,ref_price,shares,reason,bar_source,trade_id,size,keel_size"


def _trade(leg, n, exit_px=701.0, side="long", size="1.245", closed=True):
    tid, t = f"{leg}-{n}", f"2026-10-{n:02d}T10:00:00-04:00"
    rows = [f"{t},{leg},ENTRY,{side},{t},700.0,1,,webull,{tid},{size},"]
    if closed:
        x = t.replace("T10", "T11")
        rows.append(f"{x},{leg},EXIT,{side},{x},{exit_px},1,,webull,{tid},{size},")
    return rows


def _run(tmp, name, rows, shares=10):
    d = tmp / name
    (d / "cloud_signal" / "shadow").mkdir(parents=True)
    (d / "qqq_exec").mkdir()
    (d / "cloud_signal" / "shadow" / "signals.csv").write_text("\n".join([COLS] + rows) + "\n", encoding="utf-8")
    (d / "qqq_exec" / "config.json").write_text(json.dumps({"shares": {"ENGUQ": shares}}), encoding="utf-8")
    return str(d)


@pytest.fixture
def con():
    return M.connect(":memory:")


def _rows(n, start=1):
    return [r for i in range(start, start + n) for r in _trade("DIP_424F", i)]


def test_closed_trades_only_and_field_for_field_the_boxs_row(tmp_path, con):
    run = _run(tmp_path, "2026-12-29_1445", _rows(2) + _trade("NOISE_422_PLAIN", 5, 698.5, "short")
               + _trade("ENGUQ_335", 9, closed=False))
    doc = shp.publish(run, con=con)
    assert doc["n"] == 3 and [t["trade_id"] for t in doc["trades"]] == ["NOISE_422_PLAIN-5", "DIP_424F-2", "DIP_424F-1"]
    assert shp.totals(doc["trades"]) == {"DIP_424F": (2, 24.9), "NOISE_422_PLAIN": (1, 18.68)} or \
        shp.totals(doc["trades"]) == {"DIP_424F": (2, 24.9), "NOISE_422_PLAIN": (1, 18.67)}
    from tools import shadow_legs_report as slr
    from api import cloud_signal as cs
    trades, _l, _e = qe._parse_shadow_ledger(os.path.join(run, *shp.LEDGER), slr, cs)
    box = {t["trade_id"]: qe._shadow_trade_row(t, 10, None, slr) for t in trades}
    for t in doc["trades"]:
        assert dict(t, mark_px=None, unreal_usd=None) == box[t["trade_id"]]
    assert M.get(con, shp.DOC_PATH) == doc
    assert M.get(con, "meta/qqq_exec") is None, "the box's own document is never touched"


def test_the_store_accepts_the_path():
    assert not M.is_live(M.doc_path(shp.DOC_PATH))


def test_a_lost_trade_or_an_older_backup_never_replaces_the_list(tmp_path, con):
    full = shp.publish(_run(tmp_path, "2026-12-29_1445", _rows(3)), con=con)
    with pytest.raises(shp.Refused, match="1 published trade"):
        shp.publish(_run(tmp_path, "2026-12-30_1445", _rows(2)), con=con)
    with pytest.raises(shp.Refused, match="newer"):
        shp.publish(_run(tmp_path, "2026-12-28_1445", _rows(4)), con=con)
    assert M.get(con, shp.DOC_PATH) == full
    assert shp.publish(str(tmp_path / "2026-12-30_1445"), allow_fewer=True, con=con)["n"] == 2


@pytest.mark.parametrize("rows", [[], _trade("ENGUQ_335", 9, closed=False)])
def test_no_closed_trade_writes_nothing(tmp_path, con, rows):
    with pytest.raises(shp.Refused):
        shp.publish(_run(tmp_path, "2026-12-29_1445", rows), con=con)
    assert M.get(con, shp.DOC_PATH) is None


def test_too_big_is_refused_never_cut(tmp_path, con, monkeypatch):
    monkeypatch.setattr(qe, "FS_DOC_BUDGET_BYTES", 300)
    with pytest.raises(shp.Refused, match="too big"):
        shp.publish(_run(tmp_path, "2026-12-29_1445", _rows(3)), con=con)
    assert M.get(con, shp.DOC_PATH) is None


def test_newest_run_skips_half_copies_and_folders_without_the_ledger(tmp_path):
    _run(tmp_path, "2026-12-28_1445", _rows(1))
    _run(tmp_path, "2026-12-29_1445.partial", _rows(1))
    (tmp_path / "2026-12-30_1445").mkdir()
    assert os.path.basename(shp.newest_run(str(tmp_path))) == "2026-12-28_1445"


def test_the_nightly_backup_reports_it_and_a_failure_never_fails_the_backup(tmp_path, monkeypatch):
    from tools import chat_inbox
    lines, posts = [], []
    monkeypatch.setattr(chat_inbox, "post", lambda chat, text, frm: posts.append((chat, text)))
    monkeypatch.setattr(pb, "_log", lines.append)
    monkeypatch.setattr(shp, "publish", lambda run: {"n": 7})
    pb._publish_shadow_history("x")
    assert posts == []

    def boom(run):
        raise shp.Refused("gone")
    monkeypatch.setattr(shp, "publish", boom)
    pb._publish_shadow_history("x")
    assert lines == ["SHADOW HISTORY written: 7 closed trades", "SHADOW HISTORY not written: Refused: gone"]
    assert [c for c, _t in posts] == ["MANAGER", "PAPER-WB"] and all("gone" in t for _c, t in posts)
