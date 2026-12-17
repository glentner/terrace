---
slug: refused-start-leaves-mounted
title: A refused mount leaves the overlay as it found it
kind: fix
appetite: small
status: in_progress
branch: fix/refused-start-leaves-mounted
base: main
current_phase: P1
last_updated: '2026-12-17'
phases:
- id: P1
  name: A refused start settles the flag back and forgets a refused first registration
  status: pending
  satisfies:
  - R1
  - R2
  - R3
  - R4
  - R5
  - R6
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: tools/lint.sh && uv run pytest -n auto -m unit && uv run pytest -m unit -q tests/engine/test_refused_start.py && git diff --quiet HEAD -- tests/state/test_lifecycle.py tests/state/test_survival.py tests/engine/test_namespace.py && git diff --quiet origin/main...HEAD -- tests/state/test_lifecycle.py tests/state/test_survival.py tests/engine/test_namespace.py
- id: P2
  name: The foreground mount prints the refusal on every attempt
  status: pending
  satisfies:
  - R7
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  verify: tools/lint.sh && uv run pytest -n auto -m unit && uv run pytest -m unit -q tests/test_cli.py -k refused_mount
review:
  last_reviewed_commit: ''
  verdict: none
  blocked_reason: ''
  cycle: 0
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

## Phase P1 — A refused start settles the flag back and forgets a refused first registration
**Satisfies:** R1, R2, R3, R4, R5, R6 · **Depends on:** —
**Goal:** every refusal of `OverlayEngine.start` leaves `shutdown_state` as it found it and a refused
first registration unregistered, while a kill during or after `start` still reads as a crash.

Test first. Write the tests below before any source edit, run them on the base, and see them fail as
stated; then make the source change (PLAN § 2; `research/prototype.patch` is the measured prototype).

- [ ] **Lead test, `tests/engine/test_refused_start.py`** (new module, `pytestmark = mark.unit`), a
  test parametrized over the GOAL's reproduction, cases A–D, on a three-tier POSIX stack from
  `build_spec(tmp_path, tiers=3)` with `/a.txt` seeded. A, B and C first start, open and release
  `/a.txt`, and stop `clean`; D is a first-ever start whose `tmp` root holds another overlay's marker.
  Then: A removes the `tmp` root (two attempts); B moves the source root away (attempt), then back
  (attempt); C changes `tmp`'s scope to `shared` (attempt), then back (attempt); D attempts, deletes
  the foreign marker, attempts. Assert per attempt: the exception class and message (A's second equal
  to its first, naming `'tmp'` and `missing`), the flag read from the database after each refusal
  (`clean`), and success where the GOAL's outcome says so (B, C and D's second attempt). On the base
  every case's second attempt raises `CrashDetected`: confirm it before the source change.
- [ ] R1, prior states: a refusal after a stop `detached` leaves `detached`; a refusal on a first-ever
  start (no overlay row before the call; source root absent) leaves `clean`.
- [ ] R2, D with its cause kept: two attempts with the foreign marker in place give the same class and
  message, and `tmp` is not registered after either (`engine.registry.get('tmp') is None` on a fresh
  engine's store, or a read of the `tier` table).
- [ ] R5, in a child process as `tests/state/test_survival.py` runs one (`sys.executable -c`, the
  child `SIGKILL`s itself): (a) a first-ever start whose `Marker.write` is wrapped to kill the process
  right after the first marker lands; (b) a `tar.gz` source (`build_archive`, `archive_spec` from
  `tests/engine/test_archive_source.py`) whose `ArchiveTier.stage` kills the process on entry. After
  each, a start in the test process raises `CrashDetected`. Both pass on the base and must still pass.
- [ ] R4: a child that starts the engine, reports readiness and is killed with `SIGKILL`; the next start
  raises `CrashDetected`. The three pinned tests (`tests/state/test_lifecycle.py:67`,
  `tests/state/test_survival.py:101`, `tests/engine/test_namespace.py:46`) are not edited; the
  `verify:` diffs their files against the base.
- [ ] The settle that fails: with `Lifecycle.end_mount` patched to raise, a refused start (source root
  absent) raises the refusal itself (class and message), carries a note naming the settle's failure,
  and leaves `mounted`; restored, the next start raises `CrashDetected`.
- [ ] `tests/state/test_registry.py`: a first `attach` refused by status (foreign marker) leaves no
  `tier` and no `tier_usage` row; a first `attach` whose `read` raises, and one whose `write` raises,
  re-raise that error and leave no row; a known tier whose marker vanished still reads `MISSING` and
  stays registered (the existing `test_attach_detects_evaporation` covers it; do not weaken it); a
  `_forget` whose delete raises is logged and the refusal stands.
- [ ] `tests/engine/test_archive_source.py`: `test_missing_archive_is_refused_at_start` and the moved
  and rewritten restart tests also assert the flag after the raise; in
  `test_interrupted_bundle_count_is_recovered_at_restart`, the hand settle
  (`first.lifecycle.end_mount('clean')` and its comment) becomes an assertion that the flag reads
  `clean`. It is the only edit to an existing test's steps; it fails `LifecycleError` once the fix
  lands, as measured.
- [ ] Source, `src/terrace/engine/overlay.py` `start`: read the row before `begin_mount` (creating it as
  today), move everything after `begin_mount` into a helper, and wrap the call in the handler PLAN § 2
  gives: settle `before.shutdown_state` with `end_mount`, log and note a settle that fails, re-raise
  the refusal. `started = True` and the log line follow the handler.
- [ ] Source, `src/terrace/state/registry.py`: `_attach` as PLAN § 2 gives it; `_marker_status` is
  today's body moved verbatim, returning the status; `_forget` deletes `tier_usage` then `tier` in one
  `_atomic` transaction and logs, never raises. No other registry function changes.
- [ ] `AGENTS.md`, same commit (PLAN § 2, *Same-commit edits*): remove the § *Known open violations*
  row for `issues/refused-start-leaves-mounted.md`, and correct the section's opening count if the
  removal makes it wrong; add the § 8 bullet; add `_marker_status` and `_forget` to the `_attach` row
  of § *High-blast-radius paths* and `engine/overlay.py — start` to the region beside `begin_mount`;
  update every figure the phase moves, from this phase's run: § *Commands* (`1015 tests, ~85 s`),
  § *Repository map*'s `tests/` row (57 files, 1035 tests, 1015 `unit`, 20 `integration`), § *Conventions*'
  integration-gate line (`1015 deselected`), § *Verification* (`1015 unit tests in ~85 s serial, ~32 s`)
  and § *Code style*'s SPDX count (91 `.py` files; the new module makes it 92, and `tools/lint.sh`
  prints the count it checks).
- [ ] Comments and docstrings name no spec id; comments state the constraint (set first so a kill is a
  crash; settled inside the engine so under the state lock), not the change.
- **Verify:** the frontmatter `verify:` (the full unit lane, then the new module by name, then R4's
  three files unchanged against the base). Assert the reported pass count, not the exit code; stage by
  path per code-build Step 6.
- **Touches:** `src/terrace/engine/overlay.py`, `src/terrace/state/registry.py`,
  `tests/engine/test_refused_start.py`, `tests/state/test_registry.py`,
  `tests/engine/test_archive_source.py`, `AGENTS.md`.

## Phase P2 — The foreground mount prints the refusal on every attempt
**Satisfies:** R7 · **Depends on:** P1
**Goal:** `terrace mount -f` refused at start exits non-zero with the engine's message, leaves no
pidfile and no lock, and says the same thing when run again with the cause present.

- [ ] **Lead test, `tests/test_cli.py::test_refused_mount_reports_its_cause_each_time`**, with the
  `temp_site` fixture: write a two-tier spec file (POSIX source and stage, `state` under `tmp_path`;
  the TOML shape of `tests/fuse/conftest.py`) whose source root does not exist, make the mount point,
  and run `main(['mount', '-f', spec, mountpoint])` twice. Assert each time: a non-zero return code,
  `Source root does not exist` on stderr, no `CrashDetected` and no `Unclean shutdown`, no lock
  refusal (`DatabaseLocked`, `Lock already held`), and no `mount.pid` in the state directory. Run it on
  the base first: its second run prints `CrashDetected` and the test fails.
- [ ] No source change is expected. If the test needs one, stop: R7 was to follow from P1.
- [ ] Drive the GOAL's CLI sequence once by hand through `tools/temp_site.sh` (a two-tier spec whose
  source root does not exist, run twice in the foreground) and quote the two output lines in the
  build report. No gate sees the terminal.
- [ ] `AGENTS.md`: the same figures P1 updated (§ *Commands*, § *Repository map*'s `tests/` row,
  § *Conventions*' integration-gate line, § *Verification*), from this phase's run. No file is added,
  so the SPDX count holds.
- [ ] **Deferral ledger.** Walk P1's and P2's bodies, the build commits after the plan's last commit
  and any `REVIEW.md` prose for "do not fix here", "known limitation", "follow-up" and the like; each
  needs an `issues/{slug}.md` and a `ROADMAP.md` entry (`AGENTS.md` § *Where deferred work goes*). Read
  entries, not headings, and skip the factory's own dated amendment lines. A seed the sign-off files
  for PLAN § 5's question 2 is such an entry.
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
