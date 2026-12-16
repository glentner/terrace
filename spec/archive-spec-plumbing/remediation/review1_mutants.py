# SPDX-FileCopyrightText: 2026 Geoffrey Lentner
# SPDX-License-Identifier: Apache-2.0

"""
A pytest plugin that plants one mutant of review cycle 1's remediation before any test runs, for
`review1.py`'s `mutants` mode. Loaded as `-p review1_mutants` with this directory on PYTHONPATH; the
mutant is named by REVIEW1_MUTANT, and the plugin appends `<name> planted` once the rewrite took and
`<name> fired` each time the rewritten function runs, to REVIEW1_MUTANT_LOG. Never collected as a test.

Each mutant rewrites one decision inside one function, anchored on text inside that function's own
source (never a whole file), and refuses to plant if the anchor is not found exactly once.
"""

# Standard libs
import os
import inspect
import textwrap
import functools
import __future__
from typing import Callable, Dict, Tuple


def _log(text: str) -> None:
    target = os.environ.get('REVIEW1_MUTANT_LOG')
    if target:
        with open(target, 'a') as stream:
            stream.write(text + '\n')


def _owner(path: str) -> Tuple[object, str, object]:
    """(owner, attribute, module) for a dotted `module:Owner.attr` or `module:function` path."""
    import importlib
    module_name, _, qualified = path.partition(':')
    module = importlib.import_module(module_name)
    parts = qualified.split('.')
    owner = module
    for part in parts[:-1]:
        owner = getattr(owner, part)
    return owner, parts[-1], module


def rewrite(name: str, path: str, old: str, new: str) -> None:
    """Replace `old` by `new` once in the source of the function at `path`, and install the result."""
    owner, attribute, module = _owner(path)
    found = vars(owner)[attribute] if isinstance(owner, type) else getattr(owner, attribute)
    wrapper = type(found) if isinstance(found, (staticmethod, classmethod)) else None
    function = found.__func__ if wrapper is not None else found
    source = inspect.getsource(function)
    if source.count(old) != 1:
        raise RuntimeError(f'mutant {name}: anchor found {source.count(old)} times in {path}')
    lines = textwrap.dedent(source.replace(old, new)).splitlines(keepends=True)
    body = ''.join(line for line in lines if not line.lstrip().startswith('@'))
    code = compile(body, f'<mutant {name}>', 'exec', flags=__future__.annotations.compiler_flag, dont_inherit=True)
    namespace: Dict[str, object] = {}
    exec(code, vars(module), namespace)
    mutated = namespace[attribute]

    @functools.wraps(mutated)
    def fired(*args, **kwargs):
        _log(f'{name} fired')
        return mutated(*args, **kwargs)

    installed = wrapper(fired) if wrapper is not None else fired
    setattr(owner, attribute, installed)


ARCHIVE = 'terrace.tier.archive'
SPEC = 'terrace.tier.spec'
STACK = f'{SPEC}:OverlaySpec._validate_stack'
STAGING = f'{SPEC}:OverlaySpec._refuse_staging'
NAME = f'{SPEC}:TierSpec._refuse_unsafe_name'
BUNDLE = f'{ARCHIVE}:bundle_path'
MEMBER = f'{ARCHIVE}:ArchiveTier._member_bytes'

# name -> (function, anchor, replacement). The checker names each mutant's guarding rows.
MUTANTS: Dict[str, Tuple[str, str, str]] = {
    # review cycle 1, F1: a member read fails only with an OSError that carries an errno.
    'member-unmapped': (MEMBER, '        try:\n            data = self._extract(member)\n',
                        '        return self._extract(member)\n'
                        '        try:\n            data = self._extract(member)\n'),
    'decoders-unmapped': (MEMBER, '        except Exception as error:', '        except ArithmeticError as error:'),
    'errno-less-passed': (MEMBER,
                          '            if isinstance(error.errno, int) and error.errno > 0:\n                raise\n',
                          '            raise\n'),
    'short-read-accepted': (MEMBER, '        if len(data) != member.size:', '        if False:'),
    # review cycle 1, F2: a stage directory made by a promotion over an archive source has owner rwx.
    'stage-dir-exact': ('terrace.engine.overlay:OverlayEngine._serve', 'dir_owner=self._stage_dir_owner',
                        'dir_owner=0'),
    'materialize-exact': ('terrace.engine.transfer:materialize_dirs', ' | owner)', ')'),
    # review cycle 1, F3: a tier name is one plain path component; a bundle stays in the bundle directory.
    'name-dot': (NAME, "name.startswith('.') or ", ''),
    'name-slash': (NAME, "'/' in name or ", ''),
    'name-dotdot': (NAME, "'..' in name or ", ''),
    'name-nul': (NAME, " or '\\0' in name", ''),
    'bundle-parent': (BUNDLE, 'path.parent != bundles or ', ''),
    'bundle-dot': (BUNDLE, "path.name.startswith('.') or ", ''),
    'bundle-nul': (BUNDLE, " or '\\0' in source", ''),
    # review cycle 1, S1: every decision in `_validate_stack`'s overlap keys.
    's3-tier-resolved': (STACK, "remote = tier.type == 's3' or (", 'remote = False or ('),
    's3-location-resolved': (STACK, " or (tier.location is not None and tier.location.type == 's3')", ''),
    'remote-swapped': (STACK, 'PurePath(tier.path if remote else os.path.realpath(tier.path))',
                       'PurePath(os.path.realpath(tier.path) if remote else tier.path)'),
    'root-unresolved': (STACK, 'else os.path.realpath(tier.path))', 'else tier.path)'),
    'state-unresolved': (STACK, 'PurePath(os.path.realpath(state_dir))', 'PurePath(state_dir)'),
    'overlap-inner': (STACK, 'root.is_relative_to(other_root) or ', ''),
    'overlap-outer': (STACK, ' or other_root.is_relative_to(root)', ''),
    'pairs-skipped': (STACK, 'roots[i + 1:]', 'roots[i + 2:]'),
    'state-unchecked': (STACK, 'if state_key.is_relative_to(root):', 'if False:'),
    'overlap-equal': (STACK, 'root == other_root or ', ''),
    # review cycle 1, S2: every decision in `_refuse_staging`.
    'staging-key-inverted': (STAGING, 'RETIRED_STAGING not in table', 'RETIRED_STAGING in table'),
    'staging-single-tier': (STAGING, 'len(tables) > 1 and ', ''),
    'staging-below-any': (STAGING, 'isinstance(tables[1], dict)', 'True'),
    'staging-below-none': (STAGING, 'below is not None and ', ''),
    'staging-role': (STAGING, "below.get('role', 'stage') == 'stage'", 'True'),
    'staging-role-default': (STAGING, "below.get('role', 'stage')", "below.get('role', 'source')"),
    'staging-scope': (STAGING, "below.get('scope', 'shared') == 'shared'", 'True'),
    'staging-scope-default': (STAGING, "below.get('scope', 'shared')", "below.get('scope', 'node')"),
    'staging-type': (STAGING, "below.get('type') == 'posix'", 'True'),
    'staging-holder-swapped': (STAGING, 'if holds else', 'if not holds else'),
    'staging-not-table': (STAGING, 'not isinstance(table, dict) or ', ''),
    # review cycle 1, S3: a failed bundle pull resolves its intent.
    'pull-no-rollback': ('terrace.engine.overlay:OverlayEngine._stage_bundle',
                         '            self.journal.rollback(intent)\n            raise\n', '            raise\n'),
    # review cycle 1, S4: `sync` is refused on every tier but tar.gz.
    'sync-any-type': (f'{SPEC}:TierSpec._sync',
                      "        if kind != 'tar.gz':\n            raise SpecError(f'The sync setting",
                      "        if False:\n            raise SpecError(f'The sync setting"),
    'sync-direct-update': (f'{SPEC}:TierSpec._sync', "        if kind in ('zip', 'tar'):", '        if False:'),
}


def pytest_configure(config) -> None:
    name = os.environ.get('REVIEW1_MUTANT')
    if name:
        rewrite(name, *MUTANTS[name])
        _log(f'{name} planted')
