#!/usr/bin/env python3
"""Check installed identity and offline CLI help without account login."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import yaml

if os.environ.get('TESSL_DISPOSABLE_TEST') != '1':
    raise SystemExit('Run only in a disposable test account with TESSL_DISPOSABLE_TEST=1')
if (Path.home() / '.tessl').exists():
    raise SystemExit('Refusing an existing Tessl profile')
results = Path('test-results')
results.mkdir(exist_ok=True)
recipe = yaml.safe_load(Path('snap/snapcraft.yaml').read_text())
version = str(recipe['version'])
root = Path('/snap/tessl/current')
report = {'passed': False, 'scope': 'classic installed snap; version and CLI help only; no login or account operations', 'checks': []}
env = {k: v for k, v in os.environ.items() if not k.startswith('TESSL_')}
env.update(TESSL_DISABLE_UPDATE='true', TESSL_AUTO_UPDATE_INTERVAL_MINUTES='0', DO_NOT_TRACK='1', NO_COLOR='1')


def run(name, flags):
    p = subprocess.run(['snap', 'run', 'tessl', *flags], text=True, capture_output=True, env=env, timeout=30)
    (results / f'{name}.stdout').write_text(p.stdout)
    (results / f'{name}.stderr').write_text(p.stderr)
    assert p.returncode == 0, (name, p.returncode, p.stderr)
    report['checks'].append({'name': name, 'exit': p.returncode})
    return p.stdout


try:
    meta = yaml.safe_load((root / 'meta/snap.yaml').read_text())
    assert str(meta['version']) == version and meta['confinement'] == 'classic'
    assert meta['apps']['tessl']['environment']['TESSL_DISABLE_UPDATE'] == 'true'
    digest = hashlib.sha256((root / 'bin/tessl').read_bytes()).hexdigest()
    assert digest == (root / 'usr/share/tessl/binary.sha256').read_text().strip()
    report.update(version=version, binary_sha256=digest, architectures=meta['architectures'])
    report['upstream_binary_sha256'] = (root / 'usr/share/tessl/upstream-binary.sha256').read_text().strip()
    architecture = meta['architectures'][0]
    interpreter, triplet = {
        'amd64': ('/snap/core24/current/lib64/ld-linux-x86-64.so.2', 'x86_64-linux-gnu'),
        'arm64': ('/snap/core24/current/lib/ld-linux-aarch64.so.1', 'aarch64-linux-gnu'),
    }[architecture]
    elf = subprocess.check_output(['readelf', '-l', '-d', str(root / 'bin/tessl')], text=True)
    (results / 'elf.txt').write_text(elf)
    assert f'Requesting program interpreter: {interpreter}' in elf
    assert re.search(r'\(RPATH\).*\[/snap/core24/current/lib/' + triplet + r'\]', elf), elf
    libraries = subprocess.check_output([interpreter, '--list', str(root / 'bin/tessl')], text=True)
    (results / 'libraries.txt').write_text(libraries)
    assert 'not found' not in libraries
    targets = [line.split('=>', 1)[1].strip().split()[0] for line in libraries.splitlines() if '=>' in line]
    assert targets and all(path.startswith('/snap/core24/current/') for path in targets), targets
    report['library_paths'] = targets
    actual = run('version', ['--version']).strip()
    assert re.fullmatch(r'(?:tessl\s+)?' + re.escape(version), actual, re.IGNORECASE), actual
    help_text = run('help', ['--help'])
    assert all(word in help_text.lower() for word in ('usage', 'login', 'install', 'cli')), help_text
    cli_help = run('cli-help', ['cli', '--help'])
    assert all(text in cli_help for text in ('tessl cli update', '--target', '--channel', '--dry-run', 'CLI self-management commands')), cli_help
    assert run('version-again', ['--version']).strip() == actual
    assert hashlib.sha256((root / 'bin/tessl').read_bytes()).hexdigest() == digest
    report['passed'] = True
finally:
    (results / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
print('Tessl installed identity and CLI help passed')
