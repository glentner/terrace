# PLAN — A refused mount leaves the overlay as it found it

> **Status:** Draft for review · **Last updated:** 2026-12-17
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/). Every design element traces to a GOAL R-ID.

## 1. Summary

`OverlayEngine.start` keeps setting `shutdown_state = 'mounted'` before it touches a tier, and settles
the flag back to the value it held before when anything after that raises. Set first, a process killed
during `start` still leaves `mounted`, so the crash gate is exactly as strict as today (R5); settled
back, a refusal leaves the overlay as it found it and the next start reads the refusal's own cause
(R1–R3). `TierRegistry._attach` removes a registration it made in the same call when the tier's marker
did not attach `OK`, so a retry is a first registration again (R6). Two production files, about forty
lines added; two phases.

## 2. Design

### The flag: set first, settle back (`src/terrace/engine/overlay.py`, `start`)

`start` reads the overlay row before `begin_mount`, creating it when absent as today, and keeps that
row as `before`:

```python
before = self.lifecycle.load() or self.lifecycle.create(self.spec.name, uuid=str(uuid4()), now=now)
self.overlay = self.lifecycle.begin_mount(socket.gethostname(), now=now)
try:
    ...  # today's tier loop, _stage_bundle and root entry, unchanged, moved into a helper
except BaseException as refusal:
    try:
        self.lifecycle.end_mount(before.shutdown_state)
    except Exception as error:
        log.error(...)
        refusal.add_note(...)
    raise
self.started = True
```

- **What is settled.** `before.shutdown_state` is `clean` or `detached`: `begin_mount` refuses
  `mounted` with `CrashDetected` inside its own transaction, which rolls back, so the handler is only
  reached from a row that was not `mounted`. An overlay the call created reads `clean` (the schema's
  default, `state/schema.sql:25`), which is R1's "or `clean` for an overlay the call itself created".
  The settle reuses `Lifecycle.end_mount`, whose transition (`mounted` → `clean` | `detached`) is
  exactly this one; `lifecycle.py` does not change.
- **What is covered.** The handler wraps everything after `begin_mount`: every site the GOAL lists,
  `overlay.py:154-156`, `:162`, `:168-170`, `:175`, `SpecDrift` from the registry, `:182-183`, `:186`
  and `:188` (the table in [`research/01`](research/01-start-refusal-and-attach.md)), and any site a
  later change adds between them. `CrashDetected` is raised by `begin_mount`, before the `try`, so it
  never settles anything. Exceptions raised before `begin_mount` (`mkdir`, `initialize`, `create`)
  leave the flag untouched because nothing set it. `BaseException` is caught so a `KeyboardInterrupt`
  during a foreground start settles too, as R1's "any exception" reads; `_stage_bundle` already rolls
  its intent back on `BaseException` (`overlay.py:218-222`).
- **What is not settled.** `host`, `generation` and `last_mounted` keep what `begin_mount` wrote (a
  GOAL non-goal). The tiers that attached `OK` keep their registrations and markers (non-goal; Q2).
  A pull's pending intent, left when the bundle's confirm raised, stays pending: the next start's
  `_stage_bundle` settles its own pending pulls first (`overlay.py:206-214`), counting a bundle that
  landed. That is the path `test_interrupted_bundle_count_is_recovered_at_restart` drives.
- **R5, for every site.** The flag is `mounted` from `begin_mount`'s commit until the settle's commit.
  Every marker write (`_attach` on a first registration) and every bundle pull (`_stage_bundle`) falls
  inside that span, so a `SIGKILL` anywhere in it leaves `mounted` and the next start raises
  `CrashDetected`, as on the base. The settle runs only in a live process that has caught a raise; a
  kill gives it no chance to run. A kill during the settle's own transaction leaves the transaction
  uncommitted and the flag `mounted`. No site needs its own handling.

### Lock order and the settle that fails

- **Placement.** The settle is one `BEGIN IMMEDIATE` transaction (the SQLite write lock), taken with no
  engine lock held: `start` holds no path lock, source mutex or handle mutex, and the archive index
  lock that `:188`'s stat takes on an archive source is released by its own `with` before the raise
  leaves it. Nothing is acquired inside the transaction. No raise reaches the handler from inside an
  open transaction: `db.transaction()` rolls back on a raise (`state/db.py:133-138`), and `register`,
  `enlist` and `_stage_bundle` raise after or out of their own. § 10's order (path locks → source
  mutex → archive index lock → `_handles_mutex` → SQLite write lock → purge-watch mutex) gains no
  holder and no edge.
- **The state lock.** `Mount.start` takes the overlay's exclusive lock before `engine.start()` and
  releases it in its `except` after the raise (`fuse/mount.py:213-218`). The settle runs inside
  `engine.start()`, so it commits while the state lock is still held. A settle after the release would
  race the next process's `begin_mount`: it could overwrite a live mount's `mounted` with `clean`, or
  make that mount read a crash. Placing it in the engine rules both out and keeps the engine-level
  tests honest (they drive `OverlayEngine.start` with no `Mount`).
- **A settle that fails.** If `end_mount` raises (the database refuses the write, a full disk), the
  handler logs it at error, adds a note to the refusal (`shutdown_state left mounted: …`), and
  re-raises the refusal itself, so the user still reads its cause first. The flag stays `mounted`; the
  next start raises `CrashDetected`, which is today's behavior: the failure fails closed, never open.
  This is a reading of R1 put to the sign-off (§ 5, question 1).

### The registration: undone when the marker did not attach (`src/terrace/state/registry.py`, `_attach`)

The smallest change that keeps the function's case analysis intact. `_attach` becomes:

```python
record, new = self.register(name, position=position, type=type, role=role, scope=scope)
status = None
try:
    status = self._marker_status(record, new, uuid=uuid, now=now, read=read, write=write)
    return record, status
finally:
    if new and status is not MarkerStatus.OK:
        self._forget(name)
```

- `_marker_status` is today's body after `register`, moved verbatim except that it returns the status
  alone: corrupt → `CORRUPT`; absent and known → `MISSING`; absent and new → write, `OK`; present → its
  status. No branch of it changes.
- `_forget(name)` deletes the `tier_usage` row and then the `tier` row in one transaction (`_atomic`).
  If that raises, it logs at error and returns, so a failed removal never replaces the refusal in
  flight; the registration then stays and a retry reads `missing`, which is today's behavior.
- **Keyed on `new`.** Only a registration this same call inserted is removed: a tier that was
  registered before the call is never removed, whatever its marker says, so the check that an
  evaporated tier reads `MISSING` (§ 8; `test_attach_detects_evaporation`) is untouched. A registration
  inserted in this call holds no residency, queue, intent or archive-index row; if one ever did, the
  foreign keys (`PRAGMA foreign_keys = ON`) would refuse the delete, and the failure would be logged
  with the registration left in place.
- **Covered.** A first registration refused by status (foreign, corrupt, tier or generation mismatch:
  case D) and one refused by a raise (an S3 store that cannot be reached, Q2; a marker write that
  fails). After the removal the retry is a first registration: with the cause still present it
  reports the same status or raises the same error (R2); with the cause gone it writes the marker and
  attaches `OK` (R6).
- `enlist` (archive sources) needs nothing: it has no marker and refuses only a known tier.

### The CLI (R7)

No change to `fuse/mount.py` or the CLI. The foreground path is `Mount.run` → `serve` → `start`,
which takes the lock, calls `engine.start()` and, on the raise, releases the lock and re-raises
before any pidfile is written. With the engine settling the flag, a second `terrace mount -f` with
the cause still present prints the same refusal. P2 pins it with a CLI test.

### Same-commit edits (`AGENTS.md`)

In P1, with the code:

- § *Known open violations*: remove the § 8 row "A refused mount leaves `shutdown_state = mounted`"
  (the fix closes it). If the section's opening count of rows added on 2026-12-16 then misstates the
  table, correct it.
- § 8: one bullet that states the rule: a refused start settles the flag back, set first so a kill
  during `start` reads as a crash, settled inside the engine and so under the state lock, failing
  closed; `_attach` removes only a registration it made in the same call whose marker did not attach.
- § *High-blast-radius paths*: the `state/registry.py — _attach` row gains `_marker_status` and
  `_forget` (the list widens when code moves); the `state/lifecycle.py` row's region gains
  `engine/overlay.py — start` (the order of `begin_mount` before the first tier, and the settle),
  since setting the flag last or settling on success would weaken the crash gate silently.
- Every figure the phase moves, measured: the unit and total test counts and timings (§ *Commands*,
  § *Repository map*'s `tests/` row, § *Conventions*' integration-gate line, § *Verification*) and the
  SPDX file count in § *Code style* (one new test module).

In P2: the test counts and timings again.

### Design fit

- **Seam:** `OverlayEngine.start`'s existing lifecycle bracket (`begin_mount` … `end_mount`) and
  `TierRegistry._attach`'s first-registration branch.
- **Adds:** a start that raises after `begin_mount` puts the flag back as it was; a registration exists
  only once its marker attached.
- **Cost:** about +18 / −4 lines in `overlay.py` and +25 / −5 in `registry.py`, docstrings included
  (measured on the prototype, `research/prototype.patch`); no other production file.
- **Case analyses:** `_attach`'s marker analysis is unchanged; one condition after it removes a failed
  first registration. The by-construction alternative (register only after the marker verifies) is a
  deviation row below.
- **Deleted:** the hand settle in `test_interrupted_bundle_count_is_recovered_at_restart`, which
  existed only because a raised start left `mounted`; it becomes an assertion that the flag reads
  `clean`.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `start`'s handler settles `before.shutdown_state` for any raise after `begin_mount`; `before` is the created row (`clean`) on a first-ever start. Tests: cases A–D and the prior states `clean`, `detached` and created, asserting the flag after the raise. |
| R2 | The flag no longer turns the second attempt into `CrashDetected`, and `_forget` makes a refused first registration refuse the same way again. Tests: case A and case D with the foreign marker kept, each asserting the class and message of every attempt equal the first. |
| R3 | With the flag settled and the registry unchanged for B and C, the retry after the cause is restored succeeds. Tests: cases B and C. |
| R4 | `begin_mount` and its `CrashDetected` are untouched and sit before the handler. The three pinned tests run unmodified (P1's `verify:` diffs them against the base); a new subprocess test kills a started engine and reads `CrashDetected`. |
| R5 | The flag is set first and is `mounted` through every marker write and bundle pull. Tests: a child process `SIGKILL`s itself right after the first marker write of a first-ever start, and at the head of a `tar.gz` bundle pull; the next start raises `CrashDetected`. |
| R6 | `_attach` removes a registration it made when the marker did not attach `OK`, by status or by a raise. Tests: case D (foreign marker removed, retry succeeds, `tmp` not refused as `missing`); registry unit tests for a first attach refused by status, by a read that raises and by a write that raises. |
| R7 | No production change beyond R1–R2; a CLI test runs `terrace mount -f` twice in a subprocess over a spec whose source root does not exist. |

## 3. Invariant gate (AGENTS.md constitution check)

Walked before research, against the GOAL, and again against this design. Sections touched: § 8, § 1,
§ 2, § 10, § 9, § *Conventions*.

- **§ 8, `shutdown_state` is a three-valued dirty bit; finding `mounted` is an unconditional stop.**
  Unchanged: `begin_mount` still raises `CrashDetected` on `mounted`, before anything this design adds,
  and a process killed during `start` still leaves `mounted`. The settle restores the value the row
  held before the call. `clean` still says the source is final: a refused start writes nothing to the
  source (a pulled bundle lands in the durable tier, and the source archive is read only). `detached`
  still says metadata is trusted and node-local dirty data was rescued: a refused start records no
  residency, moves no copy and serves nothing, so the promise the row made before the call still holds
  after it.
- **§ 8, a marker is never rewritten for an already-registered tier.** Held: `_forget` removes only a
  registration the same call inserted, so a known tier whose marker vanished still reads `MISSING`. The
  tier a retry re-marks was never attached: it had a registration for the length of one call and no
  rows beside it.
- **§ 8, `start()` orders lock → engine → pidfile → pumps.** Unchanged; the settle runs within the
  "engine" step, under the lock.
- **§ 1, intent → act → confirm.** A bundle pull whose confirm raised leaves its intent pending behind
  a settled flag; `_stage_bundle` settles its own pending pulls at the next start, before anything
  else touches the durable tier. No other intent is begun in `start`.
- **§ 2, state-store durability.** The settle and the removal are ordinary `db.transaction()` writes
  (`BEGIN IMMEDIATE`, autocommit outside it). No pragma, schema or `SCHEMA_VERSION` change.
- **§ 10, lock order.** The settle takes the SQLite write lock with no engine lock held, and acquires
  nothing inside it; `_forget` likewise. No new lock, no new holder.
- **§ 9, layering.** `engine/` calls `state/`; nothing new is imported.
- **§ Conventions.** No spec ids in `src/` or `tests/`; every new test module declares `pytestmark`;
  the `AGENTS.md` row, bullet, high-blast-radius rows and figures change in the commit that changes the
  behavior.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| `_attach` undoes a failed first registration after the fact, adding one condition beside its marker analysis, instead of registering a tier only once its marker attached. | A first registration that does not attach must not outlive the call (R6), and the undo leaves the existing case analysis and its tests untouched. | Registering last needs the new tier's generation before its row exists, a `TierRecord` to return for a tier that was never inserted, and the drift check split from the insert: a rewrite of the whole high-blast-radius function. One transaction around registration and marker I/O would hold the SQLite write lock across an S3 round trip and still need a raise to roll back a refusal the function reports as a status. |

No row bends an R-ID. Read against R1–R7: the row narrows none of them; it is how R6 is met.

## 4. Rabbit holes (resolved)

- **Does any refusal site fall outside the settle, or need its own handling for R5?** No: one handler
  after `begin_mount` covers all of them, and the flag is `mounted` through every marker write and
  bundle pull ([`research/01`](research/01-start-refusal-and-attach.md), the site table). Measured: both
  `SIGKILL` probes read `CrashDetected` on the prototype.
- **Is a pending bundle intent safe behind a settled flag?** Yes: `_stage_bundle` settles its own
  pending pulls at the next start; the existing archive test drives it, changed only to assert the
  flag (`research/01`).
- **Can `_forget` remove a tier that holds rows?** No: it is keyed on `new`, and the foreign keys
  refuse the delete otherwise (`research/01`, the `_attach` contracts).
- **Does the change break the suite?** The prototype's unit lane passed (945, `tests/loop` aside for
  want of `tools/` in the scratch copy) once the archive test's hand settle became an assertion.
- Trigger 2 (high blast radius) fired for `_attach`; the research ran in sequence in this session, one
  brief and a digest ([`research/00-digest.md`](research/00-digest.md)). Trigger 3 did not fire: the
  deliverable is a fix and its regression tests, not a gate, so no adversarial review ran.

## 5. Risks & open questions

1. **Question: a settle that fails.** R1 is unconditional. If the state database refuses the settle's
   own write, the design keeps the refusal's message, logs the failure, and leaves `mounted`, so the
   next start reads `CrashDetected`. That reads R1 as not covering a state store that refuses the
   write; no design can settle a flag the store will not write. Confirm this reading at sign-off, or
   say what R1 should require there.
2. **Question: a second member of the defect family, outside the GOAL's inputs.** `Mount.start`
   (`fuse/mount.py:205-224`) writes the pidfile and starts the two pumps *after* `engine.start()`
   returned. If any of those raises (a full state directory, a thread that cannot start), the engine is
   started and nothing stops it: the flag stays `mounted` and, in process, the lock stays held. The
   next attempt raises `CrashDetected` in place of the cause. Read from the code, not run. Not in this
   plan; seed it, or widen the GOAL.
3. **Risk: `KeyboardInterrupt` during a foreground start** now settles the flag, where it left
   `mounted`. This follows R1's "any exception"; `_stage_bundle` already rolls its intent back on it.
   A `SIGTERM`, unhandled until `_serve_after_start` installs its handlers, still kills the process and
   leaves `mounted`.
4. **Risk: `before` is read outside `begin_mount`'s transaction.** Two processes starting one overlay
   at once is excluded by the state lock; the engine-level tests start one engine at a time.
   `begin_mount` itself is unchanged.

## 6. Verification strategy

- **Engine-first.** A new module, `tests/engine/test_refused_start.py`, drives `OverlayEngine.start`
  over the `tests/engine/conftest.py` stack (three POSIX tiers): the reproduction's cases A–D, which
  fail on the base with `CrashDetected` on the second attempt; the flag after a refusal from each prior
  state; the two `SIGKILL` probes (R5) and a kill after `start` returned (R4), in a child process as
  `tests/state/test_survival.py` does; the settle that fails. `tests/state/test_registry.py` gains the
  `_attach` removal cases.
- **Archive sites.** The missing-archive and drifted-archive tests in
  `tests/engine/test_archive_source.py` assert the flag after the raise; the interrupted-bundle test
  asserts it in place of its hand settle.
- **CLI (R7).** `tests/test_cli.py` runs `terrace mount -f` in a subprocess (`tests.main`) with the
  `temp_site` fixture, twice, over a spec whose source root does not exist: non-zero exit, the
  engine's message on stderr both times, no `CrashDetected`, no `DatabaseLocked`, no pidfile.
- **Gates.** Each phase runs the profile's full `verify` (`tools/lint.sh && uv run pytest -n auto -m
  unit`, about 32 s), then its own module by name so a missing or empty module fails. P1 also checks
  that R4's three test files are unchanged against the base.
- **What no gate sees.** The daemonized mount's launching process (a GOAL non-goal); a real FUSE mount
  after a refused one, on Linux. P2's body asks build to drive the GOAL's CLI sequence once through
  `tools/temp_site.sh` and quote the two lines of output in its report.

---

*Backing research: [`research/00-digest.md`](research/00-digest.md).*
