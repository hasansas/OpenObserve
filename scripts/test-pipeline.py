#!/usr/bin/env python3
"""Test pinned Vector with synthetic files and a loopback mock, never OpenObserve.

Uses the native Docker Engine's host network. All containers and checkpoints
belong to an isolated temporary directory; application files are never mounted.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import gzip
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import uuid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--docker-context', default='default')
    parser.add_argument('--image', default='timberio/vector:0.59.0-alpine')
    args = parser.parse_args()
    project = Path(__file__).resolve().parents[1]
    accepted = []
    rejected = []
    malformed = []
    accepting = threading.Event()
    accepting.set()
    lock = threading.Lock()

    class Receiver(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            self.send_response(200 if self.path == '/healthz' else 404)
            self.end_headers()

        do_HEAD = do_GET

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get('Content-Length', '0')))
            try:
                decoded = json.loads(body)
                if not isinstance(decoded, list):
                    raise ValueError('OpenObserve _json expects a JSON array batch')
                events = decoded
            except (json.JSONDecodeError, ValueError):
                with lock:
                    malformed.append(body.decode('utf-8', errors='replace'))
                self.send_response(400)
                self.end_headers()
                return
            with lock:
                (accepted if accepting.is_set() else rejected).extend(events)
            self.send_response(200 if accepting.is_set() else 503)
            self.end_headers()
            self.wfile.write(b'{}')

    server = ThreadingHTTPServer(('127.0.0.1', 0), Receiver)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    docker = ['docker', '--context', args.docker_context]
    container = 'openobserve-pipeline-test-' + uuid.uuid4().hex[:10]

    def command(*parts, check=True):
        result = subprocess.run(docker + list(parts), capture_output=True, text=True)
        if check and result.returncode:
            raise RuntimeError(result.stderr.strip() or result.stdout.strip())
        return result

    def wait_for(predicate, description, timeout=30):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            with lock:
                if predicate():
                    return
            time.sleep(0.2)
        diagnostic = command('logs', '--tail', '100', container, check=False)
        raise RuntimeError('Timed out: ' + description + '\nMalformed synthetic batches: '
                           + repr(malformed) + '\nAccepted fixture names: '
                           + repr([e.get('message') for e in accepted])
                           + '\n' + diagnostic.stdout + diagnostic.stderr)

    def fixture(message):
        return json.dumps({
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'level': 'error', 'message': message, 'statusCode': 500,
            'error': {'message': 'synthetic fixture; not an application error'},
        }) + '\n'

    try:
        with tempfile.TemporaryDirectory(prefix='openobserve-pipeline-') as temp:
            root = Path(temp)
            logs, state = root / 'logs', root / 'state'
            logs.mkdir()
            state.mkdir()
            active = logs / 'error-test.log'
            active.write_text(fixture('current-file') + 'synthetic-invalid-json\n')
            (logs / 'error-test.log.1').write_text(fixture('size-rotation'))
            with gzip.open(logs / 'error-test.log.2.gz', 'wt') as archive:
                archive.write(fixture('excluded-gzip'))

            def start():
                env = {
                    'VECTOR_DANGEROUSLY_ALLOW_ENV_VAR_INTERPOLATION': 'true',
                    'OPENOBSERVE_INGEST_URL': f'http://127.0.0.1:{server.server_port}/mock',
                    'OPENOBSERVE_HEALTHCHECK_URL': f'http://127.0.0.1:{server.server_port}/healthz',
                    'OPENOBSERVE_INGEST_USER': 'synthetic',
                    'OPENOBSERVE_INGEST_PASSWORD': 'synthetic-test-only',
                    'LOG_SERVICE': 'pipeline-test', 'LOG_ENVIRONMENT': 'test',
                    'LOG_TIMEZONE': 'Asia/Jakarta',
                    'VECTOR_LOG': 'debug',
                }
                options = ['run', '--detach', '--name', container, '--network', 'host',
                           '--user', f'{os.getuid()}:{os.getgid()}']
                for key, value in env.items():
                    options += ['--env', f'{key}={value}']
                for source, target, readonly in [
                    (project / 'vector.toml', '/etc/vector/vector.toml', True),
                    (logs, '/var/log/winston', True),
                    (state, '/var/lib/vector', False),
                ]:
                    mount = f'type=bind,src={source},dst={target}'
                    options += ['--mount', mount + (',readonly' if readonly else '')]
                command(*options, args.image, '--config', '/etc/vector/vector.toml',
                        '--internal-log-rate-limit', '0')

            try:
                start()
                expected = {'current-file', 'size-rotation', 'synthetic-invalid-json'}
                wait_for(lambda: expected.issubset({e.get('message') for e in accepted}),
                         'current file, size rotation, and parse-error delivery')
                with lock:
                    assert not any(e.get('message') == 'excluded-gzip' for e in accepted)
                    bad = next(e for e in accepted if e.get('message') == 'synthetic-invalid-json')
                    assert bad['parse_error'] is True and bad['raw_log'] == 'synthetic-invalid-json'
                print('PASS: current files, .log.1 rotations, gzip exclusion, parse-error preservation')

                # Rename an already watched file; the inode checkpoint should follow it.
                for rotation in range(3, 6):
                    active.rename(logs / f'error-test.log.{rotation}')
                    message = f'after-rotation-{rotation}'
                    active.write_text(fixture(message))
                    wait_for(lambda: any(e.get('message') == message for e in accepted),
                             'new file after live rotation ' + str(rotation))
                print('PASS: three successive live file rotations')

                accepting.clear()
                with active.open('a') as handle:
                    handle.write(fixture('buffered-during-outage'))
                wait_for(lambda: any(e.get('message') == 'buffered-during-outage' for e in rejected),
                         'simulated HTTP 503')
                # Allow the disk buffer sync before simulating an ungraceful crash.
                time.sleep(2)
                command('kill', container)
                command('rm', container)
                accepting.set()
                start()
                wait_for(lambda: any(e.get('message') == 'buffered-during-outage' for e in accepted),
                         'persistent buffered delivery after a crash/restart')
                with lock:
                    counts = Counter(e.get('message') for e in accepted)
                print('PASS: HTTP outage + forced Vector restart + disk-buffer recovery')
                print('Delivered fixture counts:', json.dumps(dict(counts), sort_keys=True))
                print('Delivery is at least once; consumers must allow retries/duplicates.')
            finally:
                command('rm', '--force', container, check=False)
    finally:
        server.shutdown()
        server.server_close()


if __name__ == '__main__':
    main()
