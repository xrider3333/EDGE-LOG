r"""READ-ONLY: has NinjaTrader compiled the NinjaScript files now in bin\Custom?

Compares NinjaTrader.Custom.dll (the compile output) with the newest EdgeLog*.cs in
bin\Custom. If a source is newer than the dll, it is NOT compiled yet (F5 still pending).
Also prints the last compile-related lines from today's NT log. Touches nothing.
"""
import datetime as dt
import glob
import json
import os
import sys

NT = os.path.join(os.path.expanduser("~"), "Documents", "NinjaTrader 8")


def status(nt=NT):
    cust = os.path.join(nt, "bin", "Custom")
    dll = os.path.join(cust, "NinjaTrader.Custom.dll")
    dll_t = os.path.getmtime(dll) if os.path.exists(dll) else None
    srcs = [p for p in glob.glob(os.path.join(cust, "**", "EdgeLog*.cs"), recursive=True)]
    newer = sorted(os.path.relpath(p, cust) for p in srcs
                   if dll_t is None or os.path.getmtime(p) > dll_t)
    iso = lambda t: dt.datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M:%S") if t else None
    return {"dll_compiled": iso(dll_t), "sources": len(srcs),
            "pending_compile": newer, "compiled_current": not newer and dll_t is not None}


if __name__ == "__main__":
    s = status(sys.argv[1] if len(sys.argv) > 1 else NT)
    print(json.dumps(s, indent=1))
    sys.exit(0 if s["compiled_current"] else 1)
