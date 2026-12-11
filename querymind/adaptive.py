"""Credit-bounded, revision-aware online plan tournament (exclusive in-memory SQLite)."""
from collections import OrderedDict
from dataclasses import dataclass, asdict
from itertools import permutations
from .core import Query, TABLES, measure, sql_for, ProbeBudget

# Only dimension-first connected orders: the 6 candidates avoid a fact-table full scan.
CANDIDATES=tuple((a,'s',b,c) for a,b,c in permutations(('c','p','h')))

@dataclass
class Entry:
    visits: int = 0
    native_steps: int = 0
    native_rows: int = 0
    observed_native_work: int = 0
    trial_steps: int = 0
    candidates: tuple = ()
    cursor: int = 0
    order: tuple | None = None
    reason: str = 'warming_up'

class AdaptiveSession:
    def __init__(self, conn, *, min_visits=12, credit_percent=25, max_budget=400_000, cache_size=128):
        if min_visits<2 or not 1<=credit_percent<=100 or max_budget<200 or cache_size<1:
            raise ValueError('invalid policy configuration')
        if conn.in_transaction or any(name!='main' or path for _,name,path in conn.execute('PRAGMA database_list')):
            raise ValueError('requires exclusive in-memory database without attached databases or open transaction')
        self.conn=conn;self.min_visits=min_visits;self.credit_percent=credit_percent;self.max_budget=max_budget;self.cache_size=cache_size
        self.cache=OrderedDict();self.epoch=0;self.token=self._token()

    def _token(self):
        if any(name not in ("main", "temp") or path for _,name,path in self.conn.execute("PRAGMA database_list")):
            raise ValueError("attached or persistent database is unsupported")
        return self.conn.total_changes,self.conn.execute('PRAGMA schema_version').fetchone()[0]

    def invalidate(self):
        self.cache.clear();self.epoch+=1;self.token=self._token()

    def write(self,sql,args=()):
        """Trusted local maintenance; never expose arbitrary SQL to clients."""
        if self.conn.in_transaction: raise RuntimeError('unexpected transaction')
        try:
            with self.conn: self.conn.execute(sql,args)
        finally: self.invalidate()

    def _alternatives(self,q):
        native_sql,args=sql_for(TABLES,q,native=True)
        details=[r[3].split() for r in self.conn.execute('EXPLAIN QUERY PLAN '+native_sql,args)]
        order=tuple(words[1] for words in details if len(words)>1 and words[0] in ('SEARCH','SCAN') and words[1] in TABLES)
        # Try permutations that keep the native leading dimension first, then change it.
        return tuple(sorted((o for o in CANDIDATES if o!=order),key=lambda o:(o[0]!=order[0] if order else False,o)))

    def _check_credit(self, entry):
        if not 0 <= entry.trial_steps <= entry.observed_native_work*self.credit_percent//100:
            raise RuntimeError('trial credit invariant violated')

    def execute(self,q:Query):
        if self.conn.in_transaction: raise RuntimeError('unexpected transaction')
        if self._token()!=self.token: self.invalidate()
        entry=self.cache.get(q)
        if entry is None:
            entry=Entry();self.cache[q]=entry
            if len(self.cache)>self.cache_size:self.cache.popitem(last=False)
        self.cache.move_to_end(q)
        self._check_credit(entry)
        credit=entry.observed_native_work*self.credit_percent//100-entry.trial_steps
        budget=min(credit,self.max_budget,entry.native_steps+1)
        waste=trial=0;trial_order=None; m=None
        if entry.order is None and entry.visits>=self.min_visits and budget>=entry.native_steps+1 and entry.native_steps>0:
            if not entry.candidates and entry.cursor==0: entry.candidates=self._alternatives(q)
            if entry.cursor<len(entry.candidates):
                trial_order=entry.candidates[entry.cursor];entry.cursor+=1
                try:
                    candidate=measure(self.conn,*sql_for(trial_order,q),budget=budget,quantum=1)
                    trial=candidate.steps
                    if candidate.rows!=entry.native_rows: raise AssertionError('candidate answer differs from stable native answer')
                    # Completed trial is the actual response; no redundant query execution.
                    m=candidate
                    if candidate.steps<entry.native_steps:
                        entry.order=trial_order;entry.reason='verified_cheaper_plan'
                    else: entry.reason='equal_cost_trial'
                except ProbeBudget as exc:
                    waste=trial=exc.steps;entry.reason='aborted_expensive_trial'
                entry.trial_steps+=trial
            else: entry.reason='alternatives_exhausted'
        if m is None:
            m=measure(self.conn,*sql_for(entry.order or TABLES,q,native=entry.order is None),quantum=1)
            if entry.order is None:
                entry.native_steps=m.steps;entry.native_rows=m.rows;entry.observed_native_work+=m.steps
        entry.visits+=1
        self._check_credit(entry)
        return dict(epoch=self.epoch,query=asdict(q),rows=m.rows,execution_steps=m.steps,exploration_steps=waste,trial_steps=trial,trial_order=trial_order,selected_order=entry.order,reason=entry.reason,visits=entry.visits,credit_before=max(0,credit))
