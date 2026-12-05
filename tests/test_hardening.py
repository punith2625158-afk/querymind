import pytest
from querymind.core import make_db, measure, ProbeBudget, Query
from querymind.adaptive import AdaptiveSession

@pytest.mark.parametrize("budget", [1, 17, 101])
def test_non_aligned_hard_budget(budget):
    with make_db(1, 300) as c:
        with pytest.raises(ProbeBudget) as e:
            measure(c, "SELECT sum(id) FROM sales", budget=budget, quantum=100)
        assert e.value.steps == budget
        assert c.execute("SELECT 1").fetchone()[0] == 1

def test_invalid_quantum():
    with make_db(1, 100) as c:
        with pytest.raises(ValueError): measure(c, "SELECT 1", quantum=0)

def test_attachment_after_session_creation():
    with make_db(1, 100) as c:
        s=AdaptiveSession(c)
        c.execute("ATTACH DATABASE ':memory:' AS extra")
        with pytest.raises(ValueError): s.execute(Query(0,0,0))
