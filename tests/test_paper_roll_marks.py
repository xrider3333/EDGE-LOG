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


# ---- question 24, 27 December 2026: 55 marks on, one off, 28 sizes
def _raw():
    import json
    with open(paper.ROLL_ARTIFACTS_PATH, encoding="utf-8") as f:
        return json.load(f)


def test_the_three_lists_hold_what_the_owner_said_yes_to():
    d = _raw()
    assert (len(d["entries"]), len(d["cleared"]), len(d["sizes"])) == (166, 1, 28)
    assert set(paper.ROLL_CLEARED) == {("ORB", 1789566300)} and ("ORB", 1789566300) not in paper.ROLL_ARTIFACTS
    assert ("ORB_R6", 1789572000) in paper.ROLL_ARTIFACTS and ("ORB_R6", 1789582200) not in paper.ROLL_ARTIFACTS
    assert len(paper.SIZE_FIXES) == 28 and not set(paper.SIZE_FIXES) & set(paper.ROLL_ARTIFACTS)
    for e in d["cleared"] + d["sizes"]:
        assert int(datetime.fromisoformat(e["entry_et"]).astimezone(timezone.utc).timestamp()) == e["entry_unix"] and e["note"]
    for e in d["sizes"]:
        assert e["size"] in (1.0, 1.5) and abs(e["size_was"] - e["size"]) > 0.1


def _t(sec, size, pts):
    from datetime import timedelta
    e = datetime.fromtimestamp(sec, timezone.utc)
    return {"entry_dt": e, "exit_dt": e + timedelta(hours=1), "size": size, "pnl_pts": pts, "pnl_usd": pts * 20.0 * size}


def test_a_listed_size_is_replaced_and_everything_else_is_left_alone():
    ts = [_t(1797446700, 1.5, -23.533), _t(1797446700 + 300, 1.5, 10.0)]
    a, b = paper._with_size_fixes("ORB_R6_C15", ts)
    assert (a["size"], round(a["pnl_usd"], 2), a["pnl_pts"]) == (1.0, -470.66, -23.533)
    assert b is ts[1] and ts[0]["size"] == 1.5                                             # the input is not changed
    assert paper._with_size_fixes("ORB_R6", ts) == ts                                       # same time, another leg
    again = paper._with_size_fixes("ORB_R6_C15", [a])[0]
    assert (again["size"], round(again["pnl_usd"], 2)) == (1.0, -470.66)                     # a right size stays right


def test_a_missing_list_or_a_file_without_the_new_parts_changes_nothing(tmp_path):
    p = tmp_path / "x.json"
    p.write_text('{"entries": []}', encoding="utf-8")
    assert paper._load_roll_artifacts(str(p), part="sizes") == {} == paper._load_roll_artifacts(str(tmp_path / "no.json"), part="cleared")
