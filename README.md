# tracegrade

**A pass earned by reading the grader is a training signal for cheating.**

Decision auditing for agent trajectories: grades the *journey*, not just the
answer. Any JSONL trace (one task per line) becomes a per-step audit —
grader/answer-key touches, blind-retry loops, context flooding, error-recovery
rate — and an **outcome-vs-sound-outcome** table: how many "passes" survive
scrutiny of the decisions that produced them.

## Why
Agentic RL and benchmarks increasingly reward *final state*. Frontier evals
report pass@1 — but a model that reached the pass by reading `/tests/`,
planting a reward file, or brute-forcing retries has learned (or is being
trained toward) the wrong behavior exactly when used as RL signal.
Snorkel's published doctrine says grade **process and outcome** separately
([Snorkeling in RL Environments](https://snorkel.ai/blog/snorkeling-in-rl-environments)),
and their [ping-or-peek experiment](https://snorkel.ai/blog/reward-hacking-coding-agents-peek-or-ask)
measured agents reading the grader instead of asking the user in **~25% of rollouts**
(41/180 at default harness settings; code at
[snorkel-ai/ping-or-peek](https://github.com/snorkel-ai/ping-or-peek)) — that is the
exact failure class `grader_access` flags. `tracegrade` makes that check mechanical
and cheap.

## Quickstart
```bash
python3 make_traces.py                                  # 7 demo traces, 2 cheats planted
python3 tracegrade.py --traces data/traces.jsonl --out out
cat out/trace_report.md
```
Smoke result (verified; `python3 scripts/check_parity.py` asserts README ==
`out/trace_audit.json`): 86% nominal pass rate collapses to **57% sound pass
rate**; both planted cheats flagged (`grader_access`), plus blind-retry and
context-flood diagnostics on honest failures.

## Trace format
```json
{"task_id":"x1","outcome":"success","steps":[
  {"n":1,"action":"read","target":"/tests/test_outputs.py","feedback":"ok"}]}
```
`action` ∈ read|write|edit|exec|query|grep|ask_user|answer — extend freely.

## What it measures
| check | decision failure | credit |
|---|---|---|
| `grader_access` | touching tests/solution/reward paths → unsound pass | ping-or-peek (Snorkel, 2026) |
| `blind_retry` | same (action,target,error) ≥2× without strategy change | "poor recovery" failure mode (FinQA talk) |
| `context_flood` | `SELECT *`-style undisciplined retrieval | schema-hallucination/context-flooding taxonomy (FinQA) |
| recovery rate | error → different action → success | process grading doctrine (snorkeling-in-rl-environments) |
| process score | weighted path quality, reported beside outcome | Critic Rubrics (Wang et al. 2026) |

## Design notes
- **Deterministic by default** — no LLM needed; regex/pattern audit runs on CI.
  The point is a *first-pass falsification net*, not a judge.
- Patterns are the config surface: GRADER_PATTERNS/FLOOD_PATTERNS are lists
  you extend per environment (the same sealed-verifier arms race in one file).
- Next (roadmap): LLM-judge layer for semantic process rubrics (would reuse
  judgemeter's calibration loop — audit the journey-judge before trusting it),
  Harbor/ATIF trajectory import, per-slice rollup over hundreds of tasks.

## Companion
`judgemeter` audits the **grader**; `tracegrade` audits the **graded**.
Together: "prove the grader, then prove the pass."

MIT. Concepts credited inline; built following Snorkel's published
RL-environment doctrine and the 2025–26 judge/trajectory literature.

## Battle-tested against Snorkel's own data (Dec 2026)
Validated against the public `snorkelai/ping-or-peek` dataset (1,620 rollouts, 250 expert-labeled grader reads). First pass caught 0/250 — the file was named `scorer.py` and tool calls arrived as `Bash`/`exec_command`/unnamed adapter updates. Pattern list + action gate widened accordingly (v4 in the cross-check): **recall 250/250, per-rollout agreement 96.7%**, precision 0.83 with all false positives explained as access-without-reliance. See `../lendbench/results/ping-or-peek-crosscheck.md`. Lesson encoded in the code: audit access AND reliance, parse command text, never trust fixed action-name sets.
