from querymind.core import make_db,Query,TABLES,measure,sql_for
from querymind.revalidate import HintSession
from querymind.adaptive import Entry,CANDIDATES

def test_hint_never_retains_credit_or_rows():
    c=make_db(20,1000);s=HintSession(c);a,b=Query(0,0,0),Query(1,1,1)
    for q in (a,b):s.cache[q]=Entry(visits=40,native_steps=100,native_rows=999,observed_native_work=4000,order=CANDIDATES[0])
    s.shift_segment(0,7);assert not s.cache and a not in s.hints and b in s.hints
    r=s.execute(b);assert r['visits']==1 and r['trial_steps']==0 and r['rows']==measure(c,*sql_for(TABLES,b,native=True),quantum=1).rows
    assert s.cache[b].observed_native_work==r['execution_steps'];s.write('DELETE FROM sales');assert not s.hints

def test_untracked_write_invalidates_hints():
    c=make_db(20,1000);s=HintSession(c);q=Query(1,1,1);s.hints[q]=CANDIDATES[0]
    with c:c.execute('DELETE FROM sales')
    assert not s.execute(q)['hint_available']
