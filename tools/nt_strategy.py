r"""Enable / disable a NinjaTrader strategy through the EdgeLog bridge (v2.3+).

DRY RUN BY DEFAULT: every bridge gate runs and the answer says what WOULD happen.
Add --go to really do it. Guards live in the bridge (EdgeLogBridge.cs), not here:
  L1 1810769 hard-locked, L2 bridge.json allow-list (Sim101 / demo), loopback only,
  L6 connection gate, param ranges, breaker / size gate,
  L7 token (C:\EdgeLog\bridge_token.txt), L8 open-position guard (AdoptAccountPosition +
  matching enguq_state.json, else refuse).

Run:  python tools/nt_strategy.py enable EdgeLogNOISE          (dry run)
      python tools/nt_strategy.py enable EdgeLogNOISE --go     (real)
"""
import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

BRIDGE = "http://127.0.0.1:8391"
TOKEN_PATH = r"C:\EdgeLog\bridge_token.txt"


def build_url(action, name, token, go):
    """name = strategy name for enable/disable, spec file name (C:\EdgeLog\nt_specs) for add."""
    if action not in ("enable", "disable", "add", "remove"):
        raise ValueError("action must be enable, disable or add")
    q = {"spec" if action == "add" else "name": name, "token": token}
    if not go:
        q["dry_run"] = "1"
    return "%s/strategy/%s?%s" % (BRIDGE, action, urllib.parse.urlencode(q))


def call(action, name, go=False, token_path=TOKEN_PATH):
    token = open(token_path, encoding="utf-8").read().strip()
    req = urllib.request.Request(build_url(action, name, token, go), data=b"", method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["enable", "disable", "add", "remove"])
    ap.add_argument("name")
    ap.add_argument("--go", action="store_true", help="really do it (default: dry run)")
    a = ap.parse_args()
    code, body = call(a.action, a.name, a.go)
    print(code, json.dumps(body))
    sys.exit(0 if code == 200 else 1)
