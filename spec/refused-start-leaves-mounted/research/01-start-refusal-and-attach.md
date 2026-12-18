# 01 — The refusal sites of `start`, the contracts of `_attach`, and a lab of the fix

Research for a plan that touches `TierRegistry._attach` (high blast radius). Read on `46c35d7`; the
lab ran on Python 3.15.3, macOS, against a scratch copy of `src/` and `tests/` with the prototype
applied (`prototype.patch` beside this file).

## The refusal sites

`OverlayEngine.start` (`src/terrace/engine/overlay.py:137-193`) does, in order: create the state
directory and schema, build the stores, read the overlay row and create it when absent (`:146-148`),
`begin_mount` (`:149`), then the tier loop (`:150-184`), `_stage_bundle` for a `tar.gz` source
(`:185-186`), the root entry's stat and insert (`:187-191`), and `started = True`.

Every site the GOAL lists sits after `:149` and before `started = True`:

| Site | What raises | Registration left by the raise |
|---|---|---|
| `:154-156` | `S3Tier.from_spec`, or `attach_tier` → `_attach` → `read_marker`/`write_marker` (an unreachable store) | a first registration stays, with no marker (Q2) |
| `:162` | `EngineError('Source archive does not exist')` | none: before `enlist` |
| `:168-170` | `SpecDrift` from `enlist` (archive moved or rewritten) | none: `enlist` raises only on a known tier |
| `:175` | `EngineError('Source root does not exist')` | none: before `attach` |
| registry | `SpecDrift` from `register` | none: raised only for a known tier, after its transaction |
| `:182-183` | `EngineError('Tier … marker is …')` on a status that is not `OK` | a first registration stays (case D) |
| `:186` | anything in `_stage_bundle`: `source.stage()` (its intent rolled back), or the confirm (its intent left pending) | none new |
| `:188` | `self.source.stat('/')`, under the archive index lock for an archive source | none new |

`begin_mount` itself raises `CrashDetected` (or `LifecycleError` for a missing row) inside its own
transaction, which rolls back, so a raise there never changes the flag.

## `_attach` today (`src/terrace/state/registry.py:119-140`)

`register` commits the tier row and a zeroed `tier_usage` row in one transaction and reports `new`.
Then the marker is read: corrupt → `CORRUPT`; absent and known → `MISSING`; absent and new → write
the marker, `OK`; present → its status against (uuid, name, the tier's generation). Marker I/O runs
outside any SQLite transaction. Contracts a change must keep:

- A known tier is never re-marked: an absent marker on a registered tier reads `MISSING`
  (`tests/state/test_registry.py::test_attach_detects_evaporation`). This is what stops a wiped
  node-scope tier being silently re-adopted with its residency rows (§ 8).
- A foreign, corrupt, tier-mismatched or generation-mismatched marker is reported, never adopted
  (`test_attach_detects_foreign_and_corrupt`, `test_attach_detects_generation_mismatch`).
- The schema refuses to drop a tier row anything references: `tier_usage`, `residency`, `queue`,
  `intent` and `archive_index` reference `tier (name)`, and `PRAGMA foreign_keys = ON`
  (`state/db.py:96`). A registration made in the same call has only its `tier_usage` row.

## The lab

`repro.py` (cases A–D of the GOAL, engine-level, three-tier POSIX stack) on the base reproduced
the GOAL's table exactly: each case's second attempt raised `CrashDetected`, flag `mounted`.

With the prototype (the flag settled back in `start`; a first registration whose marker did not
read `OK` removed in `_attach`):

```
--- A   1 EngineError Tier 'tmp' marker is missing — audit required [ clean ]
        2 EngineError Tier 'tmp' marker is missing — audit required [ clean ]
--- B   1 EngineError Source root does not exist: <tmp>/project [ clean ]     2 OK
--- C   1 SpecDrift Tier 'tmp' was registered as (… scope=node); the spec now says (… scope=shared) [ clean ]     2 OK
--- D   1 EngineError Tier 'tmp' marker is foreign — audit required [ clean ]     2 OK
```

`r5.py`, a child process that runs `start` and kills itself with `SIGKILL`:

```
marker killed rc -9 -> CrashDetected ok      # right after the first Marker.write of a first-ever mount
bundle killed rc -9 -> CrashDetected ok      # at the head of ArchiveTier.stage, a tar.gz source
settle fails: EngineError Source root does not exist: … ['shutdown_state left mounted: disk I/O error']
after failed settle: CrashDetected (fail closed)
write fails: PermissionError denied           # the first Marker.write of tier 'tmp' raises
retry after write fix: OK ['project', 'scratch', 'tmp']
```

The prototype's full unit lane (less `tests/loop`, which needs `tools/` the scratch copy lacked):
945 passed in 31 s. Before the archive test below was changed, one test failed:
`tests/engine/test_archive_source.py::test_interrupted_bundle_count_is_recovered_at_restart`. It
raises inside the bundle's confirm, then settles the flag by hand, "as a recovering mount would";
with the fix the flag is already `clean`, so its `end_mount('clean')` raises `LifecycleError`. The
test's subject (the next start counts the bundle a lost confirm left uncounted) is unchanged: its
hand settle becomes an assertion that the flag reads `clean`. It is not one of the three tests R4
pins.

## What the lab shows the design relies on

- Setting the flag first and settling it back keeps every kill after `begin_mount` a crash: R5
  holds by construction, not by a list of points.
- A pending bundle intent behind a settled flag is safe: `_stage_bundle` settles its own pending
  pulls at the next start (`overlay.py:206-214`), which is what the archive test exercises.
- A settle that fails leaves `mounted` and the refusal's own message on the raise: the next start
  reads `CrashDetected`, today's behavior.

## R8: a mount that fails after the engine started (added 2026-12-18)

`Mount.start` (`src/terrace/fuse/mount.py:205-224`) takes the lock, calls `engine.start()` (releasing
the lock and re-raising if it raises), then writes the pidfile, builds both pumps and starts them, with
no handler. `r8.py` drives it with `tests/fuse/test_mount.py::make_mount`, first with
`_write_pidfile` raising `OSError(ENOSPC)`, then with `EvictionManager.start` raising; a second `Mount`
is tried with the cause kept, then the first object's lock is freed and a third tried with the cause
removed. On the base (`7731a84`):

```
pidfile 1: OSError [Errno 28] No space left on device | flag mounted | lock held True | pidfile False | engine started True | writeback alive False
pidfile 2: second attempt (cause still present): DatabaseLocked State locked by <host>:<pid> (<tmp>/state/lock)
pidfile 3: cause removed: CrashDetected Unclean shutdown detected (last mounted on <host>) — audit required
pump 1: RuntimeError can't start new thread | flag mounted | lock held True | pidfile True | engine started True | writeback alive True
pump 2: second attempt (cause still present): DatabaseLocked State locked by <host>:<pid> (<tmp>/state/lock)
pump 3: cause removed: CrashDetected Unclean shutdown detected (last mounted on <host>) — audit required
```

With the prototype (a second handler in `Mount.start`: `_stop_pumps`, `engine.abandon`, which stops
the transfers and calls the same `_settle` the engine's own handler calls, then the pidfile, then the
lock):

```
pidfile 1: OSError [Errno 28] No space left on device | flag clean | lock held False | pidfile False | engine started False | writeback alive False
pidfile 2: second attempt (cause still present): OSError [Errno 28] No space left on device
pidfile 3: cause removed: started            (then a drain: flag clean)
pump 1: RuntimeError can't start new thread | flag clean | lock held False | pidfile False | engine started False | writeback alive False
pump 2: second attempt (cause still present): RuntimeError can't start new thread
pump 3: cause removed: started            (then a drain: flag clean)
```

`r8b.py`, the pidfile case with `TransferPool.stop` raising as well: the original `OSError` with the
note `shutdown_state left mounted: transfers did not stop: pool stuck`, flag `mounted`, lock free, no
pidfile; the next start raises `CrashDetected`.

`abandon` is a new public engine method, and
`tests/engine/test_archive_readonly.py::test_every_public_engine_method_is_classified` fails until it
is added to `NON_MUTATING` (measured). With it there, the unit lane passed again (945, `tests/loop`
aside). Both `SIGKILL` probes still read `CrashDetected`.
