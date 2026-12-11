"""Offline, local HTTP integration checks shipped for reproducible verification."""
import http.server
import io
import json
import os
from pathlib import Path
import struct
import tempfile
import threading
import zlib
import zstandard
import remotezip_core as core


def run(parent=None):
    checks = []
    scratch = Path(tempfile.mkdtemp(prefix='zipstream-test-', dir=parent)).resolve()
    payload = os.urandom(240000)
    records = [('SampleGame/', b'', 0), ('SampleGame/plain.bin', os.urandom(80000), 0), ('SampleGame/deflate.bin', payload, 8), ('SampleGame/zstd.bin', payload, 93), ('SampleGame/empty.txt', b'', 0)]
    local, central = bytearray(), bytearray()
    for name, data, method in records:
        encoded = name.encode('utf-8')
        if method == 93:
            c = zstandard.ZstdCompressor()
            packed = c.compress(data[:100000]) + struct.pack('<II', 0x184D2A50, 4) + b'test' + c.compress(data[100000:])
        elif method == 8:
            c = zlib.compressobj(wbits=-15)
            packed = c.compress(data) + c.flush()
        else:
            packed = data
        crc, offset = zlib.crc32(data), len(local)
        local.extend(struct.pack('<IHHHHHIIIHH', 0x04034b50, 63, 0, method, 0, 0, crc, len(packed), len(data), len(encoded), 0) + encoded + packed)
        central.extend(struct.pack('<IHHHHHHIIIHHHHHII', 0x02014b50, 63, 63, 0, method, 0, 0, crc, len(packed), len(data), len(encoded), 0, 0, 0, 0, 0, offset) + encoded)
    archive = bytes(local + central + struct.pack('<IHHHHIIH', 0x06054b50, 0, 0, len(records), len(records), len(central), len(local), 0))
    state = {'dropped': False, 'requests': []}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == '/expired':
                self.send_response(403)
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            if self.path == '/no-range':
                self.send_response(200)
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            start, end = map(int, self.headers['Range'][6:].split('-'))
            state['requests'].append((start, end))
            self.send_response(206)
            self.send_header('Content-Range', f'bytes {start}-{end}/{len(archive)}')
            self.send_header('Content-Length', str(end - start + 1))
            self.end_headers()
            if end - start + 1 > 32000 and not state['dropped']:
                state['dropped'] = True
                self.wfile.write(archive[start:start + 997])
                self.wfile.flush()
                self.close_connection = True
            else:
                self.wfile.write(archive[start:end + 1])
        def log_message(self, *args): pass

    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f'http://127.0.0.1:{server.server_port}/sample.zip'
    original_chunk, original_window, original_reserve = core.CHUNK, core.RANGE_WINDOW, core.RESERVE
    core.CHUNK, core.RANGE_WINDOW = 65536, 65536
    core.RESERVE = 1024**2  # Tiny fixtures only; production retains its 5 GiB reserve.
    stop = threading.Event()
    events = []
    try:
        root = scratch / 'fresh'
        core.extract(url, root, lambda **event: events.append(event), stop)
        for name, data, _ in records:
            if not name.endswith('/'): assert (root / name).read_bytes() == data
        assert events[-1]['state'] == 'complete'
        assert state['dropped'] and any(e['state'] == 'retrying' for e in events)
        checks += ['ZIP Store/Deflate/Zstandard + CRC', 'Zstandard multiple/skippable frames', 'reconnect after premature HTTP EOF']
        core.extract(url, root, lambda **event: None, stop)
        checks.append('completed-file resume with CRC validation')
        (root / 'SampleGame/plain.bin').write_bytes(b'existing-user-file')
        try: core.extract(url, root, lambda **event: None, stop)
        except RuntimeError: pass
        else: raise AssertionError('existing file overwritten')
        assert (root / 'SampleGame/plain.bin').read_bytes() == b'existing-user-file'
        checks.append('preserve differing existing files')

        resumed = scratch / 'resumed'
        (resumed / 'SampleGame').mkdir(parents=True)
        partial = resumed / 'SampleGame/zstd.bin.remotezip-part'
        partial.write_bytes(payload[:137123])
        core.extract(url, resumed, lambda **event: None, stop)
        assert (resumed / 'SampleGame/zstd.bin').read_bytes() == payload and not partial.exists()
        checks.append('partial prefix validation and full-file CRC after resume')

        cancelled = scratch / 'cancelled'
        def cancel_after_data(**event):
            if event.get('state') == 'downloading' and event.get('file_done', 0) > 0: stop.set()
        try: core.extract(url, cancelled, cancel_after_data, stop)
        except core.Cancelled: pass
        else: raise AssertionError('cancel ignored')
        assert any(x.stat().st_size > 0 for x in cancelled.rglob('*.remotezip-part'))
        stop.clear()
        core.extract(url, cancelled, lambda **event: None, stop)
        checks.append('stop keeps partial; subsequent restart completes')

        for unsafe in ('../escape', '/outside', 'C:/outside', 'a:stream', 'CON', 'dir/LPT1.txt', 'dir/bad?.txt', 'dir/name.', 'dir/name '):
            try: core.safe_target(root, unsafe)
            except RuntimeError: pass
            else: raise AssertionError(f'unsafe path accepted: {unsafe}')
        checks.append('path traversal, Windows reserved names, ADS and invalid names rejected')
        for unsafe in ('file:///C:/secret', 'ftp://example.org/test.zip', 'https://user:password@example.org/test.zip'):
            try: core.validate_url(unsafe)
            except ValueError: pass
            else: raise AssertionError('invalid URL accepted')
        checks.append('HTTP/HTTPS URL validation')
        try: core.inspect_zip(url.replace('/sample.zip', '/no-range'))
        except RuntimeError: pass
        else: raise AssertionError('server ignoring range accepted')
        checks.append('server without range support rejected before bulk download')
        try: core.inspect_zip(url.replace('/sample.zip', '/expired'))
        except core.urllib.error.HTTPError as exc: assert exc.code == 403
        else: raise AssertionError('expired-link rejection ignored')
        checks.append('expired/denied download URL handled')
        original_usage = core.shutil.disk_usage
        usage = original_usage(scratch)
        core.shutil.disk_usage = lambda path: type(usage)(usage.total, usage.total, 0)
        try:
            try: core.extract(url, scratch / 'no-space', lambda **event: None, stop)
            except RuntimeError as exc: assert 'Not enough free space' in str(exc)
            else: raise AssertionError('insufficient-space check skipped')
        finally:
            core.shutil.disk_usage = original_usage
        checks.append('insufficient destination space rejected')

        import msvcrt
        locked = scratch / 'locked'
        locked.mkdir()
        with (locked / '.zipstream.lock').open('w+b') as handle:
            handle.write(b'0'); handle.flush(); handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            try:
                try: core.extract(url, locked, lambda **event: None, stop)
                except RuntimeError: pass
                else: raise AssertionError('simultaneous destination writer accepted')
            finally:
                handle.seek(0); msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        checks.append('exclusive destination lock')
        return {'ok': True, 'checks': checks, 'count': len(checks)}
    finally:
        server.shutdown()
        server.server_close()
        core.CHUNK, core.RANGE_WINDOW, core.RESERVE = original_chunk, original_window, original_reserve
