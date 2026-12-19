---
status: unshaped
kind: fix
appetite: small
lane: public
---

# A source directory with no mode, or without owner search, blocks every promotion below it

> **Candidate, not a contract.** `code terrace feature` promotes this into a `spec/{slug}/GOAL.md`, and
> that promotion is where appetite, non-goals and the R-IDs are negotiated with a human.

## Problem

`_adopt` (`src/terrace/engine/overlay.py:356`) catalogs a source entry whose mode is `None` as `0o644`,
whatever its kind. A promotion then creates the file's ancestors on the stage with the cataloged mode
(`materialize_dirs`, `src/terrace/engine/transfer.py:40`, through `PosixTier.mkdir`, which sets the exact
bits, `src/terrace/tier/posix.py:192`). A stage directory of `0o644` cannot be searched, so the promotion
of any file below it fails `EACCES` for a user who is not root.
- 2026-12-19: on the `refused-start-leaves-mounted` tree, `overlay.py:356` above is
  `src/terrace/engine/overlay.py:400`.

- **An S3 source.** `S3Tier` reports every directory with no mode (`src/terrace/tier/s3.py:122`, `:130`,
  `:149`), so each is cataloged `0o644`, and opening a file one level down or deeper fails as above.
  Measured over the S3 tier on an in-memory store, as a user who is not root (Notes, 2026-12-16); the
  same mechanism was first measured over a ZIP whose directories carry no mode
  (`spec/archive-spec-plumbing/research/06-read-path.md` § 2). No test in the suite promotes a nested
  file adopted from an S3 source.
- **A directory whose own mode lacks owner `w` or `x`** (`0o555`, say), at a POSIX or S3 source. The
  stage copy gets the exact bits, and nothing can be created inside it, so every promotion below it
  fails the same way (brief 06 § 3). Over an archive source this case is fixed (below).

A host that runs the tests as root hides both.

## Why it was deferred

Pre-existing on `main` for any source. `archive-spec-plumbing` met it over a ZIP and fixed it in the
archive adapter, which now reports `0o755` for a directory with no mode, so its read path stays open
without touching `_adopt`. Its review then ruled the owner-bits case in for archive sources (that
cycle's `GOAL.md`, Clarification of review 1): over an archive source a promotion gives each stage
directory it makes owner read, write and search beside the archive's bits, and the catalog keeps the
archive's mode. `engine/overlay.py` is on the high-blast-radius list, and the S3 source and the
owner-bits case at a POSIX or S3 source are outside that cycle's GOAL.

## Outcome / vision

A file below any source directory can be promoted and read, whatever mode the source reports for
the directories above it, and the overlay still presents each directory's own mode.

## Sketch of the acceptance criteria

- **R1** — WHEN a source reports a directory with no mode, the engine SHALL catalog it with a mode
  that lets its owner search it (`0o755`, as the engine's root has).
- **R2** — WHEN a file is promoted below a source directory whose mode lacks owner `w` or `x`, the
  promotion SHALL succeed, and the directory SHALL keep its own mode in what the overlay presents.
- **R3** — A unit test SHALL promote a nested file below a mode-less S3 directory, against moto, as a
  user who is not root.

## Notes

- Shaping decides whether the stage's ancestors take the source's bits with owner `wx` added, or are
  created searchable and given their bits after the promotion, and what an eviction that empties such a
  directory leaves behind.
- Related: `issues/archive-tier-test-coverage.md`; `spec/archive-spec-plumbing/` (the archive cases: the
  mode-less directory in the adapter, the owner bits at promotion).
- Found by: `archive-spec-plumbing`'s research brief 06, at its plan step (2026-11-28).
- 2026-12-16, measured by an assessment of the whole tree at `184115f`: with the S3 tier over an
  in-memory store, as a user who is not root, directories are adopted with mode `0o644`, and opening a
  nested file raises `PermissionError` (`EACCES`) on its stage directory
  (`issues/stat-owner-and-blocks.md`).
