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

## Review cycle 2 — changes-requested (2026-12-19)

- **Reviewed commit:** `bc3096e`, graded by the reviewer. The `{sha}` pinned in `TECH.md` is `dc56191`,
  which adds only the two seeds below (`issues/`, `ROADMAP.md`). **Base:** `main` @ `42bf58e`.
- **Verdict:** changes-requested. 1 CONFIRMED (HIGH), 0 PLAUSIBLE, 0 DESIGN. H1 is **second of class:
  G4**, so a **design ruling is pending** before any remediation round.
- **Cycle:** 2 of ≤3 (`review.cycle` in `TECH.md`).
- **Mode:** the default, a fresh blind pass over the full spec-excluded diff. One reviewer ran at
  xhigh. Its prompt listed the cycle-1 findings by headline and class only, without routing.
  `debate` was not requested. The sequential fallback did not run.
- **Evidence:** `.local/review2/` in the worktree (gitignored).
  - The orchestrator's gates are in `gates/`, the clause-table check in `clause/`, and its re-runs
    and sanity check in `orch/`.
  - The reviewer's probes are in `probes/` and its logs in `logs/`.

### Verification run

**Orchestrator, before the reviewer** (`gates/gates.md`). No `remediation/` wrappers exist, so the
spec-held gate is P1's `verify:`, run in full. The remediation round retuned it to include P2's CLI
step.

- **Contract drift: none.** Every GOAL commit on the branch comes before the first build commit.
  GOAL is byte-identical to review 1's input.
- `tools/lint.sh` → all five checks OK; SPDX on 92 files.
- `uv run pytest -n auto -m unit` → **1068 passed, 7 xfailed**. That is 1075, matching every
  `AGENTS.md` figure.
- The narrowed steps:
  - `tests/engine/test_refused_start.py` → 12 passed;
  - `tests/fuse/test_mount.py -k after_engine` → 41 passed, 18 deselected;
  - `tests/test_cli.py -k refused_mount` → 1 passed.
- The three R4 pin files: unchanged against `HEAD` and against `origin/main...HEAD`, and 33 passed
  when run alone.
- **Mutation:** this cycle has no listed-mutant gate in `spec/` and no generated diff sweep. That is
  a gap, not a pass. The build's own sweep is build evidence, not a spec-held gate, and was not
  given to the reviewer.
- **CI on `bc3096e`:** run 50512870092, success, as relayed by the foreman. Not read by this step.

**Reviewer.**

- **Lint and unit:** `tools/lint.sh` is green. `uv run pytest -n auto -m unit` gives 1068 passed,
  7 xfailed, 0 failed, 0 skipped. Run serially, it gives the same counts in 79 s.
- **Collection:** 1095 tests: 1075 unit and 20 integration, over 58 test files. This matches
  `AGENTS.md`.
- **In-process probes (`p1`, `p2`, `p8`):** each ran on a HEAD export and a base export, and every
  base run reproduces the defect. They cover:
  - every refusal the GOAL lists;
  - cases A–D;
  - R8's 45 combinations: 5 failure points × 3 causes × 3 priors.

  `p8` records the undo order at the primitives (pump stop, pool stop, the SQLite trace of the flag's
  `UPDATE` and its commit, the database close, the pidfile unlink, `flock(LOCK_UN)`).
- **Other drives:** the SIGKILL probe (`p3`) covers R4 and R5. CLI drives (`p4_cli.sh`) went through
  `tools/temp_site.sh`.
- **Mutants:** 26 planted by hand in HEAD exports (`p5`). 24 were killed. M16 and M28b survived
  (O2 below).

**Orchestrator sanity check (step 3, `orch/`).**

- `git status --porcelain` is empty, HEAD was still `bc3096e` at hand-back, and the sorted
  `uv pip freeze` matches the fingerprint taken before the reviewer ran.
- **H1 reproduced** on a HEAD export whose `src/` is identical to the worktree:
  - `orch/rerun-p10.log`: the engine-tail and mount-tail windows, as the reviewer reported.
  - `orch/rerun-p7.log`: `abandon` raising `KeyboardInterrupt` with no note, and the same interrupt
    through `Mount.start` ending in the original `OSError`, a note, the lock free, the flag
    `mounted`.
- **M16 and M28b re-run** in an export that keeps `spec/` (`clause/logs-batch3.txt`). Both survive
  the full unit lane: 1068 passed, 7 xfailed. The reviewer's one failure under M28b,
  `tests/loop/test_support.py`, came from its export leaving out `spec/`. It is not a kill, as the
  reviewer said.

### Review 1 findings, re-verified by the orchestrator

`orch/review1-rerun.md`. Review 1's recorded probes were re-run at `bc3096e`. **G1–G4 are all
closed.**

- **G4:** `.local/review1/probes/undo_pidfile_step_fails.py` now raises the original
  `IsADirectoryError` with the note `pidfile not undone: PermissionError(…)`. The lock is free and
  the flag `clean`. A second start raises the same `IsADirectoryError`, not `DatabaseLocked`
  (`orch/rerun-g4-undo-pidfile.log`).
- **G1–G3:**
  - `.local/review1/probes/mount_undo.py` gives `unexpected: []` over all 10 runs
    (`orch/rerun-mount-undo-head.log`).
  - The survivors' recorded anchors for M2, M4, M6 and M10 are gone at HEAD, because the undo is now
    a loop; M3's is unchanged. Each was re-expressed on HEAD and run against the full unit lane in
    an export (`clause/mutants.py`). All are killed:

    | Mutant | Killed by |
    |---|---|
    | M2 | 30 tests |
    | M3 | 10 tests |
    | M4 | 30 tests |
    | M6 | 30 tests |
    | M10 | 15 tests |

### Clause-table check (orchestrator, from `TECH.md` P1)

`clause/result.md`. The P1 clause table sets each `start` clause of `AGENTS.md` § Invariants § 8's
`shutdown()`/`start()` bullet against the test that fails when that clause is false.

- **Coverage:** the table's eight rows cover the bullet's eight `start` clauses as they read at HEAD:
  1. the start order;
  2. the undo in order, through `abandon`;
  3. the flag put back as `start` read it;
  4. the settle under the lock;
  5. a failed step is logged;
  6. the rest still run;
  7. the original exception is the one raised;
  8. the flag stays `mounted` when the transfers do not stop.
- **Mutants:** 15 were planted one at a time in a HEAD export. Each ran against the full unit lane
  and was restored byte-exact, with the sha1 checked after each. All are killed, each by the test
  the table names:
  - **The order** (pidfile before abandon; lock before pidfile; lock before abandon; pumps after
    abandon): `test_failure_after_engine_start_undoes_in_order[*]`, 30 cases each.
  - **"The rest still run":**
    - the undo stopping at its first failed step: `lets_the_rest_run[pumps|engine|pidfile-*]`. The
      lock goes last, so the mutant changes nothing there;
    - the step guard narrowed to `Exception`: `lets_the_rest_run[*-interrupt]`.
  - **"The original exception is the one raised":**
    - the last failed step raised in its place: `lets_the_rest_run[*]`;
    - the outer guard narrowed to `Exception`: `undoes_in_order[*-interrupt]`.
  - **"The flag stays `mounted`"** (settle even when the transfers did not stop):
    `test_failure_after_engine_start_fails_closed`.
  - **The other clauses:**
    - the log dropped: `lets_the_rest_run[*]`;
    - engine before lock: `test_second_mount_is_locked_out`;
    - pumps before pidfile: `test_failure_after_engine_start_is_undone[pidfile]`;
    - `_settle` writing `clean`: `[*-detached-*]` and `test_refused_start_leaves_the_flag_it_found[detached]`.
- **Gap, in naming only (routed below).** Row 1 names a test for lock → engine and one for
  pidfile → pumps, but none for engine → pidfile. The mutant that writes the pidfile before the
  engine starts is killed by 18 tests, among them
  `test_interrupt_during_engine_start_releases_the_lock` and
  `test_refused_mount_reports_its_cause_each_time`. So the clause is pinned; the table under-names it.
- **Docstrings:**
  - **`Mount.start`** agrees with § 8 and with the table. It adds "or the engine was not abandoned"
    to the stays-`mounted` clause. That is true, and pinned by `lets_the_rest_run[engine-*]`, but
    the table does not name it.
  - **`OverlayEngine.abandon`** agrees on the order and on stuck transfers. It does not agree on
    "every failure is noted on `refusal`, never raised over it":
    `clause/abandon_docstring_probe.py` shows `abandon` raising, with no note, on an interrupt in
    `TransferPool.stop`, an interrupt in the settle's `end_mount`, and a `RuntimeError` from
    `Database.close`.

    This is the same claim as the reviewer's H1 (its `p7` part 2), so it is folded into H1. The
    probe adds one instance H1 does not have: `Database.close` raising an ordinary `Exception`.

### Requirement → evidence matrix

All rows were verified by the reviewer, and none was graded by the orchestrator: this cycle has no
artifact-deliverable R-IDs.

| R-ID | Implemented by | Verified how | Status |
|------|----------------|--------------|--------|
| R1 | `engine/overlay.py` `start`, `_settle` | `p1_cases` and `p2_refusals` cover every refusal the Problem lists, an interrupt during a marker write included. Each leaves the prior flag. Q4's failed settle is pinned and passes. | ✅, except an interrupt in the one-call tail window after the attach (H1, O1) |
| R2 | same | The same probes: attempts 2 and 3 repeat the class and message, never `CrashDetected`. | ✅ |
| R3 | same | B, C, the archive put back, the bundle pull and the stat working again, S3 reachable: each next start goes ahead. | ✅ |
| R4 | the gate, unchanged | `p3_kill`: SIGKILL after an engine start and after a full `Mount.start` gives `CrashDetected` twice. The three pin files are unmodified and pass (33 passed). | ✅ |
| R5 | the flag set before the attach | `p3_kill`: a kill after the first marker, after the second, on entry to the bundle pull and mid-pull. Each leaves `mounted`, then `CrashDetected`. | ✅ |
| R6 | `state/registry.py` `_attach`, `_forget` | `p1` D, D', D2, and S3 unreachable on a first registration: each starts once the cause is removed, never `missing`. | ✅ |
| R7 | P2, `fuse/mount.py` | `p4_cli.sh` through `tools/temp_site.sh`, two causes, three attempts each. Every attempt exits 5 with the engine's message, leaves no pidfile, leaves the lock free and leaves the flag `clean`. A successful CLI mount needs FUSE and is ungraded. | ✅ |
| R8 | `fuse/mount.py` `start`, `engine/overlay.py` `abandon` | `p8_mount_undo`: 45 of 45 combinations in order at the primitives. The suite now pins the prior, the order and the interrupt (G1–G3 closed). | ✅, except an interrupt in `Mount.start`'s one-call tail window (H1, O1) |

**Unmapped changes:** none that block.
- The 2026-12-19 re-anchoring notes in 16 seeds and four `PLAN.md` citations: a build step routed by
  review 1.
- The cycle-1 seeds.
- The `AGENTS.md` figures and the high-blast-radius rows. Those rows only widen the list.
- `abandon` added to `NON_MUTATING`.

### Findings

#### H1 [HIGH/CONFIRMED] Text on the settle and the undo claims more than the code does for an interrupt (second of class: G4)

- **Where the text overclaims** (all written by this diff):
  - `AGENTS.md:613-615`, § 8: "on any raise after that, `_settle` puts the flag back".
  - `src/terrace/engine/overlay.py:139-140`, the `start` docstring: "A raise after `begin_mount`
    puts `shutdown_state` back".
  - `src/terrace/fuse/mount.py:209-214`, the `Mount.start` docstring: "Releases the lock if the
    engine fails to start, an interrupt included (the engine has put its flag back)", and "A failure
    after the engine started is undone in this order…".
  - `src/terrace/engine/overlay.py:222-224`, the `abandon` docstring: "every failure is noted on
    `refusal`, never raised over it".
  - `src/terrace/state/registry.py:157`, the `_forget` docstring: "never raised over a refusal".
    This one is by reading: `_forget` catches only `Exception`.
- **Where the code doesn't match:**
  - The engine's closing `log.info` (`overlay.py:160-161`, after `self.started = True`) sits
    outside the settle's `try`.
  - `Mount.start`'s closing `log.info` (`mount.py:244`) sits outside the undo's `try`.
  - `abandon`, `_settle` and `_forget` guard only `Exception`.
- **Failure scenario.** An interrupt at either tail call escapes every handler:
  - **Engine tail:** `Mount.start` raises `KeyboardInterrupt`. The flag stays `mounted`, the engine
    is left started, the lock is freed, and the next start raises `CrashDetected`.
  - **Mount tail:** the flag stays `mounted`, the lock is held, the pidfile is left and both pumps
    are alive. Once the process exits, the pidfile points at a dead process.
  - **`abandon` called directly:** with an interrupt in `TransferPool.stop` or in the settle,
    `abandon` raises with no note on the refusal. A `Database.close` failure, an ordinary
    `Exception`, does the same.
- **What holds:** through `Mount.start`, `abandon`'s only caller, the undo's per-step guard catches
  each of these. The original is raised with `engine not undone: …` noted, the lock and pidfile are
  let go, and the flag fails closed to `mounted`.
- **Evidence:**
  - `PYTHONPATH=<export>/src $TMPDIR/venv-asp/bin/python .local/review2/probes/p10_tail_window.py`
    (`logs/p10_tail_window.log`; reproduced in `orch/rerun-p10.log`).
  - `…/probes/p7_claims.py` part 2 (`logs/p7_claims.log`, `orch/rerun-p7.log`).
  - `clause/abandon_docstring_probe.py` (`clause/abandon_docstring_probe.log`).
- **Grading (orchestrator).**
  - **The reviewer graded it LOW:** every counterexample needs an interrupt (logging swallows an
    ordinary exception), the tail windows are one log call wide, and the outcome fails closed, which
    Q4 accepts.
  - **The orchestrator grades it HIGH by the rubric's letter,** as it graded G4: "operating-manual
    drift that degrades a gate: stale text in § Invariants". The § 8 sentence is a universal claim
    this diff wrote, and it is false. The orchestrator's probe adds `Database.close`, an ordinary
    `Exception` that `abandon`'s docstring also mis-states. That weakens "interrupt-only".
  - **The case for MEDIUM or LOW:** the claim over-states rather than narrows what later reviews
    check, and every behavioural counterexample is reach-limited.
  - Left to the foreman's ruling with Geoffrey.
- **Second of class: G4.** G4's class is text that describes the undo (an § Invariants sentence, a
  docstring) claiming more than the code does. H1 is that class again: other windows and other
  helpers of the same undo and settle. The reviewer flagged it as a candidate. It blocks, and the
  foreman's gate stops for a design ruling before any remediation round.
- **Touches:** R1 and R8 (their "any exception"); § Invariants § 8.

### Routing to build — pending the design ruling

No route is settled. **The foreman takes the class to Geoffrey.** The property, both ways: the text
on the start's settle and undo, and what the code does, agree for every exception that can reach
them, an interrupt included.

- **(a) By construction: make the text true.**
  - Move each tail call inside its guarded span, or before `self.started = True` and before
    `Mount.start` leaves its `try`. That covers the engine's closing `log.info` and `Mount.start`'s.
  - Have `abandon`, `_settle` and `_forget` guard `BaseException`, `Database.close` included, and
    note each failure on the refusal instead of raising it. This is what the § 8 sentence and the
    `Mount.start` docstring already claim.
  - The domain to pin:
    - an interrupt in each tail window;
    - an interrupt and an error in each step of `abandon` (the transfers, the settle, the close);
    - an interrupt in `_settle`'s write, which kills the surviving M16;
    - an interrupt in `_forget`.

    Then sweep every handler in `start`, `_settle`, `abandon`, `_forget` and `Mount.start` with
    `Exception`↔`BaseException` swaps and tail-call moves.
  - This closes O1's behaviour as well.
  - Cost: small code changes in three gated files, and their tests.
- **(b) Narrow the text.**
  - § 8, the `start`, `Mount.start`, `abandon` and `_forget` docstrings each name exactly which
    exceptions, and which windows, the settle and the undo cover.
  - Cost: documentation only.
  - O1 stays as behaviour. R1's and R8's "any exception" literally reach an interrupt: review 1's
    G3 read R8 that way. So under (b), O1 needs a seed as reach-limited, or a GOAL clarification.
- **With either option, the same round:**
  - **Clause-table naming gap:** row 1 names a test for engine → pidfile. A good fit is
    `test_interrupt_during_engine_start_releases_the_lock`, which asserts no pidfile after an engine
    refusal. Each docstring clause the table leaves unnamed is added beside its row: "or the engine
    was not abandoned" is pinned by `lets_the_rest_run[engine-*]`.
  - **The seeded coverage observations below:** the round either pins them or files them as seeds.

### Out of Scope and observations

- **O1 (reviewer), the behaviour beneath H1:** an interrupt in the engine's or `Mount.start`'s
  closing `log.info` breaks R1's or R8's "any exception" literally. It stays with H1 and is not
  seeded separately: option (a) closes it, and under option (b) the ruling decides its home.
- **O2 (reviewer), two surviving mutants.** Both survive the full unit lane, as reproduced by the
  orchestrator in an export that keeps `spec/`. Each is a seeded coverage observation, not a
  finding, under `method/mutation-testing.md` § When a review is done.
  - **M28b:** on an ordinary engine refusal, the lock is released only for an interrupt.
    - It breaks no R-ID's stated check on reachable input. R7's "a following attempt is not refused
      for the lock" holds under the mutant: `test_refused_mount_reports_its_cause_each_time` runs
      the CLI twice in one process and passes, and a refused CLI process exits, which drops the
      `flock`. R8 covers only failures after the engine started.
    - It is the same family as G1–G3: the start's undo pinned only by its end state. Because it is
      not a finding, it is not marked second of class.
    - Coverage observation: no in-process test pins the lock release on an ordinary engine refusal,
      and base had none either.
  - **M16:** `_settle` catching `BaseException` survives. It differs only for an interrupt inside
    the settle's own write. Under H1 option (a) it becomes the fix and gets a killing pin; under
    option (b) it is a coverage observation.
- **O3 (reviewer):** `_attach_stack` is a new symbol holding the attach, the marker refusal, the
  bundle pull and the root stat. Neither region table names it. Not a finding:
  - the human gate is keyed by file, and `engine/overlay.py` is on it;
  - `start` was not named on base, so no named, gated code moved without the list widening;
  - the new `start` row's span covers `_attach_stack` through the call.

  The remediation round may widen the row to name it; the list only widens.
- **O4 (reviewer), out of Scope, pre-existing:** four `engine/overlay.py` citations in `PLAN.md`'s
  rulings table were wrong on `42bf58e` (Rulings B and C `:1521`, K `:401` and `:1557`, L `:357`).
  The orchestrator checked each with `git show 42bf58e:…`. Seeded:
  [`issues/plan-ruling-citations-stale.md`](../../issues/plan-ruling-citations-stale.md), with its
  `ROADMAP.md` entry.
- **O5 (reviewer):** no finding. All 44 "X above is Y" pairs and 8 new citations hold. The two
  cycle-1 seeds' measured claims reproduce at HEAD.
- **O6 (reviewer), out of Scope, pre-existing:** an engine refused under `Mount.start` keeps its
  database connection open; no worker thread is left. Measured by the orchestrator:
  `orch/o6_refused_engine_leaves_open.py` → `orch/o6.log`, one open connection. Seeded:
  [`issues/refused-engine-start-leaves-connection-open.md`](../../issues/refused-engine-start-leaves-connection-open.md),
  with its `ROADMAP.md` entry.
- **Seeded coverage observations:** M28b, and M16 if option (b) is taken. On this changes-requested
  verdict, the remediating round pins or files them.
- **Reviewer conduct:**
  - Its mutants ran in exports, never in `$WT`, and it ran no `uv run` from an export.
  - Its HEAD export followed the prompt's `':(exclude)spec/'`, which drops a file
    `tests/loop/test_support.py` reads. That one test failed on every mutant and on the unmutated
    export alike. The reviewer controlled for it.
  - Blindness is intact.

### Human-gate triggers

**Triggered.** H1 cites functions on § Invariants § *High-blast-radius paths*:
- `engine/overlay.py` — `start`, `_settle`, `abandon`;
- `fuse/mount.py` — `start`;
- `state/registry.py`, which is on the short list.

The gate keys on the cited file. Cycle 1's trigger (G1–G4) also stands. Geoffrey's sign-off is
required before publish; it is recorded here when given.

### Optional completeness sub-pass

Not requested.
