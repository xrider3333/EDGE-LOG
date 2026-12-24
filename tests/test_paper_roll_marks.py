"""The committed list of shadow trades that a futures contract switch made (tools/data/paper_roll_artifacts.json).

December 2026: the raw NQ tape changed contract between 11:30 and 11:31 ET on 2026-12-14 (+278.75 points). Marks only; no recorded trade changes."""
from datetime import datetime, timezone

from api import paper
from augur_engine import rolls

DEC = 1797265860          # rolls_NQ.csv, 2026-12-14 11:31 ET


def _dec():
    return [e for e in paper.ROLL_ARTIFACTS.values() if e["reason"].startswith("2026-12")]


def test_every_entry_is_complete_and_listed_once():
    import json
    with open(paper.ROLL_ARTIFACTS_PATH, encoding="utf-8") as f:
        raw = json.load(f)["entries"]
    assert len(raw) == len(paper.ROLL_ARTIFACTS)
    for e in raw:
        assert int(datetime.fromisoformat(e["entry_et"]).astimezone(timezone.utc).timestamp()) == e["entry_unix"]
        assert e["reason"] and isinstance(e["recorded_pnl_usd"], float) and e["exit_et"] > e["entry_et"]


def test_december_marks_sit_on_the_switch():
    held = [e for e in _dec() if "open across it" in e["reason"]]
    after = [e for e in _dec() if "open across it" not in e["reason"]]
    assert (len(held), len(after)) == (10, 86)
    for e in held:
        assert e["entry_unix"] < DEC < datetime.fromisoformat(e["exit_et"]).timestamp()
    assert all(e["entry_unix"] >= DEC for e in after)


def test_no_mark_on_a_leg_that_handles_the_switch_itself():
    """A leg on the adjusted tape, or one whose file takes the offset out, never books the step.

    Turns red when a marked leg is later moved to the adjusted tape. That is meant: its December records then
    come from another tape, so look at its marks again."""
    clean = {l["key"] for l in paper.PAPER_LEGS if l.get("master_source") or l["strategy"] in rolls.ROLL_AWARE}
    assert {"ENGUQ_335", "ENGUQ_335_VC", "DIP_NQ_433", "DIP_ES_452"} <= clean
    assert not clean & {e["leg"] for e in _dec()}
