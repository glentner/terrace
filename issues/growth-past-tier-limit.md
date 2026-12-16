---
status: unshaped
kind: feature
appetite: big
lane: public
---

# A file that outgrows its tier while it is written

> **Candidate, not a contract.** `code terrace feature` promotes this into a `spec/{slug}/GOAL.md`, and
> that promotion is where appetite, non-goals and the R-IDs get negotiated. `status: unshaped` means
> none of that has happened yet.

## Problem

A tier's limits are checked when a copy is admitted and never again. `create` places a new file by
`eligible_tier(0)` (`src/terrace/engine/overlay.py:401`): size zero fits every tier, so the file
lands on the fastest one. `_serve` asks `eligible_tier(entry.size)` at each open (`overlay.py:750`),
with the size the file has then. Between an open and its release, `write` and `truncate` admit
through `_change` (`overlay.py:838`), which marks the copy dirty and checks no limit. The tier's usage
counter follows the file up.

Reclaim cannot help. `evict_copy` refuses a copy with an open handle (`overlay.py:1557-1558`), so the
one copy that is growing is the one copy a pass may not move
(`issues/eviction-pinned-copies.md` has what a pass does instead).

So a file created through the mount and written for an hour sits on the fastest tier whatever its
size. On a RAM tier the only stop is the device: the write fails with the device's `ENOSPC`, every
other writer on the tier fails with it, and on a compute node the memory that backs the tier is the
job's own. A simulation's output file is the ordinary case.

Measured on the engine with no mount (`tests/engine/conftest.py` helpers), a stage tier with
`quota.size = 1000` and `bypass_size = 500` above a POSIX source, Python 3.15.2 on macOS, `main` at
`184115f`:

```
created on the stage; written to 100000 bytes through one handle
residency: the stage, size 100000; tier usage 100000 (quota 1000, bypass_size 500)
```

**Ruled.** The maintainer ruled on 2026-12-16 (`PLAN.md` § *Settled rulings*, Ruling K): a tier's
limits bind a file while it is written. A file that outgrows its tier while it is open moves one tier
up with its open handles. Until that is built, the write that would take it past the limit fails
with `ENOSPC`.

## Why it was deferred

Found by a whole-tree assessment on 2026-12-16, outside any cycle, and put to the maintainer as a
design question before it was a seed. `write`, `_change`, `create` and `eligible_tier` are
high-blast-radius. `PLAN.md` said only that a file past `bypass_size` is never staged into a tier,
which speaks of a file whose size is known.

## Outcome / vision

A limit in a spec is a limit. A program that writes a file larger than its fastest tier keeps
writing, and the file is found a tier up; no tier holds more than its spec allows for longer than one
move takes.

## Sketch of the acceptance criteria

Draft R-IDs, to be firmed up at promotion. R1 and R2 are the floor the ruling names; R3 to R6 are the
design.

- **R1** — WHEN a write or a truncate would take a file past its tier's `bypass_size`, and the file
  cannot be moved (R3), the call SHALL fail with `ENOSPC` before a byte lands, and the file SHALL
  keep the content it had.
- **R2** — WHEN a write would take a tier past its size limit and a reclaim pass frees nothing, the
  call SHALL fail with `ENOSPC` in the same way.
- **R3** — WHEN a file open for writing crosses its tier's limit, the engine SHALL move the copy one
  tier up, and every open handle on it SHALL go on reading and writing the same bytes, with no error
  returned to the caller.
- **R4** — The move SHALL be journaled as one intent. WHEN the process is killed at any point in it,
  recovery SHALL find one copy that holds every acknowledged write, marked dirty.
- **R5** — WHILE the move runs, metadata-before-ack SHALL hold for every write it meets: no write is
  acknowledged against a copy the catalog does not record as dirty.
- **R6** — WHEN no tier above can take the file either, the file SHALL be written at the first tier
  that can, the source included, and the caller SHALL see `ENOSPC` only when the source refuses.

## Open questions

- Which limit triggers the move: `bypass_size` alone, or the tier's size limit too, once reclaim has
  freed what it can. And whether a write waits for a reclaim pass or fails at once.
- **The floor alone changes what works.** With R1 and no R3, a file larger than the fastest tier's
  `bypass_size` cannot be written through the mount at all, where today it can be until the device
  fills. Whether the floor ships before the move, and whether a spec key turns it off, is the first
  thing shaping decides.
- The handle holds a descriptor on the stage file. A move swaps it under the handle mutex, which is
  the mechanism `issues/stage-handle-outlives-its-file.md` needs for a file a faster tier committed
  over.
- The move is a hop: it shares `_commit_hop` and the one-tier-up rule with
  `issues/eviction-one-hop.md`. It differs in keeping the copy dirty and its handles open.
- What a move costs the writer. The file is copied whole while the handle mutex is held, so a write
  stalls for the length of the copy. A range copy is not in the protocol's first version.
- Placement at `create`. A file whose final size is unknown could start a tier up when the fastest
  tier is small; a hint in the spec, or none.

## Related materials

- `PLAN.md` § *Settled rulings*, Ruling K; § *What the tree does not yet do*.
- `issues/eviction-one-hop.md`, `issues/eviction-pinned-copies.md`: pressure, and the copies it
  cannot move.
- `issues/stage-handle-outlives-its-file.md`: a handle whose file is replaced.
- Found by: an out-of-cycle assessment of the whole tree at `184115f` (2026-12-16).
