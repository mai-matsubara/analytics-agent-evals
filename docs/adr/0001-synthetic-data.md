# ADR-0001: Synthetic warehouse with planted traps

- **Status**: Accepted
- **Date**: 2026-12-13

## Context

The evaluation is only as good as the questions it can tell apart. Public e-commerce datasets rarely contain the things that make business questions hard in practice: test accounts mixed into real orders, cancellations, partial returns, returns that arrive weeks after the order, and two different things both called "channel". We also need every number to be reproducible from a clean checkout, with no licensing or privacy questions.

## Decision

Generate the warehouse from a single seeded numpy `Generator` (`src/analytics_agent_evals/datagen.py`) and deliberately plant the traps the eval is meant to catch.

- Three domains, nine tables: sales & returns, inventory, marketing. Data window 2026-01-01 to the fixed `as_of` date 2026-11-30.
- Planted traps: ~1% test customers who order 8x as often, ~4% cancelled orders, partial and rejected returns, a return lag that leaves the latest month's cohort immature, storefront `orders.channel` vs marketing `campaigns.channel`, a planted October return-rate spike in Apparel, and products forced out of stock in every warehouse at the end of the window.
- Tests assert that each trap is actually present (`tests/test_datagen.py`), so a generator change cannot silently make the eval easier.
- Parquet output is not committed. A content fingerprint per table is pinned in `evals/expected/data_fingerprint.json`; CI regenerates the data and fails on drift.

## Alternatives considered

| Option | Why not |
|---|---|
| Public dataset (e.g. an open e-commerce sample) | Traps would have to be found, not designed; no control over immature cohorts or ambiguity; licence review for redistribution. |
| Commit the Parquet files | Larger repo, and a stale file can diverge from the generator unnoticed. Regeneration takes ~2 s. |
| Fully random data with no planted signal | Comparison questions ("which category got worse?") would have noise-driven answers that flip with the seed. |

## Consequences

- Every failure mode in the eval is intentional and documented, which makes failure analysis explainable.
- The data is plainly synthetic; absolute numbers mean nothing outside this repo. Results are about agent behaviour, not business insight.
- Revisit if a reviewer asks for realism we cannot plant (e.g. long-tail text fields), or if we add a domain that needs real-world distributions.
