# GOAL — A refused mount leaves the overlay as it found it

> **Origin spec.** The *what* and *why* — the locked contract `code-review` grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md) (written by `code-plan`).
> Keep this at the right altitude: solved and bounded, but not over-specified — leave design
> freedom for the plan. Edit requirements here; do **not** silently drift them during build.

- **slug:** refused-start-leaves-mounted
- **kind:** fix
- **appetite:** small

## Problem

A mount that is refused makes the overlay unmountable. `OverlayEngine.start` calls
`Lifecycle.begin_mount` (`src/terrace/engine/overlay.py:149`) before it attaches a single tier
(`:150-184`), and `begin_mount` (`src/terrace/state/lifecycle.py:94`) commits
`shutdown_state = 'mounted'` (`:103-105`). Every refusal after that line raises out of `start` with
the flag still set. On `42bf58e` those are: a source archive that does not exist (`overlay.py:162`), an
archive that changed since it was recorded (`SpecDrift` from `TierRegistry.enlist`, `:168-170`), a
source root that does not exist (`:175`), `SpecDrift` from the registry for any tier, a store that
cannot be reached when an S3 marker is read (`:154-156`), a marker that is not `OK` (`:182-183`), and
anything that fails in the bundle pull of a `tar.gz` source (`:186`) or the root entry's stat
(`:188`). `Mount.start` releases the lock and re-raises (`src/terrace/fuse/mount.py:213-218`). Nothing
settles the flag.

The next attempt raises `CrashDetected` from `begin_mount` (`lifecycle.py:100-102`), whatever refused
the first. The audit that would clear it does not exist (`issues/audit-command.md`), so one refused
mount makes the overlay unmountable, and the message the user reads names a crash that did not happen
in place of the cause. Fixing the cause does not help: a restored source root or a restored spec is
still refused as a crash.

The ordinary sequence on a cluster reaches it. A job mounts on one node and unmounts clean. The next
job mounts on another node, whose node-scope tiers are empty; the marker check refuses
(`src/terrace/state/registry.py:137`; the 2026-12-16 note in `issues/shutdown-rescue-gaps.md`). From
then on every mount is refused as a crash, the first node included.

A first-ever mount refused at a tier has a second trap. `TierRegistry._attach` registers the tier
(`registry.py:130`) before it reads the marker (`:132`), so the refused tier stays registered with no
marker of this overlay's. Remove the cause (a stale marker from another overlay, say) and put the
flag back by hand, and the retry is refused again, now as `missing` (`:136-137`). The tiers attached
before it were registered and marked, and read `OK` on a retry.

Pre-existing on `main`: the ordering has stood since the engine's first commit (`437e27fd`,
2026-07-02, before the factory), and the review of `archive-spec-plumbing` dropped it as pre-existing
for every start failure (`spec/archive-spec-plumbing/REVIEW.md`).

**Reproduction on `42bf58e`.** The engine with no mount, the `tests/engine/conftest.py` helpers, a
three-tier POSIX stack (`project` source, `scratch` shared stage, `tmp` node-scope stage), Python
3.15.3 on macOS. Each case first mounts, opens and releases `/a.txt`, drains and stops `clean`, then:
A empties the node-scope tier (`shutil.rmtree(root / 'tmp')`); B moves the source root away, then
back; C changes the `tmp` tier's scope to `shared`, then back. D is a first-ever mount whose `tmp`
root holds another overlay's marker, which is then deleted. The host name is elided.

```
--- A: the seed, a node-scope tier empty on the next node
after a clean unmount: shutdown_state=clean
attempt 1: EngineError: Tier 'tmp' marker is missing — audit required   [shutdown_state=mounted]
attempt 2: CrashDetected: Unclean shutdown detected (last mounted on <host>) — audit required   [shutdown_state=mounted]
--- B: a source root that does not exist
after a clean unmount: shutdown_state=clean
attempt 1: EngineError: Source root does not exist: <tmp>/project   [shutdown_state=mounted]
attempt 2 (root restored): CrashDetected: Unclean shutdown detected (last mounted on <host>) — audit required   [shutdown_state=mounted]
--- C: a spec that drifted (a stage scope changed)
after a clean unmount: shutdown_state=clean
attempt 1: SpecDrift: Tier 'tmp' was registered as (position=2, type=posix, role=stage, scope=node); the spec now says (position=2, type=posix, role=stage, scope=shared)   [shutdown_state=mounted]
attempt 2 (spec restored): CrashDetected: Unclean shutdown detected (last mounted on <host>) — audit required   [shutdown_state=mounted]
--- D: a first-ever mount refused at its third tier (a foreign marker there)
attempt 1: EngineError: Tier 'tmp' marker is foreign — audit required   [shutdown_state=mounted]
  registered: ['project', 'scratch', 'tmp']; markers on disk: ['project', 'scratch', 'tmp']
attempt 2 (foreign marker removed): CrashDetected: Unclean shutdown detected (last mounted on <host>) — audit required   [shutdown_state=mounted]
```

D again, with `shutdown_state` set back to `clean` by hand after each attempt, to isolate the
registration:

```
attempt 1: EngineError: Tier 'tmp' marker is foreign — audit required
attempt 2 (foreign marker removed, flag put back by hand): EngineError: Tier 'tmp' marker is missing — audit required
```

At the command line, foreground, through `tools/temp_site.sh`, a two-tier spec whose source root does
not exist yet, then created:

```
CRITICAL [terrace] EngineError: Source root does not exist: <tmp>/cli/project
exit=5
CRITICAL [terrace] CrashDetected: Unclean shutdown detected (last mounted on <host>) — audit required
exit=5
```

No pidfile was left either time, and the second attempt was not refused for the lock.

## Outcome / vision

A mount that is refused leaves the overlay as it found it, and the refusal's own message is what the
user reads on every attempt until the cause is gone. Then the mount goes ahead. `mounted` after a
process is gone means a process died, and the crash gate that tells a mount whether to trust its
metadata is exactly as strict as it was.

## Acceptance criteria (the contract)

The inputs are the refusals of `OverlayEngine.start` listed in Problem. A test covers at least cases
A, B and C of the reproduction, and D where R6 holds; the other refusals need not each have one.

- **R1** — IF `OverlayEngine.start` raises any exception other than `CrashDetected`, THEN the overlay
  row's `shutdown_state` SHALL afterwards hold the value it held before the call, or `clean` for an
  overlay the call itself created.
- **R2** — WHILE the cause of a refused start is still present, every following start SHALL raise the
  same exception class with the same message as the first (for a marker refusal, naming the same tier
  and the same status), and never `CrashDetected`.
- **R3** — WHEN the cause of a refused start is removed (the source root restored, or the spec put back
  as it was registered), the next start SHALL succeed.
- **R4** — WHILE a process that started the engine was killed (`SIGKILL`) after its start returned and
  before any shutdown, every following start SHALL raise `CrashDetected`. The tests that pin the gate
  today (`tests/state/test_lifecycle.py:67`, `tests/state/test_survival.py:101`,
  `tests/engine/test_namespace.py:46`) SHALL pass unmodified.
- **R5** — WHEN a process is killed (`SIGKILL`) while its `OverlayEngine.start` runs, after that start
  has written a tier marker or begun a bundle pull, the next start SHALL raise `CrashDetected`.
  [NEEDS CLARIFICATION: is a kill during start a crash the gate must report? Q1 below.]
- **R6** — WHEN a start is refused at a tier that it registered for the first time, and the cause is
  then removed (for a foreign or corrupt marker, the marker deleted), the next start SHALL succeed and
  SHALL NOT refuse that tier as `missing`. [NEEDS CLARIFICATION: in this cycle, out, or wider? Q2
  below.]
- **R7** — WHEN `terrace mount -f <spec> <mountpoint>` is refused at start, the command SHALL exit
  non-zero and print the engine's message; no pidfile SHALL remain, and the state lock SHALL not be
  held (a following attempt is not refused for the lock). Run again with the cause present, it SHALL
  print the same message, not `CrashDetected`.

## Non-goals (no-gos)

- **Admitting a second node after a clean unmount.** With this fix, case A is refused on every attempt
  with the true message (`Tier 'tmp' marker is missing`), not admitted. The rule that a node-scope
  tier whose marker is missing and which holds no dirty copy is a fresh tier belongs to
  `issues/read-only-mount.md` (its note of 2026-12-16), with the measurement in
  `issues/shutdown-rescue-gaps.md`.
- **What a start does on finding `mounted`.** It raises `CrashDetected` here and after this cycle.
  Recovering and serving (`PLAN.md` Decision 5) is `issues/audit-command.md`, with its read-only slice
  `issues/read-only-mount.md`.
- **What the launching process of a daemonized mount reports**, and that its message goes to
  `mount.log` rather than the terminal: `issues/daemonized-mount-first-run.md` (its note of
  2026-12-16). R7 is the foreground path.
- **A shutdown that leaves `mounted`**, such as a drain that raises: `issues/shutdown-rescue-gaps.md`.
- **The markers and registrations of tiers that attached `OK`** before the refusal. They read `OK` on a
  retry (case D) and stay where they are, unless Q2's ruling widens this.
- **The overlay row's `host`, `generation` and `last_mounted` after a refusal.** Not constrained; the
  plan leaves them as its design falls.

## Constraints

- `Lifecycle.begin_mount` is in `AGENTS.md` § *High-blast-radius paths*; so are `_stage_bundle` and,
  if R6 stands, `TierRegistry._attach`. A confirmed finding in any of them takes a human gate.
- `spec/archive-spec-plumbing/GOAL.md` R6 (a second start over an archive source after a clean stop
  succeeds, its registration reading `OK`) still holds. No earlier GOAL constrains what a refused start
  leaves behind.

## Clarifications

- **Q1 — Is a kill during `start` a crash the gate must report (R5)?** The seed asked whether to attach
  first and set the flag last, or set it first and settle it back on a refusal. R1–R3 hold under both,
  so the GOAL leaves that choice to the plan, except for this. Today a process killed anywhere after
  `begin_mount` leaves `mounted`, so a kill in the middle of `start` reads as a crash. Setting the flag
  last would narrow the gate to a kill after `start` returns, and a kill during marker writes or a
  bundle pull would then read as a clean overlay.
  [NEEDS CLARIFICATION: does R5 stand?]
  - **A.** Yes. A kill during `start`, once it has written to a tier, reads as a crash, as it does
    today. In effect the flag is set before the first such write and settled back on a refusal.
    **Recommended**: it is the only reading under which "the fix does not weaken the crash gate"
    holds without proof that every write `start` makes is self-healing, and that proof is research
    a small cycle should not take on. As the seed says of the window, a kill there is a crash.
  - **B.** No. R5 is struck, and the plan may set the flag after the tiers are attached. It must then
    show that a kill during marker writes, a first registration or a bundle pull leaves nothing the
    next start would trust wrongly.
- **Q2 — The partially registered first-ever mount (R6).** Measured in case D: the refused tier stays
  registered with no marker, and once the cause is gone a retry is refused as `missing`, which with no
  audit is as fatal as the flag. A reused stage directory that holds another overlay's marker reaches
  it, as does an S3 tier whose store cannot be reached on its first registration (read from the code,
  not run). [NEEDS CLARIFICATION: is R6 in this cycle?]
  - **A.** In, as written: only the tier refused at its own first registration; the tiers before it
    keep their registrations and markers. **Recommended**: it is the same failure the seed fixes (one
    refusal and no way back without an audit), in the same start, measured, and small.
  - **B.** Out. R6 is struck and becomes a seed of its own (draft in the shaping report).
  - **C.** Wider. A refused first-ever start removes every registration and marker it made. That
    deletes markers on tiers that read `OK`, for no case a retry needs.
- **Q3 — How does this interact with `PLAN.md` Decision 5?** — **A:** It does not depend on it. R1–R3
  and R7 are as right after Decision 5 lands as before; then a refusal left `mounted` would cost a
  recovery pass for a crash that did not happen and still hide the cause. R4 pins today's gate. The
  cycle that builds Decision 5 changes what a start does on `mounted`, and it supersedes R4 by name.
  The order comes from `ROADMAP.md` § *Queued: a first mount on a cluster* (the maintainer's ruling of
  2026-12-16), where this cycle runs first and the read-only mount later. (Shaping; 2026-12-17.)

## Related materials

- Seed: `issues/refused-start-leaves-mounted.md` (found by a whole-tree assessment at `184115f`,
  2026-12-16).
- `AGENTS.md` § *Known open violations*, the § 8 row that names this seed.
- `issues/shutdown-rescue-gaps.md`, `issues/read-only-mount.md`, `issues/audit-command.md`,
  `issues/daemonized-mount-first-run.md`.
- `spec/archive-spec-plumbing/REVIEW.md` (*Checked and dropped by the reviewer*).
- Source: `src/terrace/engine/overlay.py:137-193` (`start`), `src/terrace/state/lifecycle.py:94-108`
  (`begin_mount`), `src/terrace/state/registry.py:84-140` (`register`, `_attach`),
  `src/terrace/fuse/mount.py:205-224` (`Mount.start`).
- Line references moved since the seed was written at `184115f`: `overlay.py:138` → `:149`;
  `:139-159` → `:150-184`; `:150` → `:175`; `:158` → `:182-183`; `registry.py:136` → `:137`.
  `lifecycle.py:94` and `mount.py:213-218` hold. New since then: `:162`, `:168-170` and `:186`.
