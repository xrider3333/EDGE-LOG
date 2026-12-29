"""Every strategy file has its own plain name on the page, and no research row reads MISC (board 386, owner 12-27).
The page's own naming code is cut out of index.html and run in node, the same way tests/test_index_guard.py does it. No browser."""
import json
import os
import re
import subprocess

import pytest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")

# RE-RUNS: files that may show the same full name, each group with the reason. A group is exact: one more file with that
# name, or a group whose files no longer share a name, fails.
SAME_NAME = {}

# every file name goes through: the name on lists and tags (label, without the family number), its parts, and the plain name of COMPARE
_RUN = r'''
globalThis.window=globalThis;globalThis.document={addEventListener(){}};
const store={};globalThis.localStorage={getItem:k=>k in store?store[k]:null,setItem:(k,v)=>{store[k]=String(v);}};
globalThis.runHistory=[];globalThis.metaStrats=[];globalThis.APREF={};
const INPUT=JSON.parse(require('fs').readFileSync(process.argv[2],'utf8'));
//__TOP__
const readNames=()=>(function(){
//__NAMES__
return INPUT.files.map(f=>{const i=stratInfo(f);return {file:f,num:i.num,abbr:i.abbr,fam:i.fam,label:i.label,plain:_fileNm(f)};});})();
const before=readNames();                                             // the library is not loaded yet
metaStrats=INPUT.files.map(f=>({file:f,name:f.replace(/\.py$/,'')}));
const after=readNames();
const RESEARCH_STUDIES=(function(){
//__STUDIES__
return RESEARCH_STUDIES;})();
const rows=[];
RESEARCH_STUDIES.forEach(st=>(st.rows||[]).forEach(r=>{
//__STAMP__
  rows.push({n:r.n,fam:String(r.fam||st.fam||''),name:String(r.name||'')});}));
process.stdout.write(JSON.stringify({before:before,after:after,rows:rows}));
'''


def _page():
    return open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()


def _files():
    return sorted(f for f in os.listdir(os.path.join(ROOT, "augur_strategies"))
                  if f.endswith(".py") and not f.startswith("_"))


def _cut(s, a, b):
    """The text from the line starting with a up to the first b behind it."""
    i = s.index("\n" + a) + 1
    return s[i:s.index("\n" + b, i) + 1]


def _read(files, tmp_path):
    from test_index_guard import _node
    node = _node()
    if not node:
        pytest.skip("no node binary on this machine - the page's naming code cannot be run here")
    s = _page()
    stamp = re.findall(r"^ *if\(r\)\{const k=window\.studyFam\(r\.n,.*$", s, re.M)
    assert len(stamp) == 1, "the one line that gives every research row its family and name"
    js = (_RUN.replace("//__TOP__", _cut(s, "window.MISC_NAMES={", "// none = what stands for .CFG")
                       + _cut(s, "function _famText", "function _rbResearchPlane"))
          .replace("//__NAMES__", _cut(s, "    const _norm=", "    const _runNm="))
          .replace("//__STUDIES__", _cut(s, "      const RESEARCH_STUDIES=[", "      ];") + "      ];")
          .replace("//__STAMP__", stamp[0]))
    (tmp_path / "names.js").write_text(js, encoding="utf-8")
    (tmp_path / "in.json").write_text(json.dumps({"files": files}), encoding="utf-8")
    r = subprocess.run([node, str(tmp_path / "names.js"), str(tmp_path / "in.json")], capture_output=True, text=True,
                       encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-1200:]
    return json.loads(r.stdout)


def _full(x):
    return re.sub(r"^\d+ \u00b7 ", "", x["label"]).strip()


def _bad_words(x):
    """What is wrong with one file's name, '' = nothing. A new family without an entry in FAM may show its own first word (AOSTOCH 1.0)."""
    for t in (_full(x), x["plain"], str(x["abbr"] or "")):
        if not t.strip():
            return "empty name"
        if re.search(r"MISC|_|\.py\b|undefined|\bnull\b|NaN", t, re.I):
            return "reads '%s'" % t
    if re.search(r"NQDIP|ETFDIP|ENGUQ|TTMSQZ", x["plain"]):
        return "reads the file word '%s'" % x["plain"]
    return ""


def _doubles(names):
    by = {}
    for x in names:
        by.setdefault(_full(x).lower(), []).append(x["file"])
    allowed = [frozenset(g) for g in SAME_NAME]
    return {k: v for k, v in by.items() if len(v) > 1 and frozenset(v) not in allowed}


@pytest.fixture(scope="module")
def names(tmp_path_factory):
    return _read(_files(), tmp_path_factory.mktemp("names"))


def test_every_strategy_file_has_a_plain_name(names):
    assert len(names["after"]) == len(_files()) > 250
    for when in ("before", "after"):
        bad = {x["file"]: _bad_words(x) for x in names[when] if _bad_words(x)}
        assert not bad, "give the file a name in index.html (MISC_NAMES for a MISC_ file), library %s: %s" % (when, bad)


def test_no_two_strategy_files_share_a_full_name(names):
    d = _doubles(names["after"])
    assert not d, "two files under one name (VARIANT / VARWORDS in index.html tell them apart): %s" % d
    have = {}
    for x in names["after"]:
        have.setdefault(_full(x).lower(), set()).add(x["file"])
    for g in SAME_NAME:
        assert any(set(g) == v for v in have.values()), "no longer one name, take it out of SAME_NAME: %s" % (g,)


def test_no_research_row_reads_misc(names):
    # a row filed MISC that is in no list of window.STUDY_FAMS shows OTHER IDEAS on the screen: that is MISC under another word
    rows = names["rows"]
    assert len(rows) >= 1700
    bad = [(r["n"], r["fam"], r["name"][:60]) for r in rows if not r["fam"].strip() or re.search(r"MISC|UNTAGGED|OTHER IDEAS", r["fam"])
           or not r["name"].strip() or re.search(r"\bMISC", r["name"])]
    assert not bad, "give these rows a family in window.STUDY_FAMS (index.html): %s" % bad[:20]


def test_a_new_file_without_a_name_is_caught(tmp_path):
    """The check itself: a MISC_ file nobody named must be reported, and so must a second file under a name in use."""
    got = {x["file"]: x for x in _read(["MISC_NOBODYNAMEDME_1_0.py", "ORB_3_7.py", "ORB_3.7.py"], tmp_path)["after"]}
    assert _bad_words(got["MISC_NOBODYNAMEDME_1_0.py"])
    assert not _bad_words(got["ORB_3_7.py"])
    assert _doubles(got.values())


_CTL = re.compile("[\x01-\x08]")


def _ctl_in_regex(line):
    """Columns of control characters inside a regular expression of one line: a /literal/ or the text given to RegExp( .
    A plain string may hold one (the '\\x01' that separates the parts of a cache key)."""
    out, i, n, last = [], 0, len(line), ""
    while i < n:
        c = line[i]
        if c in "'\"`":
            j = i + 1
            while j < n and line[j] != c:
                j += 2 if line[j] == "\\" else 1
            if re.search(r"RegExp\(\s*$", line[:i]):
                out += [i + m.start() for m in _CTL.finditer(line[i:j])]
            i, last = j + 1, c
        elif line.startswith("//", i) and last != ":":
            break
        elif line.startswith("/*", i):
            j = line.find("*/", i + 2)
            i = n if j < 0 else j + 2
        elif c == "/" and (last in "(,=:[!&|?{};+->" or last == "" or re.search(r"\b(?:return|typeof|case)\s*$", line[:i])):
            j, cls = i + 1, False
            while j < n and (line[j] != "/" or cls):
                cls = True if line[j] == "[" else False if line[j] == "]" else cls
                j += 2 if line[j] == "\\" else 1
            out += [i + m.start() for m in _CTL.finditer(line[i:j])]
            i, last = j + 1, "/"
        else:
            if not c.isspace():
                last = c
            i += 1
    return out


def test_no_control_character_inside_a_regular_expression():
    """A script that writes '\\b' or '\\1' into the page unescaped leaves U+0008 or U+0001 there, and the pattern never matches again."""
    assert _ctl_in_regex("x=t.replace(/\x08(ORB)/g,'$1')") and _ctl_in_regex("new RegExp('\x01x')")
    assert not _ctl_in_regex("const sig=a+'\x01'+b/c;") and not _ctl_in_regex(r"t.replace(/\b(ORB)/g,'\1')")
    bad = [(k, line[max(0, p - 40):p + 20]) for k, line in enumerate(_page().split("\n"), 1) if _CTL.search(line)
           for p in _ctl_in_regex(line)]
    assert not bad, bad[:10]
