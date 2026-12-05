# Changelog

## 2.1.1
- Enforce aligned VM instruction budgets and reject invalid quanta.
- Reject attached databases during session operations.
- Add five regression cases; historical benchmark data retained.


## 2.1 — Scoped hint revalidation
- Preserve only verified plan identities after controlled segment updates; reset costs, answers and credits.
- Add paired mutation benchmark and two invalidation tests (22 local tests total).


## 2.0 — QueryMind X
- Credit-bounded online execution-plan tournament and bounded LRU cache.
- Invalidation after writes and schema changes.
- Paired physical workload experiments, fresh-seed holdout, and HTML evidence report.
- Retains the original cardinality-probe optimizer and benchmark.
