# SPDX-FileCopyrightText: 2026 Geoffrey Lentner
# SPDX-License-Identifier: Apache-2.0

"""
The remediation checkers for review cycle 2 of archive-spec-plumbing, by checker id:

    C2-G1  review cycle 2, G1: first source lookups racing the index build wait for one build and see it whole
    C2-G2  review cycle 2, G2: a ZIP entry whose unix mode records a FIFO, a device or a socket is not served
    C2-G3  review cycle 2, G3: a TAR FIFO or device member is not served, for tar and tar.gz

Modes:

    rows          every row a checker names passes, in one unit run of the files that hold them
    mutants       each mutant plants and fires, and every row that guards it fails; the equivalents are listed
    all           rows, then mutants
    freethreaded  C2-G1's rows on the free-threaded build: the interpreter REVIEW2_FREETHREADED_PYTHON names,
                  which must report the GIL disabled; never part of `all`, since a host may have no such build

Usage, from the worktree root: `uv run python -I spec/archive-spec-plumbing/remediation/review2.py all`.
The verdict line is `review2: <mode> ok` or `review2: <mode> FAILED, <n> problem(s)`; the full record is
kept at `.local/archive-spec-plumbing-review2.log` beside the main checkout, as review1.py keeps its own.
"""

# Type annotations
from __future__ import annotations
from typing import Dict, List, Tuple

# Standard libs
import os
import sys
import tempfile
import subprocess
import xml.etree.ElementTree as ElementTree
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
LOG = REPO.parent.parent / '.local' / 'archive-spec-plumbing-review2.log' \
    if REPO.parent.name == '.worktrees' else REPO / '.local' / 'archive-spec-plumbing-review2.log'

SOURCE = 'tests.engine.test_archive_source'
FORMATS = ('zip', 'tar', 'tar.gz')

G1 = [f'test_first_lookups_racing_the_index_build_list_their_members[{fmt}-{cache}]'
      for fmt in FORMATS for cache in ('cached', 'scanned')]

ZIP_KINDS = ('fifo', 'chardev', 'blockdev', 'socket')
TAR_KINDS = ('fifo', 'chardev', 'blockdev')
G2 = [f'test_special_member_is_neither_listed_nor_found[zip-{kind}]' for kind in ZIP_KINDS]
G3 = [f'test_special_member_is_neither_listed_nor_found[{fmt}-{kind}]'
      for fmt in ('tar', 'tar.gz') for kind in TAR_KINDS]

# Every row the checkers add, by checker id: module -> test ids.
ROWS: Dict[str, Dict[str, List[str]]] = {
    'C2-G1': {SOURCE: G1},
    'C2-G2': {SOURCE: G2},
    'C2-G3': {SOURCE: G3},
}

# mutant -> (checker id, the rows that must each fail under it). Mutants live in review2_mutants.py.
GUARDS: Dict[str, Tuple[str, Dict[str, List[str]]]] = {
    'publish-members-first': ('C2-G1', {SOURCE: G1}),
    'publish-before-children': ('C2-G1', {SOURCE: G1}),
    'build-in-place': ('C2-G1', {SOURCE: G1}),
    'lock-dropped': ('C2-G1', {SOURCE: G1}),
    'recheck-dropped': ('C2-G1', {SOURCE: G1}),
    **{f'zip-{kind}-admitted': ('C2-G2', {SOURCE: [f'test_special_member_is_neither_listed_nor_found[zip-{kind}]']})
       for kind in ZIP_KINDS},
    **{f'tar-{kind}-admitted': ('C2-G3', {SOURCE: [f'test_special_member_is_neither_listed_nor_found[{fmt}-{kind}]'
                                                   for fmt in ('tar', 'tar.gz')]})
       for kind in TAR_KINDS},
    'tar-special-admitted': ('C2-G3', {SOURCE: G3}),
}

# Each mutant runs the whole module, so every archive type's rows run under it; these must still pass, since a
# ZIP mutant cannot reach a TAR scan and the reverse. A failure here means a mutant reached past its own decision.
UNAFFECTED: Dict[str, List[str]] = {
    name: [row for row in G2 + G3 if row not in guarded[SOURCE]]
    for name, (checker, guarded) in GUARDS.items() if checker in ('C2-G2', 'C2-G3')
}

# Mutants whose change no input can observe, with the reason; planted, they must survive their modules.
EQUIVALENT: Dict[str, Tuple[str, str, List[str]]] = {}

lines: List[str] = []
problems: List[str] = []
Outcomes = Dict[Tuple[str, str], str]


def note(text: str) -> None:
    lines.append(text)
    print(text, flush=True)


def fail(text: str) -> None:
    problems.append(text)
    note(f'FAIL {text}')


def files_of(modules: List[str]) -> List[str]:
    return sorted({'tests/' + '/'.join(module.split('.')[1:]) + '.py' for module in modules})


def pytest_run(*arguments: str, env: Dict[str, str] | None = None, python: str = sys.executable) -> Outcomes:
    """Run pytest once; every test's outcome by (classname, name)."""
    with tempfile.TemporaryDirectory() as scratch:
        report = Path(scratch) / 'junit.xml'
        done = subprocess.run([python, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', '-m', 'unit',
                               '-o', 'junit_family=xunit1', f'--junitxml={report}', *arguments],
                              cwd=REPO, capture_output=True, text=True, env=env)
        if not report.is_file():
            fail(f'pytest wrote no report for {" ".join(arguments)}: {done.stdout[-400:]}{done.stderr[-400:]}')
            return {}
        outcomes: Outcomes = {}
        for case in ElementTree.parse(report).getroot().iter('testcase'):
            outcome = 'passed'
            for child in case:
                if child.tag in ('failure', 'error'):
                    outcome = 'failed' if child.tag == 'failure' else 'error'
                elif child.tag == 'skipped':
                    outcome = 'skipped'
            outcomes[(case.get('classname', ''), case.get('name', ''))] = outcome
        return outcomes


def rows() -> None:
    """Every named row passes, none skipped."""
    modules = sorted({module for table in ROWS.values() for module in table})
    outcomes = pytest_run('-n', 'auto', *files_of(modules))
    for checker, table in ROWS.items():
        good = 0
        for module, names in table.items():
            for name in names:
                found = outcomes.get((module, name))
                if found != 'passed':
                    fail(f'{checker}: {module}::{name} is {found or "absent"}, expected passed')
                else:
                    good += 1
        note(f'{checker}: {good} of {sum(len(names) for names in table.values())} rows passed')


def plant(name: str, modules: List[str]) -> Tuple[Outcomes, List[str]]:
    """Run `modules` with mutant `name` planted; the outcomes and the plugin's log lines."""
    with tempfile.TemporaryDirectory() as scratch:
        log = Path(scratch) / 'mutant.log'
        environment = dict(os.environ, REVIEW2_MUTANT=name, REVIEW2_MUTANT_LOG=str(log),
                           PYTHONPATH=os.pathsep.join(filter(None, [str(HERE), os.environ.get('PYTHONPATH')])))
        outcomes = pytest_run('-p', 'review2_mutants', *files_of(modules), env=environment)
        return outcomes, log.read_text().splitlines() if log.is_file() else []


def mutants() -> None:
    """Each mutant plants and fires, and every guarding row fails; each equivalent plants and its modules pass."""
    for name, (checker, guarded) in GUARDS.items():
        outcomes, seen = plant(name, list(guarded))
        if f'{name} planted' not in seen or f'{name} fired' not in seen:
            fail(f'{checker} mutant {name} did not take effect: {seen[:3]}')
            continue
        survivors = [f'{module}::{row}' for module, names in guarded.items() for row in names
                     if outcomes.get((module, row)) == 'passed']
        absent = [f'{module}::{row}' for module, names in guarded.items() for row in names
                  if (module, row) not in outcomes]
        if survivors:
            fail(f'{checker} mutant {name} survived: {len(survivors)} guarding row(s) passed: {survivors[:6]}')
        if absent:
            fail(f'{checker} mutant {name}: guarding rows did not run: {absent[:6]}')
        spilled = [row for row in UNAFFECTED.get(name, []) if outcomes.get((SOURCE, row)) != 'passed']
        if spilled:
            fail(f'{checker} mutant {name} failed rows outside its own decision: {spilled[:6]}')
        if not survivors and not absent:
            note(f'{checker} mutant {name}: killed by all {sum(len(names) for names in guarded.values())} '
                 f'guarding rows' + (f'; {len(UNAFFECTED[name])} other special-member rows pass'
                                     if name in UNAFFECTED else ''))
    for name, (checker, reason, modules) in EQUIVALENT.items():
        outcomes, seen = plant(name, modules)
        if f'{name} planted' not in seen or f'{name} fired' not in seen:
            fail(f'{checker} equivalent {name} did not take effect: {seen[:3]}')
            continue
        failed = sorted(f'{module}::{row}' for (module, row), outcome in outcomes.items() if outcome != 'passed')
        if not outcomes or failed:
            fail(f'{checker} equivalent {name} is observable after all: {failed[:6] or "nothing ran"}')
        else:
            note(f'{checker} equivalent {name}: {len(outcomes)} rows pass under it ({reason})')


def freethreaded() -> None:
    """C2-G1's rows pass on an interpreter that reports the GIL disabled."""
    python = os.environ.get('REVIEW2_FREETHREADED_PYTHON')
    if not python:
        fail('freethreaded: REVIEW2_FREETHREADED_PYTHON names no interpreter')
        return
    probe = subprocess.run([python, '-c', 'import sys; print(sys.version); print(sys._is_gil_enabled())'],
                           capture_output=True, text=True)
    version, _, enabled = probe.stdout.strip().rpartition('\n')
    if probe.returncode != 0 or enabled != 'False':
        fail(f'freethreaded: {python} does not report the GIL disabled: {probe.stdout[-200:]}{probe.stderr[-200:]}')
        return
    note(f'freethreaded: {python}: {version.splitlines()[0]}; GIL disabled')
    outcomes = pytest_run('-n', 'auto', *files_of(list(ROWS['C2-G1'])), python=python)
    good = 0
    for module, names in ROWS['C2-G1'].items():
        for name in names:
            found = outcomes.get((module, name))
            if found != 'passed':
                fail(f'freethreaded: C2-G1: {module}::{name} is {found or "absent"}, expected passed')
            else:
                good += 1
    note(f'freethreaded: C2-G1: {good} of {len(G1)} rows passed')


MODES = {'rows': [rows], 'mutants': [mutants], 'all': [rows, mutants], 'freethreaded': [freethreaded]}


def main(argv: List[str]) -> int:
    if len(argv) != 1 or argv[0] not in MODES:
        print(f'usage: review2.py {{{"|".join(MODES)}}}', file=sys.stderr)
        return 2
    for check in MODES[argv[0]]:
        check()
    verdict = f'review2: {argv[0]} FAILED, {len(problems)} problem(s)' if problems else f'review2: {argv[0]} ok'
    print(verdict)
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        LOG.write_text('\n'.join(lines + [verdict]) + '\n')
    except OSError as error:
        print(f'review2: could not keep the log at {LOG}: {error}', file=sys.stderr)
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
