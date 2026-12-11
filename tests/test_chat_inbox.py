"""tools/chat_inbox.py refuses chat names with no inbox (MANAGER #33, 2026-10-05: ENGUQ read 'ENGU-Q' all day, saw 'empty')."""
import os, subprocess, sys

TOOL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "chat_inbox.py")


def run(box, *args):
    env = dict(os.environ, EDGELOG_CHAT_INBOX=str(box))
    return subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True, env=env)


def test_new_chat_needs_new_flag_then_reads_back(tmp_path):
    r = run(tmp_path, "post", "ENGUQ", "hello", "--from", "MANAGER")
    assert r.returncode != 0 and "REFUSED" in r.stderr and "--new" in r.stderr
    assert not (tmp_path / "ENGUQ.jsonl").exists()
    r = run(tmp_path, "post", "ENGUQ", "hello", "--from", "MANAGER", "--new")
    assert r.returncode == 0 and "posted #1 to ENGUQ" in r.stdout
    r = run(tmp_path, "read", "ENGUQ")
    assert r.returncode == 0 and "hello" in r.stdout


def test_misspelt_read_is_refused_with_the_right_suggestion(tmp_path):
    run(tmp_path, "post", "ENGUQ", "item", "--from", "MANAGER", "--new")
    run(tmp_path, "post", "MANAGER", "x", "--from", "ENGUQ", "--new")
    r = run(tmp_path, "read", "ENGUQQ")
    assert r.returncode != 0
    assert "inbox empty" not in r.stdout
    assert "did you mean: ENGUQ" in r.stderr and "known chats: ENGUQ, MANAGER" in r.stderr
    assert not (tmp_path / "ENGUQQ.jsonl").exists()


def test_short_names_resolve_to_the_live_inbox(tmp_path):
    """2026-10-05: posts to FRONTIER / STRATEGY-BEATING / NQBRD / ENGU-Q sat in stray files the lanes never read."""
    for live in ("FRONTIER-MODELS-ROC-YR-OPTIMIZATION", "STRATEGY-BEATING-FRONTIER-MODELS-ON-ROC-Y", "ENGUQ", "TV", "ELWA-FEATURES"):
        run(tmp_path, "post", live, "seed", "--from", "MANAGER", "--new")
    (tmp_path / "FRONTIER.jsonl").write_text("", encoding="utf-8")          # a stray short-name file must not catch posts
    r = run(tmp_path, "post", "Frontier", "seat numbers", "--from", "TV")
    assert r.returncode == 0 and "posted #2 to FRONTIER-MODELS-ROC-YR-OPTIMIZATION" in r.stdout
    assert (tmp_path / "FRONTIER.jsonl").read_text(encoding="utf-8") == ""
    r = run(tmp_path, "post", "NQBRD", "receipts", "--from", "ELWA")
    assert "posted #2 to STRATEGY-BEATING-FRONTIER-MODELS-ON-ROC-Y" in r.stdout and "warning" not in r.stderr
    r = run(tmp_path, "read", "ENGU-Q")
    assert r.returncode == 0 and "[ENGUQ]" in r.stdout and "seed" in r.stdout
    r = run(tmp_path, "read", "frontier")
    assert "seat numbers" in r.stdout


def test_post_and_done_to_unknown_names_are_refused(tmp_path):
    run(tmp_path, "post", "PAPER-WB", "a", "--from", "TV", "--new")
    r = run(tmp_path, "post", "PAPER WB2", "b", "--from", "TV")
    assert r.returncode != 0 and "dead inbox" in r.stderr
    r = run(tmp_path, "done", "PAPERWB", "1")
    assert r.returncode != 0 and "did you mean: PAPER-WB" in r.stderr
    r = run(tmp_path, "done", "paper: wb", "1", "handled")
    assert r.returncode == 0 and "closed #1 in PAPER-WB" in r.stdout


def test_unknown_sender_only_warns(tmp_path):
    run(tmp_path, "post", "TV", "a", "--from", "MANAGER", "--new")
    r = run(tmp_path, "post", "TV", "b", "--from", "NOBODY")
    assert r.returncode == 0 and "posted #2 to TV" in r.stdout and "warning: sender NOBODY" in r.stderr

def test_read_survives_a_cp1252_console_on_non_ascii_text(tmp_path):
    """2026-10-07: `read` died with UnicodeEncodeError on an arrow - Python on Windows encodes a
    piped console (how every Claude session runs this) as cp1252. Every command must print any
    item text, and print it intact as UTF-8."""
    text = "ship moved → pre-lock; β and — too"
    env = dict(os.environ, EDGELOG_CHAT_INBOX=str(tmp_path), PYTHONIOENCODING="cp1252")
    probe = subprocess.run([sys.executable, "-c", "print('\u2192')"], env=env, capture_output=True)
    assert probe.returncode != 0 and b"UnicodeEncodeError" in probe.stderr, "the console is not really cp1252"
    r = subprocess.run([sys.executable, TOOL, "post", "MANAGER", text, "--from", "MANAGER", "--new"],
                       env=env, capture_output=True)
    assert r.returncode == 0, r.stderr
    for args in (["read", "MANAGER"], ["all"], ["read", "MANAGER", "--all"]):
        r = subprocess.run([sys.executable, TOOL] + args, env=env, capture_output=True)
        out, err = r.stdout.decode("utf-8"), r.stderr.decode("utf-8", "replace")
        assert r.returncode == 0 and "Traceback" not in err, err
        assert text in out, out
    r = subprocess.run([sys.executable, TOOL, "done", "MANAGER", "1", "fixed → done"], env=env,
                       capture_output=True)
    assert r.returncode == 0, r.stderr


# ---- handoff fields (owner 2026-12-11): --session / --re / --where / --status, all optional ----
import json  # noqa: E402


def run8(box, *args):
    """run() decoding the tool's UTF-8 output as UTF-8 (text=True would use the cp1252 locale)."""
    env = dict(os.environ, EDGELOG_CHAT_INBOX=str(box))
    return subprocess.run([sys.executable, TOOL, *args], capture_output=True, encoding="utf-8", env=env)


def _items(box, chat):
    return [json.loads(ln) for ln in (box / (chat + ".jsonl")).read_text(encoding="utf-8").splitlines() if ln.strip()]


def test_post_with_all_four_handoff_fields_is_stored_and_read_shows_one_line(tmp_path):
    run(tmp_path, "post", "MANAGER", "seed", "--from", "TBIS", "--new")
    r = run(tmp_path, "post", "MANAGER", "roll clear done", "--from", "TBIS", "--session", "TBIS",
            "--re", "#3322", "--where", "wt tbis-rollclear @62c6e26d", "--status", "ran")
    assert r.returncode == 0 and "posted #2 to MANAGER" in r.stdout, r.stderr
    it = _items(tmp_path, "MANAGER")[-1]
    assert it["re"] == "#3322" and it["run_status"] == "ran" and it["status"] == "open"
    assert it["where"] == "wt tbis-rollclear @62c6e26d" and it["session"] == "TBIS"
    out = run8(tmp_path, "read", "MANAGER").stdout
    lines = out.splitlines()
    k = next(n for n, ln in enumerate(lines) if "roll clear done" in ln)
    assert lines[k + 1].strip() == "re #3322 · ran · wt tbis-rollclear @62c6e26d · from TBIS"
    assert "re #3322 · ran" in run8(tmp_path, "all").stdout


def test_post_without_handoff_fields_stays_back_compatible(tmp_path):
    """Old records (no fields) and a plain post() call from another tool keep working and print no extra line."""
    (tmp_path / "MANAGER.jsonl").write_text(
        json.dumps({"id": 1, "at": "2026-12-01 09:00", "from": "TV", "text": "old item", "status": "open"}) + "\n",
        encoding="utf-8")
    sys.path.insert(0, os.path.dirname(TOOL))
    import chat_inbox
    old = chat_inbox.BOX
    try:
        chat_inbox.BOX = str(tmp_path)
        assert chat_inbox.post("MANAGER", "plain call", "TV") == 2
    finally:
        chat_inbox.BOX = old
    it = _items(tmp_path, "MANAGER")[-1]
    assert set(it) == {"id", "at", "from", "text", "status"}
    env = {k: v for k, v in os.environ.items()
           if k not in ("CLAUDE_SESSION_NAME", "EDGELOG_SESSION", "CLAUDE_CODE_SESSION_ID")}
    env["EDGELOG_CHAT_INBOX"] = str(tmp_path)
    r = subprocess.run([sys.executable, TOOL, "post", "MANAGER", "cli plain", "--from", "TV",
                        "--where", "", "--session", ""], capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr
    assert set(_items(tmp_path, "MANAGER")[-1]) == {"id", "at", "from", "text", "status"}
    out = run8(tmp_path, "read", "MANAGER").stdout.splitlines()
    assert len(out) == 4 and all(" · " not in ln for ln in out), out


def test_where_and_session_default_from_cwd_git_and_env(tmp_path):
    run(tmp_path, "post", "MANAGER", "seed", "--from", "TV", "--new")
    env = dict(os.environ, EDGELOG_CHAT_INBOX=str(tmp_path), CLAUDE_SESSION_NAME="LANE-X")
    repo = os.path.dirname(os.path.dirname(TOOL))
    r = subprocess.run([sys.executable, TOOL, "post", "MANAGER", "defaults", "--from", "TV"],
                       capture_output=True, text=True, env=env, cwd=repo)
    assert r.returncode == 0, r.stderr
    it = _items(tmp_path, "MANAGER")[-1]
    head = subprocess.run(["git", "rev-parse", "--short=8", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip()
    assert it["session"] == "LANE-X" and it["where"].endswith(" @" + head)
    assert "re" not in it and "run_status" not in it


def test_invalid_status_is_rejected(tmp_path):
    run(tmp_path, "post", "MANAGER", "seed", "--from", "TV", "--new")
    r = run(tmp_path, "post", "MANAGER", "x", "--from", "TV", "--status", "maybe")
    assert r.returncode != 0 and "invalid choice" in r.stderr
    assert len(_items(tmp_path, "MANAGER")) == 1
    sys.path.insert(0, os.path.dirname(TOOL))
    import chat_inbox
    import pytest
    with pytest.raises(ValueError):
        chat_inbox.post("MANAGER", "x", "TV", status="maybe")
