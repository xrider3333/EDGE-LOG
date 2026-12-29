"""A page check drawn in parts is judged on all of them (MANAGER 2026-12-27)."""
import glob
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import page_parts as H  # noqa: E402


def test_the_last_part_judges_all_and_never_a_stale_or_missing_one(tmp_path):
    f, drawn, jobs = str(tmp_path / 'x'), [], list('abcdef')

    def run(job):
        drawn.append(job)
        return ({'why': 'done', 'job': job}, None)

    def good(g):
        return not g[1]
    want = [({'why': 'done', 'job': j}, None) for j in jobs]
    assert H.draw(jobs, run, (1, 3), f, good) is None and H.draw(jobs, run, (2, 3), f, good) is None and drawn == list('abcd')
    assert H.draw(jobs, run, (3, 3), f, good) == want and drawn == jobs
    drawn.clear()
    assert H.draw(jobs, run, (3, 3), f, good) == want and drawn == jobs                # the files were used up: all of it anew
    drawn.clear()
    H.draw(jobs, run, (2, 3), f, good)
    assert H.draw(jobs, run, (3, 3), f, good) == want and drawn == list('cdabef')      # part 1 never ran: drawn here
    assert H.draw(jobs, run, None, None, good) == want
    bad = H.draw(jobs, lambda j: (None, 'chrome failed'), (1, 3), f, good)               # a part that did not draw is no pass
    assert len(bad) == 6 and all(err for _, err in bad) and not glob.glob(f + '*')


def test_a_changed_page_gets_other_files(tmp_path):
    page = tmp_path / 'index.html'
    page.write_text('one')
    was = H.parts_file('x', [str(page)])
    page.write_text('two')
    assert H.parts_file('x', [str(page)]) != was


def test_the_part_is_read_from_the_command_line():
    assert H.split('2/3') == (2, 3) and H.split(None) is None
    with pytest.raises(ValueError):
        H.split('4/3')
