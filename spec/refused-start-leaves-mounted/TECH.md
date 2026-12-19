---
slug: refused-start-leaves-mounted
title: A refused mount leaves the overlay as it found it
kind: fix
appetite: small
status: in_review
branch: fix/refused-start-leaves-mounted
base: main
current_phase: done
last_updated: '2026-12-19'
phases:
- id: P1
  name: A start that does not become a mount puts the flag back; a refused first registration is forgotten
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  - R5
  - R6
  - R8
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: tools/lint.sh && uv run pytest -n auto -m unit && uv run pytest -m unit -q tests/engine/test_refused_start.py && uv run pytest -m unit -q tests/fuse/test_mount.py -k after_engine && uv run pytest -m unit -q tests/test_cli.py -k refused_mount && git diff --quiet HEAD -- tests/state/test_lifecycle.py tests/state/test_survival.py tests/engine/test_namespace.py && git diff --quiet origin/main...HEAD -- tests/state/test_lifecycle.py tests/state/test_survival.py tests/engine/test_namespace.py
- id: P2
  name: The foreground mount prints the refusal on every attempt
  status: done
  satisfies:
  - R7
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  verify: tools/lint.sh && uv run pytest -n auto -m unit && uv run pytest -m unit -q tests/test_cli.py -k refused_mount
review:
  last_reviewed_commit: a0b97e6b22004eb16b78bdadb9a0aaeef1fc2db4
  verdict: changes-requested
  blocked_reason: 'Review 1: R8 undo pins short (prior, order, interrupt; G1-G3) and section 8 over-claims the undo (G4)'
  cycle: 1
---

# TECH.md — A refused mount leaves the overlay as it found it

The **context engine and finite-state machine** for building this fix. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/{slug}/TECH.md`); the per-phase
checklists below are the work. `code-build` executes the next actionable phase, runs its
`verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** [`research/00-digest.md`](research/00-digest.md) + one brief; the prototype
  is [`research/prototype.patch`](research/prototype.patch).

## Frontmatter field reference

- `status` (top): `planned | in_progress | blocked | in_review | done` (`done` is stamped by
  `code-publish` after confirmation, just before landing — the terminal state of the retained record)
- `appetite`: `small | big` — caps phase count and build-iteration budget (circuit breaker).
- `branch`, `base`: the cycle's branch (prefix per GOAL `kind`, from the profile's `branches`) and the
  profile's `base`.
- phase `status`: `pending | in_progress | done | blocked`
- `satisfies`: GOAL R-IDs this phase delivers (traceability anchor for `code-review`).
  **Artifact-deliverable R-IDs.** Some requirements are met by a *committed document* — a research
  audit, a protocol doc, an assessment — not by CLI-observable behaviour. Attach such an R-ID to the
  phase that produces and commits the artifact, and give that phase a content `verify:`
  (`test -f …`, a `grep -q` for the sections that must exist) rather than forcing a CLI drive.
  **Say so in the phase body**, because it changes who can grade it: `code-review` blinds its reviewer
  to all of `spec/`, so an R-ID whose evidence lives there is graded by the *orchestrator*, not the
  blind reviewer. Naming it in `TECH.md` is what lets the review skill route it correctly instead of
  reporting an unverifiable requirement.
- `depends_on`: phase ids that must be `done` first (a phase is actionable only when met).
- `parallel`: `true` only for genuinely independent, non-coupled work (docs, tests, isolated leaf
  modules). Any phase touching the profile's `coupled core` is always `false`.
- `hammerable`: `false` marks a correctness/security phase that scope-hammering must **never** cut.
- `hill`: `uphill` (still figuring it out) → `crest` (unknowns resolved) → `downhill` (just
  executing). A phase stuck `uphill` across builds is a raised hand → escalate to the human.
- `attempts`: durable failed-verify counter (absent = 0), bumped by `set_phase.py --phase P<n>
  --record-attempt` on every red verify gate; `next_phase.py` warns at ≥3 — the circuit breaker
  runs on this file, not on session memory.
- `verify`: the exact command that proves the phase (prefer driving the real CLI, not just tests —
  wrap CLI drives in the profile's `throwaway environment` helper, `<helper> sh -c "…"`, so they hit
  a disposable instance, never the developer's real data). A gate carrying `$( )` or quoting the
  calling shell would mangle is set with `set_phase.py --verify-file PATH`, not `--verify`.
- `review.cycle`: completed review passes, auto-incremented by every `set_phase.py --verdict …`;
  REVIEW.md's "Cycle {n}" mirrors it and the ≤3-cycle bound is graded against it. `--verdict approved`
  also clears `review.blocked_reason` unless one is passed explicitly.

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches; that is the
  curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code and
  the `TECH.md` state change. The branch commit subject is code-build's (`$KB/skill/code-build.md` →
  Step 6), not restated here; branch commits are squashed away at `code-publish` per the profile's
  `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8),
  and every item the previous cycle's last phase carried for a project-level obligation (mpsearch's
  `## Times` quote, taken as `code-build` Step 4 says). A plan that drops one says why in `PLAN.md`.
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A CLI/feature change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the
  help text, docs, or generated files it names change **in the same commit**.

---

## Phase P1 — A start that does not become a mount puts the flag back; a refused first registration is forgotten
**Satisfies:** R1, R2, R3, R4, R5, R6, R8 · **Depends on:** —
**Goal:** every refusal of `OverlayEngine.start`, and every failure of `Mount.start` after the engine
started, leaves `shutdown_state` as it found it, through one settle routine; a refused first
registration is left unregistered; a kill during or after `start` still reads as a crash.

**The commit waits for the maintainer.** This phase's commit carries every `AGENTS.md` change the plan
makes, and its text needs the maintainer's approval first: the diff is `.local/plan/agents-md.diff` in
the cycle worktree (against `42bf58e`'s `AGENTS.md`, figures aside), and PLAN § 2 *Same-commit edits*
gives the same text. Tests and code may be written and the `verify:` run before that approval; the
commit is made only after it, with the approved text applied as approved and the figures measured.

Test first. Write the tests below before any source edit, run them on the base, and see them fail as
stated; then make the source change (PLAN § 2; `research/prototype.patch` is the measured prototype).

- [x] **Lead test, `tests/engine/test_refused_start.py`** (new module, `pytestmark = mark.unit`), a
  test parametrized over the GOAL's reproduction, cases A–D, on a three-tier POSIX stack from
  `build_spec(tmp_path, tiers=3)` with `/a.txt` seeded. A, B and C first start, open and release
  `/a.txt`, and stop `clean`; D is a first-ever start whose `tmp` root holds another overlay's marker.
  Then: A removes the `tmp` root (two attempts); B moves the source root away (attempt), then back
  (attempt); C changes `tmp`'s scope to `shared` (attempt), then back (attempt); D attempts, deletes
  the foreign marker, attempts. Assert per attempt: the exception class and message (A's second equal
  to its first, naming `'tmp'` and `missing`), the flag read from the database after each refusal
  (`clean`), and success where the GOAL's outcome says so (B, C and D's second attempt). On the base
  every case's second attempt raises `CrashDetected`: confirm it before the source change.
- [x] R1, prior states: a refusal after a stop `detached` leaves `detached`; a refusal on a first-ever
  start (no overlay row before the call; source root absent) leaves `clean`.
- [x] R2, D with its cause kept: two attempts with the foreign marker in place give the same class and
  message, and `tmp` is not registered after either (`engine.registry.get('tmp') is None` on a fresh
  engine's store, or a read of the `tier` table).
- [x] R5, in a child process as `tests/state/test_survival.py` runs one (`sys.executable -c`, the
  child `SIGKILL`s itself): (a) a first-ever start whose `Marker.write` is wrapped to kill the process
  right after the first marker lands; (b) a `tar.gz` source (`build_archive`, `archive_spec` from
  `tests/engine/test_archive_source.py`) whose `ArchiveTier.stage` kills the process on entry. After
  each, a start in the test process raises `CrashDetected`. Both pass on the base and must still pass.
- [x] R4: a child that starts the engine, reports readiness and is killed with `SIGKILL`; the next start
  raises `CrashDetected`. The three pinned tests (`tests/state/test_lifecycle.py:67`,
  `tests/state/test_survival.py:101`, `tests/engine/test_namespace.py:46`) are not edited; the
  `verify:` diffs their files against the base.
- [x] The settle that fails: with `Lifecycle.end_mount` patched to raise, a refused start (source root
  absent) raises the refusal itself (class and message), carries a note naming the settle's failure,
  and leaves `mounted`; restored, the next start raises `CrashDetected`.
- [x] `tests/state/test_registry.py`: a first `attach` refused by status (foreign marker) leaves no
  `tier` and no `tier_usage` row; a first `attach` whose `read` raises, and one whose `write` raises,
  re-raise that error and leave no row; a known tier whose marker vanished still reads `MISSING` and
  stays registered (the existing `test_attach_detects_evaporation` covers it; do not weaken it); a
  `_forget` whose delete raises is logged and the refusal stands.
- [x] **R8, lead test, `tests/fuse/test_mount.py::test_failure_after_engine_start_is_undone`**, written
  before any `mount.py` edit, with `make_mount` and the `mountpoint` fixture, parametrized over two
  causes: `Mount._write_pidfile` raising `OSError(errno.ENOSPC, …)` (the measured case first), and
  `EvictionManager.start` raising (the write-back pump already started). Assert after `start()` raises:
  the original class and message; the flag at its prior value (`clean`); `mount.engine.started` false;
  no pump alive; no pidfile; `mount.lock.held` false. Then a second `Mount` over the same spec with the
  cause kept raises the same class and message, never `CrashDetected` or `DatabaseLocked`; with the
  cause removed a third `start()` succeeds (`shutdown(Shutdown.DRAIN)` after it). On the base the
  first assertions fail (`mounted`, lock held, engine started; with the pump cause, the write-back pump
  alive and the pidfile present), and the second `Mount` is refused `DatabaseLocked`: confirm it before
  the source change.
- [x] R8, failing closed: `tests/fuse/test_mount.py::test_failure_after_engine_start_fails_closed`, the
  pidfile cause with `TransferPool.stop` also raising: the original exception, a note naming the
  transfers, the flag `mounted`, no pidfile, the lock free; the next `OverlayEngine.start` raises
  `CrashDetected`.
- [x] `tests/engine/test_archive_readonly.py`: add `abandon` to `NON_MUTATING`, beside `start` and
  `stop` (`test_every_public_engine_method_is_classified` fails until it is there; measured).
- [x] `tests/engine/test_archive_source.py`: `test_missing_archive_is_refused_at_start` and the moved
  and rewritten restart tests also assert the flag after the raise; in
  `test_interrupted_bundle_count_is_recovered_at_restart`, the hand settle
  (`first.lifecycle.end_mount('clean')` and its comment) becomes an assertion that the flag reads
  `clean`. It is the only edit to an existing test's steps; it fails `LifecycleError` once the fix
  lands, as measured.
- [x] Source, `src/terrace/engine/overlay.py`: in `start`, read the row before `begin_mount` (creating
  it as today) and keep its flag as `self._prior`; move everything after `begin_mount` into a helper
  and wrap the call in the handler PLAN § 2 gives, which calls `_settle(refusal)` and re-raises.
  `started = True` and the log line follow the handler. Add `_settle(refusal)` (the one settle routine:
  `end_mount(self._prior)`, a failure logged and noted on `refusal`, never raised) and
  `abandon(refusal)` (no-op unless started; `transfers.stop()`, then `_settle` only if that did not
  raise, else a note; `db.close()` and `started = False` in `finally`), as PLAN § 2 gives them.
- [x] Source, `src/terrace/fuse/mount.py` `start`: keep the handler around `engine.start()` as it is; put
  the pidfile write and the pumps' construction and start under a second handler that catches
  `BaseException` and, in this order, calls `_stop_pumps()`, `engine.abandon(refusal)` (both inside a
  `try` whose `except Exception` logs and notes), then in `finally` `_remove_pidfile()` and
  `lock.release()`, then re-raises the original. The docstring says what a failure leaves.
- [x] Amended at build (ruling, 2026-12-18): the handler around `engine.start()` in `Mount.start` catches
  `BaseException`, as the engine's handler and the second handler do, so an interrupt during the
  engine's start leaves the lock released. Lead test first,
  `tests/fuse/test_mount.py::test_interrupt_during_engine_start_releases_the_lock`: `_attach_stack`
  raising `KeyboardInterrupt` makes `Mount.start` raise it with the flag `clean`, no pidfile and the
  lock free (a following acquire succeeds); on the staged code the lock stayed held.
- [x] Source, `src/terrace/state/registry.py`: `_attach` as PLAN § 2 gives it; `_marker_status` is
  today's body moved verbatim, returning the status; `_forget` deletes `tier_usage` then `tier` in one
  `_atomic` transaction and logs, never raises. No other registry function changes.
- [x] `AGENTS.md`, same commit, after the maintainer's approval (above): apply
  `.local/plan/agents-md.diff` as approved (the § *Known open violations* row removed and the opening
  count to six; the new § 8 bullet and the `shutdown()` bullet's added sentences; the `_attach`,
  `engine/overlay.py — start, _settle, abandon` and `fuse/mount.py — start, …` rows of the long table
  and the two rows of the short list). If the approval changed the text, apply the approved text, not
  the draft. Then update every figure the phase moves, from this phase's run: § *Commands* (`1015 tests, ~85 s`),
  § *Repository map*'s `tests/` row (57 files, 1035 tests, 1015 `unit`, 20 `integration`), § *Conventions*'
  integration-gate line (`1015 deselected`), § *Verification* (`1015 unit tests in ~85 s serial, ~32 s`)
  and § *Code style*'s SPDX count (91 `.py` files; the new module makes it 92, and `tools/lint.sh`
  prints the count it checks).
- [x] Comments and docstrings name no spec id; comments state the constraint (set first so a kill is a
  crash; settled inside the engine so under the state lock), not the change.
- **Verify:** the frontmatter `verify:` (the full unit lane, then the new module by name, then the
  R8 tests by `-k after_engine`, then R4's three files unchanged against the base). Assert the reported pass count, not the exit code; stage by
  path per code-build Step 6.
- **Touches:** `src/terrace/engine/overlay.py`, `src/terrace/state/registry.py`,
  `src/terrace/fuse/mount.py`, `tests/engine/test_refused_start.py`, `tests/state/test_registry.py`,
  `tests/fuse/test_mount.py`, `tests/engine/test_archive_source.py`,
  `tests/engine/test_archive_readonly.py`, `AGENTS.md`.

### Review cycle 1 remediation (amended 2026-12-19)

Reopened for `REVIEW.md` cycle 1, G1–G4 (one class, G1–G3, R8's undo pinned only by its end state;
G4, § 8's "a step that fails is logged and the rest still run" false when the pidfile step failed).
`review.verdict` and `blocked_reason` stand until review cycle 2. The `verify:` is retuned to add
P2's CLI step (P1 is reopened below a done P2): the one combined run stands in for P2's `verify:`,
whose lint and unit steps it shares, and P2 stays done. The new tests carry `after_engine` in their
names, so the gate's `-k after_engine` step selects them.

- [x] The undo of a start that fails after the engine started, pinned over its whole domain in
  `tests/fuse/test_mount.py::test_failure_after_engine_start_undoes_in_order`: the five steps after
  the engine (the pidfile write, the write-back and eviction constructors, the write-back and eviction
  starts) × the prior flag (`clean`, `detached`, an overlay the start created) × the cause (`OSError`
  `ENOSPC`, `KeyboardInterrupt`), 30 cases. Each asserts the class and message, the undo order as
  recorded (pumps → transfers → flag → database → pidfile → lock), the flag back at its prior, no new
  worker thread alive, the lock free and no pidfile; then a second start with the cause kept raises
  the same class and message and leaves the same flag, and one without it starts.
- [x] `Mount.start`'s undo makes the § 8 sentence true by construction (G4): each step
  (`_stop_pumps`, `engine.abandon`, `_remove_pidfile`, `lock.release`) runs under its own guard
  against `BaseException`, so a failure, an interrupt included, is logged and noted on the original,
  the rest still run, the lock is released last, and the original is raised. The docstring says the
  same; the § 8 text is unchanged. Lead test first,
  `tests/fuse/test_mount.py::test_undo_step_failure_after_engine_start_lets_the_rest_run`, each step
  failing with an error and with an interrupt (8 cases): on the reviewed code all 8 failed, 7 on
  behaviour (the interrupt raised in place of the original, the lock held, the flag `mounted`, no
  note) and `engine-error` on the note's wording only, since that code already guarded `abandon`
  against an `Exception`.
- [x] A mutant sweep over `Mount.start`'s undo, `OverlayEngine.abandon`, `_settle` and the engine
  start's handler, every mutant against the full unit gate, each killed or recorded as equivalent
  with its reason (the clause table below names the killing tests).
- [x] Every `file:line` citation outside `spec/` that was right on `42bf58e` and that this branch
  moved is re-anchored: in place in `PLAN.md` and in this cycle's own note
  (`issues/daemonized-mount-first-run.md`, 2026-12-18); in landed seeds by a dated line beneath the
  cite (code-build Step 2.3), the historical text left as it was. Citations already wrong on the
  base are left alone.
- [x] `AGENTS.md`: the figures this round moves (§ *Commands*, § *Repository map*'s `tests/` row,
  § *Conventions*' integration-gate line, § *Verification*).

**Clause table.** Each `start` clause of `AGENTS.md` § 8's `shutdown()`/`start()` bullet, and the
test that fails when it is false (node ids in `tests/fuse/test_mount.py`; `[*]` is every case). The
last column names the mutants of the final sweep that make the clause false and that test kills.

| Clause | Test that fails when it is false | Mutants |
|---|---|---|
| `start()` orders lock → engine → pidfile → pumps | `test_second_mount_is_locked_out` (engine after the lock); `test_failure_after_engine_start_is_undone[pidfile]` (pidfile before the pumps) | O2; O1 |
| a failure after the engine started is undone: the pumps stopped, the engine abandoned, the pidfile removed, the lock released last, in that order | `test_failure_after_engine_start_undoes_in_order[*]` | M2, M4, M6, S1, S2, D1–D4, A7, A9 |
| the flag put back as `start` read it | `test_failure_after_engine_start_undoes_in_order[*-detached-*]`, `[*-created-*]` | M3, A1, A2, A3, E2 |
| so the settle commits under the lock | `test_failure_after_engine_start_undoes_in_order[*]` (`flag` recorded before `lock`) | M2 |
| a step that fails is logged | `test_undo_step_failure_after_engine_start_lets_the_rest_run[*]` | L1 |
| and the rest still run (an interrupt in a step included, the docstring's clause) | `test_undo_step_failure_after_engine_start_lets_the_rest_run[*-error]`; `[*-interrupt]` | G2, G3; G1 |
| the original exception is the one raised (a failed step noted on it, the docstring's clause) | `test_undo_step_failure_after_engine_start_lets_the_rest_run[*]`; `test_failure_after_engine_start_undoes_in_order[*-interrupt]` for an interrupt as the cause | G4, G5, G6; M10 |
| when the transfers do not stop, the flag stays `mounted` | `test_failure_after_engine_start_fails_closed` | A4, A5, A6 |

The sweep's script is `.local/refused-start-leaves-mounted/remediation1/sweep.py` (gitignored): 41
mutants over `Mount.start`, `OverlayEngine.abandon`, `_settle` and the engine start's handler, each
against the full unit gate. One survives, as an equivalent: A10 drops `abandon`'s `if not
self.started: return`, and the only caller, `Mount.start`, calls `abandon` only once `engine.start`
has returned, so the guard is never taken on a reachable path. Adding the log assertion (L1's
killer) was the last test change; the final sweep ran after it.

## Phase P2 — The foreground mount prints the refusal on every attempt
**Satisfies:** R7 · **Depends on:** P1
**Goal:** `terrace mount -f` refused at start exits non-zero with the engine's message, leaves no
pidfile and no lock, and says the same thing when run again with the cause present.

- [x] **Lead test, `tests/test_cli.py::test_refused_mount_reports_its_cause_each_time`**, with the
  `temp_site` fixture: write a two-tier spec file (POSIX source and stage, `state` under `tmp_path`;
  the TOML shape of `tests/fuse/conftest.py`) whose source root does not exist, make the mount point,
  and run `main(['mount', '-f', spec, mountpoint])` twice. Assert each time: a non-zero return code,
  `Source root does not exist` on stderr, no `CrashDetected` and no `Unclean shutdown`, no lock
  refusal (`DatabaseLocked`, `Lock already held`), and no `mount.pid` in the state directory. Run it on
  the base first: its second run prints `CrashDetected` and the test fails.
- [x] No source change is expected. If the test needs one, stop: R7 was to follow from P1. P2 makes
  no `AGENTS.md` text change beyond the figures, so its commit does not wait for an approval.
- [x] Drive the GOAL's CLI sequence once by hand through `tools/temp_site.sh` (a two-tier spec whose
  source root does not exist, run twice in the foreground) and quote the two output lines in the
  build report. No gate sees the terminal.
- [x] `AGENTS.md`: the same figures P1 updated (§ *Commands*, § *Repository map*'s `tests/` row,
  § *Conventions*' integration-gate line, § *Verification*), from this phase's run. No file is added,
  so the SPDX count holds.
- [x] **Deferral ledger.** Walk P1's and P2's bodies, the build commits after the plan's last commit
  and any `REVIEW.md` prose for "do not fix here", "known limitation", "follow-up" and the like; each
  needs an `issues/{slug}.md` and a `ROADMAP.md` entry (`AGENTS.md` § *Where deferred work goes*). Read
  entries, not headings, and skip the factory's own dated amendment lines. The GOAL's non-goal for a
  FUSE session that fails after `Mount.start` returned already has its home: the 2026-12-18 note in
  `issues/daemonized-mount-first-run.md`, whose ROADMAP entry stands.
- **Verify:** the frontmatter `verify:` (the full unit lane, then the CLI test by name). Assert the
  reported pass count; stage by path per code-build Step 6.
- **Touches:** `tests/test_cli.py`, `AGENTS.md`.

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` / `research/` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[{category}]` commit; stop and report.
