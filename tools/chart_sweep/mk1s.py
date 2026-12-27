"""Stand-in 1-second capture for the chart sweep's 1s step (tools/chart_sweep/ones.js): one day of 1s rows made from a day of the
real 10 s capture (each 10 s bar split into ten), written to <out>/NQ_1s.csv and ES_1s.csv. Never written into C:/EdgeLog/ohlc_addon.
  python mk1s.py <out dir> [source day] [day to carry]   (default: the newest day with 2,000 or more 10 s rows (a full day has 2,340); an old day is
  stepped over by the page, which looks 0, 1, 2, 3, 5, 8 ... days back and halves the gap only once it has found bars)"""
import csv, datetime as dt, os, sys
out = sys.argv[1]; src_day = sys.argv[2] if len(sys.argv) > 2 else None
if not src_day:
    cnt = {}
    with open("C:/EdgeLog/ohlc_addon/NQ_10s.csv", newline="") as f:
        for row in csv.reader(f):
            if row[0].isdigit():
                k = (dt.datetime.fromtimestamp(int(row[0]) - 5 * 3600, dt.timezone.utc)).date().isoformat(); cnt[k] = cnt.get(k, 0) + 1
    src_day = max(k for k, n in cnt.items() if n >= 2000)
as_day = sys.argv[3] if len(sys.argv) > 3 else src_day
d0 = dt.date.fromisoformat(src_day); shift = (dt.date.fromisoformat(as_day) - d0).days * 86400
a = int(dt.datetime(d0.year, d0.month, d0.day, 5, 0, tzinfo=dt.timezone.utc).timestamp()); b = a + 86400
q = lambda x: round(x * 4) / 4
os.makedirs(out, exist_ok=True)
for root in ("NQ", "ES"):
    n = 0
    with open(f"C:/EdgeLog/ohlc_addon/{root}_10s.csv", newline="") as f, open(os.path.join(out, f"{root}_1s.csv"), "w", newline="") as g:
        r = csv.reader(f); w = csv.writer(g); w.writerow(next(r))
        for row in r:
            t = int(row[0])
            if t <= a or t > b:
                continue
            o, hi, lo, c = map(float, row[1:5]); v = float(row[5])
            for k in range(10):
                p0 = o + (c - o) * k / 10; p1 = o + (c - o) * (k + 1) / 10
                h1 = hi if k == 3 else max(p0, p1); l1 = lo if k == 6 else min(p0, p1)
                w.writerow([t - 9 + k + shift, q(p0), q(h1), q(l1), q(p1), max(1, int(v / 10)), 0, 0, 0, 1, 1]); n += 1
    print(root, n)
