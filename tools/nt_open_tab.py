"""NinjaTrader opens on its Strategies tab (owner's Go on board 347, 2026-12-27; question 4 of 2026-12-25).

nt_recover.ps1 calls this right before it starts NinjaTrader. After a start the bridge finds a strategy only while that
tab is drawn. The open tab is one number in workspaces/_Workspaces.xml, which NinjaTrader reads at its start.
Only that number is changed, and only when NinjaTrader is closed, exactly one tab holds the strategy table and the
active workspace is the one with the current rows ("Untitled 4" holds three old rows of the December contract).
In every other case nothing is written. It switches nothing on: C:/EdgeLog/nt_roster.txt decides that.

  python tools/nt_open_tab.py             say what it would do
  python tools/nt_open_tab.py --commit    do it (backup in <EDGELOG_HOME>/nt_restore)
Always ends with 0: a start of NinjaTrader never waits for this."""
import os
import re
import shutil
import subprocess
import sys
import time

FILE = os.path.join(os.path.expanduser("~"), "Documents", "NinjaTrader 8", "workspaces", "_Workspaces.xml")
WORKSPACE = "Untitled"


def plan(data, workspace=WORKSPACE):
    """bytes -> (new bytes or None, one line of text)"""
    act = re.findall(rb"<ActiveWorkspace>([^<]*)</ActiveWorkspace>", data)
    if act != [workspace.encode()]:
        return None, "active workspace is %s, not %s - tab left alone" % ([a.decode("utf-8", "replace") for a in act], workspace)
    cc = re.findall(rb"<ControlCenter>.*?</ControlCenter>", data, re.S)
    if len(cc) != 1:
        return None, "%d Control Center blocks - tab left alone" % len(cc)
    sel = re.findall(rb"<SelectedIndex>(\d+)</SelectedIndex>", cc[0])
    tabs = re.findall(rb"<(Tab-[0-9A-Za-z]+)>(.*?)</\1>", cc[0], re.S)
    hit = [i for i, (_, body) in enumerate(tabs) if re.search(rb"<PropertyType>[^<]*StrategyGridProperties</PropertyType>", body)]
    if len(sel) != 1 or len(hit) != 1:
        return None, "%d tab numbers, %d strategy tables - tab left alone" % (len(sel), len(hit))
    if int(sel[0]) == hit[0]:
        return None, "already opens on the Strategies tab (%d)" % hit[0]
    new = cc[0].replace(b"<SelectedIndex>" + sel[0] + b"</SelectedIndex>", b"<SelectedIndex>%d</SelectedIndex>" % hit[0])
    return data.replace(cc[0], new), "tab %d -> %d (Strategies)" % (int(sel[0]), hit[0])


def nt_running():
    """True also when Windows does not answer: then nothing is written."""
    r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq NinjaTrader.exe", "/NH"], capture_output=True, text=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=30)
    return r.returncode != 0 or "NinjaTrader.exe" in r.stdout


def main(argv, path=None, home=None):
    path, home = path or FILE, home or os.environ.get("EDGELOG_HOME", r"C:\EdgeLog")
    with open(path, "rb") as f:
        old = f.read()
    new, say = plan(old)
    if new is None or "--commit" not in argv:
        return say + ("" if new is None else " - dry run, nothing written")
    if nt_running():
        return "NinjaTrader is running - tab left alone"
    keep = os.path.join(home, "nt_restore")
    os.makedirs(keep, exist_ok=True)
    shutil.copy2(path, os.path.join(keep, "_Workspaces.xml.bak-tab-" + time.strftime("%Y%m%d-%H%M%S")))
    tmp = path + ".edgelog.tmp"
    with open(tmp, "wb") as f:
        f.write(new)
    os.replace(tmp, path)
    return say + " - written"


if __name__ == "__main__":
    try:
        print(main(sys.argv[1:]))
    except Exception as e:                       # noqa: BLE001 - never in the way of a start
        print("tab left alone: %s: %s" % (type(e).__name__, e))
