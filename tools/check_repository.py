#!/usr/bin/env python3
"""Check Git blobs, not just filenames visible in the working directory."""
# SPDX-License-Identifier: AGPL-3.0-or-later
import argparse
import posixpath
from pathlib import PurePosixPath
import re
import subprocess
import sys

SOURCE_SUFFIXES = {'.c', '.h', '.py', '.sh', '.md', '.rst', '.txt', '.toml',
                   '.yml', '.yaml', '.cmake', '.csv', '.defaults', '.4mb',
                   '.atoms3u', '.notused', '.patch', '.projbuild', '.ld'}
SPECIAL_NAMES = {'LICENSE', 'README', 'Dockerfile', 'Makefile', 'Kconfig',
                 '.gitignore', '.gitmodules', 'pre-commit', 'pre-push'}
JSON_SOURCES = {'pico-keys-sdk/config/rp2350/pt.json'}
FORBIDDEN_SUFFIXES = {'.pem', '.key', '.der', '.crt', '.cer', '.p12', '.pfx',
                      '.jks', '.keystore', '.enc', '.encrypted', '.gpg', '.pgp',
                      '.age', '.asc', '.bin', '.uf2', '.elf', '.img', '.dump',
                      '.dat', '.db', '.sqlite', '.pcap', '.pcapng', '.zip',
                      '.tar', '.gz', '.xz', '.7z', '.bak', '.log', '.ovpn',
                      '.lfk', '.lfb'}
FORBIDDEN_DIRS = {'build', 'dist', 'release', 'artifacts', 'reports', 'captures',
                  'private', 'local-data', 'secrets', 'backups', 'dumps',
                  '.venv', 'venv', '__pycache__', 'managed_components'}
DEPENDENCIES = {
    'pico-fido/pico-keys-sdk': 'fcb453f4596df0967574b203a0c7a3f703ec6051',
    'pico-keys-sdk/mbedtls': 'e185d7fd85499c8ce5ca2a54f5cf8fe7dbe3f8df',
    'pico-keys-sdk/mlkem': '1453da5cd11ea6be7ae83d619d1a72b21e48ec7d',
    'pico-keys-sdk/tinycbor': 'c0aad2fb2137a31b9845fbaae3653540c410f215',
    'pico-openpgp/pico-keys-sdk': 'fcb453f4596df0967574b203a0c7a3f703ec6051',
}
PRIVATE_KEY = re.compile(rb'-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED |PGP )?PRIVATE KEY(?: BLOCK)?-----')

def git(*args):
    return subprocess.check_output(['git', *args], stderr=subprocess.PIPE)

def entries(staged):
    if staged:
        for item in git('ls-files', '--stage', '-z').split(b'\0'):
            if not item:
                continue
            meta, name = item.split(b'\t', 1)
            mode, oid, stage = meta.decode().split()
            if stage != '0':
                raise ValueError('Unmerged index cannot be checked')
            yield mode, oid, name.decode()
    else:
        for commit in git('rev-list', '--all').decode().splitlines():
            for item in git('ls-tree', '-r', '-z', commit).split(b'\0'):
                if item:
                    meta, name = item.split(b'\t', 1)
                    mode, _, oid = meta.decode().split()
                    yield mode, oid, name.decode()

def check_path(name):
    path = PurePosixPath(name)
    parts = [p.lower() for p in path.parts]
    if path.is_absolute() or '..' in parts:
        return 'path outside source tree'
    if any(p in FORBIDDEN_DIRS or p.startswith(('build-', 'build_')) for p in parts[:-1]):
        return 'generated or private directory'
    if path.name.startswith('.env') or path.name in {'id_rsa', 'id_ed25519'}:
        return 'credential filename'
    if any(s.lower() in FORBIDDEN_SUFFIXES for s in path.suffixes):
        return 'binary, encrypted, credential or generated artifact'
    if name not in JSON_SOURCES and path.name not in SPECIAL_NAMES and path.suffix.lower() not in SOURCE_SUFFIXES:
        return 'file type is not an allowed source format'
    return None

def check_content(mode, name, data):
    if len(data) > 1024 * 1024:
        return 'oversize source blob'
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        return 'non-text blob'
    if '\0' in text:
        return 'binary blob'
    if PRIVATE_KEY.search(data):
        return 'private-key container'
    if mode == '120000':
        target = posixpath.normpath(posixpath.join(posixpath.dirname(name), text))
        if text.startswith('/') or target == '..' or target.startswith('../'):
            return 'symlink leaves source tree'
    elif mode not in {'100644', '100755'}:
        return 'unsupported Git file mode'
    return None

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--staged', action='store_true')
    mode.add_argument('--history', action='store_true')
    args = parser.parse_args()
    seen = set()
    failures = []
    batch = subprocess.Popen(['git', 'cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        for mode, oid, name in entries(args.staged):
            entry = (mode, oid, name)
            if entry in seen:
                continue
            seen.add(entry)
            if mode == '160000':
                if DEPENDENCIES.get(name) != oid:
                    failures.append((name, 'dependency is not the reviewed public commit'))
                continue
            reason = check_path(name)
            if not reason:
                batch.stdin.write(oid.encode() + b'\n'); batch.stdin.flush()
                header = batch.stdout.readline().split()
                if len(header) != 3 or header[1] != b'blob':
                    raise ValueError('Expected Git source blob')
                size = int(header[2])
                data = batch.stdout.read(size)
                assert batch.stdout.read(1) == b'\n' and len(data) == size
                reason = check_content(mode, name, data)
            if reason:
                failures.append((name, reason))
    finally:
        batch.stdin.close(); batch.stdout.close(); batch.wait()
    if failures:
        for name, reason in failures:
            print(f'REJECTED {name!r}: {reason}', file=sys.stderr)
        return 1
    print(f'Source policy passed: {len(seen)} Git entries checked ({"index" if args.staged else "all reachable history"}).')
    return 0

if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, subprocess.CalledProcessError) as error:
        print('Repository check failed: ' + type(error).__name__, file=sys.stderr)
        raise SystemExit(2)
