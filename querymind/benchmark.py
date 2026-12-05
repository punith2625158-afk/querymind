import argparse,json,statistics
from pathlib import Path
from .core import *


def benchmark(seeds=5,queries=12,rows=30000,reuses=100,first=0):
    records=[]
    for seed in range(first,first+seeds):
        conn=make_db(seed,rows); rng=random.Random(seed+999)
        for _ in range(queries):
            q=Query(*(rng.randrange(5) for _ in range(3)))
            conn.execute(*sql_for(TABLES,q,native=True)).fetchone(); base=measure(conn,*sql_for(TABLES,q,native=True),quantum=1); decision=optimize(conn,q,expected_reuses=reuses)
            chosen=tuple(decision['order']) if decision['order'] else None
            result=measure(conn,*sql_for(chosen or TABLES,q,native=chosen is None),quantum=1)
            assert result.rows==base.rows
            # Counterfactual exhaustive comparison, not included in optimizer cost.
            oracle=min(measure(conn,*sql_for(o,q),quantum=1).steps for o in orders())
            probe=decision['probe_steps']; total=probe+reuses*result.steps; native_total=reuses*base.steps
            records.append(dict(seed=seed,query=q.__dict__,rows=base.rows,native_steps=base.steps,selected_steps=result.steps,oracle_steps=oracle,probe_steps=probe,native_ms=base.ms,selected_ms=result.ms,selected_order=chosen,reason=decision['reason'],amortized_delta_steps=native_total-total))
        conn.close()
    summary=dict(pairs=len(records),equivalent_results=len(records),selected=sum(r['selected_order'] is not None for r in records),execution_wins=sum(r['selected_steps']<r['native_steps'] for r in records),execution_ties=sum(r['selected_steps']==r['native_steps'] for r in records),execution_losses=sum(r['selected_steps']>r['native_steps'] for r in records),amortized_wins=sum(r['amortized_delta_steps']>0 for r in records),amortized_losses=sum(r['amortized_delta_steps']<0 for r in records),native_steps=sum(r['native_steps'] for r in records),selected_steps=sum(r['selected_steps'] for r in records),probe_steps=sum(r['probe_steps'] for r in records),expected_reuses=reuses)
    return dict(summary=summary,records=records,method='Identical query parameters and database; VM instruction counts at single-step resolution for execution; conservative upper bounds for successful probes. Optimization overhead reported separately and amortized for hypothetical repeated execution on unchanged data.')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--seeds',type=int,default=5);p.add_argument('--queries',type=int,default=12);p.add_argument('--rows',type=int,default=30000);p.add_argument('--reuses',type=int,default=100);p.add_argument('--first',type=int,default=0);p.add_argument('--output',default='examples/benchmark.json');a=p.parse_args(); r=benchmark(a.seeds,a.queries,a.rows,a.reuses,a.first); path=Path(a.output);path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r['summary'],indent=2))
