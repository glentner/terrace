# SPDX-FileCopyrightText: 2026 Geoffrey Lentner
# SPDX-License-Identifier: Apache-2.0

"""Engine suite: a member an archive source cannot return whole fails its read with EIO, and leaves nothing behind."""

# Type annotations
from __future__ import annotations
from typing import Callable, Dict, Optional, Tuple

# Standard libs
import io
import os
import errno
import gzip
import struct
import tarfile
import zipfile
from pathlib import Path

# External libs
from pytest import mark, raises

# Internal libs
from terrace.tier.archive import bundle_path
from terrace.tier.spec import OverlaySpec, TierSpec, LocationSpec, WritebackSpec
from terrace.engine.overlay import OverlayEngine


pytestmark = mark.unit

PAYLOAD = bytes(range(256)) * 64                                         # 16 KiB, no run a stream would elide
GOOD = b'an undamaged member'
ZIP_DATE = (2026, 1, 2, 3, 4, 5)
LOCAL, CENTRAL = b'PK\x03\x04', b'PK\x01\x02'


def build_zip(method: int) -> bytearray:
    """`ok.txt`, then `bad.bin` compressed with `method`."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, mode='w') as archive:
        archive.writestr(zipfile.ZipInfo('ok.txt', date_time=ZIP_DATE), GOOD)
        info = zipfile.ZipInfo('bad.bin', date_time=ZIP_DATE)
        info.compress_type = method
        archive.writestr(info, PAYLOAD)
    return bytearray(buffer.getvalue())


def header(data: bytearray, signature: bytes) -> int:
    """The offset of `bad.bin`'s local header (`LOCAL`) or central directory record (`CENTRAL`)."""
    name_at, fixed = (26, 30) if signature == LOCAL else (28, 46)
    at = 0
    while (at := data.find(signature, at)) != -1:
        length = struct.unpack_from('<H', data, at + name_at)[0]
        if bytes(data[at + fixed:at + fixed + length]) == b'bad.bin':
            return at
        at += len(signature)
    raise AssertionError(f'no {signature!r} header for bad.bin')


def payload_at(data: bytearray) -> int:
    """Where `bad.bin`'s stored data starts."""
    at = header(data, LOCAL)
    name, extra = struct.unpack_from('<HH', data, at + 26)
    return at + 30 + name + extra


def set_flag(data: bytearray, bit: int) -> bytearray:
    """Set a general-purpose flag bit on `bad.bin` in both of its headers."""
    for signature, offset in ((LOCAL, 6), (CENTRAL, 8)):
        at = header(data, signature) + offset
        struct.pack_into('<H', data, at, struct.unpack_from('<H', data, at)[0] | bit)
    return data


def set_method(data: bytearray, method: int) -> bytearray:
    """Name an unknown compression method for `bad.bin` in both of its headers."""
    for signature, offset in ((LOCAL, 8), (CENTRAL, 10)):
        struct.pack_into('<H', data, header(data, signature) + offset, method)
    return data


def damaged(method: int, skip: int, count: int) -> bytearray:
    """The ZIP with `count` bytes of `bad.bin`'s stored data damaged, `skip` bytes in."""
    data = build_zip(method)
    start = payload_at(data) + skip
    for at in range(start, start + count):
        data[at] ^= 0x5A
    return data


def bad_header() -> bytearray:
    """The ZIP with `bad.bin`'s local header signature damaged; its central directory still names it."""
    data = build_zip(zipfile.ZIP_DEFLATED)
    data[header(data, LOCAL)] ^= 0x5A
    return data


def build_tar(fmt: str, sparse: bool) -> bytes:
    """`ok.txt`, then `bad.bin`: a plain member, or a sparse one (GNU sparse 0.1 in PAX headers) with one hole."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w', format=tarfile.PAX_FORMAT) as archive:
        info = tarfile.TarInfo('ok.txt')
        info.size, info.mode, info.mtime = len(GOOD), 0o644, 111.0
        archive.addfile(info, io.BytesIO(GOOD))
        info = tarfile.TarInfo('bad.bin')
        info.mode, info.mtime = 0o644, 111.0
        if sparse:
            stored = PAYLOAD[:4096] + PAYLOAD[-4096:]
            info.size = len(stored)
            info.pax_headers = {'GNU.sparse.map': f'0,4096,{len(PAYLOAD) - 4096},4096',
                                'GNU.sparse.size': str(len(PAYLOAD))}
            archive.addfile(info, io.BytesIO(stored))
        else:
            info.size = len(PAYLOAD)
            archive.addfile(info, io.BytesIO(PAYLOAD))
    content = buffer.getvalue()
    return gzip.compress(content, mtime=0) if fmt == 'tar.gz' else content


def truncate_member(path: Path) -> None:
    """Cut the file `bad.bin`'s data is in one KiB into that data, as a short copy or a full disk leaves it."""
    at = path.read_bytes().find(PAYLOAD[:1024])
    assert at > 0
    with open(path, 'r+b') as handle:
        handle.truncate(at + 1024)


def rename_member(path: Path) -> None:
    """Rewrite the archive in place with `bad.bin` renamed `bxd.bin`, as an archive replaced during a mount."""
    data = bytearray(path.read_bytes())
    for signature, fixed in ((LOCAL, 30), (CENTRAL, 46)):
        data[header(data, signature) + fixed + 1] = ord('x')
    path.write_bytes(bytes(data))


# Each shape: the archive type, how to build it, and a damage done after the engine has started, if any.
Build = Callable[[], bytes]
SHAPES: Dict[str, Tuple[str, Build, Optional[Callable[[Path], None]]]] = {
    'zip-crc': ('zip', lambda: damaged(zipfile.ZIP_STORED, 9, 1), None),
    'zip-header': ('zip', bad_header, None),
    'zip-encrypted': ('zip', lambda: set_flag(build_zip(zipfile.ZIP_DEFLATED), 0x1), None),
    'zip-deflate': ('zip', lambda: damaged(zipfile.ZIP_DEFLATED, 0, 2), None),
    'zip-lzma': ('zip', lambda: damaged(zipfile.ZIP_LZMA, 4, 8), None),
    'zip-bzip2': ('zip', lambda: damaged(zipfile.ZIP_BZIP2, 4, 8), None),
    'zip-method': ('zip', lambda: set_method(build_zip(zipfile.ZIP_DEFLATED), 97), None),
    'zip-renamed': ('zip', lambda: build_zip(zipfile.ZIP_DEFLATED), rename_member),
    'tar-truncated': ('tar', lambda: build_tar('tar', sparse=False), truncate_member),
    'tar-sparse-truncated': ('tar', lambda: build_tar('tar', sparse=True), truncate_member),
    'tar.gz-truncated': ('tar.gz', lambda: build_tar('tar.gz', sparse=False), truncate_member),
    'tar.gz-sparse-truncated': ('tar.gz', lambda: build_tar('tar.gz', sparse=True), truncate_member),
}


def engine_over(tmp_path: Path, fmt: str, content: bytes) -> Tuple[OverlayEngine, Path]:
    """A started engine over an archive source holding `content`, above one shared POSIX stage tier."""
    archive = tmp_path / 'data' / f'space.{fmt}'
    archive.parent.mkdir(parents=True)
    archive.write_bytes(bytes(content))
    location = LocationSpec(type='posix', path=str(archive))
    source = TierSpec(name='archive', type=fmt, path=str(archive), location=location, role='source')
    scratch = TierSpec(name='scratch', type='posix', path=str(tmp_path / 'scratch'), role='stage',
                       scope='shared', writeback=WritebackSpec())
    engine = OverlayEngine(OverlaySpec(name='damaged', state=tmp_path / 'state', tiers=(source, scratch)))
    engine.start()
    return engine, archive


def read_whole(engine: OverlayEngine, path: str) -> bytes:
    """Open, read the whole file, and release."""
    handle = engine.open(path, os.O_RDONLY)
    try:
        return engine.read(handle, engine.getattr(path).size + 1, 0)
    finally:
        engine.release(handle)


@mark.parametrize('shape', list(SHAPES))
def test_damaged_member_read_fails_eio(tmp_path: Path, shape: str) -> None:
    """
    A member the archive cannot return whole fails `open` with OSError EIO naming it, whatever the decoder raised:
    no intent stays pending, no copy is recorded, counted or left on the stage, and an undamaged member still reads.
    """
    fmt, build, damage = SHAPES[shape]
    engine, archive = engine_over(tmp_path, fmt, build())
    try:
        assert {entry.path for entry in engine.readdir('/')} == {'/ok.txt', '/bad.bin'}
        counted = engine.registry.usage('scratch')
        assert counted == engine.tiers['scratch'].usage()
        if damage is not None:
            damage(bundle_path(tmp_path / 'scratch', 'archive') if fmt == 'tar.gz' else archive)
        with raises(OSError) as caught:
            read_whole(engine, '/bad.bin')
        assert (caught.value.errno, caught.value.filename) == (errno.EIO, '/bad.bin')
        assert engine.journal.pending() == []
        assert [residency.tier for residency in engine.residencies('/bad.bin')] == ['archive']
        scratch = tmp_path / 'scratch'
        assert not (scratch / 'bad.bin').exists()
        assert list((scratch / '.terrace' / 'partial').glob('*')) == []
        assert engine.registry.usage('scratch') == counted
        assert read_whole(engine, '/ok.txt') == GOOD
    finally:
        engine.stop()
