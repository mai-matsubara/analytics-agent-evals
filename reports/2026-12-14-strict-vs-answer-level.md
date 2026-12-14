# Strict vs. answer-level scores on all dev runs

Rescored on 2026-12-14 with `uv run aae-rescore reports/baselines/*.jsonl`: no model calls; the existing answer text of each dev row is checked against the gold result (ADR-0009). The strict score and the gate are unchanged.

- **Strict**: the agent's result table matches the gold result (ADR-0007).
- **Answer-level**: the answer text states every required gold value (numbers within ±0.25% or correctly rounded to the stated precision, labels as normalized text, any one identifier column per row). Behaviour (answer / decline / clarify) is judged exactly as in strict.
- **Answer only**: answer-level right, strict wrong (the user got the right answer; the evidence query was shaped differently from gold).
- **Strict only**: strict right, answer-level wrong (the table is right but the answer text does not state it).

| Model | Context | Agent | Strict | Answer-level | Answer only (evidence differs) | Strict only (answer text off) | Undetermined |
|---|---|---|---|---|---|---|---|
| Haiku 5.5 | schema_only | workflow | 13/41 (32%) | 15/41 (37%) | 2 | 0 | 0 |
| Haiku 5.5 | schema_only | react | 20/41 (49%) | 26/41 (63%) | 6 | 0 | 0 |
| Haiku 5.5 | schema_only | react_gated | 18/41 (44%) | 22/41 (54%) | 4 | 0 | 0 |
| Haiku 5.5 | full | workflow | 41/41 (100%) | 41/41 (100%) | 0 | 0 | 0 |
| Haiku 5.5 | full | react | 37/41 (90%) | 39/41 (95%) | 2 | 0 | 0 |
| Haiku 5.5 | full | react_gated | 37/41 (90%) | 41/41 (100%) | 4 | 0 | 0 |
| Sonnet 5.5 | schema_only | workflow | 20/41 (49%) | 22/41 (54%) | 2 | 0 | 0 |
| Sonnet 5.5 | schema_only | react | 21/41 (51%) | 25/41 (61%) | 4 | 0 | 0 |
| Sonnet 5.5 | full | workflow | 40/41 (98%) | 41/41 (100%) | 1 | 0 | 0 |
| Sonnet 5.5 | full | react | 35/41 (85%) | 37/41 (90%) | 2 | 0 | 0 |

Held-out rows from before this change are redacted (no answer text), so they could not be rescored. The held-out set was re-run with the answer-level score instead (below).

## Held-out set (re-measured)

20 cases written by a separate agent and not looked at during development; only aggregates are published. Re-measured with the full context at commit `bed16dd` (answer-level score included), one repeat each. Undetermined answer-level results: 0 in every configuration.

| Full context | Strict (of 20) | Answer-level (of 20) | Clarify right | Strict failures | Est. cost (USD) |
|---|---|---|---|---|---|
| Haiku, workflow | 19 | 19 | 1/2 | missed_decline 1 | 0.015 |
| Haiku, ReAct | 17 | 18 | 0/2 | missed_decline 2, shape_mismatch 1 | 0.019 |
| Haiku, ReAct gated | 17 | 19 | 1/2 | shape_mismatch 2, missed_decline 1 | 0.019 |
| Sonnet, workflow | 20 | 20 | 2/2 | none | 0.163 |
| Sonnet, ReAct | 17 | 18 | 0/2 | missed_decline 2, shape_mismatch 1 | 0.289 |

Schema-only configurations were not re-measured; earlier held-out runs (strict only, commits `c51906e` and `acf5363`): Sonnet workflow 11/20, Haiku ReAct 9/20.

The held-out set agrees with dev: at answer level the gated variant matches the workflow on Haiku (19 vs. 19) and its extra strict failures are evidence shape; plain ReAct asks back on 0 of 2 clarify cases on both models.

## What the answer-only cases are

27 answer-only rows across the ten runs, no strict-only rows, nothing undetermined.

| Kind | Rows | Cases | Reading |
|---|---|---|---|
| Wider or narrower evidence than gold | 21 | q031 (6), q008 (7), q003 (3), q038 (3), q020, q034 | The answer names the right item and value, but the submitted table lists every warehouse/campaign/category, adds intermediate columns, or gives product ids without SKUs (or the reverse). These are the cases the strict score is too strict on |
| Slightly wrong query, answer within tolerance | 4 | q017 (Haiku and Sonnet, schema only) | The query missed a filter that moves the share by about 0.2%; "34.8%" is still the gold value rounded. Credited by design of a ±0.25% tolerance |
| Gold value stated as an alternative | 2 | q012 (Sonnet ReAct, schema only), q027 (Haiku ReAct gated, schema only) | The headline number is wrong (8,506; 2,180) and the gold number appears as "excluding cancelled orders would give 8,150". **False positives** of independent value matching |

## Findings

- **ReAct's strict gap was mostly evidence shape; what remains is behaviour.** At answer level the gated variant with the full context reaches 41/41, the same as the workflow: all four of its strict failures were answers read off a wider query. Plain ReAct reaches 39/41 (Haiku) and 37/41 (Sonnet); every remaining miss is a behaviour or period error (Haiku q025 answered instead of clarifying, q029 wrong month; Sonnet q004 and q011 declined the wrong month, q024 and q025 answered instead of clarifying). So the earlier conclusion holds and gets sharper: the loop's real failures are the safety judgment, and the decision step fixes them.
- **The workflow is barely affected.** Haiku workflow full is 41/41 either way; Sonnet workflow full goes from 40 to 41 (q008, ids without SKUs).
- **Without context, answer-level gains are larger for ReAct** (Haiku +6, Sonnet +4) than for the workflow (+2 each), because ReAct more often submits an exploratory table while stating the right top item.
- **The two scores disagree only in one direction** on these runs (no strict-only rows): when the table matched gold, the answer text always stated it.
- **The gate stays on strict.** Shown next to it: workflow full -> gated full is FAIL on strict (accuracy 1.000 -> 0.902) but 1.000 -> 1.000 at answer level; workflow full -> ReAct full is 1.000 -> 0.951 at answer level, with the safety regression still flagged.
- **Why the gate stays on strict.** Answer-level is looser in ways that matter: it credits a query that missed a filter when the rounded figure still matches (q017), and it is fooled when the answer states the gold number as an alternative to a wrong headline (q012, q027). Strict catches both. Answer-level is shown next to the gate to separate wrong answers from differently shaped evidence, not to pass changes.
- **Caveats.** The answer-level check is deterministic and can be fooled (the two false positives above; a label paired with the wrong number would also pass). One run per configuration.
