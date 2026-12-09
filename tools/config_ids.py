"""tools/config_ids.py - board 258 (owner 12-08): ONE config id per row of a run, stored on the run doc.

Every row of a run - the raw walk-forward candidates (selection.candidates) AND the ML rows (gate_validate
candidates / tilts / hybrids at the three sizes ONE / HR / HD / keel) - gets ONE id <run>.<k>, k = its rank by
ROC %/yr at a $30k worst drawdown inside that run (30 x net-per-year / worst DD, $). The type is a tag, never
part of the number. Every tab of the site reads the stored id; nothing recomputes it in the page.

MANAGER GO 12-09 (owner delegated choices):
  - DD = CLOSED-TRADE max drawdown of the basis stretch (wf_rng.max_drawdown); the page labels it 'closed-trade DD'.
    A daily-marked DD replaces it later, once each row's daily walk-forward curve exists.
  - Grid rows that are not a candidate (doc.points the walk-forward never ran) get NO id: 'grid-only'.
  - HR / HD hybrids stay ranked (same ROC30 as their one-lot twin, a scaled copy); ties -> higher net first.
  - Paper legs: display-only mapping through `grid` / `history` (order path untouched).

Basis: the first stretch EVERY row carries - 'wf_rng' (the continuous replay over the walk-forward range), else
'pre' (the optimize window: raw metrics / ML pre). A run where no stretch covers every row ranks on the stretch
that covers most; rows without it (and rows with no drawdown) rank LAST by net, flagged 'nb' (no basis).

Stored on runs/<id>:
  config_ids = {v, metric, dd, basis, span, years, stamped_at, n_ranked, n_grid_only,
                rows: [{k, kind, i, roc30, net, dd, n, nb?}],   kind in raw|gate|tilt|hybrid|hr|hd|keel, i = index
                                                               in its own array (selection.candidates, GV.candidates,
                                                               GV.tilts, GV.hybrids, keel list or 0)
                grid: {<old grid set>: k | None}}             old ledger set (rank by in-sample net) -> new k
  config_id_history = [{at, v, map: {old label: new label}}]  appended only when the ids change

Usage:  python tools/config_ids.py 382 [--write]      one run, prints the table (dry by default)
        python tools/config_ids.py --all [--write]    every run with rows
"""
import argparse
import datetime
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

VERSION = 1
NOT_PARAM = set('total_pnl num_trades win_rate profit_factor wins losses avg_pnl max_drawdown fold train_bars test_bars '
                'pnl dd trades pf wr sharpe sortino n asset phantom_safe sess_from sess_to'.split())


def _num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _eq(a, b):
    x, y = _num(a), _num(b)
    if x is not None and y is not None and a != '' and b != '':
        return x == y
    return str(a) == str(b)


# ---- the OLD labels (index.html cfgGridOf / cfgSetOfParams / cfgMlBaseSetOf / cfgMlNOf), for the history map ----
def grid_of(doc):
    pts = [p for p in (doc.get('points') or []) if isinstance(p, dict)]
    return sorted(pts, key=lambda p: -(_num(p.get('pnl')) or 0.0))      # stable, like Array.sort in V8


def grid_set_of(doc, params, is_pnl=None):
    g = grid_of(doc)
    if not g:
        return None
    keys = [k for k in (params or {}) if k not in NOT_PARAM]
    if keys:
        for i, row in enumerate(g):
            if all(k in row and _eq(params[k], row[k]) for k in keys):
                return i + 1
    v = _num(is_pnl)
    if v is not None:
        return 1 + sum(1 for x in g if (_num(x.get('pnl')) or 0.0) > v + 0.5)
    return None


def _gv(doc):
    gv = doc.get('gate_validate') or doc.get('ml_gate')
    return gv if isinstance(gv, dict) else {}


def ml_base_set_of(doc):
    gv = _gv(doc)
    tp = lambda o: _num(o.get('total_pnl')) if isinstance(o, dict) else None
    up = tp(gv.get('ungated_pre'))
    uf = tp(gv.get('ungated_full')) if up is None else None
    key = up if up is not None else uf
    cs = ((doc.get('selection') or {}).get('candidates')) or []
    if key is not None and cs:
        tol = max(0.6, abs(key) * 2e-4)
        hit = []
        for c in cs:
            if not isinstance(c, dict) or not c.get('params'):
                continue
            e = c.get('equity') if up is not None else c.get('lb_equity')
            v = _num((e or {}).get('final')) if isinstance(e, dict) else None
            if v is not None and abs(v - key) <= tol:
                hit.append(c)
        if len(hit) == 1:
            s = grid_set_of(doc, hit[0]['params'], hit[0].get('is_pnl'))
            if s is not None:
                return s
    cr = [c for c in cs if isinstance(c, dict) and c.get('crowned')]
    s = grid_set_of(doc, cr[0].get('params'), cr[0].get('is_pnl')) if cr else None
    if s is None and isinstance(doc.get('validate'), dict) and doc['validate'].get('champion'):
        s = grid_set_of(doc, doc['validate']['champion'], doc.get('best_pnl_pts'))
    if s is None and doc.get('best_pnl_pts') is not None:
        s = grid_set_of(doc, None, doc.get('best_pnl_pts'))
    return s


def ml_n_of(gv, kind, i):
    G, T, H = (len(gv.get(k) or []) for k in ('candidates', 'tilts', 'hybrids'))
    if kind == 'gate':
        return i + 1
    if kind == 'tilt':
        return G + i + 1
    if kind in ('hybrid', 'hr', 'hd'):
        return G + T + {'hybrid': 0, 'hr': H, 'hd': 2 * H}[kind] + i + 1
    if kind == 'keel':
        return G + T + 3 * H + i + 1
    return None


# ---- the rows of a run ----
def rows_of(doc):
    """[(kind, i, item)] in the run doc's own block order."""
    out = []
    for i, c in enumerate(((doc.get('selection') or {}).get('candidates')) or []):
        if isinstance(c, dict):
            out.append(('raw', i, c))
    gv = _gv(doc)
    for kind, key in (('gate', 'candidates'), ('tilt', 'tilts')):
        for i, x in enumerate(gv.get(key) or []):
            if isinstance(x, dict):
                out.append((kind, i, x))
    hy = [x for x in (gv.get('hybrids') or [])]
    for kind in ('hybrid', 'hr', 'hd'):
        for i, x in enumerate(hy):
            if isinstance(x, dict):
                out.append((kind, i, x))
    K = gv.get('keel')
    if isinstance(K, dict) and not K.get('error'):
        out.append(('keel', 0, K))
    elif isinstance(K, list):
        for i, x in enumerate(K):
            if isinstance(x, dict) and not x.get('error'):
                out.append(('keel', i, x))
    return out


def _stretch(kind, x, basis):
    if basis == 'wf_rng':
        s = x.get('wf_rng')
    else:   # 'pre'
        s = x.get('metrics') if kind == 'raw' else x.get('pre')
        if s is None and kind == 'gate':     # a gate row saves its pre-lockbox net + recovery (net / DD), as the page reads it
            pn, pr = _num(x.get('pre_pnl')), _num(x.get('pre_rec'))
            if pn is not None and pr:
                s = {'total_pnl': pn, 'max_drawdown': -abs(pn / pr), 'num_trades': x.get('kept_pre')}
    return s if isinstance(s, dict) and _num(s.get('total_pnl')) is not None else None


def _size(kind, s, ung):
    """HR / HD size factor, the page's szFac against the run's own ungated twin for this stretch."""
    if kind not in ('hr', 'hd') or not isinstance(ung, dict):
        return 1.0
    if kind == 'hr':
        a, b = _num(ung.get('num_trades')) or 0, _num(s.get('num_trades')) or 0
        return a / b if a > 0 and b > 0 else 1.0
    a, b = abs(_num(ung.get('max_drawdown')) or 0), abs(_num(s.get('max_drawdown')) or 0)
    return a / b if a > 1e-9 and b > 1e-9 else 1.0


def _years(doc, basis):
    gv = _gv(doc)
    span = None
    if basis == 'wf_rng':
        span = gv.get('wf_range')
        if not span:
            for _, _, x in rows_of(doc):
                w = x.get('wf_rng') or {}
                if w.get('from') and w.get('to'):
                    span = [w['from'], w['to']]
                    break
    else:
        sp, wr = gv.get('span'), gv.get('wf_range') or (doc.get('validate') or {}).get('windows')
        lf = gv.get('lockbox_from')
        if sp and lf:
            span = [sp[0], lf]
    if not span or not span[0] or not span[1]:
        return None, None
    try:
        a = datetime.date.fromisoformat(str(span[0])[:10])
        b = datetime.date.fromisoformat(str(span[1])[:10])
    except ValueError:
        return None, None
    y = ((b - a).days + 1) / 365.25
    return ([str(span[0])[:10], str(span[1])[:10]], y) if y > 0 else (None, None)


def stamp(doc):
    rows = rows_of(doc)
    if not rows:
        return None
    mult = _num(doc.get('multiplier')) or 1.0
    gv = _gv(doc)
    cover = {b: sum(1 for k, _, x in rows if _stretch(k, x, b)) for b in ('wf_rng', 'pre')}
    basis = 'wf_rng' if cover['wf_rng'] == len(rows) else ('pre' if cover['pre'] == len(rows)
                                                           else max(cover, key=lambda b: (cover[b], b == 'wf_rng')))
    ung = gv.get('ungated_wf') if basis == 'wf_rng' else gv.get('ungated_pre')
    span, yrs = _years(doc, basis)
    recs = []
    for kind, i, x in rows:
        s = _stretch(kind, x, basis)
        r = {'kind': kind, 'i': i}
        if s is None:   # no basis: rank last by whatever whole-run net it has
            alt = x.get('full') or x.get('metrics') or {}
            r.update(net=round((_num(alt.get('total_pnl')) or 0.0) * mult, 2), dd=None, n=None, roc30=None, nb=1)
        else:
            f = _size(kind, s, ung)
            net = _num(s['total_pnl']) * mult * f
            dd = abs(_num(s.get('max_drawdown')) or 0.0) * mult * f
            r.update(net=round(net, 2), dd=round(dd, 2) if dd > 0 else None,
                     n=int(_num(s.get('num_trades')) or 0) or None)
            r['roc30'] = round(30.0 * (net / yrs) / dd, 3) if (dd > 0 and yrs) else None
            r['_mar'] = (net / dd) if dd > 0 else None     # ranks even when the span is unknown (years cancel)
        recs.append(r)
    ranked = sorted(recs, key=lambda r: (r.get('_mar') is None, -(r.get('_mar') or 0.0), -(r.get('net') or 0.0)))
    for k, r in enumerate(ranked, 1):
        r['k'] = k
        r.pop('_mar', None)
    # grid set (old ledger number) -> new k, for raw candidates; grid rows no candidate is = None (grid-only)
    grid = {}
    g = grid_of(doc)
    cands = ((doc.get('selection') or {}).get('candidates')) or []
    raw_k = {r['i']: r['k'] for r in recs if r['kind'] == 'raw'}
    for gi, p in enumerate(g, 1):
        hit = None
        for ci, c in enumerate(cands):
            P = (c or {}).get('params') or {}
            keys = [k for k in P if k not in NOT_PARAM]
            if keys and all(k in p and _eq(P[k], p[k]) for k in keys):
                hit = raw_k.get(ci)
                break
        grid[str(gi)] = hit
    out = {'v': VERSION, 'metric': 'roc30', 'dd': 'closed-trade', 'basis': basis, 'span': span,
           'years': round(yrs, 3) if yrs else None, 'mult': mult,
           'stamped_at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
           'n_ranked': len(recs), 'n_grid_only': sum(1 for v in grid.values() if v is None),
           'rows': [{k: v for k, v in r.items()} for r in recs], 'grid': grid}
    return out


def old_label(doc, kind, i):
    """The label the page printed before board 258 (cell / cell.mlN)."""
    if kind == 'raw':
        c = doc['selection']['candidates'][i]
        s = grid_set_of(doc, c.get('params'), c.get('is_pnl'))
        return str(s) if s is not None else None
    base = ml_base_set_of(doc)
    n = ml_n_of(_gv(doc), kind, i)
    return (str(base) + '.' + str(n)) if (base is not None and n is not None) else None


def history_entry(doc, ids):
    rid = str(doc.get('id'))
    m = {}
    for r in ids['rows']:
        ol = old_label(doc, r['kind'], r['i'])
        tag = {'hr': 'hybrid HR', 'hd': 'hybrid HD'}.get(r['kind'], r['kind'])
        if ol is not None:
            m['%s.%s %s' % (rid, ol, tag)] = '%s.%d' % (rid, r['k'])
    return {'at': ids['stamped_at'], 'v': ids['v'], 'map': m}


def paper_map(con, M, html_path):
    """Display-only map for the paper / book ledgers (board 258 rule 5): for every run a paper leg or a book leg names,
    {g: {old grid set: new k, 0 = grid-only}, c: crowned raw k, keel: keel k, base: the ML rows' base set}.
    Baked into index.html as PAPER_CFG_IDS; the order path (api/paper.py, api/cloud_signal.py, box) is untouched."""
    import re as _re
    html = open(html_path, encoding='utf-8').read()
    runs = set(_re.findall(r'"run":(\d+)', _re.search(r'const PAPER_LEG_PARAMS=(\{.*?\});', html).group(1)))
    runs |= set(_re.findall(r'(\d+):', _re.search(r'const BKA_CHAMP_CELL=\{(.*?)\};', html).group(1)))
    out = {}
    for rid in sorted(runs, key=int):
        doc = M.get(con, 'runs/%s' % rid)
        if not doc:
            continue
        doc.setdefault('id', rid)
        st = stamp(doc)
        if st is None:
            continue
        ent = {'g': {g: k for g, k in st['grid'].items() if k}}   # a set not listed = grid-only
        cr = [i for i, c in enumerate(((doc.get('selection') or {}).get('candidates')) or []) if isinstance(c, dict) and c.get('crowned')]
        ks = {(r['kind'], r['i']): r['k'] for r in st['rows']}
        if cr:
            ent['c'] = ks.get(('raw', cr[0]))
        keel = [r['k'] for r in st['rows'] if r['kind'] == 'keel']
        if len(keel) == 1:
            ent['keel'] = keel[0]
        b = ml_base_set_of(doc)
        if b is not None:
            ent['base'] = b
        out[rid] = ent
    return out


def _same(a, b):
    if not isinstance(a, dict) or not isinstance(b, dict):
        return False
    key = lambda d: json.dumps([[r.get('kind'), r.get('i'), r.get('k')] for r in d.get('rows') or []] +
                               [d.get('grid'), d.get('basis'), d.get('v')], sort_keys=True)
    return key(a) == key(b)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('runs', nargs='*')
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--write', action='store_true')
    ap.add_argument('--quiet', action='store_true')
    ap.add_argument('--paper-map', metavar='INDEX_HTML', help='print the PAPER_CFG_IDS constant and stop')
    a = ap.parse_args(argv)
    import fs_mirror as M
    con = M.connect()
    if a.paper_map:
        print('const PAPER_CFG_IDS=' + json.dumps(paper_map(con, M, a.paper_map), separators=(',', ':')) + ';')
        return
    ids = [r[0] for r in M.ls(con, 'runs', fields=['id'])] if a.all else a.runs
    stats = {'runs': 0, 'stamped': 0, 'unchanged': 0, 'no_rows': 0}
    for rid in ids:
        doc = M.get(con, 'runs/%s' % rid)
        if not doc:
            continue
        stats['runs'] += 1
        doc.setdefault('id', rid)
        st = stamp(doc)
        if st is None:
            stats['no_rows'] += 1
            continue
        if not a.quiet and not a.all:
            print('run %s  basis %s  span %s  years %s  rows %d  grid-only %d' % (
                rid, st['basis'], st['span'], st['years'], st['n_ranked'], st['n_grid_only']))
            h = history_entry(doc, st)['map']
            inv = {v: k for k, v in h.items()}
            for r in sorted(st['rows'], key=lambda r: r['k']):
                print('  %s.%-3d %-6s i=%-2d roc30 %8s  net $%12s  dd $%10s  n %5s  old %s%s' % (
                    rid, r['k'], r['kind'], r['i'], r['roc30'], '{:,.0f}'.format(r['net'] or 0),
                    '{:,.0f}'.format(r['dd']) if r['dd'] else '-', r['n'], inv.get('%s.%d' % (rid, r['k']), '-'),
                    '  NO BASIS' if r.get('nb') else ''))
            print('  grid set -> k:', st['grid'])
        if _same(doc.get('config_ids'), st):
            stats['unchanged'] += 1
            continue
        if a.write:
            hist = list(doc.get('config_id_history') or [])
            hist.append(history_entry(doc, st))
            M.put(con, 'runs/%s' % rid, {'config_ids': st, 'config_id_history': hist}, 'config_ids', merge=True)
        stats['stamped'] += 1
    print(json.dumps(stats))


if __name__ == '__main__':
    main()
