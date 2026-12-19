# Roadmap

The ordered index of future cycles, in the order they should be taken. One entry per
`issues/{slug}.md`; each **Seed** points at the pre-shaped deferral that holds the evidence.
`code terrace feature` promotes one into a `spec/{slug}/GOAL.md`, and that promotion is where
appetite, non-goals and the R-IDs get negotiated. An entry here is a candidate, not a commitment.
When the cycle lands on `main`, `code terrace roadmap` retires the seed and removes its entry.

The software factory that runs these cycles — its skills, templates and method — lives in the
operator's KB, not in this repository. The repository commits only its own records: `AGENTS.md`
§ *Factory* and § *Invariants*, this file, `issues/`, and `spec/{slug}/` for work in flight.

Entries carry no numbers, and a cross-reference names the slug rather than a position. Retiring an
entry shifts everything below it, and an ordinal reference survives that shift still grammatical and
now pointing at the wrong cycle.

This file replaces the flat phase checklist that drove the project through Phase 8. Phases 1–8 are
complete and their content is in git history; what was left of Phases 9–12, and the output of the
invariant audit run while porting the software factory, is decomposed below into cycles sized to one
appetite each. Defects that audit reproduced are recorded in [`AGENTS.md`](AGENTS.md) § *Invariants*
§ *Known open violations*.

**The order was re-triaged on 2026-11-11**, after a review of the whole tree at `64faf27` and the
maintainer's statement of the same date about what the project is for. Between adoption and that date
every engine cycle worked on one mechanism, deferred namespace replay against a POSIX source, and no
entry outside it moved. Meanwhile the loop that sets the project apart — a dataset held as compressed
bundles at the source, read and written through the overlay, and re-aggregated into those bundles on a
delay — cannot be configured from a spec file, and nothing in the engine calls the re-aggregation. The
loop's section below turns the loop green, stage by stage, on a developer machine against a local
object store. `PLAN.md` was redrawn around that story first (it landed as `plan-the-bundle-loop`), and
the helper that stands the loop up and the scenario that records how far the tree gets through it
landed as `local-bundle-loop`. The lifecycle around the loop and the mount a researcher
uses follow. Sharing the staged bundles between read-only mounts may come early; many writers on one
overlay are for a later day. The maintainer agreed this order on 2026-11-11 and ruled the decisions that
gated it; what is still open is in the next section.

**The order was amended on 2026-12-16**, after an assessment of the whole tree at `184115f` and the
maintainer's ruling of the same date. Since the re-triage nothing has run on a real mount, and four
big cycles in high-blast-radius code stand between the tree and a bundle that is rebuilt on a delay.
The maintainer's statement of 2026-11-27 puts real-cluster testing next. So a short section now leads:
the small cycles a first mount on a cluster trips over, ending in a dataset read through a mount in a
batch job. The cycle then in flight, `archive-spec-plumbing`, landed on 2026-12-17, and the rest of
the bundle loop follows that section in the order it had. The same ruling settled two design questions
the assessment raised, recorded as Rulings K and L in `PLAN.md` § *Settled rulings*.

Unremediated security findings are indexed separately in `.security/ROADMAP.md`, which is gitignored.
See [`AGENTS.md`](AGENTS.md) for why.

---

## Decisions that gate the queue

Each is the maintainer's. Remove a bullet when it is ruled; the ruling's record is the seed it names.
Ruled on 2026-11-11, and recorded in the seeds: the order of the sections below; that pressure or an
expired delay moves a copy one tier up and no further, a clean copy included
([`issues/eviction-one-hop.md`](issues/eviction-one-hop.md)); what a soft unmount leaves
([`issues/shutdown-rescue-gaps.md`](issues/shutdown-rescue-gaps.md)); one database for everything, on
storage every host sees (root [`PLAN.md`](PLAN.md) § *Settled rulings*, Ruling D); row ids
that are never reused; and the namespace rebuild, with the two parked cycles folded into it
([`issues/namespace-sync-redesign.md`](issues/namespace-sync-redesign.md)).

- **Feasibility on a real cluster.** Whether compute nodes give ordinary users `/dev/fuse` and an unmount
  helper, and how a Python 3.15 runtime arrives. It does not gate the loop's section. It is minutes of
  checking, and it decides what the mount section is
  ([`issues/hpc-deployment.md`](issues/hpc-deployment.md), questions 1 and 2). Those checks come next.
  - 2026-11-27: a probe found `/dev/fuse` open to users and a setuid `fusermount` (libfuse 2) on compute
    nodes, which is the path mfusepy takes on Linux. A real mount there waits on question 2.
  - 2026-11-27: SQLite's locks and journal mode on the home filesystem (question 6) are ruled sound
    there, which is ZFS, where the one database lives; the question is closed. Real-cluster testing
    comes soon, FUSE first.
  - 2026-11-16 (`spec/plan-the-bundle-loop/`): the check for question 6 is written. `PLAN.md`
    § *Architecture* → *The state store on shared storage* prints the commands to type on a compute
    node and a login node and the output that means the assumption holds, and the seed carries it.
    The journal mode is chosen (Decision 6, a rollback journal with `synchronous = FULL`), and by the
    maintainer's ruling of 2026-11-15 the change to it does not wait for the check.
- **What follows the loop.** The lifecycle around it or the mount a researcher uses. Decided when the
  loop's section closes.
  - 2026-12-16: ruled in part. Four entries of the mount section, and one the archive cycle then in
    flight filed, go ahead of the rest of the loop (§ *A first mount on a cluster*). What follows the
    loop once it closes is still decided then.
- **Retiring two held seeds.** `replay-cost-at-scale` and `replay-defensive-branch-coverage` describe a
  function the rebuild deletes. Retiring them waits for the rebuild to land and for the maintainer's
  confirmation.

## Queued: a first mount on a cluster

What a first mount in a batch job trips over, taken ahead of the rest of the loop by the maintainer's
ruling of 2026-12-16. Each cycle is small. The section closes when a dataset held as bundles in an
object store is read through a read-only mount in a batch job: on one node, then on another, then
after a kill. That needs no write-back, and it tests FUSE, the runtime, the tier markers and the
scheduler's kill before the write-back half of the loop is built on them. Every command on a cluster
is the maintainer's to run or to approve.

`archive-spec-plumbing` has landed, and the seed it filed, `source-directory-mode`, is the section's
fourth entry, ahead of the read-only mount: until it is fixed, a nested file of an object-store source
cannot be opened by a user who is not root (measured on 2026-12-16).

### A refused mount leaves the overlay marked `mounted`

**Seed:** [`issues/refused-start-leaves-mounted.md`](issues/refused-start-leaves-mounted.md) · `fix` · appetite small

The engine sets `shutdown_state = mounted` before it attaches a tier, and a refusal after that line
leaves it set. The next attempt raises `CrashDetected` whatever refused the first, and with no audit
the overlay cannot be mounted again. A second job on another node reaches it after a clean unmount.
Reproduced on 2026-12-16. Small, and ahead of any mount on a cluster.

### The default mount fails on a first-ever mount

**Seed:** [`issues/daemonized-mount-first-run.md`](issues/daemonized-mount-first-run.md) · `fix` · appetite small

`_daemonize_and_serve` redirects its streams before `start()` runs, and the redirection opens
`mount.log` inside the state directory — which nothing has created yet, because the exclusive lock
and the engine create it. Measured: against a fresh `state =` path the documented happy-path command
exits 1 with `FileNotFoundError`; `mkdir -p` the directory first and the identical command mounts.
`-f` is unaffected, and every unit and integration test uses foreground mode or calls
`start()`/`shutdown()` directly, so nothing in the suite covers the daemonized branch at all. Small
fix, and the first thing a new user hits.

2026-12-16 (assessment at `184115f`): the seed's notes add that the launching process exits 0 before
the FUSE session is bound, so the next line of a job script races the mount and a failed bind reports
success. Read from the code; the same function and the same missing test.

### A shutdown signal on a busy mount point never drains or rescues

**Seed:** [`issues/busy-mount-point-shutdown.md`](issues/busy-mount-point-shutdown.md) · `fix` · appetite small

The shutdown path unmounts first and moves data second. When a process still holds a file below the
mount point the unmount is refused, the daemon waits for ever on a FUSE loop nothing will end, and no
drain or rescue runs; later signals do nothing and only a kill ends it. That is a batch job's time
limit, the case the detach lifecycle exists for. Reproduced on 2026-12-16 with the injected breaker;
the refusal on a real mount is owed by the integration lane. In the same functions as
`shutdown-rescue-gaps`, and shaping decides whether they are one cycle.

### A source directory with no mode, or without owner search, blocks promotion below it

**Seed:** [`issues/source-directory-mode.md`](issues/source-directory-mode.md) · `fix` · appetite small

The engine catalogs a source directory that reports no mode as `0o644`, and a promotion creates the
stage's ancestors with those exact bits, so no file below can be promoted by a user who is not root.
An S3 source reports every directory that way; a directory whose own mode lacks owner `w` or `x` does
the same at any source. `archive-spec-plumbing` met it over a ZIP and fixed only the archive adapter
(2026-11-28). Small, and placed before the read-only mount: over an S3 source a mount meets it at the
first nested file.

### A read-only mount

**Seed:** [`issues/read-only-mount.md`](issues/read-only-mount.md) · `feature` · appetite small

A mount that refuses every mutation has a contract small enough to ship: no copy is ever dirty, every
shutdown settles `clean`, and recovery after a kill resolves promotion intents and verifies or drops
stage copies, with nothing to report lost. That recovery is the read-only slice of the audit, and it
is on the deployment path regardless: a batch job that reaches its time limit is killed, and today
the next mount of the same overlay raises `CrashDetected`. The seed also states the question the
one-mount-per-overlay rule leaves open for this workload, where a multi-node job mounts on every node
and a sweep runs many jobs over one dataset; `shared-staged-tier` takes that up.

2026-12-16: leads by the maintainer's ruling of that date, a first pass through the loop having landed
(`local-bundle-loop`). The seed's notes add the case the assessment measured: a mount on a second node
after a clean unmount is refused, and for a read-only mount the rule that admits it is complete.

### A first start refused after its archive enlists keeps the archive it refused

**Seed:** [`issues/refused-archive-first-start.md`](issues/refused-archive-first-start.md) · `fix` · appetite small

A first-ever start records an archive source's signature before it reads the archive. When the read
then fails (a truncated ZIP, measured), the start is refused, and once the whole archive is in place
every later start is refused as a changed archive, with no command to re-record it. A download cut
short on a first mount reaches it. Found as an observation by the review of `refused-start-leaves-mounted`
(2026-12-18), outside that cycle's GOAL. Placed at the end of this section pending the maintainer's
order.

## Queued: the bundle loop, driven locally

What sets the project apart, built as one thin slice before any part of it is hardened: a dataset
held as compressed bundles at an object-store source, read and written through the overlay, and
re-aggregated into those bundles on a delay. Everything here runs on a developer machine against a
local object store, engine first.

The story it builds toward, from the maintainer's statement and clarification of 2026-11-11 (quoted
in the seed of [`spec/local-bundle-loop/`](spec/local-bundle-loop/GOAL.md), retired when its cycle landed;
`git log --diff-filter=D -- 'issues/local-bundle-loop*'` finds it): a spec points at an object store, or
a tape reached over SFTP, holding one bundle or ten thousand. Bundles are pulled lazily to shared
scratch and decompressed there without being unpacked. Single files land in the RAM tier as they are
read. Every stage tier has a size limit, a count limit and a write-back delay, and either pressure or
an expired delay moves a copy one tier up, never further: to node-local disk, then to scratch beside
the bundles. What is on scratch is durable, so a job that halts can recover. A bundle is repacked and
put back to its source on its own delay or under pressure on scratch. A signal commits what has
changed to the durable tier and releases the node; a commit from a login node then rebuilds the
bundles that changed and leaves the staged ones in place for the next mount.

### A write through a handle on a stage is lost once a faster tier commits over its file

**Seed:** [`issues/stage-handle-outlives-its-file.md`](issues/stage-handle-outlives-its-file.md) · `fix` · appetite small

One entry can have handles open on two tiers: one opened on a slower stage, and a later one promoted to
a faster tier. A commit from the faster tier renames a new file over the slower tier's, and a write
through the first handle then returns success into a file no path reaches; the next commit records the
copy clean without it. Reproduced on a three-tier stack by the design review of
`racing-write-marked-clean`, with the same result before and after that cycle's change. That cycle has
since landed (`spec/racing-write-marked-clean/`). Placed beside the clean-transition work because it
breaks the same promise, a clean copy whose upstream holds its bytes; the placement has not been
negotiated.

### The copy's lifecycle is declared, not spread over five fields

**Seed:** [`issues/copy-lifecycle-state-machine.md`](issues/copy-lifecycle-state-machine.md) · `refactor` · appetite small

Whether a copy is absent, clean, dirty, committing or evicting is not stored anywhere as one thing. It is
read off `residency.state`, the queued `data` row, an intent row, and a handle's `marked_dirty` and
`written`, and nine functions move it. The fix for a write racing a commit
added one more transition, a hop's own record of the changes that met it, and still no table says who may
move a copy or when. `writeback.state` also admits an `'active'` value that nothing sets, the state a commit
in flight was reserved for. Deferred out of `racing-write-marked-clean` by its non-goals, and the seed it
was sent to does not carry it. Placed beside the clean-transition entries it describes.

### Pressure or delay moves a copy one tier up, and no further

**Seed:** [`issues/eviction-one-hop.md`](issues/eviction-one-hop.md) · `fix` · appetite small

The maintainer's tier model: every stage tier has a size limit, a count limit and a delay, and either one
moves a copy exactly one tier up, which may cascade. The tree differs twice. Eviction commits a dirty
copy all the way to the source, which `AGENTS.md` § 7 states as a rule on a reason the code does not bear
out; for a bundle source that turns pressure in the RAM tier into a re-aggregation and a push per evicted
file. And eviction drops a clean copy, where the maintainer's ruling of 2026-11-11 keeps it one tier up,
so node-local disk catches what falls out of RAM. Small, and built before the re-aggregation that depends
on it.

2026-11-16 (`spec/plan-the-bundle-loop/`): `PLAN.md` records the three rulings as settled and
`AGENTS.md` § 7 carries a note naming this seed. Moved here by Decision 1 and its sign-off ruling: the
pressure rule that reclaims a staged bundle from the durable tier, where the limits now count it.

### Reclaim stops behind copies it cannot drop, and commits them again on every pass

**Seed:** [`issues/eviction-pinned-copies.md`](issues/eviction-pinned-copies.md) · `fix` · appetite small

The eviction manager picks candidates without asking whether an open handle pins them. Once 128 held
copies lead a tier's LRU order a pass drops nothing, though droppable copies lie behind them, and the
tier stays at its limit. And a dirty copy held open on a pressured tier is committed whole on every
pass, a few seconds apart, whatever its boundary's delay. Both reproduced on 2026-12-16. Placed
beside the pressure rule, which changes where a copy goes and not which copies a pass picks, so both
outlive it.

### A file that outgrows its tier while it is written

**Seed:** [`issues/growth-past-tier-limit.md`](issues/growth-past-tier-limit.md) · `feature` · appetite big

A tier's limits are checked when a copy is admitted and never again. A file created through the mount
lands on the fastest tier at size zero and grows there: 100,000 bytes on a tier limited to 1,000,
measured on 2026-12-16, and reclaim may not move a copy with an open handle. The maintainer ruled on
2026-12-16 (Ruling K) that a file which outgrows its tier while open moves one tier up with its
handles, and that until then the write past the limit fails with `ENOSPC`. The seed's first open
question is whether that floor ships alone, since it refuses files the tree accepts today.

### Rebuild how the namespace reaches the source

**Seed:** [`issues/namespace-sync-redesign.md`](issues/namespace-sync-redesign.md) · `refactor` · appetite big

Six landed cycles and a parked seventh worked on deferred namespace replay against a POSIX source,
and each found the next defect in it: 727 lines of source added, 3,281 lines of tests and some 19,000
lines of cycle records, and a directory rename still raises `IntegrityError` over a tombstone that
nothing can remove. The seed traces the family to three properties — ids that are reused, tombstones
that occupy names, and path locks that cannot see a directory rename — and proposes to remove them.
It sits here, ahead of the bundle write-back, because a bundle cannot take a replayed operation at
all: the model that fits it is to mark a bundle dirty and rebuild it from state, which in the bundle
case has no order to discover. So the model, the schema and the bundle source come first, and POSIX
and object-prefix sources move to it afterwards, when the replay is deleted. Shaping decides whether
that is one cycle or two. Its decisions are the plan cycle's; this is the build.
High-blast-radius as a whole: it changes the schema and the gated regions of `engine/overlay.py`.

2026-11-16 (`spec/plan-the-bundle-loop/`): `PLAN.md` now records three of the five decisions (stable ids;
how a bundle source catches up; the database and the durable tier), and the seed's draft R1 says which
two remain its own (where tombstones live; what excludes a directory rename) and that how a POSIX or
object-prefix source catches up is still its decision.

### One boundary at the engine API turns any other exception into `OSError`

**Seed:** [`issues/engine-api-oserror-boundary.md`](issues/engine-api-oserror-boundary.md) · `refactor` · appetite small

Every failure out of the VFS-operations API is meant to be an `OSError`, and each origin that breaks
it has been found and fixed one at a time; two more were found over archive sources. One wrapper
around the methods the adapter calls re-raises an `OSError` unchanged and turns anything else into
`EIO`, logged with its traceback. Through a mount the binding already answers a stray exception with
`EINVAL`, so this corrects the errno; it is not a crash fix. Placed ahead of the archive journaling
cycle, which lifts the read-only refusal and adds callers behind the same API. Cut from
`issues/engine-error-mapping.md`'s R3, which keeps the per-site errnos.

### Bring archive mutations under the journal and a lock

**Seed:** [`issues/archive-journaling-and-locking.md`](issues/archive-journaling-and-locking.md) · `fix` · appetite big

Re-pack and re-sync mutate a managed location — the source archive, which for an archive source is
the whole dataset — outside any intent bracket. `'compact'` and `'resync'` exist in the journal's
action vocabulary with no producer. Alongside it, `ArchiveTier` has no tier-wide lock while
`engine/locks.py` is path-keyed, so two concurrent puts to different paths in the same archive both
snapshot the member set, both re-pack, and the second rename wins — a member vanishes with both calls
returning success. Two more in the same region: a stale staging copy silently wins over a newer
source, and the archive index cache is trusted unconditionally. Sequenced before the
finalization work, which adds callers to exactly these paths.

### The durable tier records what each staged bundle now holds

**Seed:** [`issues/durable-tier-record.md`](issues/durable-tier-record.md) · `feature` · appetite big

Decision 4 of the redrawn `PLAN.md`: beside each staged bundle on the durable tier, a member index
written once and a bundle record naming what its members are now called, which are removed, and which
altered file holds a member's bytes. With them the durable tier is the set a halted job recovers from,
even without the database: the plan cycle's prototype rebuilt the oracle from the tier's files and the
record, and not from the files alone. Written by `spec/plan-the-bundle-loop/` because no seed owned
it. Placed before the finalization entry, whose rebuild writes the record first and reads it.

### Batch archive finalization at drain and commit

**Seed:** [`issues/archive-finalization-integration.md`](issues/archive-finalization-integration.md) · `feature` · appetite big

The flagship, in the maintainer's words of 2026-11-11: write-back with delayed re-aggregation into
the compressed bundles at the source. `PLAN.md` requires one re-pack per commit or flush and never
per file; the adapter re-packs on every `put`, `set_meta`, `delete`, `mkdir`, `rmdir` and `rename`,
and nothing batches. Staged re-sync's rate limit is waived at drain in the design and unreachable in
the code, because no engine module calls `resync` at all. With the synchronization model above in
place this is its first use: a change marks its bundle dirty, and the bundle's clock or a drain
rebuilds it from state and replaces it with one atomic write. It is not a small addition.

2026-11-16 (`spec/plan-the-bundle-loop/`): the rebuild's inputs and its three triggers (the bundle's
own delay, pressure on the durable tier, a commit) are now `PLAN.md`'s, in § *The tier model* (e) and
Decision 2, and this seed builds them. It reads the record of `issues/durable-tier-record.md`, and it
carries what the plan cycle's rebuild prototype did not test.

### Archive coverage at the engine and mount level

**Seed:** [`issues/archive-tier-test-coverage.md`](issues/archive-tier-test-coverage.md) · `test` · appetite small

The adapter is well covered in isolation, and the loop's scenario drives one bundle through the
engine. This closes the archive work immediately after the code that makes the tests possible: both
modes over POSIX, tar.gz over S3 against moto, index persistence across remounts, and reconstruction
correctness after a batched finalization. Re-scope at shaping: the scenario already holds the
end-to-end case, so what is left is breadth.

### The S3 tier holds a whole object in memory to read it

**Seed:** [`issues/s3-tier-whole-object-reads.md`](issues/s3-tier-whole-object-reads.md) · `fix` · appetite small

`S3Tier.open_read` buffers the object whole, and every promotion off an object-store source reads
through it: 64 MiB on the heap for a 64 MiB object before one byte moves (2026-12-16). A file larger
than the node's free memory kills the daemon and the mount with it. Placed before the sharded
sources, whose streaming read for an inner location is the same work over the same library.

### Sharded archive sources

**Seed:** [`issues/sharded-archive-sources.md`](issues/sharded-archive-sources.md) · `feature` · appetite big

The loop at scale, in the owner's words of 2026-11-04: a center refuses a 100-million-inode quota
request and the researcher's dataset lives instead as ten thousand `.tar.gz` shards of ten thousand
images each, cascading down the tier stack just in time. Placed after one bundle works end to end,
because a shard is then both the unit that is staged and the unit that is re-aggregated, and each is
built once. That placement contradicts `PLAN.md`, which schedules sharding post-v0.1.0, so under the
plan-drift rule the cycle reconciles `PLAN.md` first. A streaming or ranged read in `InnerLocation`
is a prerequisite rather than an optimization: archive I/O is whole-blob in memory today, and a shard
of that size cannot pass through RAM. Two questions were added on 2026-11-11: whether a member is
served by offset from the staged shard instead of being unpacked to a file of its own, and how many
mounts may read one staged dataset.

2026-11-16 (`spec/plan-the-bundle-loop/`): the reconciliation this entry assigns to the cycle is done.
`PLAN.md` now queues sharded sources after one bundle works end to end, as this file does, and
answers the first of the two questions: a member is read by offset from the staged bundle, which is
never unpacked.

### A bundle source over SFTP

**Seed:** [`issues/sftp-inner-location.md`](issues/sftp-inner-location.md) · `feature` · appetite small

The user story names a tape reached over SFTP beside an object store. Bundles are fetched and replaced
whole, which is how tape wants to be used, so the adapter is three methods; the open questions are
around it: the client library, atomic replacement over a rename, a recall that takes minutes while
other calls must not wait, and a local server for tests. Split out of the extended archive sources on
2026-11-11. Last in this section because it reuses the streaming read the sharding cycle builds.

2026-11-16 (`spec/plan-the-bundle-loop/`): `PLAN.md` now places SFTP here as well. A staged bundle
shared between mounts is named by its source object's signature, which an SFTP source must take from
something other than an ETag; the seed's note of this date records it.

### The bundle loop's self-excuse audit reads one file

**Seed:** [`issues/loop-excuse-audit-scope.md`](issues/loop-excuse-audit-scope.md) · `test` · appetite small

The audit that keeps a loop stage from excusing its own failure parses `tests/loop/stages.py` alone.
An `xfail` raised in `tests/loop/conftest.py`, a collection hook that widens a stage's marker, or an
indirect `getattr(pytest, 'xfail')` call passes it, the second with unchanged counts. Nothing of the
kind is in the tree; found as surviving mutants in the loop's own review (2026-11-12). Small, and
independent of the order above.

### The S3 tier tests' moto server looks its own name up as it starts

**Seed:** [`issues/tier-moto-server-name-lookup.md`](issues/tier-moto-server-name-lookup.md) · `test` · appetite small

`tests/tier/conftest.py` starts moto's `ThreadedMotoServer`, whose bind asks the resolver for the name
of 127.0.0.1 and waits for the answer; a failed construction leaves its start waiting forever. The
same lookup hung the bundle loop's helper on the macOS runner, which now binds without it (2026-11-15).
Small, and independent of the order above.

### A signal in the helper's setup or restore window can leave its handling installed

**Seed:** [`issues/loop-helper-signal-windows.md`](issues/loop-helper-signal-windows.md) · `test` · appetite small

The bundle loop's helper restores the caller's signal handling when `main()` returns, but a signal
landing in a few-bytecode window of that setup or restore leaves the helper's handlers, or a wakeup fd
on a closed descriptor, in an in-process caller. Reached only by injecting a signal at that point;
teardown stays complete (review of `local-bundle-loop`, 2026-11-16). Small, and independent of the
order above.

### An explicit pytest file list can lose the engine fixtures

**Seed:** [`issues/test-file-list-loses-fixtures.md`](issues/test-file-list-loses-fixtures.md) · `test` · appetite small

Some explicit lists of test files that leave `tests/engine/` and come back lose
`tests/engine/conftest.py`'s fixtures for the engine file named last (17 errors, `fixture 'engine' not
found`); the same files in another order pass. The run goes red, not hollow, but a narrowed gate or a
mutant run over such a list misreads it. Pre-existing on `main`; found by the review of
`refused-start-leaves-mounted` (2026-12-18). Small, and independent of the order above.

## Queued: the lifecycle around the loop

Drain, detach with rescue, recovery after a kill, and a commit from another host: what lets a job stop at
once and finalize its source later. The engine half exists and the recovery half does not. This section
can run beside the next one; which leads is a decision for when the loop closes.

### The write-back scheduler dies on a source-only stack

**Seed:** [`issues/source-only-writeback-scheduler.md`](issues/source-only-writeback-scheduler.md) · `fix` · appetite small

On a stack with the source alone, `boundary_policies` has no entry for the source, so the scheduler's
`deadline` raises `KeyError` at its first scan after any namespace op and the pump dies. Found while
mapping the nested-rmdir replay shapes, and recorded there without a fix. Small, and it sits in the
scheduler the liveness work below changes.

### Nothing notices when a policy pump dies

**Seed:** [`issues/pump-liveness-and-loss-windows.md`](issues/pump-liveness-and-loss-windows.md) · `fix` · appetite big

A `StateThread` that raises stores the exception and exits its loop; the exception surfaces only on
`join`, and nothing monitors liveness — the mount watches the FUSE thread alone. A write-back
scheduler that dies on a transient tier error leaves the filesystem fully functional and accepting
writes while nothing ever commits upstream, which converts every bounded loss window into an
unbounded one, and the only evidence is one log line. Two configuration gaps belong with it because
they are the same failure seen from the operator's side: `max_interval` defaults to `None`, so writes
closer together than `delay` defer the commit forever, and the eviction watermarks `PLAN.md`
documents as defaults are hardcoded with no configuration key at all.

### The quiescence clock starts at a handle's first write, not its last

**Seed:** [`issues/quiescence-clock-first-write.md`](issues/quiescence-clock-first-write.md) · `fix` · appetite small

A write through a handle that is already marked runs no SQL, so the queue row's `last_write` is the
first write after the last mark. A file written steadily through one handle is due `delay` seconds
after that first write and is copied whole across its boundary every `delay` seconds while the
writing lasts. Reproduced on 2026-12-16: a row committed 1.5 s after the last write under a 60 s
delay. Lands with or after a default `max_interval`, since today's early copy is the only bound a
held handle has.

### A second SIGINT settles `detached` without rescuing

**Seed:** [`issues/shutdown-rescue-gaps.md`](issues/shutdown-rescue-gaps.md) · `fix` · appetite big

The second-Ctrl-C downgrade path settles `shutdown_state = detached` and never calls `rescue()`, so
every dirty file still queued on node-local storage is stranded behind a state that says it is safe.
Two related gaps travel with it: `umount --detach` is bounded by `drain_timeout` where `PLAN.md` says
it completes, because the daemon cannot distinguish it from a scheduler's SIGTERM; and an incomplete
rescue's stranded count is discarded rather than recorded. A note of 2026-11-11 adds that a forced
unmount settles the same state by design, so the state cannot carry the promise as written, and that
the shutdown is a state machine held in three flags. A second note of that date records a defect on
the main path: after a complete rescue the database still records copies on the node-local tiers, so
the next mount on another node is refused with "audit required". Reaching the documented semantics is
a design change and belongs in `PLAN.md` first.

2026-11-16 (`spec/plan-the-bundle-loop/`): the design change is in `PLAN.md` now, as Ruling E, and
`AGENTS.md` § 8 carries a note and a row naming this seed. Moved here by Decision 7: the tier a soft
unmount commits to is the durable tier, the first tier whose `scope` is `shared`, counting up from the
fastest.

2026-12-16 (assessment at `184115f`): three more gaps are in the seed's notes, each reproduced. A SIGTERM
during a drain is ignored. One file that cannot commit aborts the drain or the rescue and leaves the
overlay `mounted`. And a clean unmount strands the next node exactly as a detach does.

### Small gaps behind inaccurate invariants

**Seed:** [`issues/invariant-audit-gaps.md`](issues/invariant-audit-gaps.md) · `fix` · appetite small

Six independent findings from the August audit, each too small for its own cycle and each a place
where an asserted property is not the one the code has. `residency.checksum` is never written though
the spec parses `checksum = true`, so `audit --full` would have nothing to verify against.
`tier.generation` never advances in production. `intent.temp_name` is dead and the archive's sibling
`.tmp` falls outside the orphan-recognition convention. `statfs` reports an entirely full filesystem
for an unquota'd non-POSIX source. There is no directory `fsync` anywhere, so a rename's *name* is not
durable even though its data is — a design decision rather than a drive-by fix. And `S3Tier.rename`'s
docstring claims an atomicity S3 does not have. Placed before the audit, which reads several of these
columns.

### `terrace audit` — reconcile the state database against the tiers

**Seed:** [`issues/audit-command.md`](issues/audit-command.md) · `feature` · appetite big

The recovery half of a sacred invariant is unimplemented. `journal.pending()` has no consumer anywhere in
`src/`, `begin_mount` raises `CrashDetected` and nothing catches it — so after a crash the next mount
fails instead of recovering — and intents accumulate resolvable only by hand. The five-step walk is fully
specified in `PLAN.md`: marker check, residency reconcile, intent resolution, counter rebuild, report
with exit codes 0/1/2. `issues/read-only-mount.md` describes its smallest slice (markers, intents,
counters); whichever of the two is taken first builds it. It also defines what "converged" means for the
fault-injection suite and unblocks the commit cycle. High-blast-radius as a whole, being the only
component licensed to delete residency rows and quarantine files on its own reading of the world.

2026-11-16 (`spec/plan-the-bundle-loop/`): Decision 5 of `PLAN.md` settles that a mount after a kill
recovers and serves, and `AGENTS.md` § 8 carries a note and a row naming this seed. Moved here: the
walk checks the durable tier's staged bundles and their records (`issues/durable-tier-record.md`)
against the database.

### `terrace commit` — finalize the source offline

**Seed:** [`issues/offline-commit-command.md`](issues/offline-commit-command.md) · `feature` · appetite big

The project's differentiating feature and the thing the detach lifecycle was built for: drain the
queued write-back state to the source from any host that sees the shared tiers, off the expensive
allocation. Exclusive lock, direct after a detach, audit first after a crash, loss-risk ordering,
checksum-match skip, batched archive finalization, `--direct` hop collapse with stale-copy
invalidation, and `--forfeit` for data stranded on an unreachable node-scope tier. Directly
downstream of the audit. `PLAN.md` promises parallel transfers here and every copy in the tree runs on
its calling thread; the seed carries that contradiction.

### Control channel, `status` and `flush`

**Seed:** [`issues/control-channel-and-status.md`](issues/control-channel-and-status.md) · `feature` · appetite small

`src/terrace/control/` does not exist. A unix-domain socket in the state directory serving
line-oriented JSON, wired into the mount daemon, with a client library; `status` reading it live and
falling back to a direct database read when no mount is running; `flush` forcing an upstream commit
for the whole overlay or a subtree. The first cheap entry after two big ones, and it reuses the
offline read path the audit cycle introduces rather than building it twice.

### Fault injection around every crash point

**Seed:** [`issues/crash-fault-injection-suite.md`](issues/crash-fault-injection-suite.md) · `test` · appetite big

The proof obligation for the audit and commit cycles, and the largest gap between the testing strategy
`PLAN.md` describes and the one that exists. Today there are three survival tests with two SIGKILL
points, no audit, no remount and no tier evaporation. What is needed: kill points between intent, act
and confirm of every mutation type, mid-drain, mid-rescue and mid-re-sync, each followed by audit and
remount, asserting convergence and loss-report accuracy; plus tier-evaporation cases that wipe a
staging tier wholesale and assert the marker attributes it correctly. Placed right after the
operations surface closes, so a defect it finds still has a natural home.

### Concurrency stress on the free-threaded build

**Seed:** [`issues/freethreaded-concurrency-stress.md`](issues/freethreaded-concurrency-stress.md) · `test` · appetite small

The 3.15t job runs the same suite as every other job; there are no targeted stress tests despite
free-threading being a first-class target. Parallel FUSE callbacks against transfers against eviction,
and race hunting with the sampling profiler. Until 2026-11-11 this seed also held the engine's known
races, several reproduced by injection; those are defects and now belong to `racing-write-marked-clean` (landed, `spec/racing-write-marked-clean/`)
and `namespace-sync-redesign`. What stays here is the workload, which needs a surface that has stopped
moving.

### A priority lane in the transfer pool

**Seed:** [`issues/transfer-priority-lane.md`](issues/transfer-priority-lane.md) · `feature` · appetite small

`TransferPool` is one flat FIFO executor that nothing submits to: every copy in the tree runs on its
calling thread, measured during a drain on 2026-11-11. So there is no queue for a lane to reorder yet,
and shaping starts by deciding whether background copies use the pool at all, which the commit cycle
decides first. Last in this section for that reason.

### An engine start refused under `Mount.start` leaves its database connection open

**Seed:** [`issues/refused-engine-start-leaves-connection-open.md`](issues/refused-engine-start-leaves-connection-open.md) · `fix` · appetite small

A start the engine refuses puts the flag back and frees the lock, but the engine keeps its state
database connection; only a failure after the engine started closes it. A foreground mount exits, so
the cost falls on a long-lived process that retries a mount. Pre-existing on `main`; found by the
review of `refused-start-leaves-mounted` (2026-12-19). Small; pending the maintainer's order.

### Four `engine/overlay.py` citations in `PLAN.md`'s rulings table point at the wrong lines

**Seed:** [`issues/plan-ruling-citations-stale.md`](issues/plan-ruling-citations-stale.md) · `docs` · appetite small

Rulings B, C, K and L cite `engine/overlay.py` lines that held other code already on `main` at
`42bf58e`. Pre-existing; found by the review of `refused-start-leaves-mounted` (2026-12-19). Small;
pending the maintainer's order.

## Queued: a mount a researcher can use

The surface between the engine and a person on a cluster: a mount that starts, files that are theirs,
a read-only mode for datasets that are never written, and a module. Its behaviour shows only on a real
mount, which is why the lane leads it.

The mount that starts and the read-only mode moved to § *A first mount on a cluster* on 2026-12-16.

### Run the integration suite somewhere

**Seed:** [`issues/ci-integration-lane.md`](issues/ci-integration-lane.md) · `ci` · appetite big

Eleven tests — the entire drain, detach, force-umount, xattr and metadata-propagation surface, a mount
over a ZIP source, and the only real-S3 round trip — execute on no automated machine. CI has no
integration job and nothing starts MinIO. Worse, the obvious gate is a trap: `uv run pytest -m
integration` exits 0 when every test skipped, so a criterion verified that way proves nothing. Moved
ahead of the mount-level fixes below because each of them is a behaviour only a real mount shows: the
daemonized branch has no test at all, and a read-only mount is defined by what the kernel is told. The
orphan fix (landed 2026-11-06), the handle-less truncate fix and the owner of created entries (landed
2026-11-27, its real-mount check not run) and archive sources (landed 2026-12-17, their mount listing
ungraded) owe mount-level cases this lane makes run. The bundle loop's scenario runs its MinIO and
mounted halves here. Needs a Linux runner with `/dev/fuse` and a MinIO service container, and a
decision about whether the lane blocks a landing or reports.

### Symlinks can be read through the mount and never made

**Seed:** [`issues/symlink-create.md`](issues/symlink-create.md) · `feature` · appetite small

The engine adopts a source symlink and serves `readlink`, and the adapter has no `symlink` callback, so
`ln -s` through the mount fails. Making one needs a write-back path of its own, which is why it was cut
from `posix-surface-gaps` at shaping.

### Non-`OSError` exceptions escape the VFS API

**Seed:** [`issues/engine-error-mapping.md`](issues/engine-error-mapping.md) · `fix` · appetite small

The engine promises `OSError` subclasses so the adapter can map errno directly. Two paths break it:
`_serve` raises `EngineError` when no resident copy exists, and writing through a handle to a file
that has been unlinked raises `LookupError` out of `mark_dirty`. The second is the ordinary
`tempfile` pattern — create, open, unlink, write — which POSIX requires to succeed, and the adapter
maps neither, so it reaches libfuse as an unhandled exception. The existing test covers only the read
case.

### Through the mount, an object-store file is root's and no file occupies a block

**Seed:** [`issues/stat-owner-and-blocks.md`](issues/stat-owner-and-blocks.md) · `fix` · appetite small

An entry adopted from a source that reports no owner is recorded as root's, an S3 directory dates
from 1970, and `getattr` reports no blocks, so `du` says zero for every tree on the mount. Measured
on 2026-12-16 over the S3 adapter. Nothing is at risk but what the first tools a researcher runs
will show. The directory mode on the same line is `source-directory-mode`'s.

### An empty or relative `XDG_*_HOME` is used as written

**Seed:** [`issues/xdg-empty-and-relative-values.md`](issues/xdg-empty-and-relative-values.md) · `fix` · appetite small

`core/platform.py` takes `XDG_CONFIG_HOME` and `XDG_STATE_HOME` as written whenever they are set. The
XDG Base Directory specification treats an empty value as unset and ignores a relative one. Measured:
with both empty, the per-user configuration file becomes `terrace/config.toml` relative to the working
directory and an import creates `./terrace/log` there, with no error. A login script that clears a
variable by assigning the empty string is enough to meet it. The rename to Terrace changed names only
and left this as it was. The throwaway environment and the `temp_site` fixture always set both
variables to absolute paths, so no test sees either case.

### No unit test pins the extended-attribute names

**Seed:** [`issues/xattr-names-unpinned.md`](issues/xattr-names-unpinned.md) · `test` · appetite small

The adapter tests query `user.terrace.tiers` and `user.terrace.dirty` through the module's own
constants, so they pass whatever the constants hold: rebinding both to another name pair leaves all
six green. The only literal check is in the integration suite, which runs nowhere. A wrong name would
pass the unit lane and break every script that reads the attribute. Tightening an existing assertion
closes it without moving the unit count.

### Share the staged bundles between read-only mounts

**Seed:** [`issues/shared-staged-tier.md`](issues/shared-staged-tier.md) · `feature` · appetite big

The maintainer's suggestion of 2026-11-11 for the time being: the top durable tier shared read-only
between mounts, each with tiers of its own below. A multi-node job and a sweep then pull and decompress
each bundle once, where today every mount stages a copy of its own. It is tractable because a staged
bundle is a function of its source alone, so overlapping pulls are harmless and a lock only saves work;
one left by a killed mount can lapse. What forbids it today is the marker that ties a tier to one
overlay, a member index kept in each overlay's own database, and limits and eviction that assume one
owner. Requires a read-only mount, which is why it follows one.

2026-11-16 (`spec/plan-the-bundle-loop/`): `PLAN.md` § *The tier model* (g) states what sharing needs,
from the plan cycle's two-process prototype. Moved here: what it costs a mount to learn a bundle's
signature, which that prototype left open, and what it did not test, more than two mounts among it.

### A source that changed between mounts is found at the next mount

**Seed:** [`issues/source-revalidation.md`](issues/source-revalidation.md) · `feature` · appetite big

The catalog keeps what it learned of the source across mounts and never checks it: a file added to a
listed directory is not seen, a file replaced under a clean stage copy is read as it was, and a
write-back overwrites an outside change. Read from the code on 2026-12-16. The maintainer ruled on
that date (Ruling L) that the record is trusted for one mount: the first open of a file and the first
listing of a directory, each mount, check the source. Its order against the namespace rebuild is an
open question in the seed.

### Opening a resident file costs three database writes

**Seed:** [`issues/read-path-metadata-writes.md`](issues/read-path-metadata-writes.md) · `perf` · appetite small

`open` advances the LRU clock and `release` rewrites the residency row and a usage counter, so every
read of a staged file passes through SQLite's single writer. Measured once through the engine API on
a laptop: about 3,100 to 4,300 opens a second against 35,900 on the stage directly, flat from four
threads up. For a dataset opened once per file per epoch this is the hot path, and the LRU clock is
the one figure in the catalog that is safe to batch. Taking the baseline is cheap at any time; the fix
belongs beside the read-only mount, whose workload it bounds.

### The state store opens a rollback journal with `synchronous = FULL`

**Seed:** [`issues/state-store-journal-mode.md`](issues/state-store-journal-mode.md) · `fix` · appetite small

Decision 6 of the redrawn `PLAN.md`: the one database sits on storage every host sees, a network
filesystem on the maintainer's clusters, where SQLite's documentation says WAL does not work. The
design assumes `journal_mode = DELETE` with `synchronous = FULL`; the tree opens WAL with `NORMAL`, and
`AGENTS.md` § 2 and § 10 carry a note naming this seed. Small: two pragmas, two sections, and an audit
of which engine reads hold a cursor long enough to make a commit wait, which only this mode does. High
blast radius, since the pragmas are gated. Placed beside the deployment entry, whose check reads the
same filesystem; by the maintainer's ruling of 2026-11-15 it does not wait for that check, and can be
taken whenever an engine cycle is not holding `state/db.py`. Measuring throughput across SQLite's
options waits until the project is more mature.

### Deploy on an HPC cluster

**Seed:** [`issues/hpc-deployment.md`](issues/hpc-deployment.md) · `feature` · appetite big

The goal is a researcher who runs `module load terrace`, mounts at the top of a batch script, and
finds that it works — free, and maintained by the center. Its first two questions are in the
decisions above and are worth answering early, since they decide whether this section is engineering
or a policy conversation. What remains here is the modulefile, the job-script patterns, a mount per
node, and the batch scheduler's time-limit sequence. For a read-only mount that sequence needs no
rescue: the criterion is that a killed mount leaves an overlay the next job can mount. The
detach-then-commit pattern depends on the lifecycle section and joins when that closes.

2026-11-16 (`spec/plan-the-bundle-loop/`): question 6 has its check, printed in `PLAN.md` § *The state
store on shared storage* and carried by the seed. A like check for the durable tier's filesystem
(atomic rename, exclusive create, reading a replaced open file on shared scratch) is not written yet,
and belongs here.

## Queued: release

What turns the sections above into a tagged version.

### `terrace config`

**Seed:** [`issues/config-command.md`](issues/config-command.md) · `feature` · appetite small

`get`/`set`/`which`/`edit` over the layered application config, on the existing `core.config`
primitives, following the hypershell pattern. The smallest remaining cycle and pure assembly. It
completes the CLI surface, so the documentation cycle has nothing stubbed left to describe.

### Benchmark harness and honest overhead numbers

**Seed:** [`issues/benchmark-harness.md`](issues/benchmark-harness.md) · `feature` · appetite small

Throughput and latency against direct tier access, published in the docs. `PLAN.md` commits to honest
overhead accounting for a Python FUSE implementation. The published table belongs here, measured on a
system believed correct. A baseline does not wait for that: the read-path entry above takes one, and a
note in the seed proposes splitting the two.

### Documentation and v0.1.0

**Seed:** [`issues/documentation-and-v0.1.0.md`](issues/documentation-and-v0.1.0.md) · `feature` · appetite big

Sphinx and furo: quickstart, overlay-spec reference, architecture from `PLAN.md`, an operations guide
built around the job-script patterns, and a CLI reference. Then release readiness — `CHANGELOG.md` for
0.1.0, `README.md`, verified build artifacts, and the version. Consumes the benchmark numbers and
documents a surface with nothing stubbed in it. Last before the tag. Whether a first tag follows the
bundle loop alone is a question for the maintainer once that section closes.

## Queued: after the first release

Wanted, and not in the first tag.

### Many writers on one overlay

**Seed:** [`issues/multi-node-mounts.md`](issues/multi-node-mounts.md) · `feature` · appetite big

Asked for in user consultations more than once, and named by the maintainer as the change that would
matter most for high-throughput work: the same spec mounted on many nodes, each writing, the nodes
negotiating at the durable tier with directory locks. Set aside by his ruling of 2026-11-11. Everything
lives in one database, one database has one writer, and "full multi-node writers is a challenge for
another day". The seed keeps the statement, the reason it is deferred, and what a first scoping pass
should decide. The reading half is not deferred; it is the shared staged tier in the section above.

### Extended archive sources

**Seed:** [`issues/extended-archive-sources.md`](issues/extended-archive-sources.md) · `feature` · appetite big

Post-v0.1.0 by design in both `PLAN.md` and the original phase outline. Two capabilities remain behind
one entry: a Globus inner location, which is a submit-and-wait transfer rather than a stream, and
synthetic-subtree wrapping for a non-conforming archive. Sharding, the priority lane and the SFTP
inner location were split out as each found a user. What is left has no one asking for it yet.

## Held for the namespace rebuild

Four seeds that repair or measure the mechanism
[`issues/namespace-sync-redesign.md`](issues/namespace-sync-redesign.md) replaces. Ruled on 2026-11-11:
the rebuild goes ahead, and the two parked cycles fold into it. The first seed below is therefore its
acceptance material and has no cycle of its own. The next two wait for the rebuild to land. The last is
shaped after it. Held, not retired: each keeps its file and its evidence.

### The model rarely reaches the scheduler and eviction commit routes

**Seed:** [`issues/model-commit-route-reach.md`](issues/model-commit-route-reach.md) · `test` · appetite small

Over the fixed CI draw the stateful model committed to the source through a scheduler poll's data row
zero times, and through the eviction manager zero times. Its cycle, parked at its plan stop on branch
`test/model-commit-route-reach`, was folded into the rebuild on 2026-11-11: widening the model's reach
found two engine defects in two dry runs, each of which opened a fix cycle. The widened model is the
instrument a rebuild should be judged by.

### A single replay's cost grows faster than its queue

**Seed:** [`issues/replay-cost-at-scale.md`](issues/replay-cost-at-scale.md) · `fix` · appetite big

Queues the nested-rmdir fix made drainable can take super-linear time to drain: hundreds of chains
removed level by level, or one deep chain removed outermost first, run for minutes in one replay,
holding the source lock throughout.

### Replay decisions no test distinguishes

**Seed:** [`issues/replay-defensive-branch-coverage.md`](issues/replay-defensive-branch-coverage.md) · `test` · appetite small

Mutants of `_replay_through`'s performance-only skips, its bottom-of-stack branch and some of its
bookkeeping survive every replay test. A coverage observation from the nested-rmdir review, not a
defect.

### Stage a source commit outside the source mutex

**Seed:** [`issues/source-commit-staged-publish.md`](issues/source-commit-staged-publish.md) · `feature` · appetite big

A data commit to the source holds the source mutex for the whole copy, so while a large file commits,
every `create`, `mkdir` and `rename` that reaches `_vacate` waits for it. Accepted as shipped on
2026-11-06 and seeded: stage the bytes outside the mutex and publish them inside it. How long that
mutex is held, and whether it survives, is one of the rebuild's four decisions.

## Terminal records

Deferrals considered and closed **without** shipping — `declined` and `accepted-behaviour`. Listed
apart from the ordered cycles so the index above stays an index of *work*. Read one before re-filing
the thing it describes. Work that shipped leaves no entry here: the code refutes a re-filing on its
own, and `spec/{slug}/` holds the account.

*(none yet)*
