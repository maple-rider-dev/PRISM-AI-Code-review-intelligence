# Evaluation of AI review

How often is the default model right? This small test set gives an idea, not a guarantee.

**Setup:** `qwen3.5:4b` through Ollama with thinking on, measured on 2026-12-31 on an RTX 5060 Ti.
35 short files in `backend/evals/cases.py`: 22 with a known bug and 13 correct ones. Run it again
with `uv run python -m evals.run --show` in `backend`.

| | Python | TypeScript |
|---|---|---|
| Bugs with a finding on the right lines | 11 of 14 | 7 of 8 |
| Correct files left alone | 7 of 8 | 2 of 5 |
| Findings on other lines | 1 | 6 |
| Claims dropped by PRISM's checks | 2 | 1 |
| Unusable answers | 1 | 0 |

## How to read this

- **It misses about one bug in five,** and it reports something in about one correct file in three.
  That is why PRISM calls AI findings hypotheses.
- **The numbers are a little too good.** A finding counts when it covers the right lines, even if it
  gives the wrong reason. In an earlier run, 3 of 18 such findings were only about missing input
  validation or error handling, or about another case than the real bug.
- **Results change between runs,** because the markers around the code are random. With thinking
  on, Python was between 11 and 12 of 14 in five runs, and TypeScript between 6 and 7 of 8 in four.
- **The instructions were adjusted while looking at these results,** so expect a bit less on other
  code. Real pull requests are also longer and depend on code the model does not see.
- The table shows the model alone. Ruff and Semgrep also find some of these bugs, always.

## What was tried

| Variant, on the Python files | Bugs found | Correct files left alone |
|---|---|---|
| No thinking | 10 of 14 | 4 of 8 |
| No thinking, then confirming each claim | 8 of 14 | 7 of 8 |
| No thinking, then confirming each claim with thinking | 8 of 14 | 8 of 8 |
| **Thinking (used)** | 11 to 12 of 14 | 5 to 7 of 8 |
| Thinking, then confirming each claim | 11 of 14 | 6 of 8 |

One request takes 5 to 15 seconds on this computer when nothing else uses the graphics card, and an
analysis sends at most 40.
