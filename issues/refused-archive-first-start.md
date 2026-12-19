---
status: unshaped
kind: fix
appetite: small
lane: public
---

# A first start refused after its archive enlists keeps the archive it refused

> **Candidate, not a contract.** `code terrace feature` promotes this into a `spec/{slug}/GOAL.md`, and
> that promotion is where appetite, non-goals and the R-IDs are negotiated with a human.

## Problem

A first-ever start over a ZIP source whose archive is truncated (a download cut short) is refused, and
once the whole archive is in place the overlay is refused for good, as a changed archive.

`OverlayEngine._attach_stack` enlists an archive source before it reads the archive
(`src/terrace/engine/overlay.py:183-185`). On the first registration `TierRegistry.enlist` records the
archive's location and signature in `tier.meta` and reads it `OK` (`src/terrace/state/registry.py:179-182`).
The archive is first opened by the root entry's stat (`overlay.py:203`), which raises
`zipfile.BadZipFile` for the truncated file. The start is refused with that message and
`shutdown_state` is put back, but the registration stays, with the truncated file's signature. Replace
the archive with the whole one and every later start raises `SpecDrift` from `enlist`'s comparison
(`registry.py:183-185`), the stand-in for a marker's swap detection. No command re-records an archive,
so the overlay cannot be mounted again with that state directory.

Measured at `02efbca` on macOS, on the engine with no mount: a ZIP built by
`tests/engine/test_archive_source.py`'s `build_archive`, its last 200 bytes cut, under `archive_spec`:

```
attempt 1 (truncated): BadZipFile: File is not a zip file   [shutdown_state=clean]
attempt 2 (truncated): BadZipFile: File is not a zip file   [shutdown_state=clean]
attempt 3 (whole archive): SpecDrift: Tier 'archive': the archive <tmp>/data/space.zip changed since this state directory recorded it (recorded {...})   [shutdown_state=clean]
```

A `tar.gz` source likely takes the same path through its bundle pull (`overlay.py:201`); not run.

## Why it was deferred

`refused-start-leaves-mounted` made a refused start leave `shutdown_state` as it found it, and forgets
only a tier whose marker did not attach `OK` at its own first registration. Its GOAL leaves the
registrations of tiers that attached `OK` before a refusal where they are (Non-goals, Q2), and an
archive's enlist reads `OK` before the archive is opened. Pre-existing on `main`: the order of enlist
and first read predates that cycle.

## Outcome / vision

An archive that a first-ever start could not read is not recorded as the archive this overlay serves.
Once a good archive is in place, the next start goes ahead; an archive that changed after a start that
read it is still refused as `SpecDrift`.

## Sketch of the acceptance criteria

- **R1** — WHEN a first-ever start is refused after it enlisted an archive source and before that
  archive was read successfully, and the archive is then replaced, the next start SHALL succeed.
- **R2** — WHEN an archive changes after a start that read it, the next start SHALL still raise
  `SpecDrift`.

## Notes

- Related: `issues/audit-command.md` (the recovery that could re-record an archive);
  `issues/engine-error-mapping.md` (a corrupt archive's `BadZipFile` or `ReadError` escapes as itself);
  `issues/read-only-mount.md`.
- Found by: `refused-start-leaves-mounted` review cycle 1, as an observation outside its GOAL
  (2026-12-18).
