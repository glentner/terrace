---
status: unshaped
kind: fix
appetite: small
lane: public
---

# A shutdown signal on a busy mount point never drains or rescues

> **Candidate, not a contract.** `code terrace feature` promotes this into a `spec/{slug}/GOAL.md`, and
> that promotion is where appetite, non-goals and the R-IDs get negotiated. `status: unshaped` means
> none of that has happened yet.

## Problem

On a shutdown signal, `_serve_after_start` breaks the FUSE loop by unmounting the mount point, joins
the FUSE thread, and only then calls `shutdown` (`src/terrace/fuse/mount.py:340-348`). `unmount` tries
`fusermount3 -u`, `fusermount -u` and `umount` (`mount.py:71`), none of them lazy. Each refuses a mount
point in use: a process with a file open below it, or with its working directory inside it.
- 2026-12-19: on the `refused-start-leaves-mounted` tree, `mount.py:340-348` above is
  `src/terrace/fuse/mount.py:360-368`.

When they refuse, `_break_loop` logs the `MountError` and returns (`mount.py:321-327`). The wait loop
has already left, and `fuse_thread.join()` (`mount.py:344`) waits on a loop nothing will end. The
daemon is then half shut:

- the FUSE session still serves and both pumps still run, because `shutdown` was never reached;
- the handlers only set flags that nothing reads again, so a later SIGINT or SIGTERM does nothing;
- `terrace umount` polls for the pidfile to go away and never returns (`_wait_for_unmount`,
  `mount.py:96`);
- the only thing that ends it is SIGKILL, which leaves `shutdown_state = mounted`.
- 2026-12-19: on the `refused-start-leaves-mounted` tree, `mount.py:321-327` above is
  `src/terrace/fuse/mount.py:341-347`, and `mount.py:344` is `:364`.

No drain and no rescue runs. This is the case the detach lifecycle exists for. At a batch job's time
limit the scheduler signals the job's processes together; the daemon reacts within half a second,
while the application whose files are open is still exiting. Node-scope dirty data is then lost with
the node, behind no state that says so. A user who runs `terrace umount` from a shell whose working
directory is inside the mount reaches it too.

Reproduction through `Mount` with its injected `runner` and `breaker` (mount-free, as
`tests/fuse/test_mount.py` drives it), the breaker raising what `unmount` raises for a busy mount
point; a three-tier POSIX stack, Python 3.15.2 on macOS, `main` at `184115f`:

```
5 s after SIGTERM      : serve still running; shutdown_state=mounted
after a further SIGINT : serve still running
```

Not measured: the refusal itself on a real mount. `fusermount -u` without `-z` is a plain `umount(2)`,
which answers `EBUSY` for a mount in use. No test in the suite unmounts with a file held open.

## Why it was deferred

Found by a whole-tree assessment on 2026-12-16, outside any cycle. `_serve_after_start` and the signal
handlers are high-blast-radius, and the behaviour shows only on a real mount, which no automated
machine runs (`issues/ci-integration-lane.md`). Pre-existing on `main`.

## Outcome / vision

A shutdown request always reaches its drain or its rescue. Whether the mount point can be unmounted
decides how the session ends, never whether dirty data is moved.

## Sketch of the acceptance criteria

Draft R-IDs, to be firmed up at promotion.

- **R1** — WHEN a shutdown is requested and the unmount helper refuses the mount point as busy, the
  mount SHALL still stop its pumps, run the drain or rescue its mode names, and settle
  `shutdown_state`.
- **R2** — WHILE that drain or rescue runs with the session still serving, the engine SHALL refuse
  every change with an `OSError`, so the pass works on a quiescent engine.
- **R3** — WHEN a second signal arrives while the first shutdown has not finished, the mount SHALL
  act on it as `PLAN.md` § *Shutdown* says, whatever the first is waiting on.
- **R4** — WHEN the daemon cannot unmount, `terrace umount` SHALL return, with a message naming the
  mount point as busy and an exit status that says the session is still attached.
- **R5** — WHEN a real mount on Linux receives SIGTERM while a process holds a file open below the
  mount point, no node-scope tier SHALL hold a dirty copy once the daemon exits.
  **Integration-only.**

## Open questions

- A lazy unmount (`fusermount -u -z`) detaches the name and leaves the session alive until the last
  open file closes, so the join still waits on the application. Is the order reversed instead: refuse
  changes, move the data, settle, then unmount, and exit whether or not the unmount took?
- What a process holding a file sees after the daemon exits is `ENOTCONN`. Is that acceptable at a
  time limit, where the process is being killed anyway, and for a plain `terrace umount`, where it is
  not? `umount(8)` refuses a busy mount and changes nothing.
- This shares the shutdown state machine with `issues/shutdown-rescue-gaps.md`. One cycle or two?

## Related materials

- `issues/shutdown-rescue-gaps.md`: the other open defects in the same functions.
- `issues/hpc-deployment.md`: the scheduler's time-limit sequence.
- `issues/ci-integration-lane.md`: where R5 runs.
- Found by: an out-of-cycle assessment of the whole tree at `184115f` (2026-12-16).
