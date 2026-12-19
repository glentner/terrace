# PLAN — A refused mount leaves the overlay as it found it

> **Status:** Draft for review, revised for R8 · **Last updated:** 2026-12-18
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/). Every design element traces to a GOAL R-ID.

## 1. Summary

`OverlayEngine.start` keeps setting `shutdown_state = 'mounted'` before it touches a tier, and settles
the flag back to the value it read before when anything after that raises. Set first, a process killed
during `start` still leaves `mounted`, so the crash gate is exactly as strict as today (R5); settled
back, a refusal leaves the overlay as it found it and the next start reads the refusal's own cause
(R1–R3). `TierRegistry._attach` removes a registration it made in the same call when the tier's marker
did not attach `OK`, so a retry is a first registration again (R6). `Mount.start`, when it fails after
the engine started, stops the pumps, stops the engine with the flag put back by the same settle
routine, removes the pidfile and releases the lock last (R8). Three production files, about
seventy-five lines added; two phases.

## 2. Design

### The flag: set first, settle back (`src/terrace/engine/overlay.py`, `start`)

`start` reads the overlay row before `begin_mount`, creating it when absent as today, and keeps its
flag as `self._prior`:

```python
before = self.lifecycle.load() or self.lifecycle.create(self.spec.name, uuid=str(uuid4()), now=now)
self._prior = before.shutdown_state
self.overlay = self.lifecycle.begin_mount(socket.gethostname(), now=now)
try:
    self._attach_stack(now)    # today's tier loop, _stage_bundle and root entry, unchanged, moved
except BaseException as refusal:
    self._settle(refusal)
    raise
self.started = True
```

- **What is settled.** `self._prior` is `clean` or `detached`: `begin_mount` refuses `mounted` with
  `CrashDetected` inside its own transaction, which rolls back, so the handler is only reached from a
  row that was not `mounted`. An overlay the call created reads `clean` (the schema's default,
  `state/schema.sql:25`), which is R1's "or `clean` for an overlay the call itself created". The
  settle reuses `Lifecycle.end_mount`, whose transition (`mounted` → `clean` | `detached`) is exactly
  this one; `lifecycle.py` does not change.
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
  uncommitted and the flag `mounted`. No site needs its own handling. R8 does not move this: a kill
  between the engine's return and the mount handler's settle also leaves `mounted`.

### The settle routine: one routine, two callers

```python
def _settle(self, refusal: BaseException) -> None:
    """Put the flag back to the value `start` read, for a start that did not become a mount; fail closed."""
    try:
        self.lifecycle.end_mount(self._prior)
    except Exception as error:
        log.error(...)                                           # names the prior state and the error
        refusal.add_note(f'shutdown_state left mounted: {error}')

def abandon(self, refusal: BaseException) -> None:
    """Stop a started engine whose mount did not come up: transfers, then the flag back as found, then the database."""
    if not self.started:
        return
    try:
        self.transfers.stop()
    except Exception as error:
        log.error(...)
        refusal.add_note(f'shutdown_state left mounted: transfers did not stop: {error}')
    else:
        self._settle(refusal)
    finally:
        self.db.close()
        self.started = False
```

- `_settle(refusal)` is the one settle routine (GOAL Q4: a write the state store refuses leaves
  `mounted` and notes it; the original exception still carries its own message). Its two callers:
  `OverlayEngine.start`'s handler (R1, the engine's own, for callers with no mount: `with
  OverlayEngine(...)` and the engine tests), and `OverlayEngine.abandon`, which the mount's handler
  calls (R8).
- `abandon` is `stop` for an engine whose mount failed: the same three steps (`transfers.stop()`, the
  flag, `db.close()`), with the flag put back to `self._prior` in place of the `clean` or `detached`
  that a shutdown decides, and with every failure kept off the exception in flight. If the transfers
  do not stop, the engine may not be quiescent, so the flag is not settled: it stays `mounted`, failing
  closed as `stop` does today when `transfers.stop()` raises before its `end_mount`.
- `abandon` is a new public engine method, so `tests/engine/test_archive_readonly.py`'s classification
  of every public method (`NON_MUTATING`) gains it beside `start` and `stop`
  (`test_every_public_engine_method_is_classified` fails until it does; measured).

### The mount: undo a start that failed after the engine (`src/terrace/fuse/mount.py`, `start`)

`Mount.start` keeps its order (lock → engine → pidfile → pumps) and its existing handler around
`engine.start()`, which releases the lock and re-raises: the engine has already settled. The steps
after the engine returned go under a second handler:

```python
try:
    self._write_pidfile()
    self.writeback = WritebackScheduler(self.engine, tick=self.writeback_tick)
    self.eviction = EvictionManager(self.engine, tick=self.evict_tick)
    self.writeback.start()
    self.eviction.start()
except BaseException as refusal:
    try:
        self._stop_pumps()                  # 1. the pumps it started (logs a pump's error and goes on)
        self.engine.abandon(refusal)        # 2. the engine, flag back at the value the engine read
    except Exception as error:
        log.error(...)
        refusal.add_note(f'engine not stopped: {error}')
    finally:
        self._remove_pidfile()              # 3. the pidfile (tolerates its absence)
        self.lock.release()                 # 4. the lock, last
    raise
```

- **Order.** Exactly R8's: pumps, engine, pidfile, lock. The settle commits inside step 2, so under
  the state lock; nothing after the lock's release touches the database, and no later mount can race
  the settle.
- **If stopping the engine raises.** Inside `abandon`, a `transfers.stop()` that raises skips the
  settle (the flag stays `mounted`) and notes it; a settle the store refuses is noted by `_settle`;
  `db.close()` runs in `finally`. Anything `abandon` or `_stop_pumps` still raises is caught by the
  mount's handler, logged and noted. In every case steps 3 and 4 run in `finally`, and the exception
  that leaves `Mount.start` is the original one with its own message, carrying the notes. The flag is
  never put back unless the engine stopped its transfers first. Measured on the prototype with
  `TransferPool.stop` raising: original `OSError` with the note, flag `mounted`, no pidfile, lock free;
  the next start raises `CrashDetected`.
- **A pump that never started.** `StateThread.stop` joins only a started thread (`core/fsm.py:94-98`),
  so stopping a pump whose `start()` raised is a no-op; `_stop_pumps` already logs a pump's error and
  goes on.
- **`BaseException`.** R8 reads "any exception", as R1 does. The existing handler around
  `engine.start()` catches `BaseException` too (a build ruling, 2026-12-18): the engine settles the
  flag on an interrupt, and a handler that caught `Exception` only left the lock held in the process.
  R8 covers only what follows the engine's return.
- **Outside R8.** A FUSE session that fails after `Mount.start` returned is torn down by
  `shutdown(FORCE)` and settles `detached` (GOAL non-goal; the 2026-12-18 note in
  `issues/daemonized-mount-first-run.md`).

### Lock order and the settle that fails

- **Placement.** Each settle is one `BEGIN IMMEDIATE` transaction (the SQLite write lock), taken with
  no engine lock held. In `start`, no path lock, source mutex or handle mutex is held, and the archive
  index lock that `:188`'s stat takes on an archive source is released by its own `with` before the
  raise leaves it. In `abandon`, the pumps are stopped and joined and the transfers shut down first, so
  no engine thread holds any lock. Nothing is acquired inside the transaction. No raise reaches the
  engine's handler from inside an open transaction: `db.transaction()` rolls back on a raise
  (`state/db.py:133-138`), and `register`, `enlist` and `_stage_bundle` raise after or out of their
  own. § 10's order gains no holder and no edge.
- **The state lock.** Both settles commit while `Mount`'s exclusive lock is held: the engine's inside
  `engine.start()`, before `Mount.start`'s first handler releases the lock; the mount's inside
  `abandon`, before its `finally` releases it. A settle after the release could race the next
  process's `begin_mount`: overwrite a live mount's `mounted` with `clean`, or make it read a crash.
- **A settle that fails.** Logged at error, noted on the original exception (`shutdown_state left
  mounted: …`), and the original re-raised, so the user reads its cause first. The flag stays
  `mounted` and the next start raises `CrashDetected`, today's behavior. Ruled at the sign-off (GOAL
  Q4): R1 and R8 do not cover a store that refuses the write.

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

No change to the CLI. The foreground path is `Mount.run` → `serve` → `start`, which takes the lock,
calls `engine.start()` and, on the raise, releases the lock and re-raises before any pidfile is
written. With the engine settling the flag, a second `terrace mount -f` with the cause still present
prints the same refusal. P2 pins it with a CLI test.

### Same-commit edits (`AGENTS.md`)

All of them land in P1's commit, which waits for the maintainer's approval of their text (TECH P1).
The diff against `42bf58e`'s `AGENTS.md`, figures aside, is in `.local/plan/agents-md.diff` of the
cycle worktree (gitignored); the text it adds and the line it removes are these.

§ *High-blast-radius paths*, the long table. The `_attach` row reads:

> | `state/registry.py` — `_attach`, `_marker_status`, `_forget` | The only thing standing between an evaporated tier and silent re-adoption of its residency rows. `_attach` calls `_forget` only for a registration the same call inserted whose marker did not attach; keyed on anything wider, it unregisters a known tier, and the next start re-marks an evaporated one. |

A new row after the `_stage_bundle` row:

> | `engine/overlay.py` — `start`, `_settle`, `abandon` | The span of the crash gate. `begin_mount` commits `mounted` before the first tier attaches, and only a start that raises, or a `Mount.start` that fails after the engine started, puts the flag back, to the value `start` read. Setting the flag after the tiers attach turns a kill during `start` into a clean mount over a half-attached stack; settling it on any other path hides a crash. |

The `fuse/mount.py` row reads:

> | `fuse/mount.py` — `start`, `shutdown`, `_on_sigint`, `_on_sigterm`, `_serve_after_start`, `_daemonize_and_serve` | The only code deciding drain versus rescue versus neither, and the `shutdown_state` it settles is what tells the next mount whether to trust its metadata. `start` undoes its own failure after the engine started: pumps, engine, pidfile, then the lock, so the engine's settle commits under the lock and no later mount can race it. |

The short list, by subsystem. The `engine/overlay.py` row's region gains `start`/`_settle`/`abandon`
after `_stage_dir_owner`, and its reason ends "…, where every write over an archive source is refused,
and where a start that did not become a mount puts the crash flag back. Failures here are silent, not
loud." The `fuse/mount.py` row reads:

> | `fuse/mount.py` — `start`, `shutdown`, the signal handlers, `_daemonize_and_serve` | The only code deciding drain vs rescue vs neither, and the undoing of a `start` that failed after its engine started. The daemonized branch has **zero test coverage**. |

§ 8, a new bullet after the dirty-bit bullet:

> - **A start that raises leaves the flag as it found it.** `OverlayEngine.start` commits `mounted` in
>   `begin_mount` before it attaches a tier; on any raise after that, `_settle` puts the flag back to
>   the value `start` read (`clean` for an overlay it created) and the raise goes on. Set first, a
>   process killed during `start`, after a marker write or a bundle pull has begun, still leaves
>   `mounted` and reads as a crash. Settled inside the engine, it commits before `Mount.start` releases
>   the state lock. A settle the state store refuses leaves `mounted` and is noted on the original
>   exception: the gate fails closed. `TierRegistry._attach` removes a registration it inserted in the
>   same call whose marker did not attach `OK`, so a retry is a first registration again; a tier
>   registered before the call is never removed, and its missing marker still reads `MISSING`.

§ 8, the `shutdown()` bullet gains three sentences after "…pointing at a dead process.":

> A failure in `start` after the engine started is undone in this order: the pumps stopped, the engine
> stopped by `abandon` with the flag put back as `start` read it, the pidfile removed, and the lock
> released last, so the settle commits under the lock. A step that fails is logged and the rest still
> run, and the original exception is the one raised; when the transfers do not stop, the flag stays
> `mounted`.

§ *Known open violations*: the § 8 row "A **refused mount leaves `shutdown_state = mounted`**…" is
removed, and the section's opening reads "…and six rows an assessment of the whole tree added on
2026-12-16, …" where it read "seven".

Figures, measured by each phase's run, not in the diff: § *Commands* (`1015 tests, ~85 s`),
§ *Repository map*'s `tests/` row, § *Conventions*' integration-gate line (`1015 deselected`),
§ *Verification*, and § *Code style*'s SPDX count (91; one new test module makes it 92).

### Design fit

- **Seam:** `OverlayEngine.start`'s existing lifecycle bracket (`begin_mount` … `end_mount`),
  `Mount.start`'s existing failure handler, and `TierRegistry._attach`'s first-registration branch.
- **Adds:** a start that does not become a mount puts the flag back as it was, through one routine; a
  registration exists only once its marker attached.
- **Cost:** about +35 / −4 lines in `overlay.py`, +17 / −5 in `mount.py` and +25 / −5 in
  `registry.py`, docstrings included (measured on the prototype, `research/prototype.patch`).
- **Case analyses:** `_attach`'s marker analysis is unchanged; one condition after it removes a failed
  first registration. The by-construction alternative (register only after the marker verifies) is a
  deviation row below.
- **Deleted:** the hand settle in `test_interrupted_bundle_count_is_recovered_at_restart`, which
  existed only because a raised start left `mounted`; it becomes an assertion that the flag reads
  `clean`.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `start`'s handler calls `_settle`, which puts back `self._prior` for any raise after `begin_mount`; `self._prior` is the created row's `clean` on a first-ever start. Tests: cases A–D and the prior states `clean`, `detached` and created, asserting the flag after the raise. |
| R2 | The flag no longer turns the second attempt into `CrashDetected`, and `_forget` makes a refused first registration refuse the same way again. Tests: case A and case D with the foreign marker kept, each asserting the class and message of every attempt equal the first. |
| R3 | With the flag settled and the registry unchanged for B and C, the retry after the cause is restored succeeds. Tests: cases B and C. |
| R4 | `begin_mount` and its `CrashDetected` are untouched and sit before the handler. The three pinned tests run unmodified (P1's `verify:` diffs them against the base); a new subprocess test kills a started engine and reads `CrashDetected`. |
| R5 | The flag is set first and is `mounted` through every marker write and bundle pull. Tests: a child process `SIGKILL`s itself right after the first marker write of a first-ever start, and at the head of a `tar.gz` bundle pull; the next start raises `CrashDetected`. |
| R6 | `_attach` removes a registration it made when the marker did not attach `OK`, by status or by a raise. Tests: case D (foreign marker removed, retry succeeds, `tmp` not refused as `missing`); registry unit tests for a first attach refused by status, by a read that raises and by a write that raises. |
| R7 | No production change beyond R1–R2; a CLI test runs `terrace mount -f` twice in a subprocess over a spec whose source root does not exist. |
| R8 | `Mount.start`'s second handler: `_stop_pumps`, `engine.abandon` (transfers, `_settle`, database), `_remove_pidfile`, `lock.release`, in that order, the original exception re-raised. Tests: `_write_pidfile` raising `OSError(ENOSPC)` after the engine started (the measured case), then a pump whose `start()` raises; each asserts the flag at its prior value, the engine stopped, no pidfile, the lock free, no pump alive, the same exception on a second `Mount.start` with the cause kept, and a start once it is removed. One more test: `TransferPool.stop` raising leaves `mounted`, the pidfile removed and the lock free. |

## 3. Invariant gate (AGENTS.md constitution check)

Walked before research, against the GOAL, and again against this design. Sections touched: § 8, § 1,
§ 2, § 10, § 9, § *Conventions*.

- **§ 8, `shutdown_state` is a three-valued dirty bit; finding `mounted` is an unconditional stop.**
  Unchanged: `begin_mount` still raises `CrashDetected` on `mounted`, before anything this design adds,
  and a process killed during `start`, or between the engine's return and the mount handler's settle,
  still leaves `mounted`. The settle restores the value the row held before the call. `clean` still
  says the source is final: a start that did not become a mount wrote nothing to the source (a pulled
  bundle lands in the durable tier). `detached` still says metadata is trusted and node-local dirty
  data was rescued: no FUSE session was bound, so nothing was written through the overlay. The pumps
  the mount may have started for a moment are stopped and joined before the settle, and a pump only
  moves a copy toward the source or drops a clean one, so the promise the row made before the call
  still holds after it.
- **§ 8, a marker is never rewritten for an already-registered tier.** Held: `_forget` removes only a
  registration the same call inserted, so a known tier whose marker vanished still reads `MISSING`. The
  tier a retry re-marks was never attached: it had a registration for the length of one call and no
  rows beside it.
- **§ 8, `start()` orders lock → engine → pidfile → pumps; `shutdown()` releases the lock and drops
  the pidfile in a `finally`.** The order is unchanged. The undo runs it in reverse and releases the
  lock and drops the pidfile in a `finally`, as `shutdown()` does. `drain` is not involved.
- **§ 8, `drain` does not stop the pumps; the caller must.** The undo stops the pumps before it stops
  the engine.
- **§ 1, intent → act → confirm.** A bundle pull whose confirm raised leaves its intent pending behind
  a settled flag; `_stage_bundle` settles its own pending pulls at the next start, before anything
  else touches the durable tier. In the mount's undo, `transfers.stop()` waits for in-flight copies,
  each bracketed by its own intent, before the settle; when it raises, the flag is not settled.
- **§ 2, state-store durability.** The settle and the removal are ordinary `db.transaction()` writes
  (`BEGIN IMMEDIATE`, autocommit outside it). No pragma, schema or `SCHEMA_VERSION` change.
- **§ 10, lock order and the FSM contract.** Each settle takes the SQLite write lock with no engine
  lock held and acquires nothing inside it; `_forget` likewise. The pumps are stopped through
  `StateThread.stop`, whose join re-raises a pump's exception, which `_stop_pumps` logs. No new lock, no
  new holder.
- **§ 9, layering.** `fuse/` calls `engine/`, `engine/` calls `state/`; nothing new is imported.
- **§ Conventions.** No spec ids in `src/` or `tests/`; every new test module declares `pytestmark`;
  the `AGENTS.md` row, bullets, high-blast-radius rows and figures change in the commit that changes
  the behavior.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| `_attach` undoes a failed first registration after the fact, adding one condition beside its marker analysis, instead of registering a tier only once its marker attached. | A first registration that does not attach must not outlive the call (R6), and the undo leaves the existing case analysis and its tests untouched. | Registering last needs the new tier's generation before its row exists, a `TierRecord` to return for a tier that was never inserted, and the drift check split from the insert: a rewrite of the whole high-blast-radius function. One transaction around registration and marker I/O would hold the SQLite write lock across an S3 round trip and still need a raise to roll back a refusal the function reports as a status. |
| `Mount.start` gains a second handler, beside its existing one, instead of one handler around the engine and the steps after it. | R1 stays the engine's own, for callers with no mount (GOAL Q5), and the engine's raise has already settled; the mount's handler must stop a started engine, which the first one has no engine to stop. | One handler around both would have to tell an engine that settled itself from one that started; the two callers share the settle routine instead. |

No row bends an R-ID. Read against R1–R8: neither row narrows any of them; the first is how R6 is
met and the second how R8 is.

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
- **Does the mount's undo hold, and fail closed?** Measured on the base and the prototype
  (`research/01`, *R8*): the pidfile and pump cases, and `TransferPool.stop` raising.
- **Does the change break the suite?** The prototype's unit lane passed (945, `tests/loop` aside for
  want of `tools/` in the scratch copy) once the archive test's hand settle became an assertion and
  `abandon` was classified.
- Trigger 2 (high blast radius) fired for `_attach`, and again for `Mount.start` and the engine's
  `start`; the research ran in sequence in the planning session, one brief and a digest
  ([`research/00-digest.md`](research/00-digest.md)). Trigger 3 did not fire: the deliverable is a fix
  and its regression tests, not a gate, so no adversarial review ran.

## 5. Risks & open questions

1. **Risk: `KeyboardInterrupt` during a foreground start** now settles the flag, where it left
   `mounted`. This follows R1's and R8's "any exception"; `_stage_bundle` already rolls its intent back
   on it. A `SIGTERM`, unhandled until `_serve_after_start` installs its handlers, still kills the
   process and leaves `mounted`.
2. **Risk: `self._prior` is read outside `begin_mount`'s transaction.** Two processes starting one
   overlay at once is excluded by the state lock; the engine-level tests start one engine at a time.
   `begin_mount` itself is unchanged.
3. **Risk: a pump that hangs in `stop`** holds the undo, and so the lock, as it holds `shutdown()`
   today: `_stop_pumps` joins with no timeout. Not changed here; `issues/pump-liveness-and-loss-windows.md`
   owns pump liveness.
4. The two questions of the first plan are ruled (GOAL Q4 and Q5). No new question.

## 6. Verification strategy

- **Engine-first.** A new module, `tests/engine/test_refused_start.py`, drives `OverlayEngine.start`
  over the `tests/engine/conftest.py` stack (three POSIX tiers): the reproduction's cases A–D, which
  fail on the base with `CrashDetected` on the second attempt; the flag after a refusal from each prior
  state; the two `SIGKILL` probes (R5) and a kill after `start` returned (R4), in a child process as
  `tests/state/test_survival.py` does; the settle that fails. `tests/state/test_registry.py` gains the
  `_attach` removal cases.
- **Mount (R8).** `tests/fuse/test_mount.py` with its `make_mount` helper and the `mountpoint`
  fixture, no FUSE: `_write_pidfile` raising `OSError(ENOSPC)` after the engine started, which on the
  base leaves `mounted`, the engine started and the lock held, a second `Mount.start` refused
  `DatabaseLocked` and, once the lock is freed, `CrashDetected`; then an `EvictionManager.start` that
  raises, which on the base also leaves the write-back pump running and the pidfile in place; then
  `TransferPool.stop` raising.
- **Archive sites.** The missing-archive and drifted-archive tests in
  `tests/engine/test_archive_source.py` assert the flag after the raise; the interrupted-bundle test
  asserts it in place of its hand settle.
- **CLI (R7).** `tests/test_cli.py` runs `terrace mount -f` in a subprocess (`tests.main`) with the
  `temp_site` fixture, twice, over a spec whose source root does not exist: non-zero exit, the
  engine's message on stderr both times, no `CrashDetected`, no `DatabaseLocked`, no pidfile.
- **Gates.** Each phase runs the profile's full `verify` (`tools/lint.sh && uv run pytest -n auto -m
  unit`, about 32 s), then its own tests by name so a missing or empty selection fails. P1 also checks
  that R4's three test files are unchanged against the base.
- **What no gate sees.** The daemonized mount's launching process (a GOAL non-goal); a real FUSE mount
  after a refused one, on Linux; a real full disk or thread exhaustion (the tests inject the raise).
  P2's body asks build to drive the GOAL's CLI sequence once through `tools/temp_site.sh` and quote
  the two lines of output in its report.

---

*Backing research: [`research/00-digest.md`](research/00-digest.md).*
