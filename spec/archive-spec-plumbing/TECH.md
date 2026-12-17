---
slug: archive-spec-plumbing
title: Make archive sources reachable from a spec file
kind: feature
appetite: big
status: blocked
branch: feature/archive-spec-plumbing
base: main
current_phase: done
last_updated: '2026-12-17'
phases:
- id: P1
  name: The engine serves a direct-update archive source, registered with no marker
  status: done
  satisfies:
  - R6
  - R8
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: tools/lint.sh && uv run python -I spec/archive-spec-plumbing/verify/check_outcomes.py p5 && uv run python -I spec/archive-spec-plumbing/remediation/review1.py all && uv run python -I spec/archive-spec-plumbing/remediation/review2.py all
- id: P2
  name: A tar.gz bundle is pulled into the durable tier, journaled and counted
  status: done
  satisfies:
  - R6
  - R7
  - R8
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  verify: tools/lint.sh && uv run python -I spec/archive-spec-plumbing/verify/check_outcomes.py p5 && uv run python -I spec/archive-spec-plumbing/remediation/review1.py all && uv run python -I spec/archive-spec-plumbing/remediation/review2.py all
- id: P3
  name: Every mutating engine call over an archive source fails EROFS
  status: done
  satisfies:
  - R9
  - R6
  depends_on:
  - P2
  parallel: false
  hammerable: false
  hill: uphill
  verify: tools/lint.sh && uv run python -I spec/archive-spec-plumbing/verify/check_outcomes.py p3
- id: P4
  name: The parser opens the archive types and refuses what the engine cannot serve; the loop moves
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  - R5
  - R8
  depends_on:
  - P3
  parallel: false
  hammerable: false
  hill: uphill
  verify: tools/lint.sh && uv run python -I spec/archive-spec-plumbing/verify/check_outcomes.py p5 && uv run python -I spec/archive-spec-plumbing/remediation/review1.py all
- id: P5
  name: The mount test, the documents and the figures
  status: done
  satisfies:
  - R10
  - R11
  depends_on:
  - P4
  parallel: false
  hammerable: false
  hill: uphill
  verify: tools/lint.sh && uv run python -I spec/archive-spec-plumbing/verify/check_outcomes.py p5 && uv run python -I spec/archive-spec-plumbing/remediation/review1.py all && uv run python -I spec/archive-spec-plumbing/remediation/review2.py all
review:
  last_reviewed_commit: cd7c78d379c33555429b20b72b53ef717d705f20
  verdict: changes-requested
  blocked_reason: 'review 3: H1 HIGH (second of class F4, § 10 lacks the index lock), G6 LOW carried; human gate'
  cycle: 3
---

# TECH.md — Make archive sources reachable from a spec file

The **context engine and finite-state machine** for building this feature. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/archive-spec-plumbing/TECH.md`); the per-phase
checklists below are the work. `code-build` executes the next actionable phase, runs its
`verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** [`research/00-digest.md`](research/00-digest.md) + briefs.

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

**This cycle's gates.** Every `verify:` runs `spec/archive-spec-plumbing/verify/check_outcomes.py`. That
gate is frozen from the plan commit. It names test ids, so the ids below are part of each phase's
work: a row named here and not written fails the gate as "did not run". Each mode also re-runs every
earlier phase's rows and the whole unit lane. Stage before running `verify:` (code-build Step 6's
staging rule, by path), because `ids` and `harness` read the staged diff against the base. The gate assumes a host
where libfuse loads, as this development host does. Every mode's lane check also enforces the following:

- **Every test that passed at the base passes now** (`verify/base-passed.txt`, 842 ids). No existing test
  may be deleted, renamed or turned into a skip. Change an assertion inside a kept test; never its name.
- **No spec id in an added line** of `src/`, `tests/` or `README.md`: `R1`, `P3`, and also `D2`, `O1`
  and `Q4` (pattern `\b[RPDOQ]\d{1,2}\b`).
- **From P4, the loop's harness is frozen.** `tests/loop/{conftest,oracle,tap,test_scenario,
  test_scenario_minio,test_support,__init__}.py` are unchanged. In `stages.py`, `blocked`, `owned`,
  `Blocked`, `Scene`, `listing`, `assert_tree` and the bodies of stages 1 and 2 are unchanged by AST
  (stage 1 and 2 lose their decorators only).
- **Mutants**, planted by `verify/archive_cycle_mutants.py`, must each be killed by their guarding rows:
  - `read-only` (P3 on): every `test_mutating_call_fails_erofs` id fails once the engine never reads as
    read-only.
  - `oracle` and `counter` (P2 on): R7's counted-bundle row fails once `PosixTier.usage` leaves the
    bundle out, or `ArchiveTier.stage` reports nothing created.
  - `realpath` (P4 on): every symlink row fails once `os.path.realpath` does no resolution.

  So `ArchiveTier.stage` is the method name, and P2's and P4's rows must exercise what their names
  say.

**Sign-off (2026-11-28).** The foreman ruled at the PLAN gate: O1 yes, O2 accepted, and D1–D7
accepted. D3, D4, D5, D6 and D7 are recorded as GOAL Clarifications. No deferrals were ruled.
`test_rewritten_archive_is_refused_at_restart` and the signature half of `enlist` stand.

**Remediation of review cycle 1 (amendment, build, 2026-12-16).** The maintainer signed off the routing
of `REVIEW.md` on 2026-12-16 (§ *Sign-off on review cycle 1*), with F2 ruled into R8 for archive sources
(`GOAL.md` § *Clarifications*). `main` was merged into the branch first (`4d406cb`); its merge base moved
from `184115f` to `55cc51b`, so the frozen gate's `harness` and `ids` modes, which take
`git merge-base HEAD origin/main`, now diff against `55cc51b`. `main` changed no file under `tests/` or
`src/`, so both read the same cycle lines as before. On the merged tree `setup` and the profile's
`verify` were green: lint ok, 947 passed and 7 xfailed.

- **Reopened:** P1 (F1 and F2 for zip and tar; R8), P2 (F1 and F2 for tar.gz, F3's `bundle_path`, S3;
  R7, R8), P4 (F3's name rule, S1, S2, S4; R1, R2, R5) and P5 (the figures the new rows change, and
  F4; R11). The findings share files (`tier/archive.py`, `tests/engine/test_archive_source.py`,
  `tests/tier/test_spec.py`, `AGENTS.md`, this file), so the four phases are built as one combined tree
  and committed together.
- **Retuned gate.** Each reopened phase's `verify:` becomes the latest done gate, `check_outcomes.py p5`,
  which re-runs every earlier phase's rows, mutants and lane, plus the class checkers in
  `remediation/review1.py` (`all`: every row the checkers name passes, then 35 mutants each killed by
  their guarding rows, and two equivalents listed with their reasons). The frozen `verify/` is not
  edited. The four phases share the one command, so it runs once on the final tree and that run stands
  for all four.
- **Checkers** (`remediation/review1.py`, mutants in `remediation/review1_mutants.py`, each anchored on
  text inside one function): C1-F1 to C1-F3 and C1-S1 to C1-S4, one per finding of review cycle 1.
- **F1, as a class:** a member read fails only with an `OSError` that carries an errno. Every decoder
  failure becomes `OSError` EIO naming the member at the adapter (`ArchiveTier._member_bytes`), and so
  does an in-place read shorter than the index's size, which before returned part of the member and
  promoted it under the full size. Pinned through the engine API, twelve shapes: zip with a bad CRC, a
  bad local header, an encrypted member, a broken deflate stream, a broken LZMA stream, a broken bzip2
  stream (an `OSError` with no errno, which mfusepy turns into `EINVAL`), an unknown method, and a
  member renamed under a mount (`KeyError`); tar and tar.gz with a member cut short and a sparse member
  cut short (`tarfile.ReadError`). `EOFError`, named in the routing, is raised by no member read: a
  stream that ends early fails zipfile's CRC check first, and the tar.gz bundle is read by offset. It is
  raised by the pull at `start`, which S3's row pins and `issues/engine-error-mapping.md` owns.
- **F2:** a promotion over an archive source makes each stage directory with owner `rwx` added to the
  mode the catalog records (`materialize_dirs`'s `owner`, `TransferPool.copy`'s `dir_owner`, set by the
  engine when the source is an archive). The routing said owner `wx`; read is added because
  `PosixTier.usage`, the rebuild oracle, walks the stage and skips a directory it cannot list. POSIX and
  S3 sources keep exact bits: they stay with `issues/source-directory-mode.md`, whose Notes now record
  the S3 case as measured. Pinned for all three types with directories stored `0o555` and `0o000`.
- **F3:** the parser refuses a tier name that starts with `.` or holds `/`, `..` or a NUL, at every
  position; the routing named the first three, and NUL is added because a NUL in the bundle's file name
  fails `open` with `ValueError`. `bundle_path` refuses a name whose file would not be a non-dot entry
  directly in `.terrace/bundles/`, so a hand-built spec is refused at start before any pull.
- **S1, S2:** the sweeps over `_validate_stack`'s overlap keys and `_refuse_staging` found two mutants no
  input can observe: dropping `root == other_root` (implied by `is_relative_to`), and dropping the
  non-table skip in `_refuse_staging` (a `[[tier]]` entry that is not a table fails `TierSpec.from_data`
  with `AttributeError` either way). The checker plants both and asserts they survive.
- **S3, S4:** tests only; the code at the reviewed commit was right.
- **F4** landed 2026-12-16 on the maintainer's approval of the table diff, with two rows reworded
  by him: `tier/archive.py` adds `signature` (both inner locations), and `engine/transfer.py`'s
  `materialize_dirs` sentence names every ancestor directory a copy, a create or a rename makes.
  No gate checks the table. P5 closed on a run of its `verify:` on that tree (log
  `.local/archive-spec-plumbing/gate-3.log`): lint ok, `check_outcomes.py p5` ok (110 rows, lane 992
  passed and 7 xfailed), `review1.py all` ok (45 rows, 35 mutants killed, two equivalents).
- **Gate run** (2026-12-16, on the staged tree of this commit, log `.local/archive-spec-plumbing/gate-2.log`):
  lint ok; `check_outcomes.py p5` ok (110 named rows, four frozen mutants killed, stages, harness,
  examples, collect, docs, ledger, figures, ids against `55cc51b`, lane 992 passed and 7 xfailed);
  `review1.py all` ok (45 rows, 35 mutants killed, two equivalents). One earlier run was stopped by
  hand before any red, to wrap four lines past 120 characters; it is not an attempt. The unit lane
  under `-n auto`, `main` against this branch back to back: 32.4 s and 32.3 s against 31.8 s and
  32.0 s.

**Remediation of review cycle 2 (amendment, build, 2026-12-17).** The maintainer ruled review 2 on
2026-12-17 (`REVIEW.md` § *Sign-off on review cycle 2*): G1 in this cycle in the lock form; the
by-construction boundary, routing (b), cut into a seed; G2 and G3 as routed; G4 to G6 and the four long
lines in one convention commit.

- **Reopened:** P1 (G1, and G2 and G3 for zip and tar; R6, R8), P2 (G1 and G3 for tar.gz; R6, R8) and P5
  (the seed, G4 to G6, the figures; R11). Each fix is its own commit, in this order: G1, the seed, G2 with
  G3, the convention commit. The FSM goes back to `in_review` in the last.
- **Retuned gate.** P1, P2 and P5 run the latest done gate, `check_outcomes.py p5` and `review1.py all`,
  plus `remediation/review2.py all`. They share the command, so one run on the final tree stands for all
  three.
- **Checkers** (`remediation/review2.py`, mutants in `remediation/review2_mutants.py`, planted as review
  1's are): C2-G1 to C2-G3, one per finding of review cycle 2.
- **G1:** `ArchiveTier.index` builds under a tier-local lock with a re-check inside; `_build_maps`
  builds both maps in locals and publishes them as one `_Maps` pair in one assignment; `reindex` takes
  the same lock. Every reader takes the pair from `index()` once per call. Pinned by
  `test_first_lookups_racing_the_index_build_list_their_members[*]`, three types with the index cached
  or gone: one thread's build is held in its children loop on a second start while a second thread
  lists another directory and reaches the lock. Both list their members, and the build reads the cache
  once (and, when it is gone, scans and writes it once). Five mutants, each killed by all six rows: the
  member map published first, the pair published before the children map is filled, both maps built in
  place, the lock dropped, the re-check dropped. The rows pass under 3.15 and under 3.15t with the GIL
  disabled (`review2.py freethreaded`, the 3.15t interpreter named by `REVIEW2_FREETHREADED_PYTHON`).
  The build writes the cache under the lock, so the SQLite write lock is taken inside it and never the
  other way round. The lock guards the index only: re-packs stay unserialized, which
  `issues/archive-journaling-and-locking.md` owns, and it and `issues/freethreaded-concurrency-stress.md`
  carry dated notes saying so.
- **The (b) seed:** `issues/engine-api-oserror-boundary.md`, `kind: refactor`, `status: unshaped`, cut
  from `issues/engine-error-mapping.md`'s R3 (which gains a dated note) and indexed in `ROADMAP.md`
  directly ahead of `issues/archive-journaling-and-locking.md`. It records the ruling that through a
  mount mfusepy answers a stray `Exception` with `EINVAL` and logs its traceback, so the boundary
  corrects the errno and is not a crash fix.
- **G2 and G3, one fix:** `_scan_zip` skips an entry whose unix mode's type is `S_IFIFO`, `S_IFCHR`,
  `S_IFBLK` or `S_IFSOCK` (the module's `SPECIAL`), as `_scan_tar` skips its special members; a regular
  mode and a mode-less entry stay files. Pinned through the engine API, listing and lookup, by
  `test_special_member_is_neither_listed_nor_found[*]`: ZIP FIFO, character, block and socket modes, and
  TAR FIFO, character and block members for tar and tar.gz, each beside a regular member (and in a ZIP an
  entry with no mode). Eight mutants, each run over every type's rows and each killed by its own: one
  per ZIP type admitted as a file (C2-G2), one per `isfifo`, `ischr` and `isblk` admitted in
  `_scan_tar`, and review 2's M1, all three at once (C2-G3). The other types' rows pass under each, so no
  mutant reaches past its decision. Review 2 showed M1 surviving at `8cf2ae1` (`.local/review2/mutant-M1.log`).
- **Figures.** The rows each fix adds move `AGENTS.md`'s counts in that fix's commit (the same-commit
  rule, and G2's routing): 1015 unit tests, 1035 in all, 545 engine tests, 57 files under `tests/`.
- **G4 to G6 and the long lines, one convention commit:** `AGENTS.md`'s SPDX figure reads 91, which
  `git ls-files` and `tools/lint.sh` both count, unchanged by this round. `PLAN.md`'s anchors in the rows of
  Decision 1, Decisions 2 and 3, and Decision 7 point at the `_stage_bundle` call (`engine/overlay.py:186`), `_repack`
  (`tier/archive.py:635`) and `_validate_stack`'s archive-source rule (`tier/spec.py:432`). The sweep of
  the line anchors this cycle added to the documents found two more in its own seed,
  `issues/source-directory-mode.md` (`_adopt`'s `0o644` and `materialize_dirs`' `mkdir`), corrected in
  place. `issues/eviction-one-hop.md`'s 2026-11-28 note, this cycle's own, is corrected in place to what
  `probe_bundle_deleted` measured. The four lines this cycle added past 120 characters are wrapped, and the
  round adds none; `tier/archive.py:195` was past 120 on `main` and is left. A dated note in
  `issues/loop-helper-signal-windows.md` records the two helper failures, not fixed here. The unit lane
  takes about 32 s under `-n auto` (33.0 s and 31.5 s) and 83 s serially, so the timings stand.
- **Gate run** (2026-12-17, on the staged tree of the convention commit without this entry, log
  `.local/archive-spec-plumbing/r2-final-gate.log`): `uv sync`; lint ok (SPDX on 91 files); the unit lane
  under `-n auto`, 1008 passed, 7 xfailed, 0 skipped in 33.1 s; `check_outcomes.py p5` ok (110 named rows,
  four frozen mutants killed, stages, harness, collect, docs, ledger, figures at 1015 unit, 20
  integration, 545 engine and 57 files, ids against `55cc51b`, lane 1008 passed and 7 xfailed);
  `review1.py all` ok (45 rows, 35 mutants killed, two equivalents); `review2.py all` ok (16 rows, 13
  mutants killed, no equivalents); `review2.py freethreaded` ok (C2-G1's six rows on 3.15t, GIL
  disabled). P1, P2 and P5 are done, and the FSM is at `in_review` for review 3.

---

## Phase P1 — The engine serves a direct-update archive source, registered with no marker
**Satisfies:** R6, R8 (zip and tar; tar.gz in P2) · **Depends on:** — · coupled core: yes
**Goal:** An engine started over a hand-built `OverlaySpec` whose source is a `zip` or `tar` tier builds
an `ArchiveTier` over the inner location. It registers the tier with no marker (status `OK`), restarts
cleanly, and lists and reads every member through the engine API. Nothing parses such a spec yet.

- [x] `tier/spec.py`: add `ARCHIVE_TYPES`, and `TierSpec.location: Optional[LocationSpec] = None` and
  `TierSpec.max_frequency: Optional[Rate] = None`. Fields only; the parser is unchanged in this phase.
- [x] `state/registry.py`: add `TierRegistry.enlist(name, *, position, type, role, scope, meta) ->
  (TierRecord, MarkerStatus)` beside `_attach`, with `_attach`, `attach` and `attach_tier` untouched.
  - It calls `register`. On a first registration it stores `meta` as JSON in `tier.meta`; on a later one
    it compares and raises `SpecDrift`. The message names the tier and the archive, and says the
    archive changed since this state directory recorded it.
  - It returns `MarkerStatus.OK` and does no marker I/O.
  - `meta = {'location': inner.identity, 'signature': list(inner.signature())}`.
- [x] `engine/overlay.py` `start`: add an archive branch ahead of the POSIX `else` (PLAN § 2.2).
  - Function-local imports.
  - A missing archive raises `EngineError('Source archive does not exist: <identity>')`.
  - Build `ArchiveTier(name, inner, db, type, bundle=None, max_frequency=…)` and `enlist` it before
    any index.
    *Amendment (build, 2026-11-28):* the keyword `bundle` exists only once P2 renames `staging`, so P1
    passes no keyword, which is the same `None`.
  - A tar.gz source still needs P2's bundle; in this phase the adapter's own constructor refusal
    stands.
- [x] `tier/archive.py` (none of these are on the high-blast-radius list):
  - `_stat_of` and synthesized ancestors report `0o755` for a directory whose mode is `None`.
  - `_scan_zip`/`_scan_tar` keep the last member of a duplicated name.
  - A tar hard link (`islnk()`) is indexed as a regular file with its target's data offset and size.
  - A sparse member (`issparse()`) is marked in `extra` and read through `tarfile`'s extraction in
    `_extract`, not by offset.
  - Device, FIFO and character members stay skipped (PLAN D4).
- [x] New module `tests/engine/test_archive_source.py` (`pytestmark = mark.unit`).
  - The fixture archive holds: a top-level file, an empty file, depth-2 and depth-3 files, a member of
    at least 1 MiB, a directory with a header and one without, and a tar symlink. The ZIP has no
    directory entries and no unix mode on one directory.
  - Parametrize with ids `zip`, `tar` (P2 adds `tar.gz`):
    - `test_start_builds_an_archive_tier_over_the_location[*]`: `engine.source` is an `ArchiveTier`
      over the spec's location; the registry row exists; start returned.
    - `test_restart_reads_ok_and_writes_nothing_beside_the_archive[*]`: start, stop, start again.
      Both starts succeed. The archive's sha256, size, `st_mtime_ns` and inode, and its parent
      directory's listing, are unchanged.
    - `test_listing_and_reads_match_the_archive[*]`: a recursive `readdir` equals the member set;
      every file read through `open`/`read`/`release` equals its bytes from `zipfile`/`tarfile`; a
      promoted directory on the stage has mode `0o755`. It asserts the mode, so it holds when run as
      root.
  - `test_missing_archive_is_refused_at_start`
  - `test_moved_location_is_refused_at_restart`
  - `test_rewritten_archive_is_refused_at_restart`: it also asserts that the message names the tier
    and the archive, and says the archive changed since this state directory recorded it.
- [x] `tests/state/test_registry.py`: `test_enlist_reads_ok_with_no_marker` and
  `test_enlist_refuses_changed_meta`.
- [x] `tests/tier/test_archive.py`: `test_directory_without_mode_is_searchable[zip|tar]`,
  `test_duplicate_member_last_wins[zip|tar]`, `test_hard_link_reads_its_target` and
  `test_sparse_member_reads_its_bytes`.
- [x] *Review 1 (2026-12-16):* F1 for zip and tar, `ArchiveTier._member_bytes` and
  `tests/engine/test_archive_member_errors.py`; F2 for zip and tar,
  `test_member_below_a_directory_without_owner_write_reads[zip-*|tar-*]`.
- [x] *Review 2 (2026-12-17):* G1, the index lock, `ArchiveTier.index`, `reindex` and `_build_maps`;
  `test_first_lookups_racing_the_index_build_list_their_members[zip-*|tar-*]`.
- [x] *Review 2 (2026-12-17):* G2, `_scan_zip` skips special entries; G2 and G3 for zip and tar,
  `test_special_member_is_neither_listed_nor_found[zip-*|tar-*]`.
- **Verify:** `tools/lint.sh && uv run python -I spec/archive-spec-plumbing/verify/check_outcomes.py p1`.
  - Every row above passes.
  - The unit lane has no failure, exactly the nine stage xfails, and at least 842 plus 17 passes.
  - No spec id appears in an added line.
- **Touches:** `src/terrace/tier/spec.py` (fields), `src/terrace/state/registry.py`,
  `src/terrace/engine/overlay.py` (`start`), `src/terrace/tier/archive.py`, and the three test files.

## Phase P2 — A tar.gz bundle is pulled into the durable tier, journaled and counted
**Satisfies:** R7, R6 and R8 for tar.gz · **Depends on:** P1 · coupled core: yes
**Goal:** Over a tar.gz source, start pulls the bundle once into
`<durable root>/.terrace/bundles/<source>.tar`, under an intent. The durable tier's counters count it as
one file at its uncompressed size, and `PosixTier.usage()` agrees. The bundle is never listed, and
members read at their offsets.

- [x] `state/journal.py`: `BUNDLE_DIR = 'bundles'` beside `PARTIAL_DIR`. `tier/archive.py`:
  `bundle_path(root, source) -> Path`, and the keyword `staging` renamed to `bundle` (tar.gz requires
  it).
- [x] `ArchiveTier.stage() -> bool`: runs `_populate` and returns whether it created the file.
  `_populate`, `index` and `atomic_write` are unchanged.
- [x] `engine/overlay.py`:
  - In `start`, build the tar.gz tier with `bundle=bundle_path(Path(spec.tiers[position + 1].path),
    name)`, with no disk access.
  - After the attach loop and before the root `stat`, `_stage_bundle()` runs when the source is
    tar.gz: `journal.begin('promote', durable, now=…, detail=…)` with no entry, then `source.stage()`.
    On an exception it rolls back and re-raises.
  - Then, in one `db.transaction()`: `confirm`, plus `registry.adjust_usage(durable,
    bytes=st_size, files=1)` only when the bundle was created.
  - No residency row. The action vocabulary and `SCHEMA_VERSION` are unchanged.
  - **Recovery of an interrupted count.** Before staging, `_stage_bundle` looks for a pending intent
    (`journal.pending(durable)`) whose `detail` names this bundle (`detail = {'kind': 'bundle',
    'bundle': <path>, 'source': <tier>}`). If it finds one, the previous pull may have landed without
    its count. It counts the bundle if the file is present, and resolves that intent in the same
    transaction. A crash between `_populate`'s rename and the confirm then cannot leave the bundle
    uncounted forever.
  - *Amendment (build, 2026-11-28):* `_stage_bundle` begins its intent only when the bundle is
    absent. A start that finds the bundle already in place journals and counts nothing, because the
    start that pulled it counted it. Read literally, "begin, then `stage()`" on every start would let
    a crash inside a non-pulling start's bracket leave a pending intent beside a bundle that is
    already counted, and the recovery above would count it a second time. This is GOAL's R7
    Clarification as written ("when the durable tier does not already hold it"). No gate check
    changes.
- [x] `tier/posix.py` `usage()` also counts regular files named `*.tar` (not dot-named) directly in
  `.terrace/bundles/`. In the same commit, narrow `AGENTS.md` § 4's `usage()` bullet, and § *Read before
  editing* if it restates it, to say the staged bundle is the one managed file the oracle counts,
  because Decision 1 counts it (PLAN D2).
- [x] `PLAN.md`'s ArchiveTier `staging` sentence (`:653-655`) may wait for P5, which owns R11's text.
  Nothing in this phase may leave `AGENTS.md` asserting a `usage()` rule the code breaks.
- [x] `tests/tier/test_archive.py`: rename `staging=` to `bundle=` at `:362`, `:365-368` (message) and
  `:512`.
- [x] `tests/engine/test_archive_source.py`:
  - Add `tar.gz` to the three parametrized tests. The tar.gz is built from the same tar.
  - `test_staged_bundle_is_one_counted_file_in_the_durable_root`. Before any member read:
    - exactly one regular file is under the durable root's `.terrace/bundles/`;
    - its size equals the decompressed archive's length;
    - no file is outside the tier roots, the state directory and the archive;
    - `registry.usage(durable) == (size, 1)`.

    After reads, `registry.usage(t) == tiers[t].usage()` for every stage tier.
  - `test_staged_bundle_is_not_listed`: `readdir('/')` equals the archive's top-level members.
  - `test_bundle_pull_leaves_no_intent`: `journal.pending()` is empty after start.
  - `test_second_start_does_not_pull_or_count_again`: the bundle's inode and the counters are unchanged
    across a stop and a start.
  - `test_interrupted_bundle_count_is_recovered_at_restart`:
    1. Make the first start fail once, at the confirm transaction, after the bundle has landed.
    2. Restart.
    3. `registry.usage(durable) == tiers[durable].usage()` and equals `(size, 1)`, and no intent is
       pending.
- [x] `tests/tier/test_posix.py`: `test_usage_counts_staged_bundles`. A bundle counts; a temp beside it,
  `partial/` and `marker` do not.
- [x] *Review 1 (2026-12-16):* F1 and F2 for tar.gz; F3's `bundle_path` check and
  `test_unsafe_source_name_writes_no_bundle[*]`; S3, `test_failed_bundle_pull_resolves_its_intent`.
- [x] *Review 2 (2026-12-17):* G1 for tar.gz,
  `test_first_lookups_racing_the_index_build_list_their_members[tar.gz-*]`; G3 for tar.gz,
  `test_special_member_is_neither_listed_nor_found[tar.gz-*]`.
- **Verify:** `tools/lint.sh && uv run python -I spec/archive-spec-plumbing/verify/check_outcomes.py p2`.
  - P1's and P2's rows all pass.
  - Nine stage xfails, and at least 842 plus 26 passes.
  - No spec ids.
- **Touches:** `src/terrace/state/journal.py` (constant), `src/terrace/tier/archive.py`,
  `src/terrace/engine/overlay.py` (`start`, `_stage_bundle`), `src/terrace/tier/posix.py` (`usage`),
  `AGENTS.md` § 4, and tests.

## Phase P3 — Every mutating engine call over an archive source fails EROFS
**Satisfies:** R9, and R6's "nothing written beside the location" under writes · **Depends on:** P2 · coupled core: yes
**Goal:** Over a zip, tar or tar.gz source, every mutating engine call fails `OSError` with errno
`EROFS`. A drain, a flush, the scheduler, a stop and a restart leave the archive's bytes, inode and
siblings unchanged.

- [x] `engine/overlay.py`:
  - `self.read_only = spec.source.type in ARCHIVE_TYPES`, set in `__init__`.
  - `_refuse(path)` raises `OSError(errno.EROFS, os.strerror(errno.EROFS), path)`.
  - Add `if self.read_only: self._refuse(path)` as the first statement of `mkdir`, `create`, `unlink`,
    `rmdir`, `rename` (before `getattr(old)`), `write`, `truncate` and `_set_meta`. For `write`, which
    takes a handle, use the handle's path. No existing statement moves (PLAN D1).
  - `open` refuses `flags & os.O_ACCMODE != os.O_RDONLY` or `flags & os.O_TRUNC` before `_ensure`.
- [x] New module `tests/engine/test_archive_readonly.py` (`unit`):
  - **`test_mutating_call_fails_erofs[{fmt}-{call}]`**, with ids exactly `fmt` in `zip`, `tar`, `tar.gz`
    and `call` in `mkdir`, `create`, `unlink`, `rmdir`, `rename`, `rename-over`, `chmod`, `chown`,
    `utimens`, `truncate`, `open-wronly`, `open-rdwr`, `open-rdonly-trunc`, `open-wronly-append`,
    `write-rdonly-handle`, `truncate-handle`: 48 ids.
    - Each asserts `errno == EROFS`.
    - The fixture includes an empty `empty/` directory for `rmdir`.
    - `rename-over` renames onto an existing file.
  - **`test_archive_unchanged_after_refusals_and_drain[{fmt}]`**:
    1. Snapshot the archive (sha256, size, `st_mtime_ns`, inode) and its parent's listing.
    2. Make every refused call.
    3. Assert `journal.queued()` is empty and no residency is dirty.
    4. Run `flush()`, a `WritebackScheduler` poll, `drain`, `stop()` and a restart, then read a member.
    5. Compare the snapshot.
  - **`test_every_public_engine_method_is_classified`**: a `MUTATING` set and a `NON_MUTATING` set
    whose union is exactly `{n for n in vars(OverlayEngine) if not n.startswith('_')}`.
- **Verify:** `tools/lint.sh && uv run python -I spec/archive-spec-plumbing/verify/check_outcomes.py p3`.
  - All earlier rows and these 52 pass.
  - Nine stage xfails, and at least 842 plus 78 passes.
  - No spec ids.
- **Touches:** `src/terrace/engine/overlay.py` (the guards, `open`, `__init__`), and the new test
  module.

## Phase P4 — The parser opens the archive types and refuses what the engine cannot serve; the loop moves
**Satisfies:** R1, R2, R3, R4, R5, R8 (stages 1–2 and the helper) · **Depends on:** P3 · coupled core: no (`tier/spec.py` is high-blast-radius)
**Goal:** The two single-bundle archive examples of `PLAN.md` § *Configuration* load. Every stack the
engine cannot serve is refused at load, naming the tier at fault. Overlap is judged on resolved paths.
Loop stages 1 and 2 pass unmarked over the helper's spec, which carries no `staging`, and stages 3–9 are
pinned at their new stops in the same commit.

- [x] `tier/spec.py`, PLAN § 2.1:
  - Add the keys `location`, `sync` and `sharded` to `TIER_KEYS`. `staging` stays out of `TIER_KEYS`,
    so `TierSpec.from_data` called directly still refuses it as unknown. `OverlaySpec.from_data` scans
    the raw `[[tier]]` tables for `staging` before any tier is built.
  - The five supported types, with the dead branch removed.
  - Refusals in `from_data`, in order: `sharded`, R3, location, `sync`.
  - The `_rate` wrapper.
  - `staging` checked first at stack level, then R4 in `_validate_stack`.
  - realpath comparison keys for POSIX roots, POSIX archive files and the state directory; S3 never
    resolved.
- [x] **The sharded refusal's exact text**, which the gate and stage 9 pin:
  `Sharded archive sources are not yet supported (tier '<name>'); see issues/sharded-archive-sources.md`.
- [x] `tests/tier/test_spec.py`: change the `tar`-at-stage assertion in `test_tier_type_validation` to the
  R3 refusal, and add these rows:
  - `test_archive_examples_load[direct-update-zip|staged-tar-gz]`: each example's `[[tier]]` tables
    are kept verbatim inside an `[overlay]` table, the ZIP above one POSIX shared stage tier.
  - `test_archive_tier_carries_location_and_rate`
  - `test_sync_refused_on_direct_update[zip|tar]`
  - `test_staging_refused_naming_the_durable_tier`: the message names `staging`, the carrying tier,
    and the durable tier.
  - `test_staging_refused_without_a_durable_tier` (PLAN D3)
  - `test_sharded_refused_naming_its_seed`
  - `test_archive_refused_at_stage_position[zip|tar|tar.gz]`
  - `test_archive_stack_rule[no-stage|node-stage|s3-stage|second-shared]`: each message names the tier
    at fault, or says the stage tier is missing.
  - `test_symlinked_root_overlap_is_refused[source|stage|both]`: the symlink is on the source side (a
    source root reached through a symlink, a stage under its real path), on the stage side (a stage
    root that is a symlink into the source), or on both. Each is refused naming both tiers.
  - `test_archive_under_a_symlinked_directory_overlaps_its_stage`: the archive's parent directory is a
    symlink, and the stage root is that directory's real path.
  - `test_symlinked_state_dir_inside_a_tier_is_refused`: the state directory is a symlink into a tier
    root.
  - `test_state_dir_under_a_symlinked_tier_is_refused`: a tier root is a symlink, and the state
    directory is a real path inside its target.
  - `test_stage_root_containing_the_archive_overlaps`
- [x] `tests/engine/test_archive_source.py`: `test_parsed_archive_spec_serves_a_read_past_a_full_stage`.
  A ZIP spec loaded through `OverlaySpec.parse`, whose one stage has `quota.size` smaller than the
  member, still serves the read, with no `EngineError` (R4's second sentence).
- [x] `tools/bundle_loop.py`: drop the `staging` attribute and line. `tests/loop/test_helper.py`: replace
  the `staging` assertions (`:76`, `:86`, `:92-93`, `:98`) with `'staging' not in source` and no
  `staging` attribute, in both forms.
- [x] `tests/loop/stages.py` (PLAN § 2.6):
  - Stages 1 and 2 lose `@owned`, and their `STAGES` entries become `spec/archive-spec-plumbing/GOAL.md`.
  - `reach` pins only the sharded form: `blocked('issues/sharded-archive-sources.md', SpecError, <text>)`.
  - `change()` pins its first mutating call: `blocked('issues/archive-journaling-and-locking.md',
    OSError, "[Errno 30] Read-only file system: '/bundle-000/member-000.txt'")`. Use the path the
    stage actually opens.
  - Stage 3 pins its `pushed` assertion: `blocked('issues/eviction-one-hop.md', AssertionError, <text
    measured on this tree>)`. The gate checks the prefix `nothing was pushed out of the fastest tier`.
  - Stages 3, 7 and 8 call `engine.stop()` in a `finally`.
  - Stage 8's bundle check uses `bundle_path`.
  - Replace `PARSER`/`REFUSAL` and update `__all__`.
- [x] `AGENTS.md`, in this commit:
  - § Verification's loop paragraph ("Today they are 9 expected failures … each stopped at the same
    step") states the new record: 2 passing and 7 expected failures, with their stops.
  - The `tests/` row's `(blocked, REFUSAL)` wording follows the code.
  - § Commands' helper paragraph no longer implies a `staging` path.
- [x] *Review 1 (2026-12-16):* F3's name rule (`TierSpec._refuse_unsafe_name`) at every position; S1,
  `test_s3_url_is_compared_as_written[*]`; S2, `test_staging_names_only_a_shared_posix_stage_as_holder[*]`;
  S4, `test_sync_refused_on_every_tier_but_tar_gz[*]`; `PLAN.md` § *Configuration* and the ArchiveTier
  bundle sentence say what the tree now does.
- **Verify:** `tools/lint.sh && uv run python -I spec/archive-spec-plumbing/verify/check_outcomes.py p4`.
  - All rows of P1–P4 pass, including the kept helper and support tests.
  - `examples`: the gate takes the two single-bundle examples from the root `PLAN.md` as written,
    found by their comments `# direct-update ZIP as source` and `# staged re-sync tar.gz on S3 as
    source`. It wraps each in an `[overlay]` table, gives the ZIP one POSIX stage, and parses them.
    P5 must keep those two blocks and their comments.
  - `harness` and `mutants` (`realpath`, plus the earlier ones), as in § This cycle's gates.
  - `stages`: stages 1 and 2 pass unmarked. Stages 3–9 are xfailed under their owners, each with the
    strict marker and the pinned `cause`/`stopped`. Stages 1 and 2 name the surviving `GOAL.md`.
  - `drive`, through `tools/temp_site.sh`: the helper's one-bundle spec loads as `tar.gz` above
    `scratch`, a shared POSIX tier; the two-bundle spec is refused with the exact sharded text; neither
    mentions `staging`.
  - The lane has seven xfails, and at least 842 plus 2 plus 101 passes.
  - No spec ids.
- **Touches:** `src/terrace/tier/spec.py`, `tools/bundle_loop.py`, `tests/tier/test_spec.py`,
  `tests/engine/test_archive_source.py`, `tests/loop/{stages.py,test_helper.py}`, and `AGENTS.md`
  (§ Verification, § Commands, the `tests/` row).

## Phase P5 — The mount test, the documents and the figures
**Satisfies:** R10, R11 · **Depends on:** P4 · coupled core: no
**Goal:** A FUSE mount over a ZIP source lists the archive's top-level members. That is proven on a
Linux host with `/dev/fuse`, and here the test skips by the platform gate. The root `PLAN.md` and
`AGENTS.md` say what the tree now does, and the residuals have homes.

- [x] `tests/fuse/test_integration.py`:
  - `start_mount` takes an optional `spec`. Its thread target records any exception `Mount.serve`
    raises, such as the engine's start failing. The wait calls `fail()` with it rather than skipping
    on the timeout. The existing `_loop_error` skip, for a host that refuses the mount itself, stays a
    skip.
  - Add `test_zip_source_mount_readdir_lists_top_level_members`: a ZIP with explicit modes (`top.txt`,
    `sub/`, `sub/nested.txt`) and a spec parsed from TOML with `OverlaySpec.parse` (a zip source over
    a posix location, one shared POSIX stage). It asserts `sorted(os.listdir(point)) == ['sub',
    'top.txt']`.
- [x] `tests/fuse/test_adapter.py` (`unit`): `test_zip_source_readdir_through_the_adapter`. It uses the
  same archive and spec through `OverlayOperations` with no mount, and asserts `readdir('/')`,
  `getattr('/')` is a directory, and `statfs('/')` returns.
- [x] **R11, the root `PLAN.md`** (PLAN § 2.8):
  - § *Configuration* (`:1225-1233`): the two single-bundle examples load; the sharded one is refused
    naming its seed. The working-copy paragraph is removed.
  - ArchiveTier (`:653-655`): the bundle lives in `.terrace/bundles/` of the durable tier and is
    pulled at mount.
  - The Decision 1 row (`:290`) narrows to the reclaim rule; the Decision 7 row (`:295`) to the tier a
    soft unmount commits to.
  - § *Managed locations* (`:825-831`): an archive source carries no marker while writes over it are
    refused.
  - ArchiveTier (`:643`): "on first access the whole archive is pulled" becomes "at mount". The
    sentence on a member write re-packing the staged `.tar` (`:658`) says writes over an archive
    source are refused, so no re-pack is reachable.
  - The Decision 1 row's "no spec reaches the adapter" and the Decision 7 row's "no spec rule limits a
    bundle source's stack to one shared stage tier" are gone.
- [x] **R11, `AGENTS.md` § Project's honest status** (`:31-32`): drop "adapter-complete but not yet
  reachable from a spec file"; say archive sources are readable and refuse writes.
- [x] **R11, `AGENTS.md` § Known open violations:**
  - Remove the `issues/archive-spec-plumbing.md` row.
  - In the two `issues/archive-journaling-and-locking.md` rows, say the defects are unreachable while
    every write over an archive source is refused, and "stale staging copy" becomes the staged bundle.
- [x] **`AGENTS.md` figures:**
  - The unit and integration counts, both 19 to 20 integration (lines 66 and 105, the word "twenty").
  - The `tests/` row's files and tests, the `-m integration` skip line, the unit count and timings in
    § Verification, and the engine test count in § Architecture.
  - Measure the timings on this tree.
  - Optionally, name the archive-source readdir in the list of tests CI never runs.
- [x] **Deferral ledger.** Walk every phase above for deferral phrases ("not in this cycle", "residual",
  "stays with", "out of scope", "left as") and confirm each has its seed and a `ROADMAP.md` entry. The
  plan's are:
  - The new seed `issues/source-directory-mode.md` (`status: unshaped`, from the KB's ISSUE template):
    an S3 source's mode-less directories are cataloged `0o644` by `_adopt`, so a promotion below one
    fails `EACCES`, as brief 06 reads it; also a directory whose own mode lacks owner `wx`. Add its
    `ROADMAP.md` entry.
  - A dated note in `issues/eviction-one-hop.md`: a re-pull during a mount is unjournaled and
    recounted, and a bundle over the durable tier's low watermark causes eviction churn there.
  - A dated note in `issues/audit-command.md`: a bundle deleted between mounts is recounted, and the
    audit's rebuild heals it through `usage()`.
  - A dated note in `issues/engine-error-mapping.md`: a corrupt archive raises `BadZipFile`/`ReadError`.
  - A dated note in `issues/invariant-audit-gaps.md`: the pull's temp now sits in
    `.terrace/bundles/`, still outside `partial/`.
  - A dated note in `issues/archive-tier-test-coverage.md`: a zip or tar over an S3 location
    downloads the whole object for each first read of a member, and no test covers that form.
  - The note in `issues/audit-command.md` also says how the audit reads a pending bundle pull: a
    `promote` intent with no entry and `detail.kind == 'bundle'`.

  Each note cites `spec/archive-spec-plumbing/`.
- [x] *Review 1 (2026-12-16):* the `AGENTS.md` figures and timings for the rows the remediation adds.
- [x] *Review 2 (2026-12-17):* the (b) seed, `issues/engine-api-oserror-boundary.md`, and its `ROADMAP.md`
  entry ahead of `issues/archive-journaling-and-locking.md`'s; a dated note in
  `issues/engine-error-mapping.md`'s R3.
- [x] *Review 2 (2026-12-17):* G4, G5 and G6, the four long lines, and the flake notes in one commit.
- [x] *Review 1 (2026-12-16), F4:* the high-blast-radius table: rows for `_stage_bundle`, `read_only` with
  `_refuse` and every `EROFS` guard (the four the review found unlisted: `mkdir`, `unlink`, `rmdir`,
  `_set_meta`), `enlist`, and the homes this remediation adds (`_stage_dir_owner`, `materialize_dirs`,
  `_member_bytes`, `bundle_path`, `_refuse_unsafe_name`); the `engine/transfer.py — copy` row's "single
  place" wording; the short list's `engine/overlay.py` row. Written and held off the branch until the
  maintainer approves the table diff.
- **Verify:** `tools/lint.sh && uv run python -I spec/archive-spec-plumbing/verify/check_outcomes.py p5`.
  - Every row of P1–P5 passes.
  - `collect`: R10's test is collected under `integration` only, and here it skips naming Linux.
  - `docs`: the retired sentences are gone; § Managed locations says an archive source carries no
    marker; `.terrace/bundles/` is named.
  - `ledger`: the new seed exists, is unshaped and indexed, and the five notes cite the cycle.
  - `figures`: every `AGENTS.md` count equals the collected count.
  - Seven xfails, and at least 842 plus 2 plus 102 passes.
  - No spec ids.
- **R10's grade is not this `verify:`.** It is graded on a Linux host with `/dev/fuse` that the foreman
  arranges, by `uv run python -I spec/archive-spec-plumbing/verify/check_outcomes.py r10`, or by the
  equivalent `uv run pytest -m integration tests/fuse/test_integration.py -k
  test_zip_source_mount_readdir_lists_top_level_members -rA` and the line `PASSED
  tests/fuse/test_integration.py::test_zip_source_mount_readdir_lists_top_level_members`. It is never
  graded by exit status. Without that run, the review records R10 as ungraded. No cluster command is
  planned or run by build.
- **R11's prose** is read by the reviewer against the tree. The `docs` mode checks only that the
  retired sentences are gone and that two statements exist.
- **Touches:** `tests/fuse/{test_integration.py,test_adapter.py}`, `PLAN.md`, `AGENTS.md`,
  `issues/source-directory-mode.md`, `ROADMAP.md`, and four existing `issues/` seeds (notes only).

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
