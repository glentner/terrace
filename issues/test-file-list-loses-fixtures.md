---
status: unshaped
kind: test
appetite: small
lane: public
---

# An explicit pytest file list can lose the engine fixtures

> **Candidate, not a contract.** `code terrace feature` promotes this into a `spec/{slug}/GOAL.md`, and
> that promotion is where appetite, non-goals and the R-IDs are negotiated with a human.

## Problem

Some explicit file lists that move between `tests/engine/`, other test directories and back lose
`tests/engine/conftest.py`'s fixtures for the engine file named last. Measured at `02efbca` on macOS,
pytest 9.1.1:

```
uv run pytest -q -m unit tests/engine/test_refused_start.py tests/fuse/test_mount.py \
    tests/state/test_registry.py tests/test_cli.py tests/engine/test_archive_source.py \
    tests/state/test_survival.py tests/state/test_lifecycle.py tests/engine/test_namespace.py
→ 124 passed, 17 errors; every error in tests/engine/test_namespace.py, "fixture 'engine' not found"
```

The same files with `tests/engine/test_namespace.py` named first pass (141 passed). A shorter list,
`tests/engine/test_refused_start.py tests/state/test_survival.py tests/engine/test_namespace.py`, passes
too (32 passed), so the trigger is not isolated. A run on `main` at `42bf58e`, with
`tests/engine/test_drain.py` first and the same files after it, gave 108 passed and 17 errors.

The errors make the run exit non-zero, so a narrowed gate goes red rather than hollow-green. The cost
is a narrowed `verify:` or a mutant run that reads errors as kills: a review's first mutant run over
such a list graded every mutant on 17 errors and had to be re-run.

## Why it was deferred

Found by a review of an unrelated cycle; test collection is outside its contract. Pre-existing on
`main`.

## Outcome / vision

Any explicit list of test files collects every file with the fixtures its directory provides, in any
order.

## Sketch of the acceptance criteria

- **R1** — WHEN pytest is given any order of files from `tests/`, every test SHALL collect with its
  directory's `conftest.py` fixtures, and the run SHALL report no fixture-not-found error.

## Notes

- Related: `tests/engine/conftest.py`, `tests/conftest.py`; `AGENTS.md` § *Verification*.
- Found by: `refused-start-leaves-mounted` review cycle 1 (2026-12-18).
