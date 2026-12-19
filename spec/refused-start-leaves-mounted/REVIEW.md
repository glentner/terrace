# REVIEW — A refused mount leaves the overlay as it found it

> Adversarial QA by `code-review`, run in an isolated context (a fresh subagent). The correctness pass
> grades the branch diff against [`GOAL.md`](GOAL.md) + the repo's `AGENTS.md` § Invariants **only**;
> it does not see `PLAN.md`/`TECH.md`. Every finding cites an **executed** command.

## Review cycle 1 — changes-requested (2026-12-18)

- **Reviewed commit:** `02efbca` (graded by the reviewer); `{sha}` pinned in `TECH.md` is `a0b97e6`,
  which adds only the two seeds below (`issues/`, `ROADMAP.md`) · **Base:** `main` @ `42bf58e`
- **Verdict:** changes-requested: 4 CONFIRMED (1 HIGH, 3 MEDIUM), 0 PLAUSIBLE, 0 DESIGN
- **Cycle:** 1 of ≤3 (`review.cycle` in `TECH.md`)
- **Mode:** a fresh blind pass over the full spec-excluded diff, one reviewer at xhigh. The diff
  touches the profile's coupled core (`registry.py`, `overlay.py`); `debate` was not requested.
  The sequential fallback did not run.
- Evidence: `.local/review1/` in the worktree (gitignored). The orchestrator's gates are in
  `gates/`, its re-runs in `orch/`, the reviewer's probes in `probes/` and logs in `logs/`.

### Verification run

Orchestrator, before the reviewer (`gates/gates.md`). No `remediation/` wrappers exist, so the
spec-held gates are the P1 and P2 `verify:` commands:

- `tools/lint.sh` → all five checks OK. A first run in the sandbox failed only because `uvx` could
  not reach the package index for ruff; it was re-run with the network and passed.
- `uv run pytest -n auto -m unit` → **1030 passed, 7 xfailed** (1037, matching § Verification).
- `pytest -m unit -q tests/engine/test_refused_start.py` → 12 passed.
- `pytest -m unit -q tests/fuse/test_mount.py -k after_engine` → 3 passed, 18 deselected.
- `pytest -m unit -q tests/test_cli.py -k refused_mount` → 1 passed, 12 deselected.
- `git diff --quiet` of `tests/state/test_lifecycle.py`, `tests/state/test_survival.py` and
  `tests/engine/test_namespace.py` against `HEAD` and against `origin/main...HEAD` → both exit 0.
  The three files run alone → 33 passed.
- Mutation: this cycle has no listed-mutant gate and no generated diff sweep, because no Python
  sweep tool has been chosen yet. That is a gap, not a pass. The reviewer planted mutants by hand
  (below).
- CI on `02efbca`: run 50437767673, success, as relayed by the foreman. Not read by this step.

Reviewer:

- `tools/lint.sh` → all checks passed. `uv run pytest -n auto -m unit` → 1030 passed, 7 xfailed,
  0 failed, 0 skipped, 0 errors. Collection gives 1057 tests (20 integration) and 58 test files,
  matching the new `AGENTS.md` figures. The "~80 s serial" figure was not measured.
- In-process drives over every refusal GOAL lists (`probes/refusal_matrix.py`, cases A–K) report 0
  unexpected results. The same probe on a base export reports 11 unexpected, `mounted` and
  `CrashDetected` among them. The new test file fails 9 of its 12 tests on base.
- SIGKILL drives (`probes/kill_gate.py`) cover R4 and R5.
- `Mount.start` undo drives (`probes/mount_undo.py`) cover 5 failure points × 2 priors.
- CLI drives go through `tools/temp_site.sh sh .local/review1/probes/cli_refusal.sh`: three causes,
  each run twice. Every attempt exits 5 with the engine's message, leaves no pidfile, leaves the lock
  free and leaves the flag `clean`.
- Hand-planted mutants M1–M10 (`probes/mutants.py`): M1, M5, M7, M8 and M9 were killed; M2, M3, M4,
  M6 and M10 survived.

Orchestrator sanity check (step 3, `orch/`):

- `git status --porcelain` is empty, and HEAD is still `02efbca` at hand-back.
- The sorted `uv pip freeze` of the project venv is identical to the fingerprint taken before the
  reviewer ran.
- Re-run against the full unit suite, all five survivors survive again (`orch/rerun-survivors-full.log`):
  M2, M3, M4, M6 and M10 each give 1030 passed, 7 xfailed. Every file was restored byte-exact, and the
  shasums of the three source files match before and after.
- Re-run with each survivor planted, `probes/survivors_vs_probe.py` shows the wrong behaviour every
  time (`orch/rerun-survivors-vs-probe.log`). Unmutated, `probes/mount_undo.py` gives 0 unexpected
  across all 10 runs (`orch/rerun-mount-undo-head.log`).
- O2 and O3 were re-run and reproduced (`orch/rerun-o2.log`, `orch/rerun-o3.log`), and so was O4
  (`orch/o4-order.log`).

### Requirement → evidence matrix

All rows were verified by the reviewer. This cycle has no artifact-deliverable R-IDs.

| R-ID | Implemented by | Verified how | Status |
|------|----------------|--------------|--------|
| R1 | `engine/overlay.py` `start`, `_settle` | `refusal_matrix.py` A–K: the prior flag (`clean`, `detached`, or `clean` for a created overlay) is left after every listed refusal, including an interrupt during the attach. The base control shows `mounted`. | ✅ |
| R2 | same | Same matrix: attempt 2 raises the same class and message, never `CrashDetected`. Marker refusals name the same tier and status. | ✅ |
| R3 | same | Same matrix: B, C, D, D2, D3, E, F, H, I and K start once the cause is removed (A stays refused, a non-goal). `test_refused_start_reports_its_cause_until_it_is_removed[*]` passes. At the CLI, R3 is ungraded: a successful CLI mount needs a live FUSE session, which this host has never run. | ✅ (engine) |
| R4 | unchanged gate | `kill_gate.py`: SIGKILL after the engine start returned, and after `Mount.start` returned; the next two starts both raise `CrashDetected`. The three pin files are unmodified and pass. | ✅ |
| R5 | flag set before the attach | `kill_gate.py`: a kill after the second marker write, on entry to the bundle pull, and after the pull before its confirm each leave `mounted`; the next starts raise `CrashDetected`. | ✅ |
| R6 | `state/registry.py` `_attach`, `_marker_status`, `_forget` | Matrix D, D2 and K: the refused tier is not left registered, and the retry succeeds without `MISSING`. M1 (forget a known tier too) is killed. S3 was not driven: K, a POSIX tier whose marker read raises, stands in for an unreachable store. | ✅ |
| R7 | P2, `fuse/mount.py` | `cli_refusal.sh` through `tools/temp_site.sh`: three causes, each run twice. Every attempt exits 5, prints the engine's message, leaves no pidfile and leaves the lock free. `test_refused_mount_reports_its_cause_each_time` passes. | ✅ |
| R8 | `fuse/mount.py` `start`, `engine/overlay.py` `abandon` | `mount_undo.py`: 5 failure points × priors `clean`/`detached`. The undo order is pumps → transfers → flag → db → pidfile → lock, the flag returns to its prior, and the retry raises the same class and message, then succeeds once the cause is removed. Behaviour is met, but the suite does not pin the prior, the order or the interrupt clause (G1–G3). The docstring and § 8 over-claim the undo (G4). | ❌ (pins, G1–G3; text, G4) |

Unmapped changes (possible scope creep): none of consequence.
- The `issues/daemonized-mount-first-run.md` note of 2026-12-18 is cited by name in GOAL's Non-goals.
- `_attach_stack`, `_marker_status` and `_forget` are support for R1 and R6.
- `abandon` was added to `NON_MUTATING` in `tests/engine/test_archive_readonly.py`.
- The `AGENTS.md` counts changed.

### Findings

**One class, G1–G3:** R8's undo is pinned only by its end state, from a `clean` prior, with an
`Exception` cause. Each survivor breaks a clause R8 names on reachable input, so under the mutation
rule (`method/mutation-testing.md` § When a review is done: "a leak the R-ID names is a finding") each
is CONFIRMED. G4 is a separate class. None is `second of class`: this is the cycle's first review.

#### G4 [HIGH/CONFIRMED] § 8 and the `Mount.start` docstring promise an undo the code does not give when the pidfile step fails
- **Where:** `src/terrace/fuse/mount.py:231-241`. The `finally:` runs `self._remove_pidfile()` and
  then `self.lock.release()`, unguarded. The text is the `Mount.start` docstring (`:206-217`) and
  `AGENTS.md` § Invariants § 8, the `shutdown()`/`start()` bullet: "A step that fails is logged and the
  rest still run, and the original exception is the one raised." This diff wrote both.
- **Failure scenario:** after the engine started, the pidfile write fails and its removal fails too.
  `lock.release()` is skipped. The removal's `PermissionError` is raised, with the original
  `IsADirectoryError` only as its context. A second in-process `Mount.start` raises `DatabaseLocked`.
- **Evidence:** `uv run python .local/review1/probes/undo_pidfile_step_fails.py`, with `state/mount.pid`
  made a directory, prints `raised: PermissionError … its context: IsADirectoryError …`,
  `lock held after the failed start: True; … flag: clean`, and
  `second Mount.start in the same process: DatabaseLocked`. Reproduced by the orchestrator
  (`orch/rerun-o2.log`).
- **Grading (orchestrator):** the reviewer reported this as O2, an observation out of Scope by reach.
  The behaviour is reach-limited: only a constructed input reaches it. The lock is an `flock`, so the
  process exit frees it; the flag settles `clean`; and every retry gives the same `PermissionError`.
  It loses no data, weakens no security and takes no service down, so the behaviour alone would be
  seeded. The sentence is another matter. It is a universal claim in § Invariants, about a mechanism
  this diff introduced, and it is false. That is the rubric's Scope 5, operating-manual drift.
  Severity HIGH by the rubric's letter ("stale text in § Invariants"). It could be argued MEDIUM
  because the claim over-states rather than narrows what later reviews check. Left to the foreman's
  ruling.
- **Touches:** R8 (its undo); § Invariants § 8.

#### G1 [MEDIUM/CONFIRMED] R8's "flag back at the value the engine read" is pinned only for a `clean` prior
- **Where:** `src/terrace/engine/overlay.py:233-234` (`abandon`: `else: self._settle(refusal)`). The
  missing pin belongs with the `Mount.start` tests in `tests/fuse/test_mount.py`.
- **Failure scenario:** mutant M3 (`self._settle(refusal)` → `self.lifecycle.end_mount('clean')`)
  passes the whole unit suite. Under it, a `Mount.start` from a `detached` prior whose pidfile write
  fails with `ENOSPC` leaves `clean`: a false promise that the source is final, just after a detach.
- **Evidence:** `RSLM_ONLY='M3' RSLM_FULL=1 python3 .local/review1/probes/mutants.py` gives
  `SURVIVED (1030 passed, 7 xfailed)`. `survivors_vs_probe.py` under M3 shows unexpected results at
  all five failure points from `detached`. Unmutated, it leaves `detached`. The engine twin, M7, is
  killed by `test_refused_start_leaves_the_flag_it_found[detached]`.
- **Touches:** R8.

#### G2 [MEDIUM/CONFIRMED] R8's "in that order" is not pinned
- **Where:** `src/terrace/fuse/mount.py:231-241`.
- **Failure scenario:** these mutants each pass the whole unit suite:
  - M2 releases the lock before `abandon`, so the settle commits after the lock is released (§ 8 and
    the `fuse/mount.py — start` gate row say it must not);
  - M4 removes the pidfile before `abandon`;
  - M6 stops the pumps after `abandon`.
- **Evidence:** `RSLM_ONLY='M2,M4,M6' RSLM_FULL=1 python3 .local/review1/probes/mutants.py` gives
  SURVIVED ×3. The undo order recorded under each:
  - unmutated: `['pumps','transfers','flag','db','pidfile','lock']`;
  - M2: `['pumps','lock','transfers','flag',…]`;
  - M4: `['pumps','pidfile','transfers',…]`;
  - M6: `['transfers','flag','db','pumps',…]`.

  The tests assert only the final state, which every reorder leaves the same.
- **Touches:** R8.

#### G3 [MEDIUM/CONFIRMED] R8's "any exception" is not pinned for an interrupt after the engine started
- **Where:** `src/terrace/fuse/mount.py:231` (`except BaseException as refusal`).
- **Failure scenario:** M10 narrows that line to `except Exception`. A `KeyboardInterrupt` in the
  pidfile step (Ctrl-C during a foreground start) then leaves the flag `mounted`, the engine started
  and the lock held, and no undo runs.
- **Evidence:** `RSLM_ONLY='M10' RSLM_FULL=1 …mutants.py` gives SURVIVED. `survivors_vs_probe.py`
  under M10 shows the result above. Only the interrupt during the engine's own start is pinned
  (`test_interrupt_during_engine_start_releases_the_lock`, which kills M9). R8's wording ("any
  exception") reaches an interrupt, so this is a finding, not a deeper layer.
- **Touches:** R8.

### Routing to build

The routing goes to `code terrace build`, reopening P1, as the class, never as the three mutants.

- **G1–G3, the property:** when `Mount.start` fails after `OverlayEngine.start` returned, the suite
  pins every clause of R8.
  - The domain to pin is each failure point after the engine started: the pidfile write, the
    write-back constructor, the eviction constructor, the write-back start and the eviction start.
  - Cross those with each prior a start can read without refusing (`clean`, `detached`, and an
    overlay the start created) and with each cause class (`Exception`, and a `BaseException` such as
    `KeyboardInterrupt`).
  - Assert the flag equals the prior and the order is pumps → engine abandoned (transfers, flag,
    database) → pidfile → lock. Assert the lock is free and the pidfile gone, then the retry: the
    same class and message while the cause is present, and success once it is removed.
  - `probes/mount_undo.py` is a probe of exactly this, and the probe check for this routing: on this
    host it observes the order and the prior on all ten failure-point × prior runs, and under each
    survivor it shows a difference.
- **G1–G3, the sweep:** after the pins land, run a mutant sweep over every decision in
  `Mount.start`'s post-engine block and in `OverlayEngine.abandon` and `_settle`. Families:
  - swap each adjacent pair of undo steps;
  - drop each step;
  - replace each settle value with each constant flag;
  - narrow each `except BaseException` to `Exception`;
  - narrow each `except Exception` that guards a step.

  Run each mutant against the full unit gate, and record every equivalent mutant with the reason.
  These are unit tests, runnable on macOS, so the profile's no-skip and lane rules are met. The
  § Verification and § Conventions test counts move in the same commit as the tests.
- **G4, the property, both ways:** the undo's text and its behaviour agree. The preferred fix makes
  the text true. After a post-engine failure in `Mount.start`, whichever undo step fails:
  - the state lock is released;
  - the original exception is the one raised, with a failed step noted on it;
  - and the flag keeps the settle's result.

  The domain is each step failing: `_stop_pumps`, `abandon`, `_remove_pidfile`, `lock.release`. Pin
  each with a test like `probes/undo_pidfile_step_fails.py`. If the build instead narrows the
  sentence, it must name exactly which step can cut the undo short, in both the docstring and § 8.
  Either way, § 8's sentence and the code are re-read against each other in the same commit.
- **Re-anchoring (O1, a build step, not a finding):** every `file:line` citation in a repository
  document outside `spec/` that was right on `42bf58e` and that this branch moved is re-anchored to
  the landing tree. These are citations into `src/terrace/fuse/mount.py` above all, and also
  `engine/overlay.py` and `state/registry.py`. The reviewer's list:
  - `issues/daemonized-mount-first-run.md` lines 22–25, 36, 109, and 121, the line this diff added
    (it cites `mount.py:345-347`, now at `:363-365`);
  - `issues/audit-command.md:34`;
  - `issues/busy-mount-point-shutdown.md:17,21,22`;
  - `issues/hpc-deployment.md:39,40,43`;
  - `issues/control-channel-and-status.md:36,46`.

  `probes/moved_citations.py` (`logs/moved_citations.log`) lists candidates by line content, and
  includes citations already wrong on base. The builder checks each against the sentence that cites
  it, and fixes only those this branch moved.

### Out of Scope and observations

- **O2:** promoted to G4 (above).
- **O3, out of Scope by the GOAL (Non-goals; Q2):** a first-ever start over a truncated ZIP is
  refused with `BadZipFile` and settled `clean`. `enlist` had already recorded the truncated file's
  signature, so the whole archive is then refused as `SpecDrift`. Reproduced
  (`probes/corrupt_archive_first_start.py`, `orch/rerun-o3.log`). Seeded:
  [`issues/refused-archive-first-start.md`](../../issues/refused-archive-first-start.md), with its
  `ROADMAP.md` entry at the end of *Queued: a first mount on a cluster*, pending the maintainer's
  order.
- **O4, pre-existing test collection:** some explicit file lists lose `tests/engine/conftest.py`'s
  fixtures for the last engine file: 124 passed, 17 errors, `fixture 'engine' not found`
  (`orch/o4-order.log`). The same files with `test_namespace.py` first give 141 passed. The
  reviewer's run on a base export reproduced it. Seeded:
  [`issues/test-file-list-loses-fixtures.md`](../../issues/test-file-list-loses-fixtures.md), with
  its `ROADMAP.md` entry.
- **Reviewer conduct:** the reviewer ran `git show HEAD:src/terrace/fuse/mount.py` and
  `git show origin/main:…` once, to read file contents. The prompt bans `git show` outright, but this
  form prints no commit body. The reviewer re-derived the evidence from the worktree and the base
  export. Blindness is intact.
- **Seeded coverage observations:** none.

### Human-gate triggers

Triggered. Every finding cites a function on § Invariants § *High-blast-radius paths*:
- G1 cites `engine/overlay.py` — `abandon`;
- G2, G3 and G4 cite `fuse/mount.py` — `start`.

The gate keys on the cited file, whatever the fix touches. The fixes for G1–G3 are test-only; G4's
fix is in `fuse/mount.py` `start`, or in the § 8 text. Sign-off is required before publish, and it is
recorded here when given.

### Optional completeness sub-pass

Not requested.
