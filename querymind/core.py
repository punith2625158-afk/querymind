"""Bounded cardinality probing for a four-relation star join (SQLite)."""
from dataclasses import dataclass
from itertools import permutations
import random
import math
import sqlite3
import time

TABLES = ('s', 'c', 'p', 'h')
NAMES = {'s':'sales', 'c':'customers', 'p':'products', 'h':'channels'}
KEYS = {'c':'s.customer_id=c.id','p':'s.product_id=p.id','h':'s.channel_id=h.id'}
FILTERS = {'c':'c.segment=?','p':'p.category=?','h':'h.zone=?'}

@dataclass(frozen=True)
class Query:
    segment: int
    category: int
    zone: int
    def params(self):
        return dict(c=self.segment,p=self.category,h=self.zone)

@dataclass
class Measurement:
    rows: int
    steps: int
    ms: float

class ProbeBudget(Exception):
    pass


def orders():
    return [p for p in permutations(TABLES) if 's' in p[:2]]


def sql_for(order, query, *, cap=None, native=False):
    if not order or len(set(order))!=len(order) or any(t not in TABLES for t in order):
        raise ValueError('invalid order')
    if len(order)>1 and 's' not in order[:2]:
        raise ValueError('disconnected join prefix')
    clauses=[KEYS[t] for t in order if t in KEYS and 's' in order]
    clauses += [FILTERS[t] for t in order if t in FILTERS]
    params=tuple(query.params()[t] for t in order if t in FILTERS)
    tables=(' JOIN ' if native else ' CROSS JOIN ').join(f'{NAMES[t]} {t}' for t in order)
    inner='SELECT 1 FROM '+tables+(' WHERE '+' AND '.join(clauses) if clauses else '')
    if cap is not None:
        if not isinstance(cap,int) or cap<1: raise ValueError('invalid cap')
        inner+=' LIMIT ?'; params+= (cap,)
    return 'SELECT count(*) FROM ('+inner+')',params


def measure(conn, sql, params=(), *, budget=None, quantum=100):
    """Count SQLite VM instruction quanta; steps are rounded down by < quantum."""
    if type(quantum) is not int or quantum < 1:
        raise ValueError("quantum must be a positive integer")
    if budget is not None:
        if type(budget) is not int or budget < 1:
            raise ValueError("budget must be a positive integer")
        quantum = math.gcd(quantum, budget)  # never overshoot the hard VM budget
    steps=0
    def tick():
        nonlocal steps
        steps+=quantum
        return int(budget is not None and steps>=budget)
    conn.set_progress_handler(tick,quantum)
    start=time.perf_counter()
    try:
        rows=conn.execute(sql,params).fetchone()[0]
    except sqlite3.OperationalError as exc:
        if budget is not None and steps>=budget and 'interrupt' in str(exc).lower():
            err=ProbeBudget('probe budget exhausted'); err.steps=steps; raise err from exc
        raise
    finally:
        conn.set_progress_handler(None,0)
    return Measurement(rows,steps,(time.perf_counter()-start)*1000)


def optimize(conn, query, *, cap=256, budget=400_000, expected_reuses=1):
    """Probe connected prefixes; fall back to native plan on exhaustion.

    The prefix count is capped, so a saturated count is a lower bound.
    A plan is selected using sum of prefix counts, not a latency guarantee.
    The budget is a VM-step proxy, not an elapsed-time deadline.
    """
    if budget<100 or expected_reuses<1: raise ValueError('invalid budget or reuses')
    if expected_reuses==1:
        return dict(order=None,reason='one_off_native',probe_steps=0,probe_ms=0.,candidates=0,cap=cap)
    candidates=orders(); cache={}; used=0; elapsed=0.; ranking=[]
    try:
        for order in candidates:
            counts=[]
            for k in range(1,len(order)):
                prefix=order[:k]; key=frozenset(prefix)
                if key not in cache:
                    remaining=budget-used
                    if remaining<199: raise ProbeBudget('probe budget exhausted')
                    stmt,args=sql_for(prefix,query,cap=cap,native=True)
                    try: m=measure(conn,stmt,args,budget=remaining-99)
                    except ProbeBudget as e:
                        used+=e.steps; raise
                    used+=m.steps+99; elapsed+=m.ms; cache[key]=m.rows
                counts.append(cache[key])
            ranking.append((sum(counts),counts,order))
    except ProbeBudget:
        return dict(order=None,reason='budget_exhausted',probe_steps=used,probe_ms=elapsed,candidates=len(ranking),cap=cap)
    ranking.sort(key=lambda x:(x[0],x[1],x[2]))
    best=ranking[0]; native_sql,native_args=sql_for(TABLES,query,native=True)
    native_plan=[r[3] for r in conn.execute('EXPLAIN QUERY PLAN '+native_sql,native_args)]
    # Verify the estimated winner against native execution, within the remaining budget.
    # The same count query is executed; no writes or user-supplied SQL are allowed.
    trial=[]
    for stmt,args in [sql_for(TABLES,query,native=True),sql_for(best[2],query)]:
        remaining=budget-used
        if remaining<100:
            return dict(order=None,reason='verification_budget_exhausted',probe_steps=used,probe_ms=elapsed,candidates=len(ranking),cap=cap)
        try: m=measure(conn,stmt,args,budget=remaining,quantum=1)
        except ProbeBudget as e:
            used+=e.steps
            return dict(order=None,reason='verification_budget_exhausted',probe_steps=used,probe_ms=elapsed,candidates=len(ranking),cap=cap)
        used+=m.steps;elapsed+=m.ms;trial.append(m)
    native,alternative=trial
    if native.rows!=alternative.rows: raise AssertionError('query result mismatch')
    gain=native.steps-alternative.steps
    selected=best[2] if gain>0 and gain*expected_reuses>used else None
    return dict(order=selected,reason='verified_amortized_gain' if selected else 'unprofitable_native',probe_steps=used,probe_ms=elapsed,cap=cap,candidates=len(ranking),prefix_counts=best[1],native_plan=native_plan,verified_native_steps=native.steps,verified_alternative_steps=alternative.steps,ranking=[dict(order=o,score=s,counts=c) for s,c,o in ranking])



def make_db(seed=1,n=30_000):
    rng=random.Random(seed); c=sqlite3.connect(':memory:')
    c.executescript('''CREATE TABLE customers(id INTEGER PRIMARY KEY,segment INTEGER);
    CREATE TABLE products(id INTEGER PRIMARY KEY,category INTEGER);
    CREATE TABLE channels(id INTEGER PRIMARY KEY,zone INTEGER);
    CREATE TABLE sales(id INTEGER PRIMARY KEY,customer_id INTEGER,product_id INTEGER,channel_id INTEGER);
    CREATE INDEX customer_segment ON customers(segment);
    CREATE INDEX product_category ON products(category);
    CREATE INDEX channel_zone ON channels(zone);
    CREATE INDEX sales_c ON sales(customer_id);
    CREATE INDEX sales_p ON sales(product_id);
    CREATE INDEX sales_h ON sales(channel_id);''')
    # Same marginal table sizes, but correlated fact-table keys and unequal fanout.
    for table,col,size in [('customers','segment',300),('products','category',200),('channels','zone',40)]:
        c.executemany(f'INSERT INTO {table} VALUES(?,?)',[(i,i%5) for i in range(size)])
    rows=[]
    for i in range(n):
        group=rng.choices(range(5),weights=[45,27,16,9,3])[0]
        cg=group if rng.random()<.85 else rng.randrange(5)
        pg=(group+1)%5 if rng.random()<.85 else rng.randrange(5)
        hg=group if rng.random()<.9 else rng.randrange(5)
        rows.append((i,5*rng.randrange(60)+cg,5*rng.randrange(40)+pg,5*rng.randrange(8)+hg))
    c.executemany('INSERT INTO sales VALUES(?,?,?,?)',rows); c.commit(); c.execute('ANALYZE'); return c
