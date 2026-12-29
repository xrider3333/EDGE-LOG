"""The COMPARE beta page test runs in parts (tools/cmp2_render_probe.py --part K/N): together they must hold every case once."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import cmp2_render_probe as C


def test_the_parts_hold_every_block_once():
    for n in range(1, 10):
        spans = [C.part_range('%d/%d' % (k, n), 20) for k in range(1, n + 1)]
        assert spans[0][0] == 0 and spans[-1][1] == C.N_BLOCKS
        assert all(a[1] == b[0] for a, b in zip(spans, spans[1:])) and all(lo < hi for lo, hi in spans)
        assert all(lo % 20 == 0 for lo, _ in spans)        # a case may lean on an earlier one of its own batch


def test_every_case_is_named_once():
    names = [c for b in C.BLOCKS for c in b]
    assert len(names) == len(set(names)) == C.N_CASES


def test_a_part_runs_the_case_another_one_is_judged_against():
    import re
    src = open(C.__file__, encoding='utf-8').read()
    crossed = set(re.findall(r"\(cases\.get\('([\w-]+)'\) or \{\}\)", src))      # how the judge reads a second case
    assert crossed == set(C.LEANS_ON.values())
    for a, b in C.LEANS_ON.items():
        assert [C.BLOCKS[i] for i in C.leaned_blocks([a])] == [[b]] and C.leaned_blocks([a, b]) == []


def test_ship_runs_every_part():
    import wt
    got = sorted(g.args[1] for g in wt.GATES if g.script == 'tools/cmp2_render_probe.py')
    assert got == ['%d/9' % k for k in range(1, 10)]
