import pytest
from querymind.core import *

@pytest.fixture
def db():
    c=make_db(2,5000);yield c;c.close()

def test_orders():
    assert len(orders())==12 and len(set(orders()))==12

@pytest.mark.parametrize('query',[Query(0,1,0),Query(4,0,4),Query(2,2,2)])
def test_equivalence(db,query):
    expected=measure(db,*sql_for(TABLES,query,native=True)).rows
    assert all(measure(db,*sql_for(o,query)).rows==expected for o in orders())

def test_budget_fallback(db):
    d=optimize(db,Query(0,1,0),budget=100,expected_reuses=10)
    assert d['order'] is None and d['reason']=='budget_exhausted'
    assert measure(db,'SELECT count(*) FROM sales').rows==5000

def test_probe_cap(db):
    assert measure(db,*sql_for(('s',),Query(0,0,0),cap=10)).rows==10

def test_one_off(db):
    assert optimize(db,Query(0,0,0))['probe_steps']==0

def test_deterministic(db):
    q=Query(4,0,4);a=optimize(db,q,expected_reuses=20);b=optimize(db,q,expected_reuses=20)
    assert a['order']==b['order'] and a.get('ranking')==b.get('ranking')

def test_invalid_order():
    with pytest.raises(ValueError): sql_for(('c','p','s'),Query(1,1,1))
