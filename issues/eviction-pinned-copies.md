---
status: unshaped
kind: fix
appetite: small
lane: public
---

# Reclaim stops behind copies it cannot drop, and commits them again on every pass

> **Candidate, not a contract.** `code terrace feature` promotes this into a `spec/{slug}/GOAL.md`, and
> that promotion is where appetite, non-goals and the R-IDs get negotiated. `status: unshaped` means
> none of that has happened yet.

## Problem

The eviction manager picks its candidates without asking whether an open handle pins them, and
`evict_copy` then refuses each pinned one (`src/terrace/engine/overlay.py:1557-1559`). Two defects
follow.

**Reclaim stops at a pinned head.** `_drop_clean` reads the 128 least recently used clean copies
(`SCAN_BATCH`, `src/terrace/engine/evict.py:30`, `:126`) and gives up when a whole batch drops nothing
(`:132`), on the reading that what remains is pinned. A read through an open handle does not advance
the copy's LRU clock, which `open` set (`overlay.py:725`), so a file that is held open and read is
exactly what sinks to the head of that order. Once 128 held copies lead it, a pass drops nothing,
however many droppable copies lie behind them. `_drop_dirty` has the same shape (`evict.py:144`,
`:155`). The tier stays at its limit, `eligible_tier` passes it over for every new promotion, and the
mount serves from slower tiers until the handles close. A loader that keeps a few hundred shard files
open is enough.

**A pinned dirty copy is committed on every pass.** `_drop_dirty` commits each least recently used
dirty copy to the source and then tries to drop it (`evict.py:151-152`). A copy with an open handle
is committed whole and stays. The next write dirties it, and the next pass commits it whole again.
Passes run every eviction tick (5 s in the mount, `src/terrace/fuse/mount.py:154`) for as long as the
tier is above its high mark, and the boundary's write-back `delay` plays no part. An output file
being written on a tier at its limit is copied to the source every few seconds.

Reproductions on the engine with no mount (`tests/engine/conftest.py` helpers), two-tier POSIX
stacks, Python 3.15.2 on macOS, `main` at `184115f`. First: 200 copies of 1000 bytes fill a stage
whose size limit is 200000; the oldest 130 are held open, the other 70 are not.

```
usage=200000 quota=200000 high=190000 above_high=True
poll evicted 0
usage after=200000 above_low=True
```

Second: a stage whose size limit is 1000 and whose `delay` is 3600 s holds one 5000-byte file open
for writing; five passes, with a 10-byte append between each.

```
5 eviction passes, delay=3600 s: source puts=5, evicted=0, usage=5000 (quota 1000)
```

`issues/eviction-one-hop.md` changes where a pressured copy goes, one tier up in place of the source.
It does not change which copies a pass picks, so both defects outlive it: a pinned dirty copy would
be copied one tier up on every pass.

## Why it was deferred

Found by a whole-tree assessment on 2026-12-16, outside any cycle. `_drop_dirty` and `evict_copy` are
high-blast-radius. Pre-existing on `main`. Neither loses data: the first degrades placement, the
second multiplies I/O at the source.

## Outcome / vision

A reclaim pass drops every copy it may drop, and moves no byte for a copy it cannot.

## Sketch of the acceptance criteria

Draft R-IDs, to be firmed up at promotion.

- **R1** — WHILE a tier is above its low mark and holds a clean copy with no open handle, a reclaim
  pass SHALL drop one, however many pinned copies precede it in LRU order.
- **R2** — A reclaim pass SHALL NOT commit a dirty copy that an open handle pins on the tier it is
  reclaiming.
- **R3** — WHEN every remaining copy on a pressured tier is pinned, the pass SHALL end having issued
  no put, and SHALL report the tier as pinned once, not on every tick.
- **R4** — A pass over a tier of N copies of which P are pinned SHALL read the catalog a number of
  times bounded by N / `SCAN_BATCH` plus a constant.

## Open questions

- The open-handle table is in memory and the LRU scan is SQL. Does the pass hand the scan the pinned
  ids, or page through the order by its key?
- Whether a tier pinned above its limit is something `status` should show
  (`issues/control-channel-and-status.md`).

## Related materials

- `issues/eviction-one-hop.md`: the pressure rule; placed beside it.
- `issues/pump-liveness-and-loss-windows.md`: the watermarks have no configuration key.
- `src/terrace/engine/evict.py`: `_drop_clean`, `_drop_dirty`.
- Found by: an out-of-cycle assessment of the whole tree at `184115f` (2026-12-16).
