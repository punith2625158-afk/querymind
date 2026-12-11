import pytest
from querymind.core import Query,TABLES,make_db,measure,sql_for
from querymind.adaptive import AdaptiveSession
from querymind.workload import evaluate

@pytest.fixture
def conn():
    c=make_db(20,1200);yield c;c.close()

def test_cold_no_probe(conn):
    s=AdaptiveSession(conn)
    for q in [Query(0,0,0),Query(0,1,0),Query(2,2,2)]: assert s.execute(q)['exploration_steps']==0

def test_hot_credit_and_equivalence(conn):
    q=Query(0,1,0);s=AdaptiveSession(conn,min_visits=2,credit_percent=50);base=measure(conn,*sql_for(TABLES,q,native=True),quantum=1)
    runs=[s.execute(q) for _ in range(40)]
    assert all(r['rows']==base.rows for r in runs)
    assert 1<=sum(r['trial_order'] is not None for r in runs)<=6
    e=s.cache[q];assert e.trial_steps<=e.observed_native_work//2

def test_mutation_invalidation(conn):
    s=AdaptiveSession(conn);q=Query(0,1,0);s.execute(q);s.write('DELETE FROM sales');r=s.execute(q)
    assert r['epoch']==1 and r['visits']==1 and r['rows']==0

def test_direct_write_invalidation(conn):
    s=AdaptiveSession(conn);q=Query(0,0,0);s.execute(q)
    with conn: conn.execute('DELETE FROM sales')
    assert s.execute(q)['epoch']==1

def test_schema_invalidation(conn):
    s=AdaptiveSession(conn);q=Query(0,0,0);s.execute(q);conn.execute('CREATE INDEX extra_index ON sales(customer_id,product_id)');assert s.execute(q)['epoch']==1

def test_lru_bound(conn):
    s=AdaptiveSession(conn,cache_size=2);a,b,c=Query(0,0,0),Query(0,1,0),Query(0,2,0);s.execute(a);s.execute(b);s.execute(a);s.execute(c);assert list(s.cache)==[a,c]

def test_reject_transaction(conn):
    s=AdaptiveSession(conn);conn.execute('BEGIN')
    with pytest.raises(RuntimeError): s.execute(Query(0,0,0))
    conn.rollback()

def test_reject_bad_config(conn):
    with pytest.raises(ValueError): AdaptiveSession(conn,credit_percent=0)

def test_file_db_rejected(tmp_path):
    import sqlite3
    with sqlite3.connect(tmp_path/'test.db') as c:
        with pytest.raises(ValueError): AdaptiveSession(c)

def test_paired_small():
    r=evaluate((111,),200);assert r['summary']['all']['equal']==r['summary']['all']['queries'];assert r['summary']['cold']['probes']==0;assert r['summary']['all']['exploration_steps']<=r['summary']['all']['native_steps']//4


def test_invalid_credit_fails_before_execution(conn):
    s=AdaptiveSession(conn); q=Query(0,0,0); s.execute(q)
    s.cache[q].trial_steps=s.cache[q].observed_native_work+1
    with pytest.raises(RuntimeError, match='trial credit invariant'):
        s.execute(q)
