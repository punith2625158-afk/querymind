"""Physical paired workload evaluation, including measured exploration SQL."""
import argparse,json,random,sqlite3,time
from pathlib import Path
from .adaptive import AdaptiveSession
from .core import Query,TABLES,make_db,measure,sql_for

def trace(seed,profile):
    rng=random.Random(seed+8000)
    allq=[Query(a,b,c) for a in range(5) for b in range(5) for c in range(5)];rng.shuffle(allq)
    if profile=='cold': return allq[:80]
    seq=allq[:6]*48+allq[6:46];rng.shuffle(seq);return seq

def evaluate(seeds=(901,902,903),rows=6000):
    records=[]
    for seed in seeds:
        for profile in ('cold','repeated','mutation'):
            seq=trace(seed,profile);a,b=make_db(seed,rows),make_db(seed,rows);session=AdaptiveSession(b)
            base_steps=execution=exploration=selected=probes=trial_steps=wins=ties=losses=0
            native_elapsed=adaptive_elapsed=0.
            for i,q in enumerate(seq):
                if profile=='mutation' and i==len(seq)//2:
                    sql='UPDATE sales SET channel_id=(channel_id+7)%40 WHERE id%3=0'
                    with a: a.execute(sql)
                    session.write(sql)
                start=time.perf_counter();native=measure(a,*sql_for(TABLES,q,native=True),quantum=1);native_elapsed+=time.perf_counter()-start
                start=time.perf_counter();actual=session.execute(q);adaptive_elapsed+=time.perf_counter()-start
                if actual['rows']!=native.rows: raise AssertionError(f'query mismatch: {seed}, {profile}, {i}')
                base_steps+=native.steps;execution+=actual['execution_steps'];exploration+=actual['exploration_steps'];selected+=actual['selected_order'] is not None;probes+=actual['trial_order'] is not None;trial_steps+=actual['trial_steps']
                delta=native.steps-actual['execution_steps']-actual['exploration_steps'];wins+=delta>0;ties+=delta==0;losses+=delta<0
            records.append(dict(seed=seed,profile=profile,queries=len(seq),equal=len(seq),native_steps=base_steps,execution_steps=execution,exploration_steps=exploration,selected=selected,probes=probes,trial_steps=trial_steps,wins=wins,ties=ties,losses=losses,native_seconds=native_elapsed,adaptive_seconds=adaptive_elapsed,epochs=session.epoch+1));a.close();b.close()
    summary={}
    for profile in ('cold','repeated','mutation','all'):
        subset=[r for r in records if profile=='all' or r['profile']==profile]
        totals={k:sum(r[k] for r in subset) for k in ('queries','equal','native_steps','execution_steps','exploration_steps','selected','probes','trial_steps','wins','ties','losses','native_seconds','adaptive_seconds')}
        totals['net_reduction_pct']=100*(1-(totals['execution_steps']+totals['exploration_steps'])/totals['native_steps']);summary[profile]=totals
    return dict(sqlite=sqlite3.sqlite_version,seeds=list(seeds),rows_per_database=rows,summary=summary,records=records,method='Paired physical executions; completed trials count as execution, aborted trials count as exploration; exact single-step VM counters. Excludes Python, cache and schema-version work from VM counts. Mutation maintenance outside timing for both. Instrumented times descriptive only.')

def main():
    p=argparse.ArgumentParser();p.add_argument('--seeds',type=int,default=3);p.add_argument('--first',type=int,default=901);p.add_argument('--rows',type=int,default=6000);p.add_argument('--output',default='examples/workload.json');a=p.parse_args()
    if a.seeds<1 or a.rows<100: p.error('positive seeds and at least 100 rows required')
    r=evaluate(tuple(range(a.first,a.first+a.seeds)),a.rows);path=Path(a.output);path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8');print(json.dumps(r['summary'],indent=2))
if __name__=='__main__': main()
