---
status: adopted:refused-start-leaves-mounted
kind: fix
appetite: small
lane: public
---

# A refused mount leaves the overlay marked `mounted`

> **Candidate, not a contract.** `code terrace feature` promotes this into a `spec/{slug}/GOAL.md`, and
> that promotion is where appetite, non-goals and the R-IDs get negotiated. `status: unshaped` means
> none of that has happened yet.

## Problem

`OverlayEngine.start` calls `Lifecycle.begin_mount` (`src/terrace/engine/overlay.py:138`) before it
attaches a single tier (`:139-159`). `begin_mount` commits `shutdown_state = 'mounted'`
(`src/terrace/state/lifecycle.py:94`). Every refusal after that line raises out of `start` with the flag
still set: a marker that is not `OK` (`overlay.py:158`), a source root that does not exist (`:150`),
`SpecDrift` from the registry, a store that cannot be reached when an S3 marker is read. `Mount.start`
releases the lock and re-raises (`src/terrace/fuse/mount.py:213-218`). Nothing settles the flag.
- 2026-12-19: on the `refused-start-leaves-mounted` tree, the cycle this seed became, the engine's handler
  in `Mount.start` is `src/terrace/fuse/mount.py:222-227`, and `OverlayEngine.start` puts the flag back
  before the refusal leaves it.

The next attempt then raises `CrashDetected` from `begin_mount`, whatever refused the first one. The
audit that would clear it does not exist (`issues/audit-command.md`), so one refused mount makes the
overlay unmountable, and the message the user reads names a crash that did not happen in place of the
cause.

The ordinary sequence on a cluster reaches it. A job mounts on one node and unmounts clean. The next
job mounts on another node, whose node-scope tiers are empty; the marker check refuses
(`src/terrace/state/registry.py:136`, and see the 2026-12-16 note in `issues/shutdown-rescue-gaps.md`).
From then on every mount is refused as a crash, the first node included.
- 2026-12-19: on the `refused-start-leaves-mounted` tree, the check `registry.py:136` cites is
  `src/terrace/state/registry.py:150-151`, in `TierRegistry._marker_status`.

Reproduction, on the engine with no mount (`tests/engine/conftest.py` helpers), a three-tier POSIX
stack, Python 3.15.2 on macOS, `main` at `184115f`:

```python
engine = OverlayEngine(spec, clock=Clock())
engine.start(); engine.release(engine.open('/a.txt')); drain(engine); engine.stop('clean')
shutil.rmtree(root / 'tmp')                  # the next job's node: an empty node-scope tier
OverlayEngine(spec, clock=Clock()).start()   # attempt 1
OverlayEngine(spec, clock=Clock()).start()   # attempt 2
```

```
attempt 1: EngineError: Tier 'tmp' marker is missing — audit required   [shutdown_state=mounted]
attempt 2: CrashDetected: Unclean shutdown detected — audit required    [shutdown_state=mounted]
```

The review of `archive-spec-plumbing` met the same thing over a changed archive and dropped it as
pre-existing for every start failure (`spec/archive-spec-plumbing/REVIEW.md`, *Checked and dropped by
the reviewer*). No seed held it.

## Why it was deferred

Found by a whole-tree assessment on 2026-12-16, outside any cycle. `OverlayEngine.start` and
`Lifecycle.begin_mount` are high-blast-radius: the crash gate is what tells a mount whether to trust
its metadata. Pre-existing on `main`.

## Outcome / vision

A mount that is refused leaves the overlay in the state it found, and the refusal's own message is
what the user reads on every attempt. `mounted` after a process is gone means a process died.

## Sketch of the acceptance criteria

Draft R-IDs, to be firmed up at promotion.

- **R1** — IF `OverlayEngine.start` raises after it has read the overlay row, THEN `shutdown_state`
  SHALL equal the value it held before the call.
- **R2** — WHEN a start is refused for a tier's marker, a second start against the same state SHALL
  raise the same error, naming the same tier and status.
- **R3** — WHILE a previous process died without a shutdown, `begin_mount` SHALL still raise
  `CrashDetected`: the fix does not weaken the crash gate.
- **R4** — WHEN `Mount.start` fails, the launching process SHALL exit non-zero with the engine's
  message, and neither a lock nor a pidfile SHALL remain.

## Open questions

- Attach first and set the flag last, or set it first and settle it back on a refusal? Attaching first
  writes a new tier's marker before the flag; settling back leaves a window in which a kill reads as
  a crash, which it is.
- A first-ever mount refused at its third tier has registered the first two and written their
  markers. Is that left, or undone?
- Once a mount after a kill recovers and serves (`PLAN.md` Decision 5), `mounted` stops being fatal.
  This defect then costs a recovery pass for a crash that did not happen, and still hides the cause.

## Related materials

- `issues/shutdown-rescue-gaps.md`: the refusal that reaches this on a cluster, and Ruling E.
- `issues/audit-command.md`, `issues/read-only-mount.md`: the recovery that `mounted` waits for.
- Found by: an out-of-cycle assessment of the whole tree at `184115f` (2026-12-16).
