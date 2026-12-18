#!/usr/bin/env python3
"""Snapshot the configured bind storage and secrets with brief service downtime."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess


def main():
    root = Path(__file__).resolve().parents[1]
    # Use standard Docker CLI context/environment, as with `docker compose`.
    docker = ['docker']
    compose = docker + ['compose', '--project-directory', str(root)]
    # Capture rendered credentials in memory, never print the rendered config.
    config = json.loads(subprocess.check_output(compose + ['config', '--format', 'json'], text=True))
    services = config['services']
    sources = {}
    for service, destination in [('openobserve', '/data'), ('vector', '/var/lib/vector')]:
        volume = next(v for v in services[service]['volumes'] if v['target'] == destination)
        if volume['type'] != 'bind':
            raise RuntimeError('This snapshot helper expects the configured bind storage.')
        source = Path(volume['source'])
        if not source.is_dir():
            raise RuntimeError(f'Missing storage directory: {source}')
        sources[service] = source

    backups = root / 'state-backups'
    backups.mkdir(exist_ok=True, mode=0o700)
    backups.chmod(0o700)
    target = backups / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    target.mkdir(mode=0o700)
    running = []
    for service in ['vector', 'openobserve']:
        name = services[service]['container_name']
        check = subprocess.run(docker + ['inspect', name, '--format', '{{.State.Running}}'],
                               capture_output=True, text=True)
        if check.returncode == 0 and check.stdout.strip() == 'true':
            running.append(name)

    try:
        # Remember a container before stopping so cleanup also covers partial failures.
        for name in running:
            subprocess.run(docker + ['stop', '--time', '60', name], check=True, stdout=subprocess.DEVNULL)
        mounts = [
            (sources['openobserve'], '/source/oo-data', True),
            (sources['vector'], '/source/vector-data', True),
            (root, '/config', True),
            (target, '/backup', False),
        ]
        command = docker + ['run', '--rm', '--network', 'none', '--entrypoint', '/bin/sh',
                            '--env', f'BACKUP_UID={os.getuid()}', '--env', f'BACKUP_GID={os.getgid()}']
        for source, destination, readonly in mounts:
            mount = f'type=bind,src={source},dst={destination}'
            command += ['--mount', mount + (',readonly' if readonly else '')]
        command += [services['vector']['image'], '-ec',
                    'umask 077; tar -czf /backup/state.tar.gz -C /source oo-data vector-data '
                    '-C /config docker-compose.yml vector.toml vector-tests.toml .env .env.example; '
                    'chown "$BACKUP_UID:$BACKUP_GID" /backup/state.tar.gz']
        subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
        print('Snapshot created:', target / 'state.tar.gz')
        print('Includes active storage, checkpoints/buffer, configuration, and secrets. Keep private.')
    finally:
        failures = []
        for name in reversed(running):
            result = subprocess.run(docker + ['start', name], capture_output=True, text=True)
            if result.returncode:
                failures.append(name)
        if failures:
            raise RuntimeError('Could not restart previously running containers: ' + ', '.join(failures))


if __name__ == '__main__':
    main()
