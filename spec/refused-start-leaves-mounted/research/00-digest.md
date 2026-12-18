# 00 — Digest

One brief, [`01-start-refusal-and-attach.md`](01-start-refusal-and-attach.md), written in sequence by
the planner: the change touches `TierRegistry._attach`, a high-blast-radius path, so research ran on
the small appetite. No question about how an R-ID reads stops the plan. Decisions:

1. **The flag is set first and settled back.** `begin_mount` stays where it is. Everything `start`
   does after it runs under one handler that puts `shutdown_state` back to the value read before
   `begin_mount` (`clean` for an overlay the call created) and re-raises. A kill anywhere after
   `begin_mount` still leaves `mounted`, so R5 holds for every site, today's and later ones.
2. **The settle runs inside `OverlayEngine.start`,** so under `Mount`'s state lock and before
   `Mount.start` releases it, and with no engine lock held. A settle that fails is logged and noted
   on the refusal, which is re-raised unchanged; the flag stays `mounted`, failing closed.
3. **`_attach` removes the registration it made when the marker did not attach `OK`,** on a status
   or a raise. Keyed on `new`, so a known tier's registration is never touched and the evaporated-tier
   check is unchanged. The removal deletes `tier_usage` then `tier` in one transaction; the foreign
   keys refuse it for a tier anything else references. A removal that fails is logged and the
   refusal stands.
4. **R8 (added at the sign-off, 2026-12-18): one settle routine, two callers.** `_settle` puts the
   flag back to the value `start` read; the engine's handler calls it, and so does `abandon`, which
   `Mount.start`'s second handler calls after stopping the pumps and before removing the pidfile and
   releasing the lock. `abandon` skips the settle when the transfers do not stop, failing closed.
5. **Two existing tests change:** `test_interrupted_bundle_count_is_recovered_at_restart` asserts
   the flag reads `clean` where it settled it by hand; and `abandon` joins `NON_MUTATING` in
   `tests/engine/test_archive_readonly.py`. R4's three tests are untouched.

Evidence: the prototype (`prototype.patch`) turns cases A–D into the GOAL's outcomes, keeps both
`SIGKILL` probes reading `CrashDetected`, undoes a mount that failed after its engine started
(`01`, *R8*), and passes the unit lane.
