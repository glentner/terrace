---
status: unshaped
kind: refactor
appetite: small
lane: public
---

# One boundary at the engine API turns any other exception into `OSError`

> **Candidate, not a contract.** `code terrace feature` promotes this into a `spec/{slug}/GOAL.md`, and
> that promotion is where appetite, non-goals and the R-IDs get negotiated. `status: unshaped` means
> none of that has happened yet.

## Problem

`AGENTS.md` § 11 says every failure out of the VFS-operations API is an `OSError` subclass, so the FUSE
adapter maps errno directly and needs no mapping code. Nothing enforces it at the API's edge. Each
origin that breaks it is found and closed one at a time, and the next one escapes again.

`issues/engine-error-mapping.md` holds four origins in the engine core. The two reviews of
`spec/archive-spec-plumbing/` found two more over an archive source:

- a damaged member's decoder failure (`zipfile.BadZipFile`, `RuntimeError`, `zlib.error` and others),
  mapped to `OSError` EIO at `ArchiveTier._member_bytes` by that cycle's first remediation;
- a first source lookup racing the index build on a second start, which raised `AttributeError` out of
  `readdir`, closed by that cycle's second remediation with an index lock.

Each fix closed its origin and left the class open. The cycle that lifts the `EROFS` refusal over
archive sources (`issues/archive-journaling-and-locking.md`) adds re-packs, re-syncs and their callers
behind the same API, and so more places for one to start.

**What a stray exception does today.** Through a real mount the binding already contains it. mfusepy
(3.1.1, its operation wrapper) answers any `Exception` a callback raises with `EINVAL` and logs it with
its traceback ("Uncaught exception from FUSE operation …, returning errno.EINVAL."); only a
`BaseException` that is not an `Exception` aborts the mount. The maintainer's ruling (2026-12-17)
records this: the mount does not crash, and the caller gets an errno that says its argument was
invalid, which is false. This boundary corrects the errno; it is not a crash fix.

## Why it was deferred

Review 2 of `spec/archive-spec-plumbing/` proposed two answers to its second finding of the class, side
by side: fix the origin (the index lock), or wrap the whole API. The maintainer ruled on 2026-12-17 to
fix the origin in that cycle and to cut the wrapper out of `issues/engine-error-mapping.md`'s R3 as
this seed. It is outside that cycle's requirements, it changes § 11's contract text and its § *Known
open violations* row, and it sits across every high-blast-radius method of `engine/overlay.py`.

## Outcome / vision

No exception other than an `OSError` leaves the engine API, from any origin, present or future. An
origin nobody mapped reaches the caller as `EIO`, and the log keeps the original with its traceback, so
the defect is still found and fixed at its origin.

## Sketch of the acceptance criteria

Draft R-IDs, to be firmed up at promotion.

- **R1** — Every VFS-operations method the adapter calls shall run through one wrapper at the engine
  API. The wrapper re-raises an `OSError` unchanged, and turns any other `Exception` into
  `OSError(errno.EIO)` whose message names the original's type and text, logged with its traceback.
- **R2** — For each wrapped method, a test that injects a non-`OSError` below it shall see `OSError`
  with `errno == EIO`, and one that injects an `OSError` shall see it unchanged, errno included.
- **R3** — One additive mutant, removing a method from the wrapped set, shall be killed by that
  method's row.
- **R4** — `AGENTS.md` § 11 and its § *Known open violations* row shall say what the boundary
  guarantees and what it does not (the errno of an origin nobody mapped is `EIO`, not the right one).

## Cost

About 25 lines in `engine/overlay.py`, by review 2's estimate. Its orchestrator probed the wrapper in
an exported copy of the tree at `8cf2ae1`: all 992 unit tests that were not expected failures passed
under it, and the racing `readdir` of that review's probe then failed `OSError: [Errno 5]
AttributeError: …` instead of escaping. The wrapper touches every gated method of `overlay.py` by
wrapping it, so the change is high-blast-radius in reach though small in lines. `EIO` also hides the
specific defect from the caller; only the log keeps it.

## Notes

- Not a substitute for fixing an origin. Under the wrapper alone the racing `readdir` fails `EIO` on a
  valid directory instead of listing it; review 2 needed its origin fix as well.
- `issues/engine-error-mapping.md` keeps the rest of its R3: each of its four known sites still needs
  the errno that says something true there, and its R1, R2, R4 and R5 (the write through a handle on
  an unlinked file, and the errno for "no resident copy") are design work this seed does not settle.
  Its open question, a blanket mapping against per-site errnos, is answered here for the API's edge
  only, not for `EngineError` at start-up, which never runs inside a callback.
- Ordered in `ROADMAP.md` ahead of `issues/archive-journaling-and-locking.md`, the cycle that lifts the
  archive refusal and widens the class.
- Open: **which methods.** A `grep` of `src/terrace/fuse/adapter.py` at `0487ec4` finds 18 engine
  methods it calls (`chmod`, `chown`, `create`, `fsync`, `getattr`, `mkdir`, `open`, `read`,
  `readdir`, `readlink`, `release`, `rename`, `residencies`, `rmdir`, `truncate`, `unlink`,
  `utimens`, `write`); review 2 counted 17. The wrapped set is the adapter's callers, counted at
  promotion.
- Open: **`BaseException`.** `KeyboardInterrupt` and `SystemExit` should pass through untouched, as the
  binding aborts on them by design.
- Found by: review 2 of `spec/archive-spec-plumbing/` (2026-12-16), its routing (b) for the second
  finding of the class; ruled into a seed on 2026-12-17.
