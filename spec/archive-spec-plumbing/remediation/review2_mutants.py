# SPDX-FileCopyrightText: 2026 Geoffrey Lentner
# SPDX-License-Identifier: Apache-2.0

"""
A pytest plugin that plants one mutant of review cycle 2's remediation before any test runs, for
`review2.py`'s `mutants` mode. Loaded as `-p review2_mutants` with this directory on PYTHONPATH; the
mutant is named by REVIEW2_MUTANT, and the plugin appends `<name> planted` once the rewrite took and
`<name> fired` each time the rewritten function runs, to REVIEW2_MUTANT_LOG. Never collected as a test.
`rewrite` is review1_mutants.py's, copied unchanged.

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
    target = os.environ.get('REVIEW2_MUTANT_LOG')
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
INDEX = f'{ARCHIVE}:ArchiveTier.index'
BUILD = f'{ARCHIVE}:ArchiveTier._build_maps'
CHILDREN = '        children: dict[str, list[str]] = {}\n'
SCAN_ZIP = f'{ARCHIVE}:ArchiveTier._scan_zip'
SCAN_TAR = f'{ARCHIVE}:ArchiveTier._scan_tar'
IS_REG = '                elif info.isreg():\n'

# name -> (function, anchor, replacement). The checker names each mutant's guarding rows.
MUTANTS: Dict[str, Tuple[str, str, str]] = {
    # review cycle 2, G1: one index build at a time, published whole.
    'publish-members-first': (BUILD, CHILDREN, '        self._maps = _Maps(by_path, {})\n' + CHILDREN),
    'publish-before-children': (BUILD, CHILDREN, CHILDREN + '        self._maps = _Maps(by_path, children)\n'),
    'build-in-place': (BUILD, '        by_path = {member.member: member for member in members}\n' + CHILDREN,
                       '        by_path: dict[str, ArchiveMember] = {}\n' + CHILDREN
                       + '        self._maps = _Maps(by_path, children)\n'
                       + '        for member in members:\n            by_path[member.member] = member\n'),
    'lock-dropped': (INDEX, '        with self._index_lock:\n', '        if True:\n'),
    'recheck-dropped': (INDEX, '            if self._maps is None:\n', '            if True:\n'),
    # review cycle 2, G2: a ZIP entry whose unix mode records a special file is skipped, one mutant per type.
    **{f'zip-{kind}-admitted': (SCAN_ZIP, 'stat.S_IFMT(unix_mode) in SPECIAL',
                                f'stat.S_IFMT(unix_mode) in SPECIAL - {{stat.{bit}}}')
       for kind, bit in (('fifo', 'S_IFIFO'), ('chardev', 'S_IFCHR'), ('blockdev', 'S_IFBLK'), ('socket', 'S_IFSOCK'))},
    # review cycle 2, G3: a TAR special member is skipped, one mutant per predicate, and all three at once.
    **{f'tar-{kind}-admitted': (SCAN_TAR, IS_REG, f'                elif info.isreg() or info.{predicate}():\n')
       for kind, predicate in (('fifo', 'isfifo'), ('chardev', 'ischr'), ('blockdev', 'isblk'))},
    'tar-special-admitted': (SCAN_TAR, IS_REG,
                             '                elif info.isreg() or info.isfifo() or info.ischr() or info.isblk():\n'),
}


def pytest_configure(config) -> None:
    name = os.environ.get('REVIEW2_MUTANT')
    if name:
        rewrite(name, *MUTANTS[name])
        _log(f'{name} planted')
