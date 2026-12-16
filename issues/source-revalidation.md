---
status: unshaped
kind: feature
appetite: big
lane: public
---

# A source that changed between mounts is found at the next mount

> **Candidate, not a contract.** `code terrace feature` promotes this into a `spec/{slug}/GOAL.md`, and
> that promotion is where appetite, non-goals and the R-IDs get negotiated. `status: unshaped` means
> none of that has happened yet.

## Problem

What the catalog learns of the source it keeps, across mounts, and never checks again.

- **Listings.** `readdir` reads a directory from the source only while its entry is not `listed`
  (`src/terrace/engine/overlay.py:357-358`), and `_populate` sets the flag (`overlay.py:316`) in the
  state database (`src/terrace/state/schema.sql:76`). A file added to that directory at the source
  afterwards is not in any listing, on this mount or the next.
- **Content.** `_serve` hands out the fastest recorded copy (`overlay.py:746`). A clean stage copy on
  shared scratch outlives the job that made it, and the next mount serves it with no look at the
  source. A file replaced at the source is read as it was.
- **Removals.** An entry removed at the source stays in the catalog. With a stage copy it is still
  served; without one, the open fails at the promotion.
- **Write-back.** A commit puts the stage copy over whatever the source holds. An outside change to
  the same file is overwritten with no record.

`PLAN.md` § *Explicit non-goals* says why: a named tier, the source included, is a managed location
that only its overlay changes, and outside modification is a violation for the audit to repair. That
fits a stage tier. It does not fit the sources the project is aimed at. Project space is shared with
collaborators who do not mount the overlay, and a bucket is filled by a pipeline between one job and
the next.

Read from the code at `184115f`; not measured. The first criterion below pins it.

**Ruled.** The maintainer ruled on 2026-12-16 (`PLAN.md` § *Settled rulings*, Ruling L): what the
catalog records of a POSIX or object-store source is trusted for one mount. On each mount the first
open of a file checks the source's size and modification time against the record before a clean stage
copy is served, and the first listing of a directory reads it from the source again. A bundle source
is checked by the bundle.

## Why it was deferred

Found by a whole-tree assessment on 2026-12-16, outside any cycle, and put to the maintainer as a
design question before it was a seed. `open`, `_serve`, `_adopt` and `readdir` are
high-blast-radius, and the namespace rebuild (`issues/namespace-sync-redesign.md`) changes how the
catalog meets the source.

## Outcome / vision

A researcher mounts in Monday's job what a collaborator changed on Friday, with no command to
remember. Within one mount the overlay still answers from its own record, and pays the source one
call per file and one per directory.

## Sketch of the acceptance criteria

Draft R-IDs, to be firmed up at promotion.

- **R1** — The suite SHALL first record what the tree does: a file added to a listed directory, a
  file replaced under a clean stage copy, and a file removed, each between two mounts.
- **R2** — WHEN a directory is first listed in a mount, the engine SHALL read it from the source,
  record the entries that appeared, and drop the entries that are gone and hold no dirty copy.
- **R3** — WHEN a file that holds a clean stage copy is first opened in a mount, the engine SHALL
  stat the source. IF its size or modification time differs from the record, THEN every stage copy
  SHALL be dropped, the record updated, and the file promoted again.
- **R4** — WHILE a file holds a dirty copy and its source has changed, the engine SHALL NOT commit
  the dirty copy over the source and SHALL NOT drop it. The file is reported, by name, as in
  conflict.
- **R5** — After the first check of a file or a directory in a mount, a later open or listing of it
  in that mount SHALL make no call to the source for this purpose.
- **R6** — A bundle source SHALL be checked once per bundle, by its source object's signature, and
  never per member.
- **R7** — `PLAN.md` § *Explicit non-goals* and `AGENTS.md` SHALL state the contract as built: which
  outside changes are found, when, and which are still a violation.

## Open questions

- What a conflict (R4) does next: hold the dirty copy for the user, keep both under two names, or let
  a spec key choose a winner. The audit's quarantine (`issues/audit-command.md`) is the nearest
  mechanism.
- `getattr` answers from the catalog. Until a file's first open its size and times are the last
  mount's, so `ls -l` is stale where `cat` is not. Whether the check moves to the first lookup.
- What "changed" reads on an object store: size and last-modified, or the ETag, which `TierStat` does
  not carry.
- A change made during a mount is seen at the next one. Whether a long-lived mount needs an age
  after which trust lapses again, or a `terrace refresh`.
- A read-only mount over a shared staged tier (`issues/shared-staged-tier.md`) reads bundles by
  signature already; its open choice, what learning a signature costs a mount, is this question for
  a bundle.
- Order against the namespace rebuild: before it, this is written against `_populate` and `listed`,
  which the rebuild may replace.

## Related materials

- `PLAN.md` § *Settled rulings*, Ruling L; § *Explicit non-goals*; § (g) for the bundle signature.
- `issues/namespace-sync-redesign.md`, `issues/audit-command.md`, `issues/shared-staged-tier.md`.
- Found by: an out-of-cycle assessment of the whole tree at `184115f` (2026-12-16).
