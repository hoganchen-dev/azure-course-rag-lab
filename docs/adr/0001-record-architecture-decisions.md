# 1. Record architecture decisions

- **Status:** Accepted
- **Date:** 2026-12-11

## Context

This project is built in small, reviewed steps over several milestones (see `CLAUDE.md`).
Decisions about the stack, the data model and the security boundaries need to stay
explainable later, both to reviewers and to whoever works on the code next.

## Decision

Record each significant decision as a short Architecture Decision Record in `docs/adr/`,
named `NNNN-short-title.md` and numbered in order. Each ADR has a status, a date, and three
sections: **Context**, **Decision** and **Consequences**.

An ADR is never rewritten after it is accepted. When a decision changes, a new ADR supersedes
the old one, and the old one's status is changed to `Superseded by NNNN`.

## Consequences

- Each decision and its reason are kept in one place, next to the code.
- Writing an ADR costs a few minutes per decision.
- PRs that make a significant decision should include the ADR.
