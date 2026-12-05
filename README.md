# QueryMind X — Credit-bounded online SQL plan optimization

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB) ![SQLite](https://img.shields.io/badge/SQLite-VM%20instrumentation-003B57) ![Status](https://img.shields.io/badge/status-research%20prototype-orange)

**Learn which queries are worth optimizing, stop expensive trials, and reuse verified execution plans.** A database-internals research prototype, not a replacement for SQLite's general-purpose optimizer.

## Why this exists

Optimization itself costs work. On one-off queries, exploring many plans may waste more resources than it saves. A repeated query offers an opportunity to amortize exploration, provided a plan remains valid. The v1 cardinality-probe optimizer is retained for comparison. X introduces a credit-bounded online plan tournament (COPT, working name).

## Architecture

```mermaid
flowchart TD
    Q[Parameterized star join] --> V{Database epoch unchanged?}
    V -- No --> R[Invalidate plan cache]
    R --> N[Native SQLite execution]
    V -- Yes --> C{Verified cached plan?}
    C -- Yes --> E[Execute selected order]
    C -- No --> A{Observed visits and credits sufficient?}
    A -- No --> N
    N --> L[Accrue credit from actual native work]
    A -- Yes --> T[Trial a connected alternative]
    T --> B{Completes within VM budget?}
    B -- No --> N
    B -- Yes --> S[Check result against previous stable answer]
    S --> P[Return trial result and cache cheaper plan]
```

## Engineering mechanism

1. Run native SQLite for at least 12 observations of a parameter tuple. Earn credits equal to 25% of measured native VM work.
2. Choose among six dimension-first connected join orders, omitting the recognized native order. SQLite's special `CROSS JOIN` semantics enforce the requested join order.
3. Spend at most the available credit, the configured maximum budget and the previous native count plus one instruction on a trial. Interrupt candidates that exceed the limit, and execute native as fallback.
4. Compare completed trial answers to the previous stable native scalar answer. A completed trial is the actual response, not a duplicated execution. Cache a strictly cheaper plan.
5. LRU-bound the cache; invalidate on data/schema changes and trusted maintenance. Session ownership is restricted to an exclusive in-memory connection with no attachments or active transactions. Explicitly invalidate after planner-setting changes.

Per cache residency, trial instructions cannot exceed 25% of already observed native work (default configuration), enforced by assertions. The credit bound excludes Python overhead, `EXPLAIN QUERY PLAN`, schema version checks and other maintenance. No wall-clock or global speedup guarantee. A completed trial counts once as execution; aborted trial instructions are separately charged.

## Run locally

Python 3.11+ (SQLite ships with Python). No API keys or external services.

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m querymind.workload
python -m querymind.workload --first 1201 --seeds 5 --rows 8000 --output examples/holdout.json
python -m querymind.report
```

Open `examples/report.html` in your browser. The initial v1 benchmark can still be run with `python -m querymind.benchmark --seeds 1 --queries 5 --rows 8000`.

## Paired experiments

Each query is physically run on a native and an adaptive database with identical seeded data and input parameters. Both databases run `ANALYZE`. Native and adaptive execution use the same single-instruction progress-handler instrumentation. The mutation profile applies the same UPDATE to both databases halfway through the trace. The optimizer never receives future access counts. Positive reduction means less counted VM work; all aborted trial work is included.

| Holdout workload (5 new seeds) | Pairs | Native VM instructions | QueryMind incl. aborted trials | Reduction |
|---|---:|---:|---:|---:|
| Cold | 400 | 5,358,312 | 5,358,312 | 0.00% |
| Repeated | 1,640 | 22,150,100 | 18,970,005 | 14.36% |
| Mutation | 1,640 | 22,168,308 | 21,644,803 | 2.36% |
| **Overall** | **3,680** | **49,676,720** | **45,973,120** | **7.46%** |

All 3,680 holdout answers matched. Another 2,208 development query pairs also matched, with 7.50% overall reduction. The holdout uses the same synthetic generator but new seeds and a larger fact table; it is not a different real-world workload. Individual holdout invocations: 1,057 wins, 2,387 ties and 236 losses including exploration. No claim of universal improvement.

The initial credit-funded v1 probing approach actually increased total counted work by 7.38% on the development workload; the online tournament was introduced in response. Instrumented timing is recorded in JSON but is not an uninstrumented latency benchmark. Mutation maintenance is excluded equally from both timing and instruction totals.

## Evidence and source tree

```text
querymind/
  core.py             # SQL generation, measurement, v1 cardinality probes
  adaptive.py         # Online tournament, credit accounting and LRU
  benchmark.py        # v1 comparative experiment
  workload.py         # Paired physical execution harness
  report.py           # Standalone HTML report generator
examples/
  benchmark.json      # Original v1 experiment
  workload.json       # Development evidence
  holdout.json        # Fresh-seed evidence
  report.html         # Holdout report
tests/                # Automated correctness and budget tests
.github/workflows/    # CI configuration
```

## Limitations and research context

Fixed four-relation inner star joins with scalar COUNT results, in-memory SQLite, one thread/connection per session; no arbitrary SQL, external writers, persistent cache, authentication or multi-host deployment. Revisions clear the whole cache rather than selectively invalidating affected tables. Raw connection maintenance must respect the ownership contract. Plan ordering and thresholds are heuristic. Real SQL workloads, native optimizer variants and additional adaptive baselines remain to be tested. This project-specific mechanism is not a claim of patent novelty.

References: [SQLite optimizer overview](https://www.sqlite.org/optoverview.html); [Survey of DBMS query optimization](https://doi.org/10.1007/s41019-020-00149-7); [Oracle adaptive optimization](https://docs.oracle.com/en/database/oracle/oracle-database/19/tgsql/query-optimizer-concepts.html). Adaptive optimization and cardinality probing already have substantial prior art.

## Experimental v2.1: scoped plan-hint revalidation

`querymind.revalidate.HintSession` retains only the identity of a previously winning plan after a controlled change to a different customer segment. All cached cardinalities, results, measured costs and credits are discarded. A retained plan is prioritized for exploration only after fresh native measurements fund the trial. Untracked writes and schema changes invalidate everything; the method is not a proof of unchanged plan costs. The controlled operation modifies sales channel IDs for one segment, not arbitrary SQL dependencies. The session is single-threaded and in-memory, as in v2.

Run `python -m querymind.hint_benchmark` for the paired physical experiment against native SQLite and the v2 full-invalidation policy. Four seeds, two mutation profiles, three database copies per workload: 3,120 query inputs; all three answers agreed. Counts include aborted trial SQL and exclude Python bookkeeping, mutation and schema-check work. In unrelated-segment mutations, v2 incurred 9,143,298 VM instructions and hints incurred 8,140,412; in mixed-segment mutations, 8,615,638 versus 8,013,986. The benchmark deliberately uses repeated queries and controlled mutations; general SQL and external databases remain unsupported. The mixed profile also includes scoped writes, not global writes. 22 tests passed locally. See `examples/hint-benchmark.json` for seed-level evidence.

Related work: SQL Server plan recompilation and cache invalidation are established mechanisms (https://learn.microsoft.com/en-us/sql/relational-databases/query-processing-architecture-guide). The proposed contribution is a conservative hint-only reuse policy inside this credit-bounded prototype; novelty is not established.

## v2.1.1 reliability patch

The VM progress-handler quantum is now aligned with the requested hard instruction budget, preventing counter overshoot and rejecting invalid measurement settings. The session checks database attachments at runtime, not merely at construction, to protect its exclusive in-memory assumptions. Five new regression cases cover nonaligned budgets, invalid quantums and attachment after initialization. The local patched package passed 27 tests. Existing benchmark records describe the earlier implementations; they have not been rerun for this patch. The instruction cap is not a wall-clock deadline or a limit on work performed outside the SQLite VM.
