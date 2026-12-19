# SPDX-FileCopyrightText: 2026 Geoffrey Lentner
# SPDX-License-Identifier: Apache-2.0

"""
Engine suite: a start that is refused leaves the overlay's flag as it found it and reports its own cause on every
attempt, while a process killed during or after a start still leaves a crash for the next start to find.
"""

# Type annotations
from __future__ import annotations
from typing import Callable, Dict, Iterator, List, Optional, Tuple

# Standard libs
import os
import sys
import shutil
import signal
import sqlite3
import subprocess
import dataclasses
from pathlib import Path

# External libs
from pytest import MonkeyPatch, mark, raises

# Internal libs
from terrace.state.db import Database
from terrace.state.journal import Journal
from terrace.state.lifecycle import Lifecycle, Marker
from terrace.tier.spec import OverlaySpec
from terrace.engine.overlay import OverlayEngine, EngineError, DB_NAME
from tests.engine.conftest import Clock, build_spec, seed
from tests.engine.test_archive_source import archive_spec, build_archive


pytestmark = mark.unit

ROOT = Path(__file__).resolve().parents[2]
OTHER = 'b0000000-0000-0000-0000-000000000002'

Outcome = Tuple[str, str, Optional[str]]


def flag(spec: OverlaySpec) -> Optional[str]:
    """The overlay's `shutdown_state`, read from the state database without starting an engine."""
    db = Database(Path(spec.state) / DB_NAME)
    try:
        overlay = Lifecycle(db).load()
        return None if overlay is None else overlay.shutdown_state
    finally:
        db.close()


def registered(spec: OverlaySpec) -> List[str]:
    """The names in the `tier` table, in stack order."""
    db = Database(Path(spec.state) / DB_NAME)
    try:
        return [row['name'] for row in db.execute(t'SELECT name FROM tier ORDER BY position')]
    finally:
        db.close()


def attempt(spec: OverlaySpec) -> Outcome:
    """
    Start an engine over `spec` and report the raise's class and message with the flag it left, or `started` and
    the flag of the running engine; a started engine is then stopped `clean`, and a refused one closed.
    """
    engine = OverlayEngine(spec, clock=Clock())
    try:
        engine.start()
    except Exception as error:
        engine.transfers.stop()
        engine.db.close()
        return type(error).__name__, str(error), flag(spec)
    outcome = 'started', '', flag(spec)
    engine.stop('clean')
    return outcome


STARTED: Outcome = ('started', '', 'mounted')


def mount_and_unmount(spec: OverlaySpec, state: str = 'clean') -> None:
    """A whole mount: start, open and release `/a.txt`, and stop with `state`."""
    engine = OverlayEngine(spec, clock=Clock())
    engine.start()
    engine.release(engine.open('/a.txt'))
    engine.stop(state)


def with_scope(spec: OverlaySpec, name: str, scope: str) -> OverlaySpec:
    """`spec` with tier `name` given `scope`."""
    tiers = tuple(dataclasses.replace(tier, scope=scope) if tier.name == name else tier for tier in spec.tiers)
    return dataclasses.replace(spec, tiers=tiers)


# Each case yields the spec of an attempt with the outcome it must have; the generator runs the change of the
# stack between attempts.
Case = Callable[[Path, OverlaySpec], Iterator[Tuple[OverlaySpec, Outcome]]]


def empty_node_tier(tmp_path: Path, spec: OverlaySpec) -> Iterator[Tuple[OverlaySpec, Outcome]]:
    """A node-scope tier empty after a clean unmount, as on another node: refused alike on every attempt."""
    shutil.rmtree(tmp_path / 'tmp')
    refused = ('EngineError', "Tier 'tmp' marker is missing — audit required", 'clean')
    yield spec, refused
    yield spec, refused


def source_root_moved(tmp_path: Path, spec: OverlaySpec) -> Iterator[Tuple[OverlaySpec, Outcome]]:
    """A source root that does not exist, then restored."""
    (tmp_path / 'project').rename(tmp_path / 'away')
    yield spec, ('EngineError', f'Source root does not exist: {tmp_path / "project"}', 'clean')
    (tmp_path / 'away').rename(tmp_path / 'project')
    yield spec, STARTED


def stage_scope_changed(tmp_path: Path, spec: OverlaySpec) -> Iterator[Tuple[OverlaySpec, Outcome]]:
    """A spec that drifted from its registration (a stage's scope), then put back."""
    yield with_scope(spec, 'tmp', 'shared'), (
        'SpecDrift', "Tier 'tmp' was registered as (position=2, type=posix, role=stage, scope=node); "
                     'the spec now says (position=2, type=posix, role=stage, scope=shared)', 'clean')
    yield spec, STARTED


def foreign_marker(tmp_path: Path, spec: OverlaySpec) -> Iterator[Tuple[OverlaySpec, Outcome]]:
    """A first-ever start whose third tier holds another overlay's marker, which is then deleted."""
    yield spec, ('EngineError', "Tier 'tmp' marker is foreign — audit required", 'clean')
    (tmp_path / 'tmp' / '.terrace' / 'marker').unlink()
    yield spec, STARTED


# name: (case, whether a whole mount precedes it)
CASES: Dict[str, Tuple[Case, bool]] = {
    'empty-node-tier': (empty_node_tier, True),
    'source-root-moved': (source_root_moved, True),
    'stage-scope-changed': (stage_scope_changed, True),
    'foreign-marker': (foreign_marker, False),
}


def three_tiers(tmp_path: Path) -> OverlaySpec:
    """The three-tier POSIX stack (project source, shared scratch, node-scope tmp) with `/a.txt` on the source."""
    spec = build_spec(tmp_path, tiers=3)
    seed(tmp_path / 'project', 'a.txt', b'alpha')
    return spec


@mark.parametrize('name', list(CASES))
def test_refused_start_reports_its_cause_until_it_is_removed(tmp_path: Path, name: str) -> None:
    """
    Every refused attempt raises its own class and message and leaves the flag as it was; once the cause is gone
    the next start goes ahead. A crash is never reported for a start that was refused.
    """
    case, mounted_before = CASES[name]
    spec = three_tiers(tmp_path)
    if mounted_before:
        mount_and_unmount(spec)
        assert flag(spec) == 'clean'
    else:
        Marker(uuid=OTHER, tier='tmp', generation=0, written=50.0).write(tmp_path / 'tmp')
    outcomes, expected = [], []
    for attempted, outcome in case(tmp_path, spec):
        outcomes.append(attempt(attempted))
        expected.append(outcome)
    assert len(outcomes) == 2
    assert outcomes == expected


@mark.parametrize('prior', ['clean', 'detached', 'created'])
def test_refused_start_leaves_the_flag_it_found(tmp_path: Path, prior: str) -> None:
    """A refusal after a stop leaves that stop's flag; on an overlay the start itself created, it leaves `clean`."""
    spec = three_tiers(tmp_path)
    if prior != 'created':
        mount_and_unmount(spec, prior)
    (tmp_path / 'project').rename(tmp_path / 'away')
    refused = ('EngineError', f'Source root does not exist: {tmp_path / "project"}')
    assert attempt(spec) == (*refused, 'clean' if prior == 'created' else prior)
    (tmp_path / 'away').rename(tmp_path / 'project')
    assert attempt(spec) == STARTED


def test_refused_first_registration_is_refused_alike_and_left_unregistered(tmp_path: Path) -> None:
    """
    A first-ever start refused at a tier's foreign marker is refused the same way while the marker stays, and that
    tier is not registered after either attempt; the tiers before it keep their registrations.
    """
    spec = three_tiers(tmp_path)
    Marker(uuid=OTHER, tier='tmp', generation=0, written=50.0).write(tmp_path / 'tmp')
    refused = ('EngineError', "Tier 'tmp' marker is foreign — audit required", 'clean')
    assert attempt(spec) == refused
    assert registered(spec) == ['project', 'scratch']
    assert attempt(spec) == refused
    assert registered(spec) == ['project', 'scratch']
    assert Marker.read(tmp_path / 'tmp').uuid == OTHER


def test_settle_that_fails_raises_the_refusal_and_leaves_a_crash(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    """
    When the state store refuses the write that puts the flag back, the refusal is raised with a note naming that
    failure, the flag stays `mounted`, and the next start reads a crash: the gate fails closed.
    """
    spec = three_tiers(tmp_path)
    (tmp_path / 'project').rename(tmp_path / 'away')

    def end_mount(self: Lifecycle, state: str) -> None:
        raise sqlite3.OperationalError('disk I/O error')

    monkeypatch.setattr(Lifecycle, 'end_mount', end_mount)
    engine = OverlayEngine(spec, clock=Clock())
    with raises(EngineError) as caught:
        engine.start()
    engine.transfers.stop()
    engine.db.close()
    assert str(caught.value) == f'Source root does not exist: {tmp_path / "project"}'
    assert getattr(caught.value, '__notes__', []) == ['shutdown_state left mounted: disk I/O error']
    assert flag(spec) == 'mounted'
    monkeypatch.undo()
    (tmp_path / 'away').rename(tmp_path / 'project')
    assert attempt(spec)[::2] == ('CrashDetected', 'mounted')


# -- a process killed during or after a start ------------------------------------------------------------------

# The victim starts an engine over the spec its mode names. `marker` kills the process right after the first
# marker of a first-ever start lands; `bundle` kills it on entry to the pull of a tar.gz bundle; `started` reports
# readiness once the start returned and waits to be killed. No shutdown path runs in any of them.
CHILD = '''
import os, sys, signal
from pathlib import Path
from terrace.engine.overlay import OverlayEngine
from tests.engine.conftest import Clock, build_spec
from tests.engine.test_archive_source import archive_spec

def die(*args, **kwargs):
    os.kill(os.getpid(), signal.SIGKILL)

where, mode = Path(sys.argv[1]), sys.argv[2]
if mode == 'marker':
    from terrace.state.lifecycle import Marker
    write = Marker.write
    def write_then_die(self, root):
        write(self, root)
        die()
    Marker.write = write_then_die
if mode == 'bundle':
    from terrace.tier.archive import ArchiveTier
    ArchiveTier.stage = die
    spec = archive_spec(where, where / 'data' / 'space.tar.gz', 'tar.gz')
else:
    spec = build_spec(where, tiers=3)
OverlayEngine(spec, clock=Clock()).start()
print('ready', flush=True)
if mode == 'started':
    signal.pause()
'''


def killed(tmp_path: Path, mode: str) -> None:
    """Run the victim in `mode` until it dies by SIGKILL, sending it when the start returned."""
    process = subprocess.Popen([sys.executable, '-c', CHILD, str(tmp_path), mode], cwd=ROOT,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        if mode == 'started':
            if process.stdout.readline().strip() != 'ready':
                process.kill()
                _, errors = process.communicate(timeout=60)
                raise RuntimeError(f'Child died before ready:\n{errors}')
            os.kill(process.pid, signal.SIGKILL)
        output, errors = process.communicate(timeout=60)
    except BaseException:
        process.kill()
        process.communicate()
        raise
    assert process.returncode == -signal.SIGKILL, errors
    assert 'ready' not in output or mode == 'started'


def test_kill_after_first_marker_write_is_a_crash(tmp_path: Path) -> None:
    """A first-ever start killed once it wrote a tier marker leaves `mounted`, and the next start reads a crash."""
    spec = three_tiers(tmp_path)
    killed(tmp_path, 'marker')
    assert Marker.read(tmp_path / 'project') is not None
    assert flag(spec) == 'mounted'
    assert attempt(spec)[::2] == ('CrashDetected', 'mounted')


def test_kill_during_bundle_pull_is_a_crash(tmp_path: Path) -> None:
    """A start killed as it began a tar.gz bundle pull leaves `mounted` and its intent; the next reads a crash."""
    build_archive(tmp_path / 'data', 'tar.gz')
    spec = archive_spec(tmp_path, tmp_path / 'data' / 'space.tar.gz', 'tar.gz')
    killed(tmp_path, 'bundle')
    with Database(Path(spec.state) / DB_NAME) as db:
        assert [intent.action for intent in Journal(db).pending('scratch')] == ['promote']
    assert flag(spec) == 'mounted'
    assert attempt(spec)[::2] == ('CrashDetected', 'mounted')


def test_kill_after_start_returned_is_a_crash(tmp_path: Path) -> None:
    """A process killed after its start returned, with no shutdown, leaves a crash for the next start."""
    spec = three_tiers(tmp_path)
    killed(tmp_path, 'started')
    assert flag(spec) == 'mounted'
    assert attempt(spec)[::2] == ('CrashDetected', 'mounted')
