#!/usr/bin/env python3
"""Prepare a stable native release update using Tessl's signed checksums."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile
import urllib.request
import yaml

BASE = 'https://install.tessl.io'
ROOT = Path(__file__).resolve().parents[1]


def stable(value):
    if not re.fullmatch(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)', value):
        raise ValueError('Expected a stable numeric version')
    return tuple(map(int, value.split('.')))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError('Release endpoint redirected; review required')


def fetch(path, limit):
    request = urllib.request.Request(BASE + path, headers={'User-Agent': 'tessl-snap', 'Accept': 'text/plain'})
    with urllib.request.build_opener(NoRedirect).open(request, timeout=20) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError('Release response exceeds limit')
    return data


def verified_checksums(version, manifest, signature, key):
    stable(version)
    with tempfile.TemporaryDirectory(prefix='tessl-signature-') as tmp:
        checksum_file, signature_file = Path(tmp) / 'SHA256SUMS', Path(tmp) / 'SHA256SUMS.sig'
        checksum_file.write_bytes(manifest)
        signature_file.write_bytes(signature)
        subprocess.run(['openssl', 'dgst', '-sha256', '-verify', str(key), '-signature', str(signature_file), str(checksum_file)], check=True, capture_output=True)
    values = {}
    for line in manifest.decode('ascii').splitlines():
        match = re.fullmatch(r'([a-f0-9]{64})  (\S+)', line)
        if not match or match[2] in values:
            raise ValueError('Malformed or duplicate checksum')
        values[match[2]] = match[1]
    return {arch: values[f'tessl-{version}-linux-{platform}.tar.gz'] for arch, platform in [('amd64', 'x64'), ('arm64', 'arm64')]}


def update(recipe, version, checksums):
    doc = yaml.safe_load(recipe)
    old = str(doc['version'])
    if stable(version) < stable(old):
        raise ValueError('Refusing downgrade')
    part = doc['parts']['tessl']
    for arch, platform in [('amd64', 'x64'), ('arm64', 'arm64')]:
        expected = f'{BASE}/binaries/$CRAFT_PROJECT_VERSION/tessl-$CRAFT_PROJECT_VERSION-linux-{platform}.tar.gz'
        if [v[f'on {arch}'] for v in part['source'] if f'on {arch}' in v] != [expected]:
            raise ValueError('Unexpected source URL')
        old_hashes = [v[f'on {arch}'] for v in part['source-checksum'] if f'on {arch}' in v]
        if len(old_hashes) != 1 or not re.fullmatch(r'sha256/[a-f0-9]{64}', old_hashes[0]):
            raise ValueError('Expected one pinned checksum per architecture')
        if old == version and old_hashes[0] != 'sha256/' + checksums[arch]:
            raise ValueError('Checksum changed without a version change')
    result, n = re.subn(r"(?m)^version: '[0-9.]+'$", f"version: '{version}'", recipe)
    if n != 1:
        raise ValueError('Ambiguous version')
    for arch, digest in checksums.items():
        result, n = re.subn(rf'(?m)^      - on {arch}: sha256/[a-f0-9]{{64}}$', f'      - on {arch}: sha256/{digest}', result)
        if n != 1:
            raise ValueError('Ambiguous checksum layout')
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true', help='Validate and report without editing')
    args = parser.parse_args()
    version = fetch('/.well-known/tessl/latest.txt', 128).decode('ascii').strip()
    stable(version)
    manifest = fetch(f'/binaries/{version}/SHA256SUMS', 16384)
    signature = fetch(f'/binaries/{version}/SHA256SUMS.sig', 1024)
    checksums = verified_checksums(version, manifest, signature, ROOT / 'snap/local/release-key.pem')
    path = ROOT / 'snap/snapcraft.yaml'
    original = path.read_text()
    revised = update(original, version, checksums)
    if not args.check and revised != original:
        path.write_text(revised)
    if output := os.environ.get('GITHUB_OUTPUT'):
        with open(output, 'a') as stream:
            stream.write(f'version={version}\nneeds_update={str(revised != original).lower()}\n')
    print(f'Verified stable release {version}; update needed: {revised != original}')


if __name__ == '__main__':
    main()
