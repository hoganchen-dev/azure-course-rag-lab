## What changed

<!-- A short summary of the change. Link the issue or milestone (M0–M5). -->

## Why

<!-- The problem this solves, or the decision behind it. Link an ADR if one was added. -->

## How it was tested

<!-- Commands run and their results: make lint, make test, manual checks. -->

## Eval results

<!-- If retrieval, prompts or answers changed: before/after from `make eval`. Otherwise "n/a". -->

## Checklist

- [ ] No secrets, `.env` content, keys or tokens (gitleaks passed)
- [ ] Synthetic data only. No real people or records
- [ ] New behaviour has tests; bug fixes have a regression test
- [ ] `make lint` and `make test` pass
- [ ] `docs/progress.md` updated; ADR added for significant decisions
