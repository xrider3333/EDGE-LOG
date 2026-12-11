"""CHAT INBOX - hand an issue from one chat to another without the owner approving every message.

Owner 2026-09-24: "make sure other chats get the messages when ... messages from one chat surface issues
that another chat needs to address. not sure how to manage it and dont want to have to approve it
everytime or be on it 24/7."

Why a file and not SendMessage: a live cross-session message is held for the owner's approval whenever
the receiving chat runs in a stricter permission mode, and it expires if nobody clicks. A file on this
machine needs no approval, survives restarts, and is read by the receiving chat on its own schedule.

Where: C:\\EdgeLog\\chat_inbox\\<CHAT>.jsonl - outside git, so no commits, no push races, visible to every
chat on the machine the moment it is written. <CHAT> is the chat's name as ListAgents prints it,
upper-cased with spaces and punctuation turned into '-' (e.g. "Paper: WB" -> PAPER-WB).

    python tools/chat_inbox.py read  NOISE                        # open items for the NOISE chat
    python tools/chat_inbox.py post  NOISE --from TV "text"       # hand an issue to NOISE
    python tools/chat_inbox.py done  NOISE 3 "what was done"      # close item 3 in NOISE's inbox
    python tools/chat_inbox.py all                                # every chat's open items (owner view)
    python tools/chat_inbox.py post  NEWCHAT --from TV "text" --new   # first message to a chat that has no inbox yet
    python tools/chat_inbox.py post  MANAGER --from TBIS "result" --re "#3322" --status ran --where "wt tbis-rollclear @62c6e26d"

HANDOFF FIELDS (owner 2026-12-11), all optional - old posts and callers without them keep working:
  --session  sending session name/id   (default: env CLAUDE_SESSION_NAME / EDGELOG_SESSION, else the
                                         first 8 chars of CLAUDE_CODE_SESSION_ID, else blank)
  --re       the inbox # or request this answers, e.g. "#3322"
  --where    folder or worktree + commit the work ran in (default: the cwd, as "wt <name>" inside a
             session worktree, plus " @<git short HEAD>" when the cwd is a git checkout)
  --status   ran | predicted - was the result actually run, or only predicted / expected
`read` / `all` show the set ones on one line under the header: "re #3322 · ran · wt x @62c6e26d · from TBIS".
Only the CLI fills defaults; post() called from another tool stores only what it is given (no subprocess).

UNKNOWN NAMES ARE REFUSED (2026-10-05, MANAGER #33 after ENGUQ #274): a lane read its inbox all day as "ENGU-Q" while
its items sat in ENGUQ.jsonl, and every read printed "inbox empty". A chat name is known only if its inbox file exists;
read / done / post on any other name exit non-zero, list the known names and suggest the nearest one. Creating a new
chat's inbox takes an explicit `post ... --new`. A `--from` name that has no inbox only warns (the post still lands).

THE RULE every chat follows (CLAUDE.md "Chat inbox"): run `read <your name>` when you start a task and
again before you finish one; act on anything addressed to you or reply by posting back; close what you
handle with `done`. When you find an issue another chat owns, `post` it there - and ALSO try
SendMessage, which is faster when it does get through.
"""
import argparse, datetime, difflib, json, os, re, subprocess, sys

BOX = os.environ.get("EDGELOG_CHAT_INBOX", r"C:\EdgeLog\chat_inbox")


# Short names that grew their own inbox files nobody reads (found 2026-10-05: an actionable XGAP note and two research
# hand-offs sat in FRONTIER / STRATEGY-BEATING / CUSTOM-ML / NQBRD while the chats read their long names). The refusal
# above cannot catch these - the stray files make the short names "known" - so each one resolves to the live inbox.
ALIASES = {"FRONTIER": "FRONTIER-MODELS-ROC-YR-OPTIMIZATION",
           "STRATEGY-BEATING": "STRATEGY-BEATING-FRONTIER-MODELS-ON-ROC-Y",
           "NQBRD": "STRATEGY-BEATING-FRONTIER-MODELS-ON-ROC-Y",      # a family of that lane, not a chat
           "CUSTOM-ML": "CUSTOM-ML-MODEL-OPTIMIZATION",
           "ELWA": "ELWA-FEATURES",
           "ENGU-Q": "ENGUQ"}


def norm(name):
    s = re.sub(r"[^A-Z0-9]+", "-", str(name or "").upper()).strip("-")
    return ALIASES.get(s, s) or "UNKNOWN"


def path(chat):
    return os.path.join(BOX, norm(chat) + ".jsonl")


def load(chat):
    p = path(chat)
    if not os.path.exists(p):
        return []
    out = []
    with open(p, encoding="utf-8") as f:
        for ln in f:
            ln = ln.strip()
            if ln:
                try:
                    out.append(json.loads(ln))
                except ValueError:
                    pass
    return out


def save(chat, items):
    os.makedirs(BOX, exist_ok=True)
    tmp = path(chat) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")
    os.replace(tmp, path(chat))


def known():
    if not os.path.isdir(BOX):
        return []
    return sorted(fn[:-6] for fn in os.listdir(BOX) if fn.endswith(".jsonl"))


def require_known(chat, verb):
    """Exit non-zero on a chat name with no inbox file, listing the known names and the nearest match."""
    name, names = norm(chat), known()
    if name in names:
        return
    squash = {n.replace("-", ""): n for n in names}
    near = [squash[name.replace("-", "")]] if name.replace("-", "") in squash else difflib.get_close_matches(name, names, n=3, cutoff=0.6)
    msg = [f"REFUSED: no chat named {name} - its inbox file does not exist, so {verb} would {'read nothing' if verb != 'post' else 'go to a dead inbox'}."]
    if near:
        msg.append("  did you mean: " + ", ".join(near))
    msg.append("  known chats: " + (", ".join(names) or "(none yet)"))
    if verb == "post":
        msg.append("  a genuinely new chat: add --new to create its inbox.")
    sys.exit("\n".join(msg))


def now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


# Optional handoff fields (owner 2026-12-11). Stored keys: re, run_status ("status" is already open/done), where, session.
STATUSES = ("ran", "predicted")


def post(chat, text, frm, re=None, status=None, where=None, session=None):
    """Append one open item to CHAT's inbox; returns its id. The `post` command, callable from
    another tool (tools/webull_freshness_pc.py posts this way: no console, no subprocess).
    The handoff fields are stored only when given (blank = absent), so old readers see old records."""
    if status and status not in STATUSES:
        raise ValueError("status must be one of %s, got %r" % ("/".join(STATUSES), status))
    items = load(chat)
    nid = max([i["id"] for i in items] + [0]) + 1
    item = {"id": nid, "at": now(), "from": norm(frm), "text": str(text).strip(), "status": "open"}
    for k, v in (("re", re), ("run_status", status), ("where", where), ("session", session)):
        if v and str(v).strip():
            item[k] = str(v).strip()
    items.append(item)
    save(chat, items)
    return nid


def handoff_line(item):
    """'re #3322 · ran · wt x @62c6e26d · from TBIS' from the fields an item carries; '' when none."""
    parts = []
    if item.get("re"):
        parts.append("re " + item["re"])
    if item.get("run_status"):
        parts.append(item["run_status"])
    if item.get("where"):
        parts.append(item["where"])
    if item.get("session"):
        parts.append("from " + item["session"])
    return " · ".join(parts)


def default_session():
    for k in ("CLAUDE_SESSION_NAME", "EDGELOG_SESSION"):
        if os.environ.get(k, "").strip():
            return os.environ[k].strip()
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "").strip()
    return sid[:8] if sid else ""


def default_where(cwd=None):
    """The cwd ('wt <name>' inside a session worktree) plus ' @<short HEAD>' when it is a git checkout."""
    cwd = cwd or os.getcwd()
    label = cwd
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=cwd, capture_output=True,
                             text=True, timeout=5)
        if top.returncode != 0:
            return label
        top = os.path.normpath(top.stdout.strip())
        if os.path.basename(os.path.dirname(top)).lower() == "edgelog-worktrees":
            label = "wt " + os.path.basename(top)
        head = subprocess.run(["git", "rev-parse", "--short=8", "HEAD"], cwd=cwd, capture_output=True,
                              text=True, timeout=5)
        if head.returncode == 0 and head.stdout.strip():
            label += " @" + head.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return label


def show(chat, items, only_open=True):
    rows = [i for i in items if not (only_open and i.get("status") == "done")]
    if not rows:
        print(f"[{norm(chat)}] inbox empty")
        return
    print(f"[{norm(chat)}] {len(rows)} open item(s):")
    for i in rows:
        print(f"  #{i['id']}  {i['at']}  from {i['from']}:  {i['text']}")
        line = handoff_line(i)
        if line:
            print(f"        {line}")


def utf8_console():
    """Make stdout/stderr UTF-8 (errors='replace') before anything is printed.

    Inbox items are free text from other chats and carry arrows, dashes and Greek letters. Python
    on Windows encodes a piped or redirected console - how every Claude session runs this tool - as
    cp1252, so `read` died with UnicodeEncodeError on the first such character (2026-10-07, an
    arrow) and the chat saw a traceback instead of its items. Same fix as tools/wt.py's
    utf8_console: nothing printed after this can raise on encoding."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:            # not a TextIOWrapper (None under pythonw, a test double)
            pass


def main():
    utf8_console()
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("read"); r.add_argument("chat"); r.add_argument("--all", action="store_true")
    p = sub.add_parser("post"); p.add_argument("chat"); p.add_argument("text"); p.add_argument("--from", dest="frm", required=True)
    p.add_argument("--new", action="store_true", help="create the inbox of a chat that has none yet")
    p.add_argument("--session", default=None, help="sending session name/id (default: env CLAUDE_SESSION_NAME / EDGELOG_SESSION, else CLAUDE_CODE_SESSION_ID[:8])")
    p.add_argument("--re", dest="re_", metavar="RE", default=None, help='the inbox # or request this answers, e.g. "#3322"')
    p.add_argument("--where", default=None, help="folder or worktree + commit the work ran in (default: cwd @ git HEAD)")
    p.add_argument("--status", dest="status_run", choices=STATUSES, default=None,
                   help="ran = actually run; predicted = only predicted / expected")
    d = sub.add_parser("done"); d.add_argument("chat"); d.add_argument("id", type=int); d.add_argument("note", nargs="?", default="")
    sub.add_parser("all")
    a = ap.parse_args()
    if a.cmd == "read":
        require_known(a.chat, "read")
        show(a.chat, load(a.chat), only_open=not a.all)
    elif a.cmd == "post":
        if not a.new:
            require_known(a.chat, "post")
        if norm(a.frm) not in known() and norm(a.frm) != norm(a.chat):
            print(f"warning: sender {norm(a.frm)} has no inbox - replies to it would be refused; check the name", file=sys.stderr)
        nid = post(a.chat, a.text, a.frm, re=a.re_, status=a.status_run,
                   where=default_where() if a.where is None else a.where,
                   session=default_session() if a.session is None else a.session)
        print(f"posted #{nid} to {norm(a.chat)}")
    elif a.cmd == "done":
        require_known(a.chat, "done")
        items = load(a.chat)
        hit = [i for i in items if i["id"] == a.id]
        if not hit:
            sys.exit(f"no item #{a.id} in {norm(a.chat)}")
        hit[0].update(status="done", done_at=now(), done_note=a.note)
        save(a.chat, items)
        print(f"closed #{a.id} in {norm(a.chat)}")
    else:
        if not os.path.isdir(BOX):
            print("no inboxes yet"); return
        for fn in sorted(os.listdir(BOX)):
            if fn.endswith(".jsonl"):
                show(fn[:-6], load(fn[:-6]))


if __name__ == "__main__":
    main()
