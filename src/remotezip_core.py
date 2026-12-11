"""Portable remote ZIP extraction engine. No embedded URLs, credentials or local paths."""
import argparse
import http.client
import collections
import io
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import queue
import shutil
import struct
import sys
import threading
import time
import urllib.request
import urllib.error
import zipfile
import zlib
from urllib.parse import urlsplit


def validate_url(url):
    parsed = urlsplit(url)
    if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password or any(c in url for c in '\r\n'):
        raise ValueError('Enter a direct HTTP/HTTPS ZIP URL without an embedded username or password.')


class DeflateReader(io.RawIOBase):
    """Bounded-memory ZIP method 8 decoder."""
    def __init__(self, source):
        self.source = source
        self.decoder = zlib.decompressobj(-15)
        self.pending = b''

    def read(self, n=-1):
        if n == 0: return b''
        n = n if n > 0 else CHUNK
        result = bytearray()
        while len(result) < n:
            if self.decoder.eof:
                if self.decoder.unused_data or self.pending or self.source.pos != self.source.length:
                    raise IntegrityError('Unexpected bytes after the end of the Deflate stream.')
                break
            data = self.pending or self.source.read(CHUNK)
            if not data:
                raise IntegrityError('The Deflate stream ended prematurely.')
            result.extend(self.decoder.decompress(data, n - len(result)))
            self.pending = self.decoder.unconsumed_tail
        return bytes(result)


def extract(url, destination, emit, stop):
    """One writer per destination, including between separate EXE instances."""
    import msvcrt
    validate_url(url)
    root = Path(destination).resolve()
    root.mkdir(parents=True, exist_ok=True)
    lock_path = root / '.zipstream.lock'
    if lock_path.is_symlink():
        raise RuntimeError('The lock path is a symbolic link. Choose a different destination.')
    with lock_path.open('a+b') as lock:
        if lock.tell() == 0:
            lock.write(b'0')
            lock.flush()
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise RuntimeError('Another ZipStream window is already downloading into this folder.') from exc
        try:
            return _extract(url, root, emit, stop)
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
RESERVE = 5 * 1024 ** 3
CHUNK = 4 * 1024 ** 2
RANGE_WINDOW = 512 * 1024 ** 2
ZSTD_READ_SIZE = 8 * 1024 ** 2

class Cancelled(Exception):
    pass

class IntegrityError(RuntimeError):
    pass

def request_range(url, start, length):
    validate_url(url)
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0', 'Accept-Encoding': 'identity', 'Range': f'bytes={start}-{start + length - 1}'})
    r = urllib.request.urlopen(req, timeout=60)
    cr = r.headers.get('Content-Range', '')
    expected = f'bytes {start}-{start + length - 1}/'
    if r.status != 206 or not cr.startswith(expected):
        r.close()
        raise RuntimeError('The server did not return the requested byte range. Stopped to avoid downloading the full ZIP.')
    return r

class ResilientRange(io.RawIOBase):
    """Keep one decompressor alive while reconnecting at the exact compressed byte."""

    def __init__(self, url, start, length, stop, notify=None):
        self.url, self.start, self.length = (url, start, length)
        self.stop, self.notify = (stop, notify)
        self.pos, self.response, self.window_end = (0, None, 0)

    def readable(self):
        return True

    def _disconnect(self):
        if self.response is not None:
            self.response.close()
            self.response = None

    def read(self, n=-1):
        if self.closed:
            raise ValueError('Read of closed range')
        if n == 0 or self.pos >= self.length:
            return b''
        failures = 0
        while True:
            if self.stop.is_set():
                raise Cancelled()
            try:
                if self.response is None:
                    count = min(RANGE_WINDOW, self.length - self.pos)
                    self.response = request_range(self.url, self.start + self.pos, count)
                    self.window_end = self.pos + count
                count = min(n if n > 0 else CHUNK, self.window_end - self.pos)
                data = self.response.read(count)
                if not data:
                    raise ConnectionError(f'Connection ended early at compressed byte {self.pos}/{self.length}')
                self.pos += len(data)
                if self.pos == self.window_end:
                    self._disconnect()
                return data
            except (OSError, http.client.HTTPException) as exc:
                self._disconnect()
                if isinstance(exc, urllib.error.HTTPError) and exc.code in (401, 403, 404, 410):
                    raise RuntimeError(f'The download link was denied or expired (HTTP {exc.code}). Completed files are preserved.') from exc
                failures += 1
                if failures > 12:
                    raise ConnectionError(f'Could not reconnect after 12 attempts: {exc}') from exc
                if self.notify:
                    self.notify(f'Connection interrupted; reconnecting ({failures}/12)…')
                if self.stop.wait(min(2 ** (failures - 1), 10)):
                    raise Cancelled()

    def readinto(self, buffer):
        data = self.read(len(buffer))
        buffer[:len(data)] = data
        return len(data)

    def close(self):
        self._disconnect()
        super().close()

class Remote(io.RawIOBase):

    def __init__(self, url, size):
        self.url, self.size, self.pos = (url, size, 0)

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = offset if whence == 0 else self.pos + offset if whence == 1 else self.size + offset
        return self.pos

    def read(self, n=-1):
        n = min(self.size - self.pos, n if n >= 0 else self.size - self.pos)
        if n <= 0:
            return b''
        if n > 16 * 1024 ** 2:
            raise RuntimeError('The ZIP directory exceeds the supported metadata limit.')
        with request_range(self.url, self.pos, n) as r:
            data = r.read(n + 1)
        if len(data) != n:
            raise RuntimeError('The ZIP range response was incomplete.')
        self.pos += n
        return data

def inspect_zip(url):
    validate_url(url)
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0', 'Range': 'bytes=0-0', 'Accept-Encoding': 'identity'})
    with urllib.request.urlopen(req, timeout=60) as r:
        if r.status != 206:
            raise RuntimeError('The server does not support HTTP byte-range downloads.')
        size = int(r.headers['Content-Range'].split('/')[-1])
        if len(r.read(2)) != 1:
            raise RuntimeError('Invalid ZIP range response.')
    with zipfile.ZipFile(Remote(url, size)) as z:
        return z.infolist()

def safe_target(root, name):
    p = PurePosixPath(name)
    if p.is_absolute() or not p.parts or any((x in ('.', '..') or ':' in x or '\\' in x or x.endswith((' ', '.')) or PureWindowsPath(x).is_reserved() or any(ord(c) < 32 or c in '<>"|?*' for c in x) for x in p.parts)):
        raise RuntimeError(f'Unsafe ZIP path: {name}')
    target = root.joinpath(*p.parts)
    if not target.resolve().is_relative_to(root.resolve()):
        raise RuntimeError(f'ZIP path escapes the destination folder: {name}')
    parent = target
    while parent != root:
        if parent.is_symlink() or (hasattr(parent, 'is_junction') and parent.is_junction()):
            raise RuntimeError(f'A destination path contains a symbolic link or junction: {parent}')
        parent = parent.parent
    return target

def crc_file(path, stop, progress=None):
    crc = 0
    checked, last_report = (0, time.monotonic())
    with path.open('rb') as f:
        while (block := f.read(CHUNK)):
            if stop.is_set():
                raise Cancelled()
            crc = zlib.crc32(block, crc)
            checked += len(block)
            if progress and time.monotonic() - last_report >= 1:
                progress(checked)
                last_report = time.monotonic()
    return crc & 4294967295

def _extract(url, destination, emit, stop):
    import zstandard
    root = Path(destination).resolve()
    root.mkdir(parents=True, exist_ok=True)
    emit(state='checking', message='Reading ZIP directory…')
    entries = inspect_zip(url)
    targets, names = ([], set())
    for e in entries:
        target = safe_target(root, e.filename)
        key = str(target).casefold()
        if key in names:
            raise RuntimeError('The ZIP contains duplicate paths.')
        names.add(key)
        if e.external_attr >> 16 & 61440 == 40960:
            raise RuntimeError('ZIP symbolic links are not supported.')
        if e.flag_bits & 1 or e.compress_type not in (0, 8, 93):
            raise RuntimeError('The ZIP is encrypted or uses an unsupported compression method.')
        targets.append((e, target))
    for e, target in targets:
        if not e.is_dir():
            partial = safe_target(root, e.filename + '.remotezip-part')
            if str(partial).casefold() in names:
                raise RuntimeError('A ZIP entry conflicts with a temporary download file.')
        if target == root / '.zipstream.lock':
            raise RuntimeError('A ZIP entry uses a filename reserved by ZipStream.')
    total = sum((e.file_size for e in entries))
    done = 0
    pending = []
    for e, target in targets:
        if e.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        if target.exists():
            emit(state='checking', message=f'Checking existing file: {e.filename}', total=total, done=done)

            def verifying(checked):
                emit(state='checking', message=f'Checking existing file CRC: {e.filename}', total=total, done=done, file_done=checked, file_total=e.file_size, speed=0, eta=None)
            if not target.is_file() or target.stat().st_size != e.file_size or crc_file(target, stop, verifying) != e.CRC:
                raise RuntimeError(f'An existing file has different contents. It will not be overwritten: {target}')
            done += e.file_size
        else:
            pending.append((e, target))
    saved_partials = 0
    for e, target in pending:
        partial = target.with_name(target.name + '.remotezip-part')
        if partial.exists():
            if partial.is_symlink() or not partial.is_file() or partial.stat().st_size > e.file_size:
                raise RuntimeError(f'Invalid partial download file: {partial}')
            saved_partials += partial.stat().st_size
    if shutil.disk_usage(root).free < total - done - saved_partials + RESERVE:
        raise RuntimeError('Not enough free space: the remaining extracted data plus a 5 GiB reserve are required.')
    start, initial = (time.monotonic(), done)
    samples = collections.deque([(start, done)])
    last_emit = 0
    for e, target in pending:
        if stop.is_set():
            raise Cancelled()
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(target.name + '.remotezip-part')
        resume_size = partial.stat().st_size if partial.exists() else 0
        recovering = bool(resume_size)
        emit(state='recovering' if recovering else 'downloading', message=f'Recovering partial file ({resume_size / 2 ** 30:.2f} GiB): {e.filename}' if recovering else e.filename, total=total, done=done + resume_size, file_done=resume_size, file_total=e.file_size, speed=0, speed_current=0, eta=None)
        if e.compress_size:
            with request_range(url, e.header_offset, 30) as response:
                header = response.read(31)
            if len(header) != 30 or header[:4] != b'PK\x03\x04':
                raise RuntimeError('Invalid ZIP local header.')
            name_len, extra_len = struct.unpack_from('<HH', header, 26)
            offset = e.header_offset + 30 + name_len + extra_len
            response = ResilientRange(url, offset, e.compress_size, stop, lambda message: emit(state='retrying', message=message))
            reader = zstandard.ZstdDecompressor().stream_reader(response, read_size=ZSTD_READ_SIZE, read_across_frames=True, closefd=False) if e.compress_type == 93 else DeflateReader(response) if e.compress_type == 8 else response
        else:
            response = reader = io.BytesIO(b'')
        size, crc = (0, 0)
        try:
            with partial.open('r+b' if resume_size else 'wb') as output:
                while (block := reader.read(CHUNK)):
                    if stop.is_set():
                        raise Cancelled()
                    previous_size = size
                    size += len(block)
                    if size > e.file_size:
                        raise IntegrityError('The extracted file exceeds its declared size.')
                    skip = min(len(block), max(0, resume_size - previous_size))
                    if skip and output.read(skip) != block[:skip]:
                        raise RuntimeError('The saved partial file does not match the source. Stopped and preserved the file.')
                    if skip < len(block):
                        output.write(block[skip:])
                    crc = zlib.crc32(block, crc)
                    now = time.monotonic()
                    if recovering and size >= resume_size:
                        recovering = False
                        start, initial = (now, done + size)
                        samples.clear()
                        samples.append((now, done + size))
                    if now - last_emit >= 1:
                        rate = (done + size - initial) / max(now - start, 0.001)
                        samples.append((now, done + size))
                        while len(samples) > 2 and samples[1][0] < now - 15:
                            samples.popleft()
                        recent = (done + size - samples[0][1]) / max(now - samples[0][0], 0.001)
                        emit(state='recovering' if recovering else 'downloading', message=f'Recovering: {size / 2 ** 30:.2f}/{resume_size / 2 ** 30:.2f} GiB - {e.filename}' if recovering else e.filename, total=total, done=done + max(size, resume_size), file_done=max(size, resume_size), file_total=e.file_size, speed=rate, speed_current=recent, eta=None if recovering or not recent else (total - done - size) / recent)
                        last_emit = now
            if size != e.file_size:
                raise IntegrityError(f"Incomplete file: {e.filename}; {size}/{e.file_size} bytes; read {getattr(response, 'pos', 0)}/{e.compress_size} compressed bytes")
            if crc & 4294967295 != e.CRC:
                raise IntegrityError(f'CRC mismatch: {e.filename}; got {crc & 4294967295:08x}, expected {e.CRC:08x}')
            if target.exists():
                raise RuntimeError('Another program created the destination file. It will not be overwritten.')
            partial.rename(target)
        except BaseException as exc:
            if partial.exists() and (isinstance(exc, IntegrityError) or partial.stat().st_size == 0):
                partial.unlink()
            raise
        finally:
            reader.close()
            response.close()
        done += size
        emit(state='downloading', message=e.filename, total=total, done=done, file_done=size, file_total=e.file_size)
    emit(state='complete', message=f"Downloaded and CRC-verified {len(entries)} entries. Folder: {root}", total=total, done=total)
