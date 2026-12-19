---
status: unshaped
kind: fix
appetite: small
lane: public
---

# An engine start refused under `Mount.start` leaves its database connection open

> **Candidate, not a contract.** `code terrace feature` promotes this into a `spec/{slug}/GOAL.md`, and
> that promotion is where appetite, non-goals and the R-IDs are negotiated with a human.

## Problem

When `OverlayEngine.start` raises inside `Mount.start` (a missing source root, a marker refusal), the
flag is put back and the lock released, but the engine keeps the state database connection it
opened: measured in-process with a missing source root, the refused engine still holds one entry in
`Database._connections`, and no worker thread is left alive. `Mount.start` closes the engine only
when the failure comes after `OverlayEngine.start` returned (`OverlayEngine.abandon`). The tests that
drive a refused start close the connection by hand (`tests/fuse/test_mount.py`,
`test_interrupt_during_engine_start_releases_the_lock`).

A foreground `terrace mount` exits after the refusal, so the connection closes with the process. The
cost falls on a long-lived process that retries a mount, such as the control channel of
`issues/control-channel-and-status.md`: one open connection per refused attempt.

## Why it was deferred

Found by a review of an unrelated cycle; no requirement of that cycle covers resources after a
refusal. Pre-existing on `main`.

## Outcome / vision

A refused start leaves nothing of the engine open in the process: no connection, no pool, no thread.

## Sketch of the acceptance criteria

- **R1** — WHEN `OverlayEngine.start` raises, the engine SHALL hold no open database connection and no
  transfer worker once the exception leaves `Mount.start`.

## Notes

- Related: `OverlayEngine.start`, `OverlayEngine.abandon`, `Mount.start`; `AGENTS.md` § 8.
- Found by: `refused-start-leaves-mounted` review cycle 2 (2026-12-19).
