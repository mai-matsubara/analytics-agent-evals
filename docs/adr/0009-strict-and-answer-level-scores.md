# ADR-0009: Report a strict score and an answer-level score side by side

- **Status**: Accepted
- **Date**: 2026-12-14

## Context

The scorer (ADR-0007) compares the agent's result table with the gold result. That checks the evidence precisely, but it fails answers that are right for the person asking:

- the agent read the top item off a ranked list and submitted the whole list;
- the table has an intermediate column, or identifies products by id instead of SKU;
- the question asked for a share and the table has the counts next to it.

A single strict number then mixes two different things: wrong answers and right answers with differently shaped evidence. Comparing agent designs on it alone can mislead. In this project the ReAct loop and its gated variant both scored 37 of 41 strict with the full context. Only after separating the shape failures was it clear that the plain loop's misses included safety failures while the gated variant's were all evidence shape.

The opposite risk is real too: a looser score hides query errors that happen to round to the right number, and free-text matching can be fooled.

## Decision

Score every run twice and report both. Gate on the strict score only.

**Strict** stays as defined in ADR-0007: behaviour first, then the result table against gold with tight tolerances.

**Answer-level** (`answer_scoring.py`) checks the final answer text, deterministically and without a model:

- **Behaviour** is judged exactly as in strict. Answering a question that should be declined or clarified is wrong at both levels.
- **Numbers.** Every required gold value must appear in the text: within a relative tolerance (default 0.25%, per case via `compare.answer_rel_tol`), or as the gold value correctly rounded to the precision the text states. That needs at least two significant digits; plain integers are exact. Percent and fraction forms, `K` / `M` suffixes and thousands separators are understood. Dates and codes are not read as numbers.
- **Labels** match as normalized substrings.
- **Identifiers.** Any one identifier column per row (`*_id`, `sku`, `*code`) identifies the row.
- **Dates and extra values.** Gold date cells are not required. Extra values in the text are allowed.
- **Undetermined.** When there is no answer text, no checkable gold value, or more than 24 required values, the result is *undetermined* and counted separately rather than guessed.

**Reports and the gate.**

- Reports show strict and answer-level accuracy with two disagreement counts:
  - *answer only*: right answer, evidence shaped differently;
  - *strict only*: right table, but the answer text does not state it.
- The gate prints answer-level accuracy for both runs but does not act on it.
- `aae-rescore` adds answer-level fields to existing runs without calling the model.

**Held-out runs** keep `answer_correct` per row but drop the answer text and the reason, so only aggregates can be published.

## Alternatives considered

| Option | Why not |
|---|---|
| Strict only | Mixes wrong answers with right answers shaped differently; misread the ReAct comparison |
| Answer-level only, or gate on it | Credits a slightly wrong query that rounds to the gold value and is fooled by alternatives stated in the text; the evidence check is what catches silent query errors |
| A model as judge for answer-level | Handles paraphrase and pairing, but adds cost, variance and its own evaluation problem. Kept as a future option for the *undetermined* rows and for pairing checks, with its own agreement measurement against this deterministic check |
| Loosen the strict comparison instead | Would weaken the evidence check for every case to fix a presentation problem |

## Consequences

- On the existing dev runs, 27 rows are right at answer level only:
  - 21 are evidence-shape differences;
  - 4 are a slightly wrong query whose rounded figure matches gold;
  - 2 are false positives, where the text states the gold number as an alternative to a wrong headline number.
- No row is right at strict level only, and none is undetermined.
- Known limits of the deterministic check: values are matched independently, so a label paired with the wrong number passes; a small integer can match an unrelated number; alternatives stated in the text pass.
- Whether the gate should also consider answer-level accuracy is decided after more runs, including held-out and repeated runs.
