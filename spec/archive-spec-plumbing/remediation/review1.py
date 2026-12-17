# SPDX-FileCopyrightText: 2026 Geoffrey Lentner
# SPDX-License-Identifier: Apache-2.0

"""
The remediation checkers for review cycle 1 of archive-spec-plumbing, by checker id:

    C1-F1  review cycle 1, F1: every damaged-member shape fails its read with OSError EIO, per archive type
    C1-F2  review cycle 1, F2: a member below a directory without owner write reads, per archive type
    C1-F3  review cycle 1, F3: a tier name is one plain path component; a bundle stays in its directory
    C1-S1  review cycle 1, S1: every decision in `_validate_stack`'s overlap keys has a killing test
    C1-S2  review cycle 1, S2: every decision in `_refuse_staging` has a killing test
    C1-S3  review cycle 1, S3: a failed bundle pull resolves its intent
    C1-S4  review cycle 1, S4: `sync` is refused on every tier but tar.gz

Modes:

    rows      every row a checker names passes, in one unit run of the files that hold them
    mutants   each mutant plants and fires, and every row that guards it fails; the equivalents are listed
    all       rows, then mutants

Usage, from the worktree root: `uv run python -I spec/archive-spec-plumbing/remediation/review1.py all`.
The verdict line is `review1: <mode> ok` or `review1: <mode> FAILED, <n> problem(s)`; the full record is
kept at `.local/archive-spec-plumbing-review1.log` beside the main checkout, as the frozen gate keeps its own.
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
LOG = REPO.parent.parent / '.local' / 'archive-spec-plumbing-review1.log' \
    if REPO.parent.name == '.worktrees' else REPO / '.local' / 'archive-spec-plumbing-review1.log'

ERRORS = 'tests.engine.test_archive_member_errors'
SOURCE = 'tests.engine.test_archive_source'
SPEC = 'tests.tier.test_spec'
ADAPTER = 'tests.tier.test_archive'

SHAPES = ['zip-crc', 'zip-header', 'zip-encrypted', 'zip-deflate', 'zip-lzma', 'zip-bzip2', 'zip-method',
          'zip-renamed', 'tar-truncated', 'tar-sparse-truncated', 'tar.gz-truncated', 'tar.gz-sparse-truncated']
F1 = [f'test_damaged_member_read_fails_eio[{shape}]' for shape in SHAPES]
F2 = [f'test_member_below_a_directory_without_owner_write_reads[{fmt}-{mode}]'
      for fmt in ('zip', 'tar', 'tar.gz') for mode in ('555', '000')]
NAMES = ['dot', 'dotdot', 'slash', 'escape', 'inner-dotdot', 'nul']
F3_SPEC = [f'test_tier_name_that_is_not_one_path_component_is_refused[{case}]' for case in NAMES] \
    + ['test_tier_name_with_an_inner_dot_loads']
F3_BUNDLE = [f'test_bundle_path_refuses_a_name_that_leaves_the_bundle_directory[{case}]'
             for case in ('empty', 'dot', 'dotdot', 'slash', 'escape', 'absolute', 'nul')] \
    + ['test_bundle_path_of_a_plain_name']
F3_ENGINE = [f'test_unsafe_source_name_writes_no_bundle[{case}]' for case in ('dot', 'slash', 'escape')]
S1 = ['test_s3_url_is_compared_as_written[tier]', 'test_s3_url_is_compared_as_written[location]']
S2 = [f'test_staging_names_only_a_shared_posix_stage_as_holder[{case}]'
      for case in ('s3-below', 'source-below', 'not-a-table', 'defaults')]
S3 = ['test_failed_bundle_pull_resolves_its_intent']
S4 = ['test_sync_refused_on_every_tier_but_tar_gz[posix]', 'test_sync_refused_on_every_tier_but_tar_gz[s3]']

# Every row the checkers add, by checker id: module -> test ids.
ROWS: Dict[str, Dict[str, List[str]]] = {
    'C1-F1': {ERRORS: F1},
    'C1-F2': {SOURCE: F2},
    'C1-F3': {SPEC: F3_SPEC, ADAPTER: F3_BUNDLE, SOURCE: F3_ENGINE},
    'C1-S1': {SPEC: S1},
    'C1-S2': {SPEC: S2},
    'C1-S3': {SOURCE: S3},
    'C1-S4': {SPEC: S4},
}

SYMLINKS = [f'test_symlinked_root_overlap_is_refused[{side}]' for side in ('source', 'stage', 'both')]
ZIP_DECODERS = [f'test_damaged_member_read_fails_eio[{shape}]' for shape in SHAPES
                if shape.startswith('zip-') and shape != 'zip-bzip2'] \
    + ['test_damaged_member_read_fails_eio[tar-sparse-truncated]',
       'test_damaged_member_read_fails_eio[tar.gz-sparse-truncated]']

# mutant -> (checker id, the rows that must each fail under it). Mutants live in review1_mutants.py.
GUARDS: Dict[str, Tuple[str, Dict[str, List[str]]]] = {
    'member-unmapped': ('C1-F1', {ERRORS: F1}),
    'decoders-unmapped': ('C1-F1', {ERRORS: ZIP_DECODERS}),
    'errno-less-passed': ('C1-F1', {ERRORS: ['test_damaged_member_read_fails_eio[zip-bzip2]']}),
    'short-read-accepted': ('C1-F1', {ERRORS: ['test_damaged_member_read_fails_eio[tar-truncated]',
                                               'test_damaged_member_read_fails_eio[tar.gz-truncated]']}),
    'stage-dir-exact': ('C1-F2', {SOURCE: F2}),
    'materialize-exact': ('C1-F2', {SOURCE: F2}),
    'name-dot': ('C1-F3', {SPEC: ['test_tier_name_that_is_not_one_path_component_is_refused[dot]']}),
    'name-slash': ('C1-F3', {SPEC: ['test_tier_name_that_is_not_one_path_component_is_refused[slash]']}),
    'name-dotdot': ('C1-F3', {SPEC: ['test_tier_name_that_is_not_one_path_component_is_refused[inner-dotdot]']}),
    'name-nul': ('C1-F3', {SPEC: ['test_tier_name_that_is_not_one_path_component_is_refused[nul]']}),
    'bundle-parent': ('C1-F3', {ADAPTER: [f'test_bundle_path_refuses_a_name_that_leaves_the_bundle_directory[{case}]'
                                          for case in ('slash', 'escape', 'absolute')],
                                SOURCE: ['test_unsafe_source_name_writes_no_bundle[slash]',
                                         'test_unsafe_source_name_writes_no_bundle[escape]']}),
    'bundle-dot': ('C1-F3', {ADAPTER: [f'test_bundle_path_refuses_a_name_that_leaves_the_bundle_directory[{case}]'
                                       for case in ('empty', 'dot', 'dotdot')],
                             SOURCE: ['test_unsafe_source_name_writes_no_bundle[dot]']}),
    'bundle-nul': ('C1-F3', {ADAPTER: ['test_bundle_path_refuses_a_name_that_leaves_the_bundle_directory[nul]']}),
    's3-tier-resolved': ('C1-S1', {SPEC: ['test_s3_url_is_compared_as_written[tier]']}),
    's3-location-resolved': ('C1-S1', {SPEC: ['test_s3_url_is_compared_as_written[location]']}),
    'remote-swapped': ('C1-S1', {SPEC: S1 + SYMLINKS}),
    'root-unresolved': ('C1-S1', {SPEC: SYMLINKS + ['test_archive_under_a_symlinked_directory_overlaps_its_stage',
                                                    'test_state_dir_under_a_symlinked_tier_is_refused']}),
    'state-unresolved': ('C1-S1', {SPEC: ['test_symlinked_state_dir_inside_a_tier_is_refused']}),
    'overlap-inner': ('C1-S1', {SPEC: ['test_stage_root_containing_the_archive_overlaps']}),
    'overlap-outer': ('C1-S1', {SPEC: ['test_overlapping_roots'] + SYMLINKS}),
    'pairs-skipped': ('C1-S1', {SPEC: ['test_overlapping_roots']}),
    'state-unchecked': ('C1-S1', {SPEC: ['test_state_dir_not_inside_a_tier']}),
    'staging-key-inverted': ('C1-S2', {SPEC: ['test_staging_refused_naming_the_durable_tier']}),
    'staging-single-tier': ('C1-S2', {SPEC: ['test_staging_refused_without_a_durable_tier']}),
    'staging-below-any': ('C1-S2', {SPEC: ['test_staging_names_only_a_shared_posix_stage_as_holder[not-a-table]']}),
    'staging-below-none': ('C1-S2', {SPEC: ['test_staging_refused_without_a_durable_tier']}),
    'staging-role': ('C1-S2', {SPEC: ['test_staging_names_only_a_shared_posix_stage_as_holder[source-below]']}),
    'staging-role-default': ('C1-S2', {SPEC: ['test_staging_names_only_a_shared_posix_stage_as_holder[defaults]']}),
    'staging-scope': ('C1-S2', {SPEC: ['test_staging_refused_without_a_durable_tier']}),
    'staging-scope-default': ('C1-S2', {SPEC: ['test_staging_names_only_a_shared_posix_stage_as_holder[defaults]']}),
    'staging-type': ('C1-S2', {SPEC: ['test_staging_names_only_a_shared_posix_stage_as_holder[s3-below]']}),
    'staging-holder-swapped': ('C1-S2', {SPEC: ['test_staging_refused_naming_the_durable_tier']}),
    'pull-no-rollback': ('C1-S3', {SOURCE: S3}),
    'sync-any-type': ('C1-S4', {SPEC: S4}),
    'sync-direct-update': ('C1-S4', {SPEC: ['test_sync_refused_on_direct_update[zip]',
                                            'test_sync_refused_on_direct_update[tar]']}),
}

# Mutants of a decision whose change no input can observe, with the reason; they are planted and must survive
# their module, so a later change that makes one observable shows here rather than passing unnoticed.
EQUIVALENT: Dict[str, Tuple[str, str, List[str]]] = {
    'overlap-equal': ('C1-S1', '`is_relative_to` holds for equal paths, so the equality test is implied', [SPEC]),
    'staging-not-table': ('C1-S2', 'a [[tier]] entry that is not a table fails `TierSpec.from_data` with '
                                   '`AttributeError` whether or not this scan skips it', [SPEC]),
}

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


def pytest_run(*arguments: str, env: Dict[str, str] | None = None) -> Outcomes:
    """Run pytest once; every test's outcome by (classname, name)."""
    with tempfile.TemporaryDirectory() as scratch:
        report = Path(scratch) / 'junit.xml'
        done = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', '-m', 'unit',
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
        environment = dict(os.environ, REVIEW1_MUTANT=name, REVIEW1_MUTANT_LOG=str(log),
                           PYTHONPATH=os.pathsep.join(filter(None, [str(HERE), os.environ.get('PYTHONPATH')])))
        outcomes = pytest_run('-p', 'review1_mutants', *files_of(modules), env=environment)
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
        if not survivors and not absent:
            note(f'{checker} mutant {name}: killed by all {sum(len(names) for names in guarded.values())} '
                 f'guarding rows')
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


MODES = {'rows': [rows], 'mutants': [mutants], 'all': [rows, mutants]}


def main(argv: List[str]) -> int:
    if len(argv) != 1 or argv[0] not in MODES:
        print(f'usage: review1.py {{{"|".join(MODES)}}}', file=sys.stderr)
        return 2
    for check in MODES[argv[0]]:
        check()
    verdict = f'review1: {argv[0]} FAILED, {len(problems)} problem(s)' if problems else f'review1: {argv[0]} ok'
    print(verdict)
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        LOG.write_text('\n'.join(lines + [verdict]) + '\n')
    except OSError as error:
        print(f'review1: could not keep the log at {LOG}: {error}', file=sys.stderr)
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
