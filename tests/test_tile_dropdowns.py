"""Run page dropdowns (HIST / SCATTER, DIST / SCATTER, ...): the click code itself is run in node on a small stand-in page.
Fault of 12-27: a menu moves to the page root when it opens, and the next click looked for it beside its button only,
so a menu closed without a choice never opened again."""
import json
import os
import subprocess

import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")
HTML = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()


def _handler():
    a = "content.querySelectorAll('[data-scopecur],[data-binscur],[data-dvcur]').forEach("
    assert HTML.count(a) == 1
    i = HTML.index(a)
    return HTML[i:HTML.index("// click anywhere else closes them", i)]


_PAGE = r'''
const innerWidth=1400;
function El(attrs){this.a=attrs||{};this.kids=[];this.parentElement=null;this.style={display:''};}
El.prototype.getAttribute=function(k){return k in this.a?this.a[k]:null;};
El.prototype.appendChild=function(c){if(c.parentElement){const p=c.parentElement.kids;p.splice(p.indexOf(c),1);}c.parentElement=this;this.kids.push(c);return c;};
El.prototype.getBoundingClientRect=function(){return {left:10,top:10,right:60,bottom:28,width:50,height:18};};
El.prototype.all=function(){let o=[];this.kids.forEach(k=>{o.push(k);o=o.concat(k.all());});return o;};
El.prototype.querySelectorAll=function(sel){
  return sel.split(',').reduce((out,s)=>{s=s.trim();const top=s.indexOf('body > ')===0;if(top)s=s.slice(7);
    const m=/^\[([\w-]+)(?:="([^"]*)")?\]$/.exec(s);if(!m)throw new Error('selector '+s);
    return out.concat((top?document.body.kids:this.all()).filter(e=>(m[1] in e.a)&&(m[2]===undefined||e.a[m[1]]===m[2])));},[]);};
El.prototype.querySelector=function(s){return this.querySelectorAll(s)[0]||null;};
const body=new El(),document={body:body,querySelectorAll:s=>body.querySelectorAll(s)},content=body.appendChild(new El());
function drop(key){const w=content.appendChild(new El()),b=w.appendChild(new El({'data-dvcur':key})),m=w.appendChild(new El({'data-dvopts':key}));m.style.display='none';return {b:b,m:m};}
const B=drop('distView2b'),C=drop('distView2c');
const click=x=>x.b.onclick({stopPropagation(){}}),open=x=>x.m.style.display!=='none',out=[];
'''


def _run(steps):
    from test_index_guard import _node
    node = _node()
    if not node:
        pytest.skip("no node binary on this machine")
    js = _PAGE + _handler() + "\n" + steps + "\nprocess.stdout.write(JSON.stringify(out));"
    r = subprocess.run([node, "-"], input=js, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-800:]
    return json.loads(r.stdout)


def test_a_dropdown_closed_without_a_choice_opens_again():
    # button, click elsewhere, button, button, button
    assert _run("click(B);out.push(open(B));B.m.style.display='none';click(B);out.push(open(B));"
                "click(B);out.push(open(B));click(B);out.push(open(B));") == [True, True, False, True]


def test_only_one_dropdown_is_open_at_a_time():
    assert _run("click(B);click(C);out.push(open(B),open(C));click(B);out.push(open(B),open(C));") == [False, True, True, False]
