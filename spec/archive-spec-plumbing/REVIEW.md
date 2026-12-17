# REVIEW — Archive sources reachable from a spec file, read-only

> Adversarial QA by `code-review`, run in an isolated context (a fresh subagent). The correctness pass
> graded the branch diff against [`GOAL.md`](GOAL.md) and the repo's `AGENTS.md` § Invariants only;
> it did not see this cycle's `PLAN.md` or `TECH.md`. Every finding cites an executed command.

- **Reviewed commit:** `fcb11dcf47dd787c2cdd59ae2e5e2d16d913f499`  ·  **Base:** `origin/main` at `184115f`  ·  **Date:** 2026-11-28
- **Verdict:** changes-requested
- **Cycle:** 1 of ≤3
- **Human gate:** triggered. F1, F2 and F3 are CONFIRMED in paths on § Invariants' high-blast-radius
  list. No remediation starts without the maintainer's sign-off.

Evidence is in the worktree's git-ignored `.local/review1/` (probes and `logs/`). Publish copies it to
the main checkout's `.local/archive-spec-plumbing/`.

## Verification run

- **Spec-held gate, run by the orchestrator before the reviewer launched:** `tools/lint.sh &&
  check_outcomes.py p5` at `fcb11dc` → `gate: p5 ok`. The unit lane ran 947 passed and 7 xfailed
  (floor 946). The four planted mutants were killed (read-only 51/51, oracle 2/2, counter 1/1,
  realpath 6/6). Stages: 2 passed and 7 xfailed against their pins. Harness, examples, collect,
  docs, ledger, figures and ids were all ok. This gate's green covers only the mutants it lists; it
  does not close the classes below. Log: `.local/review1/spec-gate.log`.
- **The profile's verify, run by the reviewer in its own venv:** lint passed. 954 collected, 947
  passed, 7 xfailed, 0 skipped (`logs/verify.log`).
- **Throwaway-environment drives:** every probe ran through `tools/temp_site.sh`, never against
  real state:
  - `probe_parser`: 44/44 parser cases as expected;
  - `probe_engine`: engine start, reads, `EROFS`, and the oracle against the counter;
  - `probe_escape`, `probe_dirmode`, `probe_edges`, `probe_s3loc`, `probe_staging_holder`,
    `probe_failed_pull` and `probe_failed_start`;
  - the bundle-loop scenario: stages 1 and 2 pass with no marker, and 3 to 9 xfail.
- **Mutation sweep by the reviewer:** 41 hand mutants in `git archive` copies under scratch. 37 were
  killed and 4 survived, and each survivor also passes the full unit suite
  (`logs/survivors_fullsuite.log`).
- **R10:** ungraded. The test is `tests/fuse/test_integration.py::test_zip_source_mount_readdir_lists_top_level_members`,
  under the `integration` marker. It skips here ("requires Linux with libfuse and /dev/fuse",
  `logs/r10.log`) and is graded on a Linux host with `/dev/fuse` by its pass count.

## Requirement → evidence matrix

| R-ID | Implemented by | Verified how | Status |
|------|----------------|--------------|--------|
| R1 | `tier/spec.py` (keys, types, `_archive_location`, `_sync`, `_rate`) | `probe_parser`: both `PLAN.md` examples load as written; type, location and rate are carried; `sync` on zip/tar is refused naming the tier | ✅ |
| R2 | `_refuse_staging`, `_refuse_sharded` | `probe_parser`: four `staging` cases, the sharded example, and `sharded` on posix. S2: the holder-naming check is untested | ✅ (S2) |
| R3 | role check in `TierSpec.from_data` | `probe_parser`: 7 cases refused, naming the tier | ✅ |
| R4 | `_validate_stack` | `probe_parser`: refused with no stage tier, a node tier below, S3 below, two shared tiers, or node-then-shared; shared posix plus a node tier loads. The `eligible_tier` error is unreachable from a loaded spec | ✅ |
| R5 | resolved roots and state directory in `_validate_stack` | `probe_parser`, 8 cases; `tests/tier/test_spec.py:546`. S1: the S3-location clause is untested | ✅ (S1) |
| R6 | archive branch of `OverlayEngine.start`; `TierRegistry.enlist` | `probe_engine`: an `ArchiveTier` over the named location; the second start is OK; the archive is unchanged; a changed archive is refused (`probe_edges` B) | ✅ |
| R7 | `_stage_bundle`, `PosixTier.usage` | `probe_engine`: one `.terrace/bundles/src.tar` at its uncompressed size; the oracle equals the counter; the listing equals the members. **F3** breaks it for some tier names | ❌ (F3) |
| R8 | `tier/archive.py`, the read path | `probe_engine` reads all three types; loop stages 1 and 2 pass. **F1** and **F2** break it on reachable inputs | ❌ (F1, F2) |
| R9 | guards in `engine/overlay.py` | `probe_engine`: 16 by-path and 2 by-handle calls fail `EROFS`; the archive is unchanged | ✅ |
| R10 | `tests/fuse/test_integration.py:202` | collected under `integration`; skips on this host | ungraded |
| R11 | `PLAN.md`, `AGENTS.md` | `PLAN.md:1238`, `:643`, `:653`, `:290`, `:295`, `:836`; the `AGENTS.md` seed row is removed and the archive rows are narrowed. **F4**: the operating manual misses new symbols | ✅ (F4) |

Unmapped changes:
- The new seed `issues/source-directory-mode.md` and its `ROADMAP.md` entry.
- Residual notes in five seeds.
- The `AGENTS.md` figures.
- `try`/`finally` hygiene in loop stages 7 and 8.
- The stage-3 pin.

All are ledger or loop-rule bookkeeping and creep nothing.

## Findings

### [CRITICAL/CONFIRMED] F1 — A damaged or encrypted ZIP member raises a non-`OSError` out of the VFS API
- **Where:** `src/terrace/tier/archive.py:438-441`, the ZIP branch of `_extract`. It is reached
  through `ArchiveTier.read` (`:544`) from the promotion in `OverlayEngine.open`
  (`engine/overlay.py:762`) and from `_serve` (`:812`).
- **Failure scenario:** a ZIP source holds a member with a bad CRC-32, or an encrypted member.
  - `open` raises `zipfile.BadZipFile: Bad CRC-32` or `RuntimeError: File 'bad.txt' is encrypted,
    password required for extraction`.
  - Through FUSE, mfusepy logs an uncaught exception and returns `EINVAL`.
  - On the base no spec could reach `_extract`; this diff makes the escape reachable.
- **Evidence:** `probe_escape.py`, `logs/probe_escape.log` (`NON-OSError ESCAPED`).
- **Touches:** § 11 (the engine API contract: every failure surfaces as an `OSError`) and R8. The
  Known open violations row for § 11 names only `EngineError` and `LookupError`. The note this diff
  adds to `issues/engine-error-mapping.md` covers only the start-time scan.

### [HIGH/CONFIRMED] F2 — A directory member without owner write makes every read below it fail `EACCES`
- **Where:** the promotion path. `engine/transfer.py:37` reaches `tier/posix.py:189-192`, which
  creates the stage ancestor with the archive's exact mode bits; the rename into it is then refused.
  The diff fixes only directories with no mode (`archive.py:52`, `:502`).
- **Failure scenario:** a zip, tar or tar.gz source whose directory member is `0o555` (typical of an
  archive of a read-only tree). Opening any member below it as a non-root user fails `EACCES`. The
  same archive with `0o755` reads fine. The failure leaves nothing behind: no temp, intent or
  counter.
- **Evidence:** `probe_dirmode.py`, `logs/probe_dirmode.log`, `logs/probe_dirmode_after.log`.
- **Touches:** R8 ("every member read SHALL return the archive's bytes"). The diff files the general
  case as `issues/source-directory-mode.md`, pre-existing for POSIX and S3 sources. Whether R8
  covers it for archive sources is a ruling for the maintainer (below).

### [MEDIUM/CONFIRMED] F3 — The source tier's name becomes the bundle's file name unchecked
- **Where:** `bundle_path` (`archive.py:165-167`), called at `overlay.py:158`. The parser accepts any
  non-empty tier name, and this diff introduced the first path built from one.
- **Failure scenario:**
  - A source named `.cold` or `a/b`: the engine counts 10240 B and 1 file on `scratch`, but
    `PosixTier.usage()` counts 0 (it counts only non-dot `*.tar` directly in `bundles/`), so an
    audit rebuild would "correct" the counter to a wrong value.
  - A source named `../../../outside`: the bundle is written outside every tier root and still
    counted against `scratch`.
- **Evidence:** `probe_edges.py`, `logs/probe_edges.log` § A (`AGREE=False`; the `deep-dotdot`
  path).
- **Touches:** § 4 (`usage()` as the rebuild oracle) and R7 ("none outside any tier root").

### [MEDIUM/CONFIRMED] F4 — The operating manual misses what this diff adds to gated paths
- **Where:** `AGENTS.md:243`, the high-blast-radius row for `engine/transfer.py — copy`.
- **Failure scenario:** the next cycle's plan and review read `AGENTS.md`'s gated list and miss the
  new places that carry the same risk:
  - The row calls `copy` "the single place an intent bracket wraps a real byte move, and where tier
    counters are adjusted". `_stage_bundle` (`overlay.py:188-220`) now does both and is on no row.
  - Two Known open violations rows rest on "every write over an archive source is refused
    `EROFS`", but four of the guard sites are on no row: `mkdir` (`:434`), `unlink` (`:500`),
    `rmdir` (`:514`) and `_set_meta` (`:732`).
  - `OverlayEngine.read_only` and `TierRegistry.enlist` (`registry.py:142`), the archive source's
    only swap detection, appear nowhere in `AGENTS.md`.
- **Evidence:** `grep -n 'enlist\|read_only\|_stage_bundle\|signature' AGENTS.md` returns nothing.
- **Touches:** § Conventions (the operating manual changes with the code). The high-blast-radius
  list is the maintainer's to change.

### Surviving mutants (the code at HEAD is correct; a test is missing)

Each survivor routes as a sweep over every decision in the function it sits in.

| # | Severity | Where | What survives | Evidence |
|---|---|---|---|---|
| S1 | MEDIUM, blocks | `tier/spec.py:432` (`_validate_stack`, high-blast-radius) | Dropping the S3-location branch from the overlap key lets a zip source at `s3://b/p/a.zip` load beside a node-scoped S3 stage at `s3://b/p`. HEAD refuses it. Reachable R5 input | `logs/probe_s3loc.log` |
| S2 | MEDIUM, blocks | `spec.py:389` (`_refuse_staging`) | Dropping the POSIX type check makes the refusal name a shared S3 tier as "the shared POSIX stage tier". This breaks R2's PLAN-gate Clarification | `logs/probe_staging_holder.log` |
| S3 | LOW | `overlay.py:214` | Without the rollback, a failed pull (a truncated gzip raises `EOFError` at start) leaves a `promote` intent unresolved (§ 1, bracket discipline) | `logs/probe_failed_pull.log` |
| S4 | LOW | `spec.py:289` | `sync` on a posix or s3 tier is accepted silently. R1 names zip and tar only, and both are still refused | `probe_parser` |

**Checked and dropped by the reviewer:**
- A refused restart over a changed archive leaves the overlay `mounted`. A POSIX source whose root
  went missing behaves the same, so this is pre-existing for every start failure
  (`logs/probe_failed_start.log`).
- Stage 3's stop at the eviction check is not this diff's defect.

## Human-gate triggers

**Triggered.** F1 cites `tier/archive.py` and `engine/overlay.py` (`open`, `_serve`). F2 cites
`engine/transfer.py` and `tier/posix.py`. F3 cites `archive.py` and `posix.py` `usage`. All of these
are on § Invariants' high-blast-radius list. The gate holds until publish: a later clean cycle still
needs the maintainer's sign-off recorded here.

## Routing proposed to the maintainer (not yet ruled)

- **F1, as a class:** every non-`OSError` an archive read can raise at a member read becomes an
  `OSError` (`EIO`) at the adapter boundary, naming the member. That includes `BadZipFile`, the
  encrypted-member `RuntimeError`, `zlib.error`, `EOFError`, `tarfile.ReadError` and the
  unsupported-compression `NotImplementedError`. One pinned test per shape, for all three archive
  types, through the engine API.
- **F2, a ruling first:** does R8 cover a source directory without owner write? The foreman
  recommends yes, for archive sources: R8's wording is "every member read".
  - Proposed fix: a stage-side directory made by promotion always carries owner `wx`, while the
    catalog keeps the archive's recorded mode.
  - `issues/source-directory-mode.md` keeps the POSIX and S3 cases.
- **F3:** tier names that become path components are refused at load. A name SHALL NOT be empty,
  start with `.`, or contain `/` or `..`. The rule binds every tier, since any name may later build a
  path. `bundle_path` asserts that its result lies inside `bundles/`.
- **F4:** an `AGENTS.md` diff adding `_stage_bundle`, the four guard sites, `read_only` and `enlist`
  to the high-blast-radius table, and fixing the "single place" wording. The table is the
  maintainer's, so the diff is shown to him before it lands.
- **S1 and S2:** a mutant sweep over every decision in `_validate_stack`'s overlap keys and in
  `_refuse_staging`, with a test that kills each mutant.
- **S3:** a test that a failed pull resolves its intent.
- **S4:** `sync` is refused on every tier but `tar.gz`, which is the message P4's refusal already
  writes for other tier types.

## Sign-off on review cycle 1 (2026-12-16)

The maintainer signed off the remediation as routed above, F1 to F4 and S1 to S4, on 2026-12-16.

- **F2 is ruled yes:** R8 covers a `0o555` directory member, for archive sources. The reading is
  recorded in `GOAL.md` § *Clarifications*. The POSIX and S3 cases stay with
  `issues/source-directory-mode.md`.
- **F4's diff to the high-blast-radius table is not yet approved.** The table is the maintainer's; the
  diff is shown to him whole, and lands only on his answer.

The human gate recorded under *Human-gate triggers* still holds until publish: a later clean cycle
needs the maintainer's sign-off recorded here.


## Review cycle 2 — changes-requested (2026-12-16)

- **Reviewed commit:** `8cf2ae1a62a424190d5d302497d2950b38e66b26`  ·  **Base:** `origin/main`  ·  **Mode:** the
  default, a fresh blind pass over the full spec-excluded diff, by a fresh subagent with no sight of
  `PLAN.md`, `TECH.md`, `research/` or this file. The sequential fallback did not run.
- **Contract:** one `GOAL.md` commit lands after the first build commit, `5a502cd`. It records the
  maintainer's ruling on review 1's F2 as a dated R8 Clarification, and the maintainer signed it off.
  The reviewer graded that `GOAL.md`.
- **Human gate:** triggered again. G1 cites `tier/archive.py` `index`, which is on the
  high-blast-radius table, and G2 and G3 cite `tier/archive.py`, which the short list gates whole
  (§ Invariants → High-blast-radius paths). The cycle-1 trigger still holds too.

Evidence is in the worktree's git-ignored `.local/review2/`: the reviewer's probes and logs at its
top level, and the orchestrator's re-runs and routing probes in `orch/`.

### Verification run

- **Spec-held gates, run by the orchestrator before the reviewer launched** (`.local/review2/gates.log`):
  - `uv sync` and `tools/lint.sh` pass: all five checks, SPDX on 91 files.
  - `check_outcomes.py p5` gives `gate: p5 ok`:
    - 110 of 110 named rows pass;
    - the four frozen mutants are killed;
    - stages: 2 pass and 7 xfail against their pins;
    - the lane runs 992 passed and 7 xfailed (floor 946).
    - The R10 test is collected and skips here.
  - `remediation/review1.py all` gives `review1: all ok`:
    - 45 rows pass;
    - 35 listed mutants are killed, and 2 are ruled equivalent.
  - These listed-mutant gates are evidence about their lists, not that the classes are closed.
- **The profile's verify, run by the reviewer:** lint passes. `uv run pytest -n auto -m unit` gives
  992 passed, 7 xfailed, 0 skipped and 0 failed. 999 unit and 20 integration tests are collected
  (`verify-unit.log`, `verify-lint.log`).
- **Drives:**
  - `tools/temp_site.sh sh .local/review2/drive_cli.sh` drives the real CLI: the ZIP example loads
    through to the mount-point check; `staging` and `sharded` are refused with their texts; a stage
    symlinked into the source is refused (`drive_cli.log`).
  - Engine probes use self-contained temporary sites: `probe_parser`, `probe_special_members`,
    `probe_bundle_deleted`, `probe_index_interleave`, `probe_index_race` (with its wide variant) and
    `probe_stage3`.
- **R10:** ungraded. The host has no Linux `/dev/fuse`.
- **Prior findings re-verified by the orchestrator** (Step 3.4, default mode), by re-running review
  1's recorded probes from `.local/review1/` through `tools/temp_site.sh` at `8cf2ae1`. Logs are in
  `.local/review2/orch/r1-*.log`.
  - **F1 stays fixed** (`probe_escape`). A bad-CRC member and an encrypted member each fail `open`
    with `OSError` errno 5 naming the member (`Cannot read archive member: zipfile.BadZipFile …`,
    `… RuntimeError: File 'bad.txt' is encrypted …`). The source residency stays clean and no
    intent is pending.
  - **F2 stays fixed** (`probe_dirmode`, `probe_dirmode_after`). As a non-root user, a member below a
    `0o555` directory reads the archive's bytes for zip, tar and tar.gz, as below `0o755`. `getattr`
    keeps 555. No partial temp and no pending intent remain, and the counter equals the oracle.
  - **F3 stays fixed** (`probe_edges` § A). The source names `.cold`, `a/b`, `../../escaped` and
    `../../../outside` are all refused at parse (`Invalid tier name …`).
  - **F4 is fixed.** The high-blast-radius table names `enlist`, `_stage_bundle`, `read_only` with
    `_refuse` and the `EROFS` guards, `_stage_dir_owner`, `materialize_dirs` and `signature`
    (`AGENTS.md:238-259`). The build commit records that the table diff landed on the maintainer's
    approval.
  - **S1 to S3 stay fixed:**
    - `probe_s3loc`: a zip at `s3://b/p/a.zip` beside an S3 stage at `s3://b/p` is refused, naming
      both.
    - `probe_staging_holder`: the `staging` refusal says the stack has no shared POSIX stage tier
      rather than naming an S3 tier.
    - `probe_failed_pull`: the truncated gzip still raises `EOFError` at start, with no intent row,
      zero counters and no bundle left.
  - **S4** is held by the `review1.py` rows (C1-S4, 2 of 2) and its two mutants.

### Requirement → evidence matrix

| R-ID | Verified how (reviewer unless noted) | Status |
|------|--------------------------------------|--------|
| R1 | `probe_parser`: both non-sharded `PLAN.md` examples load as written, with type, `LocationSpec` and rate `Rate(count=4, period=86400.0)` carried; `sync` on zip and tar is refused naming the tier; the CLI drive loads the zip spec | ✅ |
| R2 | `probe_parser` and the CLI drive: `staging` is refused naming the holder, or the missing one; `sharded = true` is refused naming `issues/sharded-archive-sources.md`, and stage 9 pins it | ✅ |
| R3 | `probe_parser`: an archive at a stage position is refused naming the tier | ✅ |
| R4 | `probe_parser`: refused with no stage tier, a node-scoped stage, an S3 stage, or a second shared tier; shared plus node loads | ✅ |
| R5 | `probe_parser` and the CLI drive: a symlinked stage, an archive under a symlinked directory, and a symlinked state directory are each refused naming both; `test_symlinked_root_overlap_is_refused[stage]` | ✅ |
| R6 | the unit rows for restart, moved archive and rewritten archive; `probe_bundle_deleted` second starts. G1 sits on the second-start path | ✅ (G1) |
| R7 | unit `test_staged_bundle_*`; `probe_bundle_deleted` case B: one file, counted equals walked | ✅ |
| R8 | `loop-stages.log`: stages 1 and 2 pass with no marker; the helper's spec has no `staging`; hard-link, sparse, duplicate and `0o555` rows pass. **G2** lists ZIP special members; **G3** is a surviving mutant on the TAR exclusion | ❌ (G2, G3) |
| R9 | `test_archive_readonly.py`: 16 calls × 3 formats fail `EROFS` and the archive is unchanged | ✅ |
| R10 | `tests/fuse/test_integration.py::test_zip_source_mount_readdir_lists_top_level_members` is collected and skips on this host | ungraded |
| R11 | each listed `PLAN.md` and `AGENTS.md` passage is rewritten and its claims checked. **G4**: a stale measured figure. **G5**: wrong line anchors | ✅ (G4, G5) |

No R-ID is met by a committed `spec/` artifact. R11's documents are in the graded diff, so the
reviewer graded every row.

Unmapped changes, none blocking:
- `_refuse_unsafe_name` binds every tier name (F3's routing);
- `sync` is refused on POSIX and S3 tiers too (S4's routing);
- the new seed `issues/source-directory-mode.md`, its `ROADMAP.md` entry, and dated notes in six seeds.

### Findings

#### [CRITICAL/CONFIRMED] G1 — A first source lookup racing the index build raises `AttributeError` out of `readdir` (second of class: F1)
- **Where:** `src/terrace/tier/archive.py:320-332` (`index`, `_build_maps`) and `:562` (`list`). It
  is reached from `engine/overlay.py:378` (`_populate`, from `readdir` at `:429`) and from `_ensure`'s
  `source.stat`.
- **Failure scenario:**
  - On a second start the catalog root already exists, so `start` never indexes the archive.
  - `index()` returns early once `_members` is set, and `_build_maps` sets `_members` before it
    builds `_children`. No lock covers the pair.
  - A thread whose first source lookup arrives while another thread is inside `_build_maps` reads
    `_children` as `None`. `readdir` then raises `AttributeError: 'NoneType' object has no attribute
    'get'`, which is not an `OSError`.
- **Evidence:** `probe_index_interleave.py` pauses thread A inside the real children loop. Its only
  stand-in is the list `_load_cache` returns. Thread B's `readdir('/b')` raises the `AttributeError`,
  and the traceback runs overlay.py:429 → :378 → archive.py:562 (`probe_index_interleave.log`). The
  orchestrator re-ran it at `8cf2ae1` with the same result (`orch/rerun-probe_index_interleave.log`).
- **Reach:**
  - 14 natural trials under the GIL, with 8 to 32 staggered threads, did not hit it
    (`probe_index_race*.log`).
  - On the free-threaded build, a first-class target (§ 10), nothing serializes the window. That is
    reasoned, not run.
  - It loses no data. The call fails, and a retry after the build lists correctly.
  - It is CONFIRMED by a forced interleaving of unchanged tree code, the same standard as the
    single-thread injection behind § *Known open violations*' § 5/10 row.
- **Touches:** § 11 (failures are `OSError` subclasses) and § 10 (free-threaded safety); R6's
  second-start path.
- **Second of class: F1.** Review 1's F1 was a non-`OSError` escaping the engine API over an archive
  source, at a damaged member read. G1 is another origin of the same class, which F1's routing (map
  at the member-read boundary) does not reach. By the foreman's gate it stops for a design ruling
  before any remediation round (routing below).

#### [MEDIUM/CONFIRMED] G2 — A ZIP entry with a special-file mode is listed and read as an empty file
- **Where:** `src/terrace/tier/archive.py:371-380` (`_scan_zip`). Every entry that is neither a
  directory nor a symlink becomes `'file'`.
- **Failure scenario:** a ZIP whose entries carry unix modes for a FIFO (`0o010000`), a character
  device (`0o020000`), a block device (`0o060000`) or a socket (`0o140000`). Each is listed at the
  root as a regular file and reads `b''`. R8's PLAN-gate Clarification says device, FIFO and
  character members are not listed. The TAR scan skips them.
- **Evidence:** `probe_special_members.py` (`probe_special_members.log`). For ZIP, `readdir("/")`
  lists blockdev, chardev, fifo and socket as `'file'`, and each reads `b''`. For TAR it lists only
  `/regular.txt`. The orchestrator's re-run matches (`orch/rerun-probe_special_members.log`).
- **Touches:** R8 and its Clarification on member names.

#### [MEDIUM/CONFIRMED] G3 — The TAR special-member exclusion has no test (surviving mutant)
- **Where:** `src/terrace/tier/archive.py:420-421` (`_scan_tar`).
- **What survives:** replacing `elif info.isreg():` with
  `elif info.isreg() or info.isfifo() or info.ischr() or info.isblk():` (`mutant-M1.diff`). The
  archive tier, the engine archive files and the loop helper pass under it: 177 passed
  (`mutant-M1.log`). One unrelated helper failure in the first parallel run passed 3 of 3 alone on the
  clean tree (`helper-flake.log`). M1 was reverted, and `git diff --quiet` confirmed it.
- **Why it is a finding:** a tar of a tree that holds a named pipe is ordinary input, and the mutant
  breaks R8's Clarification on it. The code at HEAD is correct; a test is missing.
- **Touches:** R8.

#### [HIGH/CONFIRMED] G4 — `AGENTS.md` keeps a stale measured figure
- **Where:** `AGENTS.md:943`, which says SPDX headers are carried by "all 88 `.py` files under
  `src/`, `tests/` and `tools/`".
- **Evidence:** `git ls-files` gives 91, after the three test modules this diff adds, and
  `tools/lint.sh` prints `SPDX header pair on all 91 .py files` (`verify-lint.log`, `gates.log`). The
  diff updated every other measured figure, and the reviewer checked each.
- **Touches:** § Conventions (the same-commit rule: this file's measured figures have no other
  owner).

#### [LOW/CONFIRMED] G5 — `PLAN.md`'s new Decision-row anchors point at the wrong lines
- **Where:** root `PLAN.md` § *What the tree does not yet do*, lines this diff changed (`:296`,
  `:297`, `:301`).
  - `_repack` is cited at `tier/archive.py:575`; it is at `:610`.
  - Decision 7's stack rule is cited at `tier/spec.py:398`; that line is inside `_refuse_staging`, and
    the rule is in `_validate_stack` (`:410`, message at `:432`).
  - Decision 1 cites `engine/overlay.py:188`; that line is the root `stat`, and `_stage_bundle` is
    called at `:186` and defined at `:195`.
- **Evidence:** `grep -n` on the three anchors and the definitions at `8cf2ae1`. The prose is
  accurate.
- **Touches:** R11.

#### [LOW/CONFIRMED] G6 — A new seed note misstates what a deleted bundle does
- **Where:** `issues/eviction-one-hop.md`, the 2026-11-28 note (`:132-133`). It says a bundle deleted
  out of band during a mount "is pulled again by the adapter's `index()`, outside any intent, so the
  re-pull is unjournaled and recounted".
- **Evidence:** `probe_bundle_deleted.py` (`probe_bundle_deleted.log`):
  - Deleted during a mount, after the first read: the bundle is not re-pulled. The next member read
    fails `FileNotFoundError` naming the bundle path.
  - Deleted before a second start touches the archive: re-pulled and counted once (counted 10247 =
    walked 10247).
  - Deleted between mounts: counted twice (20480 counted against 10240 walked). That is the case
    `issues/audit-command.md`'s note describes correctly.
- **Touches:** the rubric's seed rule (a seed that misstates the defect is a real finding).

**Convention observation, not counted as a finding.** The diff adds four lines past § *Code style*'s
120 characters: `src/terrace/tier/archive.py:240` (127), `tests/engine/test_archive_readonly.py:134`
(121), `tests/engine/test_archive_source.py:4` (121) and `tests/fuse/test_adapter.py:78` (122).
`tools/lint.sh`'s ruff selection does not check line length. This repo's § Conventions grades code
style, while the rubric excludes style nits, so the maintainer decides; the routing fixes them with
G4.

**Checked and dropped:**
- `sqlite3.OperationalError: database is locked` under 32-thread adoption is § 2's documented busy
  timeout.
- An archive tier declared `role = "source"` at position 2 gets the generic "Exactly one tier must
  have role = source" text; this is reach.
- Stage 3's new pin is accurate (`probe_stage3.log`).

**Dropped as unexecuted:** the reviewer read from the code, but did not run, that a tar.gz pull over
an S3 location holds the whole compressed object in memory at mount (`S3InnerLocation.open_read`).
`S3InnerLocation` predates this diff, and the whole-object read is the class
`issues/s3-tier-whole-object-reads.md` already owns (§ *Known open violations*, § 4), so nothing is
filed here.

**Conduct note.** The reviewer reports running `git show origin/main:<path>` on four source files, to
compare line lengths against the base, which its prompt forbade. It read base-branch source only:
nothing under `spec/`, no `PLAN.md` or `TECH.md`, and no commit body. Blindness to author intent is
intact. The tree was clean at hand-back (`git status --porcelain` empty), the planted mutant was
reverted, and the venv's sorted `uv pip freeze` matched before, mid-run and after.

### Human-gate triggers

**Triggered.**
- G1 cites `tier/archive.py` `index` (on the high-blast-radius table) and reaches `engine/overlay.py`
  `readdir`/`_populate` and `_ensure`.
- G2 and G3 cite `tier/archive.py` `_scan_zip` and `_scan_tar`, which the short list gates as part of
  `tier/archive.py`.
- No remediation starts without the maintainer's sign-off. G1, as second of its class, also needs his
  design ruling. The gate holds until publish.

### Routing proposed to the maintainer (not yet ruled)

**G1, two options side by side** (a second finding of one class).

| | (a) The case-by-case fix | (b) The by-construction fix |
|---|---|---|
| **What** | `ArchiveTier` publishes its index atomically. `_build_maps` builds both maps in locals and assigns `_children` before `_members` (the field `index()` tests), or one tuple holds both. Either that, or `index()` takes a tier-local lock with a re-check inside, so one build runs and every caller waits for it. `reindex()` shares `_build_maps` and gets the same treatment. | One boundary for the whole engine API. Every VFS-operations method the adapter calls (17 today) runs through one wrapper. It re-raises an `OSError` unchanged and turns any other exception into `OSError(EIO)` naming the original, logged with its traceback, so no later origin can escape. |
| **Closes** | G1's race and its wrong result. The class stays open: the next unmapped origin escapes again. | The class (§ 11) for every origin, present and future. It does not fix G1's behaviour: the racing `readdir` fails `EIO` on a valid directory instead of listing it, so (a) is still needed. |
| **Pins** | A test that forces the interleave G1's probe uses (a pause between the two maps on a second start) and asserts that both `readdir` calls list their members. Mutants: publish `_members` first; drop the lock or the re-check; build in place. Run under 3.15 and 3.15t. | A test per engine-API method that injects a non-`OSError` below it and asserts `OSError` with `errno == EIO`. One additive mutant: remove a method from the wrapped set. |
| **Cost** | About ten lines in `tier/archive.py` (high-blast-radius: `index`). | About 25 lines in `engine/overlay.py`. Probed in an exported copy at `8cf2ae1` (`orch/boundary_plant.py`, `orch/boundary-unit.log`): all 992 non-xfail unit tests pass under the wrapper, and G1's probe then gets `OSError: [Errno 5] AttributeError: …`. But it changes § 11's contract text and its § *Known open violations* row, and it sits across every high-blast-radius method of `overlay.py`. `EIO` also hides the specific defect from the caller, though the log keeps it. |
| **Owner** | This cycle. | `issues/engine-error-mapping.md` already owns this boundary: its R3 says the VFS API shall raise only `OSError` subclasses, and its open question is a blanket mapping against per-site errnos. (b) is the blanket answer at the API edge, not at `EngineError`. That seed's R1, R2, R4 and R5 (the unlinked-write correctness gap and the errno for "no resident copy") stay design work that (b) does not settle. |

**Recommendation for the ruling:** (a) in this cycle, with (b) carved out of
`issues/engine-error-mapping.md`'s R3 as a `kind: refactor` seed. This cycle ships ahead of that seed,
and the seed is ordered in `ROADMAP.md` ahead of `issues/archive-journaling-and-locking.md`, the
cycle that lifts R9's refusal and widens the class. (b) is outside this GOAL's R-IDs: taking it here
would need a GOAL ruling.

**G2 and G3, one routing: the special-member ruling for both formats.** No member whose type is a
FIFO, a character device, a block device or a socket is listed or served, whatever the format, as R8's
Clarification says.
- **Fix:** `_scan_zip` skips an entry whose unix mode's type bits are `S_IFIFO`, `S_IFCHR`, `S_IFBLK`
  or `S_IFSOCK`, as `_scan_tar` skips its special members. Probed in an exported copy
  (`orch/special_plant.py`, `orch/special-unit.log`): the ZIP listing is then `/regular.txt` alone,
  the same as TAR, and all 992 non-xfail unit tests still pass, so no existing test pins the old
  behaviour.
- **Shapes to pin, through the engine API, for listing and lookup:**
  - ZIP modes `0o010644` (FIFO), `0o020644` (char), `0o060644` (block) and `0o140644` (socket), plus
    a regular `0o100644` and a mode-less entry, which stay files;
  - TAR members of type FIFO, CHR and BLK (tar has no socket type), next to a regular member, for
    both `tar` and `tar.gz`.
- **Mutant family to sweep:** in `_scan_zip`, admitting each of the four type bits as a file, one
  mutant per bit. In `_scan_tar`, admitting each of `isfifo`, `ischr` and `isblk`, one per predicate,
  plus M1. Each mutant runs under every archive type the GOAL names.
- **Consequence:** the new rows raise the unit and engine counts. `AGENTS.md`'s measured figures
  (999 unit tests, 529 engine tests, 57 files under `tests/`) move in the same commit.

**G4, G5, G6 and the convention observation: LOW and convention fixes in one commit.**
- `AGENTS.md:943` reads 91. The figure is re-measured after G2 and G3's tests land: `git ls-files`
  counts the `.py` files, and `tools/lint.sh` prints the SPDX count.
- `PLAN.md`'s three anchors are re-anchored at the remediated tree (`_repack`, `_validate_stack`'s
  stack rule, the `_stage_bundle` call).
- `issues/eviction-one-hop.md`'s note is restated as `probe_bundle_deleted` measures it: no re-pull
  within a mount (the read fails `FileNotFoundError`), and a re-pull at the next start counted once.
  The double count between mounts stays with `issues/audit-command.md`.
- The four over-long lines are wrapped to 120, if the maintainer counts them.

## Sign-off on review cycle 2 (2026-12-17)

The maintainer ruled the three calls on 2026-12-17, as recommended above, with these riders.

- **G1: (a) in this cycle, in the lock form.** `index()` takes a tier-local lock with a re-check
  inside, and `_build_maps` publishes both maps in one assignment. `reindex()` goes through the same
  path. Reordering the assignments alone is not enough: it stops the `AttributeError`, but several
  first lookups can still scan and `_persist` at once. A forced-interleave test pins it under 3.15
  and 3.15t.
- **(b) becomes a seed,** `kind: refactor`, cut from `issues/engine-error-mapping.md`'s R3 and
  ordered in `ROADMAP.md` ahead of `issues/archive-journaling-and-locking.md`. The seed records that,
  through a real mount, the FUSE binding already answers a stray exception with `EINVAL` and logs its
  traceback. (b) therefore corrects the errno; it is not a crash fix.
- **G2 and G3: signed off as routed,** as one fix with the shapes and the mutant family listed above.
- **G4 to G6 and the four over-long lines: one convention commit.** The long lines count.
- **CI flakes, noted and not fixed here.** Run 49974975609 failed on the review commit `93f5a74`, in
  `tests/loop/test_helper.py::test_an_interrupt_after_main_in_process_stops_the_caller`, macOS only.
  That commit changes no code. It gets a dated note in `issues/loop-helper-signal-windows.md`, next to
  the reviewer's `test_store_answers_then_refuses_after_stop` failure (`helper-flake.log`). The head
  must be green before publish.
- **Review 3 is scoped to this round.** It verifies each named finding with its probe, and it reads
  this round's diff blind for new defects, since the lock is new concurrency code in a gated
  function. A CONFIRMED finding in that diff goes back to the maintainer as a question.

The human gate still holds. Publish needs the maintainer's sign-off recorded here after review 3.

## Review cycle 3 — changes-requested (2026-12-17)

- **Reviewed commit:** `cd7c78d379c33555429b20b72b53ef717d705f20`  ·  **Base:** `origin/main`  ·
  **Graded tree:** `b5651534731f16177a9be19a7f5d9803abe69d22`, the head of remediation round R2.
  - `cd7c78d` adds only the out-of-Scope note below, to `issues/archive-journaling-and-locking.md`.
    It was committed before the verdict, so the pin covers it.
- **Mode:** scoped, as the maintainer ruled on 2026-12-17 (§ *Sign-off on review cycle 2*). The cycle
  ran in two parts:
  - **(A)** each named finding of review 2 was verified with its probe;
  - **(B)** a blind read of round R2's own diff for new defects: `2bf1afe`, `6653920`, `4eb5e08` and
    `b565153`, on top of `0487ec4`.
- **Reviewer:** a fresh subagent. It had no sight of `PLAN.md` (the root's included), `TECH.md`,
  `research/`, anything else under `spec/`, or this file. The sequential fallback did not run.
- **Contract:** no `GOAL.md` commit since review 2. The only one after the first build commit is
  still `5a502cd`, the ruled F2 Clarification.
- **Human gate:** triggered again. H1 cites `tier/archive.py` (`index`, and the new lock beside it)
  and § Invariants itself. The cycle-1 and cycle-2 triggers still hold.

Evidence is in the worktree's git-ignored `.local/review3/`:
- the reviewer's probes and logs at its top level;
- the orchestrator's gate run in `gates.log`;
- the orchestrator's checks and the proposed diffs in `orch/`;
- the reviewer's inputs in `inputs/`.

### Verification run

- **Spec-held gates, run by the orchestrator before the reviewer launched** (`gates.log`, at
  `b565153`, clean tree). Every step exited 0.
  - `uv sync` and `tools/lint.sh` pass: all five checks, SPDX on 91 files.
  - `check_outcomes.py p5` gives `gate: p5 ok`:
    - 110 of 110 named rows pass, and the four frozen mutants are killed;
    - stages: 2 pass and 7 xfail against their pins;
    - figures: 1015 unit, 20 integration, 545 engine, 57 files under `tests/`;
    - 0 added lines carry a spec id;
    - the lane runs 1008 passed and 7 xfailed (floor 946).
    - The R10 test is collected and skips here.
  - `check_outcomes.py ledger` gives `gate: ledger ok`.
  - `remediation/review1.py all` gives `review1: all ok`: 45 rows pass, 35 listed mutants are killed,
    and 2 are ruled equivalent.
  - `remediation/review2.py all` gives `review2: all ok`:
    - rows C2-G1 6 of 6, C2-G2 4 of 4, C2-G3 6 of 6;
    - all 13 listed mutants are killed.
  - `review2.py freethreaded`, with `REVIEW2_FREETHREADED_PYTHON` naming the 3.15t venv, reports the
    GIL disabled and C2-G1 6 of 6.
  - The profile's verify, `uv run pytest -n auto -m unit`, gives 1008 passed and 7 xfailed (1015,
    as `AGENTS.md` states), with 0 skipped and 0 failed.
  - These listed-mutant gates are evidence about their lists, not that the classes are closed.
- **Run by the reviewer:**
  - the same verify, with the same counts (`verify-unit.log`, `verify-lint.log`);
  - on 3.15t (GIL disabled, checked before and after), the three engine archive test files (108
    passed) and the racing and special-member rows 20 times (16 passed each time) (`verify-315t.log`).
- **Probes:** each probe ran on an export of `0487ec4` and on one of HEAD, with the export's `src`
  first on the path. `0487ec4`'s tree outside `spec/` is the tree review 2 graded.
- **Unavailable:**
  - The 3.15t venv has no obstore or moto, so `tests/tier/` and the full suite did not run there.
  - R10 is ungraded: the host has no Linux `/dev/fuse`, and R10 is outside this round.
- **After the seed note and this section:** `check_outcomes.py ledger` was run again on the tree with
  `cd7c78d` committed and this section written, before the review commit:
  `gate: ledger ok`, exit 0 (`orch/ledger-1.log`).

### (A) The named findings of review 2

| Finding | Verdict | Verified by | Evidence |
|---|---|---|---|
| G1 | **fixed** | reviewer | `probe_index_interleave_r3.py`, the same interleave as review 2's probe. Thread A is paused inside the real build, before it publishes. Only `_load_cache`'s list and two events are stand-ins, and no line of `src/` changes. It covers both first-lookup paths (`readdir`, and `getattr` through `_ensure`'s `source.stat`), for ZIP, TAR and TAR.GZ. **At `0487ec4`**, 9 of 15 runs fail under both 3.15 and 3.15t: each `readdir` B raises `AttributeError` (overlay.py:429 → :378 → archive.py:562). **At HEAD**, 30 of 30 pass on both builds: B waits at `archive.py:330`, both results are right, and the cache is read once. The stat path has no teeth at base, since `stat` reads only `_members`. Unforced, 16 threads × 25 trials per format (`probe_index_race_r3.py`): at base on 3.15t, 26 of 1,200 calls raise and the index loads 3 to 16 times per trial; at HEAD, 0 of 1,200 raise and it loads once, on both builds. Review 2 only reasoned about the free-threaded window; this is the first run of it. |
| G2 | **fixed**, the class | reviewer | `probe_special_members_r3.py`. ZIP FIFO, char, block and socket; TAR and TAR.GZ FIFO, char and block, plus a hard link to each; each at the root and below a directory, by listing, `getattr` and `open`. At base, 6 of 10 rows pass (every ZIP special is listed as `file`). At HEAD, 10 of 10 pass: absent from listings, and `ENOENT` on lookup. Review 2's own probe lists only `/regular.txt` at HEAD. |
| G3 | **fixed** | reviewer | M1 re-planted by context in a HEAD export (`mutant-M1-r3.applied.diff`). 6 failed, each an `AssertionError` in `test_special_member_is_neither_listed_nor_found` for `[tar\|tar.gz]-[fifo\|chardev\|blockdev]` (`mutant-M1-r3.log`). The control is M1 in a `0487ec4` export, where it survives (`mutant-M1-r3.base-control.log`). Per instance on 3.15 and 3.15t (`mutation_sweep_r3.py`), M1a–c and M2a–d are each killed by their own row. |
| G4 | **fixed** | reviewer and orchestrator | `AGENTS.md:943` reads 91. `git ls-files` counts 91 (33 `src`, 57 `tests`, 1 `tools`), and `tools/lint.sh` prints 91 (`orch/g4-g5.log`). The reviewer measured the round's other figures too: 1015 unit, 1035 total, 20 integration, 545 engine, 57 test files, and "20 skipped, 1015 deselected". It found no stale figure left (`g4-counts.log`). |
| G5 | **fixed** | **orchestrator** (the reviewer may not read `PLAN.md`) | `grep -n` at HEAD (`orch/g4-g5.log`). `engine/overlay.py:186` is the `_stage_bundle()` call. `tier/archive.py:635` is `def _repack`. `tier/spec.py:432` is the stack rule's message, inside `_validate_stack` (`:410`), which the row now names. |
| G6 | **partly fixed** — carried as a finding below | reviewer | Review 2's `probe_bundle_deleted.py` gives the same cases A to C at base and HEAD; the round changed only the note. A new case D (`probe_bundle_deleted_r3.py`) shows the note's dividing line is wrong. |
| Long lines | **fixed** | reviewer | All four named lines are now ≤ 120. The round adds 233 lines under `src/` and `tests/`, the longest 115 (`long-lines.log`). `archive.py:195` (125) is on `main` already, at `:175`. |

### Requirement → evidence matrix

Only the R-IDs this round touches. The rest stand as review 2 graded them.

| R-ID | Verified how (reviewer unless noted) | Status |
|------|--------------------------------------|--------|
| R6 | The restart, refused-restart and bundle-recount rows pass. The racing test passes 6 of 6 on 3.15, and 20 × 16 on 3.15t. The G1 probes pass 30 of 30 on both builds, and the unforced races 1,200 of 1,200 on both. | ✅ |
| R8 | `probe_special_members_r3`: 10 of 10 at HEAD (6 of 10 at base). The special rows pass, all 8 special-member mutants are killed, and loop stages 1 and 2 pass. | ✅ |
| R11 | `AGENTS.md`'s figures are all measured correct (G4), and root `PLAN.md`'s anchors are right (G5, **orchestrator**). **H1**: § 10 lacks the new lock. **G6**: the seed note still contradicts two measured cases. | ❌ (H1, G6) |

No R-ID is met by a committed `spec/` artifact. R11's `PLAN.md` part was the orchestrator's, because
the reviewer was fenced from the root `PLAN.md` this cycle.

**Unmapped changes**, none blocking:
- the new seed `issues/engine-api-oserror-boundary.md` and its `ROADMAP.md` entry (the ruling's (b));
- dated notes in five seeds;
- re-anchored citations in `issues/source-directory-mode.md`, both correct.

`issues/loop-helper-signal-windows.md`'s CI run id and commit can only be checked on GitHub, which the
reviewer did not call.

### Findings

#### [HIGH/CONFIRMED] H1 — The new index lock is not in `AGENTS.md` § 10's lock order (second of class: F4)
- **Where:** `src/terrace/tier/archive.py:283` (`_index_lock`) and `:330` (`index`), `:343`
  (`reindex`), against `AGENTS.md:711-712`. The round changes nothing in § 10.
- **What the code does:** `_index_lock` is held across I/O, so it is not a leaf: the archive scan, a
  staged bundle's `_populate` (a whole tar.gz pull), the cache read, and `_persist`'s
  `BEGIN IMMEDIATE`.
- **Evidence:** `probe_index_lock_order_r3.py` on a HEAD export, 3.15t, GIL disabled
  (`probe_index_lock_order_r3.head.315t.log`).
  - On a promotion as the mount's first lookup, the lock is taken with the source mutex and the path
    lock for `/a/one.txt` held (`index ← stat ← copy ← _serve ← open`).
  - On `readdir('/')` over an empty cache, it is taken under the path lock for `/`, and
    `BEGIN IMMEDIATE` runs with it held.
  - The real order is path locks → source mutex → index lock → SQLite write lock. § 10 names "path
    locks → source mutex → `_handles_mutex` → SQLite write lock → purge-watch mutex".
- **Failure scenario:** the order holds today. The one source lookup made inside an open transaction
  (`overlay.py:1388`) cannot run over an archive source while writes fail `EROFS`.
  - But the rule "never take the index lock inside `db.transaction()`" lives only in a docstring.
  - The rule that the coming re-pack lock is taken outside it lives only in a seed note
    (`issues/archive-journaling-and-locking.md`).
  - The cycle that lifts `EROFS` adds callers, and its plan and review walk § 10. They will find
    neither rule there.
- **Severity:** HIGH. This is stale text in a load-bearing § Invariants rule, which is drift that
  degrades a gate (rubric → Severity).
- **Second of class: F4.** Review 1's F4 was the operating manual missing what the diff added to gated
  paths. H1 is the same class: a lock the round added under a gated function, missing from § 10. The
  reviewer, which saw only G1–G6, graded it a new class. The orchestrator grades it the second
  instance, so the foreman's gate stops for a ruling.
- **Question for the maintainer:** should § 10 gain the index lock in this cycle, with its place
  between the source mutex and the SQLite write lock and the rule that nothing takes it inside
  `db.transaction()`? The exact text is under the routing below.

#### [LOW/CONFIRMED] G6 (carried, partly fixed) — The restated seed note still misstates when a deleted bundle is pulled again
- **Where:** `issues/eviction-one-hop.md:132-136`, the 2026-11-28 note as round R2 restated it.
- **Evidence:** `probe_bundle_deleted.py` (`orig_probe_bundle_deleted.r3.log`) and
  `probe_bundle_deleted_r3.py` (`probe_bundle_deleted_r3.log`). Both give the same results at base
  and HEAD.
  - **A**, deleted during a mount after the first read: the next read fails `FileNotFoundError`
    naming the bundle, and the counter still counts it (10245 counted against 5 walked).
  - **B**, deleted after a later start and before any lookup: pulled again by the first lookup and
    counted once (10247 = 10247).
  - **C**, deleted between mounts: counted twice (20480 against 10240).
  - **D**, deleted after a first start returns and before any lookup: not pulled again. `read /c.txt`
    fails `FileNotFoundError`, and the counter keeps 10240/1 against 0/0 walked.
- **What the note gets wrong:** it has A and C right, but its two rules contradict B and D:
  - "not pulled again in that mount" is false for B;
  - "deleted after a start has checked for it is pulled again by the first lookup's `index()`" is
    false for D.
- **The real line:** whether this mount's index is built yet. A first start builds it at its root
  `stat` (`overlay.py:187-188`); a later start leaves it to the first lookup.
- **Severity:** LOW. It is the same finding as review 2's G6: a seed that misstates the defect (the
  rubric's seed rule), in prose, with no code consequence. It is not a new class.

**Convention note, not counted as a finding:** round R2 adds two lines over 120 characters outside
`src/` and `tests/`:
- the `AGENTS.md` `tests/` row of the Repository map table (`:124`, 1136 characters, a table row);
- a `ROADMAP.md` entry line (`:274`, 122 characters).

Both files already hold lines of that kind. § *Code style*'s 120 characters is read here as binding
code, so the maintainer decides whether it covers Markdown.

### Out of Scope, sent to its seed

- **A re-pack can hand a concurrent reader wrong bytes**, reproduced by
  `probe_reindex_readers_r3.py` (`probe_reindex_readers_r3.log`).
  - **What happens:** one thread `put`s a member of a TAR source, re-packing and moving the next
    member's offset; readers read that next member at the tier. 3,543 of 6,151 reads at HEAD on 3.15
    returned wrong bytes of the right length, and 1,918 of 5,333 on 3.15t, about the same as at base.
    Listings and every ZIP read stayed right.
  - **Why it is out of this cycle's Scope:** it predates the round. No engine call reaches it while
    every mutating call over an archive source fails `EROFS` (R9), and no R-ID here names it.
  - **Home:** a dated note under the Notes of `issues/archive-journaling-and-locking.md`, committed as
    `cd7c78d` before the verdict.

### Observations (coverage and reach, not findings)

- **Unknown ZIP file types:** eight `S_IFMT` values outside the seven POSIX types, and a directory
  mode on a name with no trailing slash, are still served as files (`probe_special_members_r3`).
  - Only hand-built archives carry them, and R8's Clarification lists the special types this falls
    outside. This is reach.
- **`_build_maps` and `reindex` are not on the high-blast-radius table**, though the lock's guarantee
  now rests on them as well as on `index`.
  - No gated code moved, so the table's widening rule does not bind. The table is the maintainer's,
    so this is his to add.
- **`AGENTS.md` § 11 is already inaccurate:** it says a stray exception "reaches libfuse as an
  unhandled exception", while mfusepy 3.1.1 answers it with `EINVAL` and logs the traceback.
  - The text predates the round. The new seed `issues/engine-api-oserror-boundary.md` owns the fix in
    its R4.
- **Mutant MR4 survives:** dropping the lock from `reindex` passes every test. `reindex` is reached
  only by `_repack`, which no engine call reaches while writes fail `EROFS`.
  - This is a coverage observation by the mutation card's rule. It belongs to
    `issues/archive-journaling-and-locking.md`, whose cycle adds the callers. MR1–MR3 (the lock, the
    re-check and the publish order in `index`) are each killed by all six racing rows on both builds.
- **No other finding in (B).** Re-entrancy is clean: nothing under the lock calls `index()` or
  `reindex()` again.
  - A failure inside the build releases the lock and publishes nothing, and the next lookup succeeds
    (`probe_index_build_failure_r3.head.log`).
  - The escaping `sqlite3.OperationalError` and `zipfile.BadZipFile` come from build code the round
    did not change. Their class is owned by `issues/engine-api-oserror-boundary.md`.
  - `reindex` readers see the old pair or the new pair, never half of one.
  - The new seed and the edited seeds match the tree: the mfusepy `EINVAL` claim, the 18 adapter
    methods, the `ROADMAP.md` order, and the re-anchored `overlay.py:356` and `transfer.py:40`.

**Reviewer conduct.** The tree was clean at hand-back (`git status --porcelain` empty). Every mutant
was planted and restored in exports under `$TMPDIR`, never in the worktree. The sorted `uv pip freeze`
of both venvs matched the snapshots taken before the launch, as the orchestrator's re-check confirmed
(`orch/freeze-after*.txt`). The reviewer ran no `git show`, `git cat-file`, `git log -p` or body format.
It ran `git archive main` once, read-only, to export `archive.py` from `main` for the long lines'
provenance. That command was outside the prompt's named exports, but not banned, and it read only
base source. Blindness to author intent is intact.

### Human-gate triggers

**Triggered.**
- H1 cites `tier/archive.py` (`index`, on the high-blast-radius table, and the file the short list
  gates whole) and § Invariants § 10.
- The triggers of cycles 1 and 2 still hold.
- No remediation starts without the maintainer's sign-off, and H1, as second of its class, needs his
  ruling first. The gate holds until publish.

### Routing proposed to the maintainer (not yet ruled)

**H1:** § 10 gains the index lock. § Invariants is the maintainer's text, so this is a proposal and
is not applied. The exact diff is also kept as `.local/review3/orch/h1-agents.diff`:

```diff
--- a/AGENTS.md
+++ b/AGENTS.md
@@ -709,12 +709,24 @@
   write lock (up to the 5 s busy timeout) and the `UPDATE` that moves every descendant's path, so
   renaming a large directory delays the same calls, and every replay and commit to the source, for that
   long. Lock order: **path locks → source
-  mutex → `_handles_mutex` → SQLite write lock → purge-watch mutex.** Nothing holding it calls `locks.hold`, `_ensure`,
+  mutex → archive index lock → `_handles_mutex` → SQLite write lock → purge-watch mutex.** Nothing
+  holding it calls `locks.hold`, `_ensure`,
   `getattr` or `readdir` (replay never takes a path lock; a nested `hold()` inside replay is the AB/BA
   deadlock above). Nothing acquires it inside `db.transaction()`. It is re-entrant because
   `rename` takes it around its `_vacate`, and the cut around `_serve`, which takes it again to promote
   off the source; a replay does not nest it, since it runs every row it reaches under the hold its caller
   took, through `_execute_namespace_locked`.
+- **The archive index lock** (`ArchiveTier._index_lock`, one per archive tier) guards that tier's member
+  index. `index()` takes it with a re-check inside, so the first lookups of a mount build the index once and
+  every caller gets the member and children maps as one published pair; `reindex()` takes it to rescan after a
+  re-pack. It is not a leaf, and it is held across I/O: the scan of the archive, a staged bundle's `_populate`
+  (the whole tar.gz pull and decompress, when the working copy is absent), the cache read and `_persist`'s
+  transaction, so the SQLite write lock is taken inside it. It is taken under a path lock (`readdir`, through
+  the engine's `_populate` and `source.list`), under the source mutex on a promotion off the source
+  (`source.stat` in `TransferPool.copy`, from `_serve`), and under no engine lock at `start`'s root `stat`.
+  Nothing takes it inside `db.transaction()`. Nothing called under it takes an engine lock, or calls `index()`
+  or `reindex()` again: it is a `threading.Lock`, not re-entrant. Every other first lookup of a mount waits
+  for the build, for the whole scan and, when the staged bundle is absent, the whole pull.
 - **The handle mutex** (`OverlayEngine._handles_mutex`) guards the open-handle table, each handle's
   `marked_dirty` and `changing`, and the open hop records, `_hops` (§ 6). It is held for a few
   statements and never across I/O, SQL or a wait; nothing is acquired while it is held, and nothing
```

- **Where the lock goes in the order:** before `_handles_mutex`. Nothing is taken while
  `_handles_mutex` is held, so the index lock can never come after it.
- **The re-pack lock:** the rule that it is taken outside the index lock stays in the seed note. The
  re-pack lock does not exist yet.
- **The class:** a by-construction check would be a lint that every lock attribute under `src/` is
  named in § 10. That would be a `kind: refactor` seed if the maintainer wants the class closed. This
  routing does not take it.

**G6:** the note is rewritten around "before or after this mount's index is built", covering cases A
to D. The exact diff is also kept as `.local/review3/orch/g6-seed.diff`:

```diff
--- a/issues/eviction-one-hop.md
+++ b/issues/eviction-one-hop.md
@@ -129,11 +129,16 @@
   `.terrace/bundles/<source tier>.tar` in the durable tier, pulled at mount under a journal intent and
   counted by that tier's limits as one file at its uncompressed size. Nothing reclaims it: the evictor
   walks residency rows and the bundle has none, so the pressure rule this seed owns is what will. That
-  cycle's plan (§ 5) leaves two residuals here. A bundle deleted out of band during a mount is not pulled
-  again in that mount: the next member read fails `FileNotFoundError` naming the bundle's path. One
-  deleted after a start has checked for it is pulled again by the first lookup's `index()`, outside any
+  cycle's plan (§ 5) leaves two residuals here. A bundle deleted out of band during a mount does one of
+  two things, by whether it goes before or after this mount's index is built. A first start builds the
+  index itself, at its root `stat` (`engine/overlay.py:187-188`); a later start, whose catalog already
+  holds the root, leaves it to the first lookup. Deleted after the index is built, on either start, the
+  bundle is not pulled again in that mount: the next member read fails `FileNotFoundError` naming the
+  bundle's path, and the tier's counter still counts the bundle. Deleted after a later start has checked
+  for it but before the index is built, it is pulled again by the first lookup's `index()`, outside any
   intent, and stays counted once. One gone when a start looks, as after a deletion between mounts, is
-  pulled again by the start and counted a second time; that double count is `issues/audit-command.md`'s
-  (measured by that cycle's second review). A bundle larger than the durable tier's low watermark keeps
-  the tier above it, so that tier's clean copies are evicted on every tick, though reads still succeed.
+  pulled again by the start and counted a second time; that double count is `issues/audit-command.md`'s.
+  All four cases were measured by that cycle's second and third reviews. A bundle larger than the
+  durable tier's low watermark keeps the tier above it, so that tier's clean copies are evicted on every
+  tick, though reads still succeed.
 - Found by: comparing the maintainer's user story of 2026-11-11 with the tree at `64faf27`.
```

**A spot fix by ruling rather than a fourth review round.** The orchestrator recommends one. Under
code-review Step 6 the maintainer rules it, the orchestrator verifies it, and
`set_phase.py --verdict approved --ruled` pins it without counting a pass.
- **Why it fits:**
  - Both fixes are prose only. No line under `src/` or `tests/` changes. The files they touch,
    `AGENTS.md` and `issues/`, feed only `p5`'s `docs`, `figures` and `ledger` checks, and those are
    re-run.
  - The maintainer approves each text verbatim anyway: § Invariants is his.
  - This verdict sets `review.cycle` to 3, the bound. A fourth review round would be past it.
  - The orchestrator can verify both mechanically:
    - each diff lands byte for byte;
    - `tools/lint.sh` and `check_outcomes.py ledger` and `p5` stay green;
    - H1: the § 10 order is re-checked against `probe_index_lock_order_r3.py`;
    - G6: the four cases are re-checked against the two deleted-bundle probes.
- **Where it strains the rule:** Step 6's exception is written for LOW findings, and H1 is HIGH and
  second of its class. So this is the maintainer's call, made explicitly, not a default.
  - If he rules the spot fix, the record should say H1's fix was ruled as a doc-only change under that
    exception.

## Sign-off on review cycle 3 (2026-12-17)

The maintainer ruled on review 3 on 2026-12-17.

- **H1: the § 10 diff proposed above, with one sentence replaced.** In the new index-lock bullet, the
  sentence "Nothing takes it inside `db.transaction()`." becomes:

  > Nothing takes it inside `db.transaction()` today. One source lookup does sit inside a transaction, the rename replay's `source.stat` in `_execute_namespace_locked`, and it cannot run over an archive source while writes there are refused `EROFS`. The cycle that lifts the refusal has to move that lookup out of the transaction, since there it would take the SQLite write lock before the index lock.

  The bullet is re-wrapped to the file's width. The same fact goes into
  `issues/archive-journaling-and-locking.md` as a dated note.
- **The lock lint, the by-construction option for H1's class: no seed.**
- **G6: the proposed note is approved as shown.**
- **The high-blast-radius row for `tier/archive.py`:** approved as proposed, adding `_build_maps` and
  `reindex` with "and a torn index publish fails a mount's first lookups". It goes in the same commit.
- **A ruled spot fix, no fourth review round.** H1 takes Step 6's exception as a doc-only change
  whose text the maintainer approved; G6 is LOW. One convention commit holds exactly these texts. The
  orchestrator verifies it: lint, `p5` and `ledger`, and both texts checked against their probes. The
  orchestrator then records the approval as ruled.
- **The human gate is signed off for publish, on three conditions:**
  - the commit holds exactly these texts;
  - the orchestrator's verification passes;
  - CI is green on the head that is merged.

  If any fails, publish stops with the verified commit.
- **Long lines in Markdown:** § *Code style*'s 120 characters binds code. Markdown table rows and
  entry lines are not counted.

### Spot fix verified (2026-12-17)

- **Commit:** `bd6581e925b54c80b66d37d9583fce898d17cf90`, signed, on top of `b487e0a`. It touches
  `AGENTS.md`, `issues/archive-journaling-and-locking.md` and `issues/eviction-one-hop.md`, and no line
  under `src/` or `tests/`. Its diff is `.local/review3/orch/spot-fix.diff`; every check below is in
  `.local/review3/orch/spot-fix-verify.log`.
- **The texts are exactly the ruled ones:**
  - § 10: the proposed diff, with the ruled sentence in place of "Nothing takes it inside
    `db.transaction()`." The new bullet is re-wrapped at 102 characters, the widest line of the bullet
    that follows it. Its words equal the proposal's with that one substitution, checked token by token.
  - The seed note in `issues/archive-journaling-and-locking.md` states the same fact. Its claim was
    checked against the code first: the rename replay's `source.stat` is `engine/overlay.py:1388`, inside
    the `db.transaction()` opened at `:1370` in `_execute_namespace_locked`.
  - G6: `issues/eviction-one-hop.md` takes the proposed diff unchanged; its changed lines equal the
    diff's.
  - The high-blast-radius row for `tier/archive.py` is the approved one.
- **Checks, each exit 0:**
  - the ledger on the tree with the sign-off written, before the commit: `gate: ledger ok`;
  - `tools/lint.sh`: `lint: all checks passed`;
  - `check_outcomes.py p5`: `rows-p5: 110 of 110 named rows passed in 9 file(s)`, `docs: retired
    sentences absent; Managed locations and the bundle place stated`, `ledger: new seed indexed; residual
    notes present`, `figures: 1015 unit, 20 integration, 545 engine, 57 files under tests/`,
    `lane-p5: {'passed': 1008, 'xfailed': 7}; floor 946`, `gate: p5 ok`;
  - `check_outcomes.py ledger`: `gate: ledger ok`;
  - `uv run pytest -n auto -m unit`: 1008 passed, 7 xfailed.
- **§ 10 against its probe.** `probe_index_lock_order_r3.py` on an export of `bd6581e`, 3.15t with the
  GIL disabled, gives the review-3 results unchanged:
  - the index lock is taken with the source mutex and the path lock for `/a/one.txt` held, from
    `_serve`'s copy;
  - under the path lock for `/` from `readdir`'s `_populate`, where `BEGIN IMMEDIATE` runs with it held;
  - never with a SQLite transaction open.

  That is path locks → source mutex → index lock → SQLite write lock, and a lock that is not a leaf and
  is held across the build and `_persist`'s transaction, as the bullet says.
- **G6 against its probes.** `probe_bundle_deleted.py` (review 2) and `probe_bundle_deleted_r3.py` on the
  same export, 3.15, give the four cases the note states:
  - A, deleted after the index is built: `FileNotFoundError` naming the bundle, still counted (10245
    against 5 walked);
  - B, deleted after a later start and before the index is built: pulled again, counted once (10247 =
    10247);
  - C, deleted between mounts: counted twice (20480 against 10240);
  - D, deleted after a first start, which built the index: not pulled again, `FileNotFoundError`,
    still counted (10240/1 against 0/0).
- **Verdict: approved by ruling,** under the maintainer's ruling (2026-12-17). H1 takes code-review
  Step 6's exception as a doc-only change whose text the maintainer approved; G6 is LOW. The approval is
  recorded as ruled: the reviewed commit is pinned to `bd6581e` and `review.cycle` stays at 3, since no
  fourth pass ran. The pin is the spot-fix commit, not the record's: the record touches only `spec/`.
- **Publish** holds on the sign-off's third condition: CI green on the head that is merged.
