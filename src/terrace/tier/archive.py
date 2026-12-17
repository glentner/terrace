# SPDX-FileCopyrightText: 2026 Geoffrey Lentner
# SPDX-License-Identifier: Apache-2.0

"""Archive tier (ZIP/TAR): direct-update re-pack, and staged re-sync for compressed sources."""

# Type annotations
from __future__ import annotations
from typing import TYPE_CHECKING, BinaryIO, Iterator, NamedTuple, Optional, Protocol, Final, runtime_checkable

# Standard libs
import io
import os
import gzip
import json
import stat
import time
import errno
import shutil
import tarfile
import zipfile
import threading
from uuid import uuid4
from pathlib import Path, PurePosixPath
from dataclasses import dataclass, field, replace
from contextlib import contextmanager, AbstractContextManager

# Internal libs
from terrace.core.logging import Logger
from terrace.core.units import Rate
from terrace.state.journal import BUNDLE_DIR
from terrace.state.lifecycle import MARKER_DIR
from terrace.tier.protocol import TierStat, TierEntry, TierUsage, FileMeta

if TYPE_CHECKING:
    from obstore.store import S3Store
    from terrace.state.db import Database
    from terrace.tier.spec import S3Spec, LocationSpec

# Public interface
__all__ = ['ArchiveTier', 'ArchiveMember', 'InnerLocation', 'PosixInnerLocation', 'S3InnerLocation',
           'inner_location', 'bundle_path']

# Initialize logger
log = Logger.with_name(__name__)


ROOT = PurePosixPath('/')
FORMATS: Final[frozenset] = frozenset({'zip', 'tar', 'tar.gz'})
STAGED: Final[frozenset] = frozenset({'tar.gz'})   # compressed/remote: staged re-sync, not in-place re-pack
TAR_MODES: Final[dict] = {'tar': 'r:', 'tar.gz': 'r:gz'}
SYNTHETIC: Final[int] = -1                       # offset sentinel: a directory the archive never stored a header for
ZIP_EPOCH: Final[int] = 315532800                # 1980-01-01 UTC — ZIP cannot represent timestamps before this
DIR_MODE: Final[int] = 0o755                     # a directory the archive gives no mode for: searchable, so its
                                                 # members can be promoted below it
SPECIAL: Final[frozenset] = frozenset({stat.S_IFIFO, stat.S_IFCHR, stat.S_IFBLK, stat.S_IFSOCK})
                                                 # file types an archive may record and v1 does not serve


@runtime_checkable
class InnerLocation(Protocol):
    """
    The single archive blob an `ArchiveTier` layers over (PLAN.md -> ArchiveTier).

    An archive is one file at an inner location — a POSIX path first, an S3 object next.
    The tier reads the whole blob (to index and to extract members), tells whether it
    exists and has changed via `signature`, and atomically replaces it via `atomic_write`
    (temp + fsync + rename on POSIX; a single PUT on S3, which is atomic per key — no
    temp-key dance, matching `S3Tier`, PLAN.md -> Tier protocol).
    """

    identity: str

    def signature(self) -> Optional[tuple[int, float]]:
        """A cheap change-detection identity (size, mtime), or None when the archive is absent."""

    def open_read(self) -> BinaryIO:
        """A seekable binary handle over the whole archive blob; the caller closes it."""

    def atomic_write(self) -> AbstractContextManager[BinaryIO]:
        """A writable handle whose content atomically replaces the archive blob on clean exit."""


class PosixInnerLocation:
    """An inner location backed by a filesystem path (the first archive backing, PLAN.md -> ArchiveTier)."""

    def __init__(self, path: str | Path) -> None:
        """Initialize over filesystem `path` (the archive file need not exist yet)."""
        self.path = Path(path)
        self.identity = str(self.path)

    def signature(self) -> Optional[tuple[int, float]]:
        """Size and mtime of the archive file, or None when it does not exist."""
        try:
            st = self.path.stat()
        except FileNotFoundError:
            return None
        return st.st_size, st.st_mtime

    def open_read(self) -> BinaryIO:
        """A seekable read handle over the archive file."""
        return open(self.path, mode='rb')

    @contextmanager
    def atomic_write(self) -> Iterator[BinaryIO]:
        """Write to a sibling temp; on clean exit fsync and rename it over the archive (crash-atomic)."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.parent / f'.{self.path.name}.{uuid4().hex}.tmp'
        try:
            with open(temp, mode='wb') as handle:
                yield handle
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, self.path)
        except BaseException:
            temp.unlink(missing_ok=True)
            raise


class S3InnerLocation:
    """
    An inner location backed by a single S3 object via obstore (PLAN.md -> ArchiveTier).

    The whole archive blob is one object addressed by `key` in a ready obstore `store`.
    `open_read` buffers the object whole (streaming is future work, as on `S3Tier`);
    `atomic_write` replaces it with one PUT on clean exit — an S3 key is never partially
    visible, so a single PUT *is* the atomic replacement (no temp-key dance). obstore is
    imported lazily so `archive.py` stays importable on hosts without it.
    """

    def __init__(self, store: S3Store, key: str, *, identity: Optional[str] = None) -> None:
        """Initialize over object `key` in a ready obstore `store`; `identity` defaults to the key."""
        self.store = store
        self.key = key
        self.identity = identity if identity is not None else key

    @classmethod
    def from_spec(cls, spec: S3Spec) -> S3InnerLocation:
        """Build a bucket-scoped `S3Store` and address the archive object by key (the spec's `prefix`)."""
        from obstore.store import S3Store
        from terrace.tier.s3 import s3_store_options
        store = S3Store(spec.bucket, **s3_store_options(spec))
        return cls(store, spec.prefix, identity=f's3://{spec.bucket}/{spec.prefix}')

    def signature(self) -> Optional[tuple[int, float]]:
        """Object size and last-modified time, or None when the object does not exist."""
        import obstore
        from obstore.exceptions import NotFoundError
        try:
            meta = obstore.head(self.store, self.key)
        except (FileNotFoundError, NotFoundError):
            return None
        return meta['size'], meta['last_modified'].timestamp()

    def open_read(self) -> BinaryIO:
        """A seekable handle over the whole object (buffered whole; streaming is future work)."""
        import obstore
        return io.BytesIO(bytes(obstore.get(self.store, self.key).bytes()))

    @contextmanager
    def atomic_write(self) -> Iterator[BinaryIO]:
        """Buffer writes; on clean exit replace the object with one atomic PUT (nothing lands on failure)."""
        import obstore
        buffer = io.BytesIO()
        yield buffer
        obstore.put(self.store, self.key, buffer.getvalue())


def bundle_path(root: str | Path, source: str) -> Path:
    """
    Where a staged bundle of the source tier `source` lives under the durable tier's `root`; no disk access.

    The tier name becomes a file name, so a name that would put the bundle anywhere but directly in the bundle
    directory, or give it a dot name `PosixTier.usage` does not count, is refused with `ValueError`.
    """
    bundles = Path(root) / MARKER_DIR / BUNDLE_DIR
    path = bundles / f'{source}.tar'
    if path.parent != bundles or path.name.startswith('.') or '\0' in source:
        raise ValueError(f'Tier name {source!r} cannot name a bundle file in {bundles}')
    return path


def inner_location(location: LocationSpec) -> InnerLocation:
    """Select and build the `InnerLocation` an archive tier layers over from a parsed `location` spec."""
    if location.type == 's3':
        return S3InnerLocation.from_spec(location.s3)
    return PosixInnerLocation(location.path)


@dataclass(frozen=True)
class ArchiveMember:
    """One indexed member of an archive, as cached in `archive_index`."""

    member: str                                  # overlay-absolute path within the archive ('/x/y')
    kind: str                                    # 'file' | 'dir' | 'symlink'
    offset: int                                  # TAR: data-block offset (in-place reads); ZIP: local header; SYNTHETIC dirs
    size: int
    mtime: float
    mode: Optional[int]
    extra: dict = field(default_factory=dict)    # {'name': <member name>, 'target': <symlink>, 'sparse': <TAR sparse>}


@dataclass(frozen=True)
class _WriteSpec:
    """One member to emit during a re-pack; file bytes come from `content` or, if None, the current archive."""

    path: str                                    # overlay-absolute
    kind: str
    mode: Optional[int]
    mtime: float
    target: Optional[str] = None                 # symlink target
    source_name: Optional[str] = None            # member name to copy bytes from in the current archive
    content: Optional[bytes] = None              # new bytes for a put/replaced member


class _Maps(NamedTuple):
    """The member map and the children map of one index build, published together."""

    members: dict[str, ArchiveMember]            # overlay-absolute path -> member
    children: dict[str, list[str]]               # directory path -> its members' paths


def _zip_mtime(date_time: tuple) -> float:
    """Convert a ZIP DOS date-time 6-tuple to epoch seconds (local time; ZIP carries no zone)."""
    try:
        return time.mktime((*date_time, 0, 0, -1))
    except (ValueError, OverflowError):
        return 0.0


def _zip_date(mtime: float) -> tuple:
    """Convert epoch seconds to a ZIP DOS date-time 6-tuple, clamped to ZIP's 1980 floor."""
    local = time.localtime(mtime if mtime and mtime > 0 else ZIP_EPOCH)
    return (max(local.tm_year, 1980), local.tm_mon, local.tm_mday, local.tm_hour, local.tm_min, local.tm_sec)


class ArchiveTier:
    """
    Tier over a ZIP or TAR archive at an inner location (PLAN.md -> ArchiveTier).

    Two operating modes, chosen by format:

    * **Direct-update** (`zip`, uncompressed `tar`): the archive at the inner location is the
      tier. Every mutation re-packs it in place — the live member set (change applied, deletes
      dropped) is written to a sibling temp, fsynced, and renamed over the original — so the
      temp+rename atomicity invariant holds and the archive stays compact (compaction implicit;
      no tombstones).

    * **Staged re-sync** (`tar.gz`): the working copy is an uncompressed `.tar`, the bundle, at a
      path inside the durable tier below the source (`bundle_path`). `stage` pulls and decompresses
      the source archive once into that `.tar` (the engine calls it at start); all member ops then
      run against it exactly as in direct-update, and `resync` reconstructs the archive by
      recompressing the working `.tar` and atomically pushing it to the source, rate-limited by
      `max_frequency` (forced at drain/commit). This bounds source I/O to periodic pushes rather
      than per-write uploads.

    Either way the member index is cached in `archive_index` (keyed by tier name), so a remount
    reuses it; TAR members carry their data-block offset for in-place seek reads; ancestor
    directories the archive omitted are synthesized. Streaming reads and indexed random access
    into compressed archives are future work (PLAN.md -> Future work). The cache is FK-bound to
    the tier registry, so the tier must be registered (the engine's attach step) before indexing.
    """

    def __init__(self, name: str, inner: InnerLocation, db: Database, fmt: str, *,
                 bundle: Optional[str | Path] = None, max_frequency: Optional[Rate] = None) -> None:
        """Initialize over `inner`; `tar.gz` is staged re-sync and requires a `bundle` path for its working `.tar`."""
        if fmt not in FORMATS:
            raise ValueError(f'Unsupported archive format: {fmt!r} (expected one of {", ".join(sorted(FORMATS))})')
        if fmt in STAGED and bundle is None:
            raise ValueError(f'A {fmt} (staged re-sync) archive requires a `bundle` path')
        self.name = name
        self.inner = inner
        self.db = db
        self.fmt = fmt
        self.bundle = Path(bundle) if bundle is not None else None
        self.max_frequency = max_frequency
        self._staged = fmt in STAGED
        # Member ops act on the working location: the source itself for direct-update, or the
        # uncompressed bundle `.tar` for staged re-sync (source touched only on populate/resync).
        self._loc: InnerLocation = PosixInnerLocation(self.bundle) if self._staged else inner
        self._loc_fmt = 'tar' if self._staged else fmt
        self._last_resync: Optional[float] = None
        self._maps: Optional[_Maps] = None
        self._index_lock = threading.Lock()

    # -- path helpers -----------------------------------------------------------------------------------------------

    @staticmethod
    def _pure(path: PurePosixPath | str) -> PurePosixPath:
        """Normalize to overlay-absolute form, refusing parent-directory escapes."""
        pure = ROOT / path
        if '..' in pure.parts:
            raise ValueError(f'Path escapes tier root: {path}')
        return pure

    @staticmethod
    def _internal(pure: PurePosixPath) -> bool:
        """Whether `pure` is the managed '.terrace' directory at the tier root (or within it)."""
        return pure.parts[1:2] == (MARKER_DIR, )

    def _guard(self, pure: PurePosixPath) -> None:
        """Refuse mutation of the root and managed internals."""
        if pure == ROOT or self._internal(pure):
            raise PermissionError(f'Managed internal: {pure}')

    @classmethod
    def _member_path(cls, name: str) -> Optional[PurePosixPath]:
        """Overlay-absolute path for an archive member name, or None to skip (root, escape, internal)."""
        rel = name.strip('/')
        if not rel or rel == '.':
            return None
        pure = ROOT / rel
        if '..' in pure.parts or cls._internal(pure):
            return None
        return pure

    # -- indexing ---------------------------------------------------------------------------------------------------

    def index(self) -> _Maps:
        """
        The member and children maps, built once: populate a staged working copy, then load or build the index.

        The first lookups of a mount can arrive on several threads at once. One builds under the index lock while
        the others wait for it and take its maps, so the archive is scanned and its cache written once, and no
        caller sees one map without the other. The build writes the cache under the index lock, so the SQLite
        write lock is taken inside it and never the other way round; it takes no other lock.
        """
        maps = self._maps
        if maps is not None:
            return maps
        with self._index_lock:
            if self._maps is None:
                created = self._populate() if self._staged else False
                cached = [] if created else self._load_cache()
                if not cached:
                    cached = self._scan()
                    self._persist(cached)
                    log.debug(f'Indexed archive {self._loc.identity} ({len(cached)} members, tier={self.name})')
                self._build_maps(cached)
            return self._maps

    def reindex(self) -> None:
        """Rescan the working archive and replace the cache, under the index lock — used after a re-pack."""
        with self._index_lock:
            members = self._scan()
            self._persist(members)
            self._build_maps(members)
        log.debug(f'Reindexed archive {self._loc.identity} ({len(members)} members, tier={self.name})')

    def _build_maps(self, members: list[ArchiveMember]) -> None:
        """Build the member and children maps from an index, and publish both in one assignment."""
        by_path = {member.member: member for member in members}
        children: dict[str, list[str]] = {}
        for member in members:
            children.setdefault(str(PurePosixPath(member.member).parent), []).append(member.member)
        self._maps = _Maps(by_path, children)

    def _load_cache(self) -> list[ArchiveMember]:
        """Read the cached member index for this tier from `archive_index`."""
        rows = self.db.execute(t'SELECT * FROM archive_index WHERE tier = {self.name} ORDER BY member')
        return [ArchiveMember(member=row['member'], kind=row['kind'], offset=row['offset'], size=row['size'],
                              mtime=row['mtime'], mode=row['mode'],
                              extra=json.loads(row['extra']) if row['extra'] else {})
                for row in rows]

    def _persist(self, members: list[ArchiveMember]) -> None:
        """Replace the cached index for this tier in one transaction."""
        with self.db.transaction():
            self.db.execute(t'DELETE FROM archive_index WHERE tier = {self.name}')
            for member in members:
                self.db.execute(
                    t'INSERT INTO archive_index (tier, member, kind, offset, size, mtime, mode, extra) '
                    t'VALUES ({self.name}, {member.member}, {member.kind}, {member.offset}, {member.size}, '
                    t'        {member.mtime}, {member.mode}, {json.dumps(member.extra)})')

    def _scan(self) -> list[ArchiveMember]:
        """Read every member from the working archive; an absent archive indexes as empty."""
        if self._loc.signature() is None:
            return []
        with self._loc.open_read() as handle:
            raw = self._scan_zip(handle) if self._loc_fmt == 'zip' else self._scan_tar(handle)
        return self._with_ancestors(raw)

    def _scan_zip(self, handle: BinaryIO) -> list[ArchiveMember]:
        """
        Index a ZIP from its central directory (offset is each member's local-header offset). A later member
        of a name supersedes an earlier one, as `zipfile` reads it by name. An entry whose unix mode records a
        FIFO, a device or a socket is skipped, as the TAR scan skips its special members.
        """
        members: dict[str, ArchiveMember] = {}
        with zipfile.ZipFile(handle) as archive:
            for info in archive.infolist():
                pure = self._member_path(info.filename)
                if pure is None:
                    continue
                unix_mode = (info.external_attr >> 16) & 0xFFFF
                extra = {'name': info.filename}
                if info.is_dir():
                    kind, size, mode = 'dir', 0, (stat.S_IMODE(unix_mode) if unix_mode else None)
                elif unix_mode and stat.S_ISLNK(unix_mode):
                    kind, size, mode = 'symlink', info.file_size, stat.S_IMODE(unix_mode)
                    extra['target'] = archive.read(info).decode('utf-8', 'surrogateescape')
                elif stat.S_IFMT(unix_mode) in SPECIAL:
                    continue                     # devices, fifos, sockets: special files are out of scope for v1
                else:
                    kind, size = 'file', info.file_size
                    mode = stat.S_IMODE(unix_mode) if unix_mode else None
                members.pop(str(pure), None)
                members[str(pure)] = ArchiveMember(member=str(pure), kind=kind, offset=info.header_offset, size=size,
                                                   mtime=_zip_mtime(info.date_time), mode=mode, extra=extra)
        return list(members.values())

    def _scan_tar(self, handle: BinaryIO) -> list[ArchiveMember]:
        """
        Index a TAR by one sequential scan (offset is each member's data-block offset, for in-place reads).

        A later member of a name supersedes an earlier one, as extraction does. A hard link is a regular file
        over its target's data: the latest member of the target's name indexed before it. A sparse member is
        marked, because its stored data is not its bytes; it is read through `tarfile`.
        """
        members: dict[str, ArchiveMember] = {}
        with tarfile.open(fileobj=handle, mode=TAR_MODES[self._loc_fmt]) as archive:
            for info in archive.getmembers():
                pure = self._member_path(info.name)
                if pure is None:
                    continue
                extra = {'name': info.name}
                offset = info.offset_data
                if info.isdir():
                    kind, size = 'dir', 0
                elif info.issym():
                    kind, size = 'symlink', 0
                    extra['target'] = info.linkname
                elif info.islnk():
                    target = self._member_path(info.linkname)
                    found = None if target is None else members.get(str(target))
                    if found is None or found.kind != 'file':
                        continue                 # a link to nothing this index serves
                    kind, size, offset = 'file', found.size, found.offset
                    if found.extra.get('sparse'):
                        extra['sparse'] = True
                elif info.issparse():
                    kind, size = 'file', info.size
                    extra['sparse'] = True
                elif info.isreg():
                    kind, size = 'file', info.size
                else:
                    continue                     # devices, fifos: special files are out of scope for v1
                members.pop(str(pure), None)
                members[str(pure)] = ArchiveMember(member=str(pure), kind=kind, offset=offset, size=size,
                                                   mtime=float(info.mtime), mode=stat.S_IMODE(info.mode),
                                                   extra=extra)
        return list(members.values())

    @staticmethod
    def _with_ancestors(members: list[ArchiveMember]) -> list[ArchiveMember]:
        """Synthesize directory members for any ancestor the archive omitted, so the tree is complete."""
        have = {member.member for member in members}
        synthetic: list[ArchiveMember] = []
        for member in members:
            parent = PurePosixPath(member.member).parent
            while str(parent) != '/' and str(parent) not in have:
                have.add(str(parent))
                synthetic.append(ArchiveMember(member=str(parent), kind='dir', offset=SYNTHETIC,
                                               size=0, mtime=member.mtime, mode=None))
                parent = parent.parent
        return members + synthetic

    def _extract(self, member: ArchiveMember) -> bytes:
        """
        Read a file member's whole content: seek to the data offset for TAR, by name for ZIP. A sparse TAR
        member is found by its data offset and read through `tarfile`, which fills its holes.
        """
        if self._loc_fmt == 'zip':
            with self._loc.open_read() as handle:
                with zipfile.ZipFile(handle) as archive:
                    return archive.read(member.extra['name'])
        if member.extra.get('sparse'):
            with self._loc.open_read() as handle:
                with tarfile.open(fileobj=handle, mode=TAR_MODES[self._loc_fmt]) as archive:
                    for info in archive:
                        if info.isreg() and info.offset_data == member.offset:
                            return archive.extractfile(info).read()
            raise FileNotFoundError(errno.ENOENT, 'No such file or directory', member.member)
        with self._loc.open_read() as handle:                # uncompressed TAR: in-place offset read
            handle.seek(member.offset)
            return handle.read(member.size)

    def _member_bytes(self, member: ArchiveMember, pure: PurePosixPath) -> bytes:
        """
        A file member's whole content, or `OSError` EIO naming the member.

        The stdlib decoders fail a damaged member with their own exceptions (`BadZipFile` on a bad CRC or header,
        `RuntimeError` when encrypted, `zlib.error` and `LZMAError` on a broken stream, `NotImplementedError` on an
        unknown method, `KeyError` for a name gone from a rewritten archive, `tarfile.ReadError` on a short sparse
        member), and bzip2 with an `OSError` that has no errno. The engine API admits only an `OSError` with an errno
        (the FUSE adapter returns it as is), so each becomes EIO here. An in-place read that comes back shorter than
        the indexed size is a truncated archive and fails the same way, rather than promoting part of the member.
        """
        try:
            data = self._extract(member)
        except OSError as error:
            if isinstance(error.errno, int) and error.errno > 0:
                raise
            raise OSError(errno.EIO, f'Cannot read archive member: {error}', str(pure)) from error
        except Exception as error:
            kind = type(error).__qualname__ if type(error).__module__ == 'builtins' \
                else f'{type(error).__module__}.{type(error).__qualname__}'
            raise OSError(errno.EIO, f'Cannot read archive member: {kind}: {error}', str(pure)) from error
        if len(data) != member.size:
            raise OSError(errno.EIO, f'Archive member is {len(data)} bytes where its index has {member.size}',
                          str(pure))
        return data

    # -- staged re-sync ---------------------------------------------------------------------------------------------

    def _populate(self) -> bool:
        """Pull and decompress the source into the staging `.tar` if it is absent; True when (re)created."""
        if self._loc.signature() is not None:
            return False                                     # working copy already present
        if self.inner.signature() is None:
            return False                                     # no source yet; working starts empty on first write
        with self.inner.open_read() as compressed:
            with gzip.GzipFile(fileobj=compressed, mode='rb') as decompressed:
                with self._loc.atomic_write() as out:
                    shutil.copyfileobj(decompressed, out)
        log.debug(f'Populated staging {self._loc.identity} from {self.inner.identity} (tier={self.name})')
        return True

    def stage(self) -> bool:
        """Pull the bundle of a staged tier if it is absent; True only when this call created it."""
        return self._populate() if self._staged else False

    def resync(self, now: float, *, force: bool = False) -> bool:
        """
        Reconstruct the source from the staging working copy: recompress and atomically push it.

        No-op for a direct-update tier (writes already hit the source). For a staged tier the
        push is rate-limited by `max_frequency` unless `force` (drain/commit finalization). The
        working `.tar` is kept current by member ops, so it is the reconstruction; returns
        whether a push happened.
        """
        if not self._staged:
            return False
        self.index()
        if self._loc.signature() is None:
            return False                                     # nothing staged to push
        if not force and self.max_frequency is not None and self._last_resync is not None \
                and now - self._last_resync < self.max_frequency.min_interval:
            log.trace(f'Resync rate-limited (tier={self.name}, since={now - self._last_resync:.0f}s)')
            return False
        with self._loc.open_read() as tar_in:
            with self.inner.atomic_write() as out:
                with gzip.GzipFile(fileobj=out, mode='wb', mtime=0) as compressed:
                    shutil.copyfileobj(tar_in, compressed)
        self._last_resync = now
        log.debug(f'Resynced {self.inner.identity} from staging (tier={self.name})')
        return True

    # -- read-only Tier contract ------------------------------------------------------------------------------------

    def _stat_of(self, member: ArchiveMember) -> TierStat:
        """Map an indexed member onto a TierStat; a directory with no mode (synthesized, or a ZIP entry) is 0o755."""
        mode = DIR_MODE if member.kind == 'dir' and member.mode is None else member.mode
        return TierStat(kind=member.kind, size=member.size, mtime=member.mtime,
                        mode=mode, target=member.extra.get('target'))

    def stat(self, path: PurePosixPath) -> Optional[TierStat]:
        """Metadata for `path`, or None when missing; the root is always a directory."""
        members = self.index().members
        pure = self._pure(path)
        if pure == ROOT:
            return TierStat(kind='dir', size=0, mtime=0.0)
        if self._internal(pure):
            return None
        member = members.get(str(pure))
        return None if member is None else self._stat_of(member)

    def list(self, path: PurePosixPath) -> Iterator[TierEntry]:
        """Entries of the directory at `path`, name-sorted, excluding managed internals."""
        members, children = self.index()
        pure = self._pure(path)
        if pure != ROOT:
            member = members.get(str(pure))
            if member is None:
                raise FileNotFoundError(errno.ENOENT, 'No such file or directory', str(pure))
            if member.kind != 'dir':
                raise NotADirectoryError(errno.ENOTDIR, 'Not a directory', str(pure))
        for child in sorted(children.get(str(pure), [])):
            member = members[child]
            yield TierEntry(name=PurePosixPath(child).name, kind=member.kind, stat=self._stat_of(member))

    def read(self, path: PurePosixPath, offset: int = 0, size: int = -1) -> bytes:
        """Bytes of the file at `path`; the whole member is extracted, then offset/size is applied."""
        members = self.index().members
        pure = self._pure(path)
        if self._internal(pure):
            raise FileNotFoundError(errno.ENOENT, 'No such file or directory', str(pure))
        member = members.get(str(pure))
        if member is None:
            raise FileNotFoundError(errno.ENOENT, 'No such file or directory', str(pure))
        if member.kind == 'dir':
            raise IsADirectoryError(errno.EISDIR, 'Is a directory', str(pure))
        if member.kind == 'symlink':
            raise OSError(errno.EINVAL, 'Cannot read a symlink as a file', str(pure))
        data = self._member_bytes(member, pure)
        if size < 0:
            return data[offset:] if offset else data
        return data[offset:offset + size]

    def open_read(self, path: PurePosixPath) -> BinaryIO:
        """A binary handle over the file at `path` (buffered whole; streaming is future work)."""
        return io.BytesIO(self.read(path))

    def usage(self) -> TierUsage:
        """Stored totals from the index: summed file sizes and file count."""
        total = count = 0
        for member in self.index().members.values():
            if member.kind == 'file':
                total += member.size
                count += 1
        return TierUsage(bytes=total, files=count)

    # -- write contract (atomic re-pack of the working archive) -----------------------------------------------------

    def _current_specs(self) -> list[_WriteSpec]:
        """Write specs for the current live members (synthetic ancestor dirs are re-derived on reindex)."""
        specs: list[_WriteSpec] = []
        for member in self.index().members.values():
            if member.kind == 'dir' and member.offset == SYNTHETIC:
                continue
            specs.append(_WriteSpec(path=member.member, kind=member.kind, mode=member.mode, mtime=member.mtime,
                                    target=member.extra.get('target'), source_name=member.extra.get('name')))
        return specs

    def _repack(self, specs: list[_WriteSpec]) -> None:
        """Write `specs` to a fresh archive atomically (copying unchanged bytes from the current one), then reindex."""
        read_handle = self._loc.open_read() if self._loc.signature() is not None else None
        try:
            with self._loc.atomic_write() as out:
                (self._write_zip if self._loc_fmt == 'zip' else self._write_tar)(out, specs, read_handle)
        finally:
            if read_handle is not None:
                read_handle.close()
        self.reindex()

    def _write_zip(self, out: BinaryIO, specs: list[_WriteSpec], read_handle: Optional[BinaryIO]) -> None:
        """Emit `specs` into a new ZIP, copying unchanged member bytes from the current archive."""
        source = zipfile.ZipFile(read_handle) if read_handle is not None else None
        try:
            with zipfile.ZipFile(out, mode='w', compression=zipfile.ZIP_DEFLATED) as dest:
                for spec in sorted(specs, key=lambda item: item.path):
                    name = spec.path[1:] + ('/' if spec.kind == 'dir' else '')
                    info = zipfile.ZipInfo(name, date_time=_zip_date(spec.mtime))
                    if spec.kind == 'dir':
                        info.external_attr = ((stat.S_IFDIR | (spec.mode or 0o755)) << 16) | 0x10
                        dest.writestr(info, b'')
                    elif spec.kind == 'symlink':
                        info.external_attr = (stat.S_IFLNK | (spec.mode or 0o777)) << 16
                        dest.writestr(info, (spec.target or '').encode('utf-8', 'surrogateescape'))
                    else:
                        info.external_attr = (stat.S_IFREG | (spec.mode if spec.mode is not None else 0o644)) << 16
                        info.compress_type = zipfile.ZIP_DEFLATED
                        dest.writestr(info, spec.content if spec.content is not None else source.read(spec.source_name))
        finally:
            if source is not None:
                source.close()

    def _write_tar(self, out: BinaryIO, specs: list[_WriteSpec], read_handle: Optional[BinaryIO]) -> None:
        """Emit `specs` into a new uncompressed TAR, copying unchanged member bytes from the current archive."""
        source = tarfile.open(fileobj=read_handle, mode='r:') if read_handle is not None else None
        try:
            with tarfile.open(fileobj=out, mode='w:') as dest:
                for spec in sorted(specs, key=lambda item: item.path):
                    info = tarfile.TarInfo(name=spec.path[1:])
                    info.mtime = int(spec.mtime)
                    info.mode = spec.mode if spec.mode is not None else (0o755 if spec.kind == 'dir' else 0o644)
                    if spec.kind == 'dir':
                        info.type = tarfile.DIRTYPE
                        dest.addfile(info)
                    elif spec.kind == 'symlink':
                        info.type, info.linkname = tarfile.SYMTYPE, spec.target or ''
                        dest.addfile(info)
                    else:
                        data = spec.content if spec.content is not None else source.extractfile(spec.source_name).read()
                        info.size = len(data)
                        dest.addfile(info, io.BytesIO(data))
        finally:
            if source is not None:
                source.close()

    def put(self, path: PurePosixPath, source: BinaryIO | Path, *, meta: FileMeta) -> None:
        """Store content at `path` (create or replace) by re-packing the working archive atomically."""
        self.index()
        pure = self._pure(path)
        self._guard(pure)
        data = source.read_bytes() if isinstance(source, Path) else source.read()
        specs = [spec for spec in self._current_specs() if spec.path != str(pure)]
        specs.append(_WriteSpec(path=str(pure), kind='file', mode=meta.mode,
                                mtime=meta.mtime if meta.mtime is not None else 0.0, content=data))
        self._repack(specs)
        log.trace(f'Put {pure} (tier={self.name}, size={len(data)})')

    def set_meta(self, path: PurePosixPath, meta: FileMeta) -> None:
        """Apply mode/mtime to the existing member at `path` (content preserved); ownership is not retained."""
        members = self.index().members
        pure = self._pure(path)
        self._guard(pure)
        if str(pure) not in members:
            raise FileNotFoundError(errno.ENOENT, 'No such file or directory', str(pure))
        specs = [replace(spec, mode=meta.mode if meta.mode is not None else spec.mode,
                         mtime=meta.mtime if meta.mtime is not None else spec.mtime)
                 if spec.path == str(pure) else spec
                 for spec in self._current_specs()]
        self._repack(specs)
        log.trace(f'Set meta {pure} (tier={self.name}, mode={meta.mode}, mtime={meta.mtime})')

    def delete(self, path: PurePosixPath) -> None:
        """Remove the file at `path`; idempotent (a committed unlink re-run never fails)."""
        members = self.index().members
        pure = self._pure(path)
        self._guard(pure)
        member = members.get(str(pure))
        if member is None:
            return
        if member.kind == 'dir':
            raise IsADirectoryError(errno.EISDIR, 'Is a directory', str(pure))
        self._repack([spec for spec in self._current_specs() if spec.path != str(pure)])
        log.trace(f'Deleted {pure} (tier={self.name})')

    def mkdir(self, path: PurePosixPath, mode: int = 0o777, *,
              uid: Optional[int] = None, gid: Optional[int] = None) -> None:
        """Create the directory at `path`; the parent must exist. `uid` and `gid` are accepted and ignored."""
        members = self.index().members
        pure = self._pure(path)
        self._guard(pure)
        parent = str(pure.parent)
        if parent != '/':
            holder = members.get(parent)
            if holder is None:
                raise FileNotFoundError(errno.ENOENT, 'No such file or directory', parent)
            if holder.kind != 'dir':
                raise NotADirectoryError(errno.ENOTDIR, 'Not a directory', parent)
        if str(pure) in members:
            raise FileExistsError(errno.EEXIST, 'File exists', str(pure))
        specs = self._current_specs()
        specs.append(_WriteSpec(path=str(pure), kind='dir', mode=stat.S_IMODE(mode), mtime=0.0))
        self._repack(specs)
        log.trace(f'Mkdir {pure} (tier={self.name})')

    def rmdir(self, path: PurePosixPath) -> None:
        """Remove the directory at `path`; it must exist and be empty."""
        members, children = self.index()
        pure = self._pure(path)
        self._guard(pure)
        member = members.get(str(pure))
        if member is None:
            raise FileNotFoundError(errno.ENOENT, 'No such file or directory', str(pure))
        if member.kind != 'dir':
            raise NotADirectoryError(errno.ENOTDIR, 'Not a directory', str(pure))
        if children.get(str(pure)):
            raise OSError(errno.ENOTEMPTY, 'Directory not empty', str(pure))
        self._repack([spec for spec in self._current_specs() if spec.path != str(pure)])
        log.trace(f'Rmdir {pure} (tier={self.name})')

    def rename(self, old: PurePosixPath, new: PurePosixPath) -> None:
        """Move `old` to `new` (subtree for directories), replacing anything at `new`."""
        members = self.index().members
        pure_old, pure_new = self._pure(old), self._pure(new)
        self._guard(pure_old)
        self._guard(pure_new)
        old_s, new_s = str(pure_old), str(pure_new)
        if old_s not in members:
            raise FileNotFoundError(errno.ENOENT, 'No such file or directory', old_s)
        if new_s == old_s or new_s.startswith(old_s + '/'):
            raise OSError(errno.EINVAL, 'Cannot rename a path into its own subtree', new_s)
        prefix = old_s + '/'
        drop = {new_s} | {path for path in members if path.startswith(new_s + '/')}
        specs: list[_WriteSpec] = []
        for spec in self._current_specs():
            if spec.path == old_s or spec.path.startswith(prefix):
                specs.append(replace(spec, path=new_s + spec.path[len(old_s):]))
            elif spec.path not in drop:
                specs.append(spec)
        self._repack(specs)
        log.trace(f'Renamed {pure_old} -> {pure_new} (tier={self.name})')
