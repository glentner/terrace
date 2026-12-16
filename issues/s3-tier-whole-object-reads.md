---
status: unshaped
kind: fix
appetite: small
lane: public
---

# The S3 tier holds a whole object in memory to read it

> **Candidate, not a contract.** `code terrace feature` promotes this into a `spec/{slug}/GOAL.md`, and
> that promotion is where appetite, non-goals and the R-IDs get negotiated. `status: unshaped` means
> none of that has happened yet.

## Problem

`S3Tier.open_read` returns `io.BytesIO(bytes(obstore.get(self.store, key).bytes()))`
(`src/terrace/tier/s3.py:179`), and `read` with no size does the same (`:169`). `TransferPool.copy`
reads its source through `open_read` (`src/terrace/engine/transfer.py:109`). So every promotion off an
S3 source, and every commit out of an S3 stage, holds the object whole in the daemon's memory before
the first byte reaches the destination. The docstring says so ("buffered whole; streaming is future
work"), and no seed owned it.

Measured with `S3Tier` over obstore's in-memory store, Python 3.15.2 on macOS, `main` at `184115f`:

```
object=64 MiB; after open_read, before one byte is read: python heap current=64 MiB peak=64 MiB
```

That is the Python copy alone; the buffer obstore fills is beside it while the copy is made.

A file larger than the node's free memory cannot be opened from an object-store source. The failure
is the daemon's death, which takes the mount with it: `shutdown_state` stays `mounted`, nothing
drains, and every other file on the mount goes with the one that was too large. With several opens
in flight on FUSE threads the limit is their sum.

`issues/sharded-archive-sources.md` names the same limit for an archive's inner location and makes a
streaming read a prerequisite there. The S3 inner location and the S3 tier read through the same
library, so the mechanism is built once.

Not measured: the write direction. `S3Tier.put` hands obstore the open stream (`s3.py:181-192`), which
is expected to upload in parts; nothing in the suite bounds its memory.

## Why it was deferred

Found by a whole-tree assessment on 2026-12-16, outside any cycle. `tier/s3.py` is high-blast-radius.
Pre-existing on `main`. The suite's S3 objects are a few bytes, so no test meets it.

## Outcome / vision

Reading an object costs memory bounded by a chunk, whatever the object's size.

## Sketch of the acceptance criteria

Draft R-IDs, to be firmed up at promotion.

- **R1** — WHEN a file is promoted off an S3 tier, the memory the read holds SHALL be bounded by a
  constant that does not grow with the object's size.
- **R2** — The suite SHALL measure that bound: the peak for an object eight times a stated chunk size
  stays under twice the chunk.
- **R3** — IF a read fails part-way, THEN no file SHALL exist at the destination's final path and the
  copy's intent SHALL be resolved.
- **R4** — The same measurement SHALL be made for `S3Tier.put` from a POSIX stream, and its result
  recorded, fixed or not.

## Open questions

- A stream of chunks, or ranged reads. Ranged reads also serve a member read by offset, which the
  sharded sources need.
- Whether this is one cycle with the inner location's streaming read or its first phase.

## Related materials

- `issues/sharded-archive-sources.md`: the same limit in `InnerLocation`; placed before it.
- `issues/sftp-inner-location.md`: reuses that streaming read.
- `src/terrace/tier/s3.py`: `open_read`, `read`, `put`.
- Found by: an out-of-cycle assessment of the whole tree at `184115f` (2026-12-16).
