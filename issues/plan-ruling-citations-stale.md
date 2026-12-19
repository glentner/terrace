---
status: unshaped
kind: docs
appetite: small
lane: public
---

# Four `engine/overlay.py` citations in `PLAN.md`'s rulings table point at the wrong lines

> **Candidate, not a contract.** `code terrace feature` promotes this into a `spec/{slug}/GOAL.md`, and
> that promotion is where appetite, non-goals and the R-IDs are negotiated with a human.

## Problem

`PLAN.md`'s table of rulings against the tree cites `engine/overlay.py` by line, and four of those
citations were already wrong on `main` at `42bf58e`:

- Rulings B and C cite `evict_copy` at `engine/overlay.py:1521`; on `42bf58e` it is defined at `:1629`.
- Ruling K cites `eligible_tier(0)` at `:401` and `evict_copy`'s open-handle refusal at `:1557`; on
  `42bf58e` `eligible_tier` is defined at `:275`, and neither line holds the cited code.
- Ruling L cites the `listed` check at `:357`; on `42bf58e` that line is part of a catalog `add` call.

Measured with `git show 42bf58e:src/terrace/engine/overlay.py` and `sed -n` on the cited lines. A
reader who follows the table lands on unrelated code.

## Why it was deferred

Found by a review of an unrelated cycle, which re-anchored only the citations its own branch moved.
Pre-existing on `main`.

## Outcome / vision

Every `file:line` citation in `PLAN.md`'s rulings table names the code it describes at the tree it
lands on, or cites by symbol where a line number would drift.

## Sketch of the acceptance criteria

- **R1** — WHEN `PLAN.md` cites a `file:line`, the cited line SHALL hold the code the sentence names
  at the landing tree.

## Notes

- Related: the rulings table in `PLAN.md`; `AGENTS.md` § *Where deferred work goes*.
- Found by: `refused-start-leaves-mounted` review cycle 2 (2026-12-19).
