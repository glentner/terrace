---
status: unshaped
kind: fix
appetite: small
lane: public
---

# The quiescence clock starts at a handle's first write, not its last

> **Candidate, not a contract.** `code terrace feature` promotes this into a `spec/{slug}/GOAL.md`, and
> that promotion is where appetite, non-goals and the R-IDs get negotiated. `status: unshaped` means
> none of that has happened yet.

## Problem

A boundary's `delay` is documented as quiescence: "seconds of write quiescence before commit"
(`src/terrace/tier/spec.py:89`), "quiescence fires when now - last_write >= delay"
(`src/terrace/state/schema.sql:103`). `WritebackScheduler.deadline` computes `last_write + delay`
(`src/terrace/engine/writeback.py:79`).

`last_write` is written in two places only: `Journal.mark_dirty` (`src/terrace/state/journal.py:154`)
and `Journal.rearm` (`:253`). A write through a handle whose flag is already set runs no SQL
(`src/terrace/engine/overlay.py:838-842`), by design. So `last_write` holds the time of the first write
after the handle was last marked, and every later write through that handle leaves it where it was.

A file written steadily through one handle is therefore due `delay` seconds after its first write,
while it is still being written. The hop copies the whole file, meets a write in flight, re-arms the
row and resets the handle's flag (`overlay.py:1098-1108`); the next write marks again, and the cycle
repeats. The result is one whole-file copy across the boundary every `delay` seconds for as long as
the writing lasts, each of a file that is still changing. A simulation that writes one large output
for half an hour at the default 60 s copies it about thirty times.

Reproduction on the engine with no mount (`tests/engine/conftest.py` helpers), a two-tier POSIX stack
with `delay = 60 s`, one write a second through one handle from t=1000 to t=1059, Python 3.15.2 on
macOS, `main` at `184115f`:

```
last write at t=1059; row.last_write=1000.0
deadline=1060.0 now=1060.5 due=1
poll committed 1 row(s) 1.5 s after the last write (delay=60 s)
```

`AGENTS.md` § 6 (*Know which windows are unbounded*, line 563) says that with `max_interval` unset,
writes closer together than `delay` defer the commit forever. That holds for a writer that opens,
writes and closes each time, since each open marks and `mark_dirty` refreshes `last_write`. It does
not hold for a writer that keeps its handle, which is what the measurement above shows. Which of the
two an application gets depends on how it holds its file, and neither is what the spec's comment
says.

## Why it was deferred

Found by a whole-tree assessment on 2026-12-16, outside any cycle. `write`, `_change`,
`_mark_handle_dirty` and `deadline` are high-blast-radius, and the write that runs no SQL is a
deliberate property of the hot path. Pre-existing on `main`.

## Outcome / vision

`delay` means what the spec says. A file commits once `delay` has passed with no write to it, or at
`max_interval`, and a file being written is not copied in the middle for want of a clock.

## Sketch of the acceptance criteria

Draft R-IDs, to be firmed up at promotion.

- **R1** — WHILE writes through one handle arrive closer together than `delay` and the boundary sets
  no `max_interval`, the scheduler SHALL NOT find the file's data row due.
- **R2** — WHEN `delay` has passed since the last write through any handle on the copy, the row SHALL
  be due.
- **R3** — A write through a handle whose flag is set SHALL still run no SQL.
- **R4** — WHEN the process is killed, the `last_write` a later mount reads SHALL be no later than the
  true last write: a row may fire early after a kill, never late.
- **R5** — WHERE `max_interval` is set, the row SHALL be due at its anchor plus `max_interval`
  whatever the writes, and `AGENTS.md` § 6 SHALL state the windows the code has.

## Open questions

- Where the last write lives. A field on the handle, read under the handle mutex by `due`, keeps the
  write free of SQL; `release` and `fsync` already write the residency row and can persist it there.
- With R1 in force, a held handle under steady writes and no `max_interval` is never due. Today's
  early copy is the only bound such a writer has. So this lands with, or after, a default
  `max_interval` (`issues/pump-liveness-and-loss-windows.md`; Ruling A in `PLAN.md`).
- Over a bundle source a commit marks its bundle dirty. Does the bundle's own delay read the same
  clock?

## Related materials

- `issues/pump-liveness-and-loss-windows.md`: `max_interval` defaults to none.
- `issues/copy-lifecycle-state-machine.md`: the handle's flag is one of the five fields.
- `src/terrace/engine/writeback.py`: `deadline`, `due`.
- Found by: an out-of-cycle assessment of the whole tree at `184115f` (2026-12-16).
