"""One page check run in several short parts (MANAGER 2026-12-27: one Chrome at a time, and no check over 5 minutes).

--part 1/3 and 2/3 each draw their share of the page loads and put what they read into a file; --part 3/3 draws the rest, takes those
files and judges everything together, exactly as one run does. The files' name holds the hash of the page and of the check, so a part of
another page is never used; what is missing the last part draws itself."""
import concurrent.futures
import hashlib
import json
import os
import tempfile


def parts_file(name, paths):
    h = hashlib.sha256()
    for p in paths:
        with open(p, 'rb') as fh:
            h.update(fh.read())
    return os.path.join(tempfile.gettempdir(), 'edgelog_%s_%s' % (name, h.hexdigest()[:20]))


def split(part):
    """'2/3' -> (2, 3); None -> None."""
    if not part:
        return None
    k, n = (int(x) for x in part.split('/'))
    if not 1 <= k <= n:
        raise ValueError('--part %s' % part)
    return k, n


def draw(jobs, run, part, path, good):
    """-> [what run() gave for each job], or None when this part only drew its share and saved it. part None = all of it, two at once."""
    if not part:
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            return list(pool.map(run, jobs))
    k, n = part
    share = [[i for i in range(len(jobs)) if i * n // len(jobs) == p] for p in range(n)]
    if k < n:
        got = {i: run(jobs[i]) for i in share[k - 1]}
        if not all(good(g) for g in got.values()):
            return [got.get(i, (None, 'not drawn: an earlier page load of this part gave no full readout')) for i in range(len(jobs))]
        with open('%s_%d.tmp' % (path, k), 'w', encoding='utf-8') as fh:
            json.dump(got, fh)
        os.replace('%s_%d.tmp' % (path, k), '%s_%d.json' % (path, k))
        return None
    got = {}
    for p in range(1, n):
        try:
            with open('%s_%d.json' % (path, p), encoding='utf-8') as fh:
                got.update((int(i), tuple(g)) for i, g in json.load(fh).items())
            os.remove('%s_%d.json' % (path, p))       # a repeat after a fail draws everything anew
        except (OSError, ValueError):
            print('  part %d is not there: this run draws it too' % p)
    return [got[i] if i in got else run(jobs[i]) for i in range(len(jobs))]
