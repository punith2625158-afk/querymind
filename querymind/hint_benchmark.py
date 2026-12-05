import json,random
from pathlib import Path
from .adaptive import AdaptiveSession
from .revalidate import HintSession
from .core import make_db,Query,measure,sql_for,TABLES

def benchmark(seeds=range(2301,2305),rows=2500):
    records=[]
    for seed in seeds:
        for profile in ('unrelated','mixed'):
            rng=random.Random(seed); dbs=[make_db(seed,rows) for _ in range(3)]; a,b=AdaptiveSession(dbs[1]),HintSession(dbs[2]); work=[0,0,0]; count=hints=0
            hot=rng.sample([Query(s,p,h) for s in range(1,5) for p in range(5) for h in range(5)],5)
            for epoch in range(4):
                if epoch:
                    segment=0 if profile=='unrelated' else epoch%5
                    sql='UPDATE sales SET channel_id=(channel_id+?)%40 WHERE customer_id IN (SELECT id FROM customers WHERE segment=?)'
                    with dbs[0]: dbs[0].execute(sql,(7,segment))
                    a.write(sql,(7,segment)); b.shift_segment(segment,7)
                trace=hot*(36 if epoch==0 else 14);rng.shuffle(trace)
                for q in trace:
                    native=measure(dbs[0],*sql_for(TABLES,q,native=True),quantum=1); x,y=a.execute(q),b.execute(q)
                    assert native.rows==x['rows']==y['rows']; work[0]+=native.steps
                    for i,r in enumerate((x,y),1):work[i]+=r['execution_steps']+r['exploration_steps']
                    hints+=y['hint_available'];count+=1
            records.append(dict(seed=seed,profile=profile,queries=count,native=work[0],v2=work[1],hint=work[2],hint_hits=hints))
            for d in dbs:d.close()
    return {'records':records,'summary':{p:{k:sum(r[k] for r in records if r['profile']==p) for k in ('queries','native','v2','hint','hint_hits')} for p in ('unrelated','mixed')}}
if __name__=='__main__':
    r=benchmark();Path('examples/hint-benchmark.json').write_text(json.dumps(r,indent=2));print(json.dumps(r['summary'],indent=2))
