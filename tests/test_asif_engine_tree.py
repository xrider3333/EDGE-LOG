"""tools/book_asif_series.py must not hand its importer another tree's engine (12-27: it put the shared checkout first on
import, so tests loaded after it in the same process ran on shared main and said green or red about the wrong code)."""
import ast
import glob
import os
import re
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


def _imports(src):
    """Names a file imports, anywhere in it: a test often imports its tool inside a function."""
    out = set()
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Import):
            out |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            out |= {n.module} | {n.module + "." + a.name for a in n.names}
        elif isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "import_module" and n.args \
                and isinstance(n.args[0], ast.Constant):
            out.add(str(n.args[0].value))
    return {x[6:] if x.startswith("tools.") else x for x in out}


def _foreign_path_lines(src):
    """Lines that run on import and put the shared checkout on the import path by its fixed address."""
    tree = ast.parse(src)
    fixed = re.compile(r"Desktop[/\\\\]+EDGE-LOG", re.I)
    names = {t.id for n in tree.body if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant)
             and fixed.search(str(n.value.value)) for t in n.targets if isinstance(t, ast.Name)}
    bad = []

    def walk(body):
        for n in body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if isinstance(n, ast.If) and "__main__" in ast.dump(n.test):
                walk(n.orelse)
                continue
            if isinstance(n, (ast.If, ast.Try, ast.With, ast.For, ast.While)):
                for part in ("body", "orelse", "finalbody"):
                    walk(getattr(n, part, []))
                for h in getattr(n, "handlers", []):
                    walk(h.body)
                continue
            for c in ast.walk(n):
                if isinstance(c, ast.Call) and "sys" in ast.dump(c.func) and "'path'" in ast.dump(c.func) \
                        and getattr(c.func, "attr", "") in ("insert", "append"):
                    used = {x.id for a in c.args for x in ast.walk(a) if isinstance(x, ast.Name)}
                    text = [str(x.value) for a in c.args for x in ast.walk(a) if isinstance(x, ast.Constant)]
                    if used & names or any(fixed.search(s) for s in text):
                        bad.append(c.lineno)
    walk(tree.body)
    return bad


def test_the_search_finds_the_fault_and_leaves_the_repaired_form():
    head = 'import sys\nS = r"C:\\Users\\x\\Desktop\\EDGE-LOG"\n'
    assert _foreign_path_lines(head + "sys.path.insert(0, S)\n") == [3]
    assert _foreign_path_lines(head + "if S:\n    sys.path.append(S + '/tools')\n") == [4]
    assert _foreign_path_lines(head + 'R = S if __name__ == "__main__" else "."\nsys.path.insert(0, R)\n') == []
    assert _foreign_path_lines(head + 'if __name__ == "__main__":\n    sys.path.insert(0, S)\n') == []
    assert _foreign_path_lines(head + "def f():\n    sys.path.insert(0, S)\n") == []


def test_no_tool_a_test_imports_puts_the_shared_checkout_on_the_path():
    """12-31: tools/asif_ext_panels.py did, and 143 tests after it went red on another tree's code."""
    def read(p):
        with open(p, encoding="utf-8-sig") as f:
            return f.read()
    tools = {os.path.basename(p)[:-3]: p for p in glob.glob(os.path.join(ROOT, "tools", "*.py"))}
    todo, seen, bad = set(), set(), []
    for p in glob.glob(os.path.join(ROOT, "tests", "*.py")):
        src = read(p)
        todo |= _imports(src) & set(tools)
        if _foreign_path_lines(src):
            bad.append("tests/" + os.path.basename(p))
    while todo:
        m = todo.pop()
        seen.add(m)
        src = read(tools[m])
        bad += ["tools/%s.py:%d" % (m, n) for n in _foreign_path_lines(src)]
        todo |= (_imports(src) & set(tools)) - seen
    assert "book_asif_series" in seen                 # main asks for asif_ext_panels too: no test of this line imports it
    assert not bad, "on import these put the shared checkout's code first for every later test: " + ", ".join(sorted(bad))
