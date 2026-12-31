"""With all three stages ticked, a write-up that has a total but no in-sample money is read on that total (owner 2026-12-28)."""
import pathlib
S = (pathlib.Path(__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8")


def test_total_is_the_figure_before_the_sum_of_parts():
    a = S.index("const _reSegVal=(rw,segOv)=>{")
    body = S[a:S.index("const _reSegMiss=", a)]
    assert body.index("if(segs.length===3&&(_reWrNoIs(rw)||(rw&&rw._mvFull&&_reNum(rw,'tot')!=null)))return +_reNum(rw,'tot');") < body.index("let t=0,got=0;")


def test_only_all_three_make_the_row_whole():
    a = S.index("const _reWrPartial=(rw,segOv)=>{")
    assert "if(recSegs.length&&_reWrNoIs(rw))return segs.length!==3;" in S[a:a + 700]
