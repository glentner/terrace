---
status: unshaped
kind: fix
appetite: small
lane: public
---

# Through the mount, an object-store file is root's and no file occupies a block

> **Candidate, not a contract.** `code terrace feature` promotes this into a `spec/{slug}/GOAL.md`, and
> that promotion is where appetite, non-goals and the R-IDs get negotiated. `status: unshaped` means
> none of that has happened yet.

## Problem

Three things `stat` reports through the mount are not true of the file.

**Owner.** `_adopt` records `uid=stat.uid or 0, gid=stat.gid or 0`
(`src/terrace/engine/overlay.py:286`; the root entry likewise at `:163`). `S3Tier.stat` carries no
owner, so every entry adopted from an S3 source is recorded as root's. `posix-surface-gaps` gave a
created entry its creator; an adopted one kept this line. The mount passes no `default_permissions`
(`src/terrace/fuse/mount.py:310`), so the kernel does not enforce the owner and the user can still
read. What breaks is what tools read: `ls -l`, a copy that preserves ownership, and any tool that
refuses a tree it does not own.
- 2026-12-19: on the `refused-start-leaves-mounted` tree, `mount.py:310` above is
  `src/terrace/fuse/mount.py:330`.

**Directory times.** `S3Tier.stat` reports every directory with `mtime=0.0`
(`src/terrace/tier/s3.py:122`, `:130`), and the catalog records it, so each directory of an S3 source
dates from 1970.

**Blocks.** `OverlayOperations.getattr` returns no `st_blocks` (`src/terrace/fuse/adapter.py:85-92`)
and libfuse fills in zero. `du` and `ls -s` report zero for every file and every tree on the mount,
for every source type.

Measured through the engine API with `S3Tier` over obstore's in-memory store, as uid 501, Python
3.15.2 on macOS, `main` at `184115f`:

```
/                        kind=dir  mode=0o755 uid=0 gid=0 mtime=0.0
/data                    kind=dir  mode=0o644 uid=0 gid=0 mtime=0.0
/data/train              kind=dir  mode=0o644 uid=0 gid=0 mtime=0.0
/data/train/img0.bin     kind=file mode=0o644 uid=0 gid=0 mtime=1797454964.06
```

The blocks figure is read from the adapter, not measured on a mount.

The `0o644` on the two directories is another seed's: `issues/source-directory-mode.md`, filed by the
`archive-spec-plumbing` cycle, which landed on 2026-12-17. That seed reads the S3 case from the code.
It is measured here: on the same stack, opening `/data/train/img0.bin` as uid 501 raises
`PermissionError: [Errno 13]` on the stage directory `scratch/data/train`.

## Why it was deferred

Found by a whole-tree assessment on 2026-12-16, outside any cycle. `_adopt` is high-blast-radius.
Pre-existing on `main`. No data is at risk; the cost is a mount that looks wrong to the tools a
researcher points at it first.

## Outcome / vision

A file reached through the mount looks like the user's own file of that size, whatever kind of
source holds it.

## Sketch of the acceptance criteria

Draft R-IDs, to be firmed up at promotion.

- **R1** — WHEN the source reports no owner for an entry, the catalog SHALL record the uid and gid of
  the process that runs the engine.
- **R2** — WHEN the source reports no modification time for a directory, the catalog SHALL NOT record
  the epoch.
- **R3** — `getattr` SHALL report `st_blocks` as the file's size in 512-byte units, rounded up, and a
  `st_blksize`.
- **R4** — WHEN a real mount on Linux serves an S3 source, `du -s` of a tree SHALL report at least
  the sum of its files' sizes, and `stat` SHALL show the mounting user as owner.
  **Integration-only.**

## Open questions

- What a directory with no recorded time shows: the time of the mount, of its newest child, or of its
  adoption.
- A TAR member records the uid of whoever packed it. Is that served as recorded, or as the mounting
  user?
- A state database written before the fix holds `uid 0` for what it adopted. There is no migration
  machinery; does the fix reach those rows, and how?

## Related materials

- `issues/source-directory-mode.md`: the mode on the same line.
  - 2026-12-16: that seed now records this measurement of the S3 case, and no longer reads it from the
    code alone.
- `issues/ci-integration-lane.md`: a POSIX conformance suite on a real mount finds this class by
  measurement.
- `spec/posix-surface-gaps/`: the owner of a created entry.
- Found by: an out-of-cycle assessment of the whole tree at `184115f` (2026-12-16).
