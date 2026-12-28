"""tools/book_asif_series.py must not hand its importer another tree's engine (12-27: it put the shared checkout first on
import, so tests loaded after it in the same process ran on shared main and said green or red about the wrong code)."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))


def _run(code, tree):
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    r = subprocess.run([sys.executable, "-c", code, tree], capture_output=True, text=True, cwd=tree, env=env, timeout=120)
    assert r.returncode == 0, r.stderr[-800:]
    return os.path.normcase(os.path.realpath(r.stdout.strip().splitlines()[-1]))


def _small_tree(tmp_path):
    """The real tool in a tree of its own, with a stand-in engine: tells the trees apart in the shared checkout too."""
    (tmp_path / "tools").mkdir()
    (tmp_path / "augur_engine").mkdir()
    (tmp_path / "augur_engine" / "__init__.py").write_text("", encoding="utf-8")
    with open(os.path.join(ROOT, "tools", "book_asif_series.py"), "rb") as f:
        (tmp_path / "tools" / "book_asif_series.py").write_bytes(f.read())
    return str(tmp_path)


def test_an_import_keeps_the_engine_of_the_files_own_tree(tmp_path):
    tree = _small_tree(tmp_path)
    got = _run("import sys; sys.path.insert(0, sys.argv[1] + '/tools'); import book_asif_series; "
               "import augur_engine; print(augur_engine.__file__)", tree)
    assert got == os.path.normcase(os.path.realpath(os.path.join(tree, "augur_engine", "__init__.py")))


def test_run_as_a_program_still_puts_the_shared_checkout_first(tmp_path):
    tree = _small_tree(tmp_path)
    got = _run("import runpy, sys; f = sys.argv[1] + '/tools/book_asif_series.py'; sys.argv = [f, '--help']; "
               "exec('try:\\n runpy.run_path(f, run_name=\"__main__\")\\nexcept SystemExit:\\n pass'); print(sys.path[0])", tree)
    import book_asif_series as b
    assert got == os.path.normcase(os.path.realpath(b.SHARED))
