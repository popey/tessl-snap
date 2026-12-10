import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('update_release', Path(__file__).with_name('update-release.py'))
updater = importlib.util.module_from_spec(spec)
spec.loader.exec_module(updater)


class ReleaseGuards(unittest.TestCase):
    def test_signed_manifest_rejects_tampering_missing_arch_and_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            private, public = tmp / 'private.pem', tmp / 'public.pem'
            subprocess.run(['openssl', 'ecparam', '-name', 'prime256v1', '-genkey', '-noout', '-out', str(private)], check=True, capture_output=True)
            subprocess.run(['openssl', 'pkey', '-in', str(private), '-pubout', '-out', str(public)], check=True, capture_output=True)
            manifest = (f'{"a" * 64}  tessl-1.2.3-linux-x64.tar.gz\n{ "b" * 64}  tessl-1.2.3-linux-arm64.tar.gz\n').encode()
            def sign(data):
                path, sig = tmp / 'manifest', tmp / 'sig'
                path.write_bytes(data)
                subprocess.run(['openssl', 'dgst', '-sha256', '-sign', str(private), '-out', str(sig), str(path)], check=True, capture_output=True)
                return sig.read_bytes()
            signature = sign(manifest)
            self.assertEqual(updater.verified_checksums('1.2.3', manifest, signature, public), {'amd64': 'a' * 64, 'arm64': 'b' * 64})
            with self.assertRaises(subprocess.CalledProcessError):
                updater.verified_checksums('1.2.3', manifest.replace(b'a', b'c', 1), signature, public)
            with self.assertRaises(subprocess.CalledProcessError):
                updater.verified_checksums('1.2.3', manifest, b'invalid', public)
            for invalid in (manifest.splitlines(keepends=True)[0], manifest + manifest):
                with self.assertRaises((ValueError, KeyError)):
                    updater.verified_checksums('1.2.3', invalid, sign(invalid), public)

    def test_version_and_architecture_guards(self):
        recipe = (updater.ROOT / 'snap/snapcraft.yaml').read_text()
        hashes = {'amd64': 'a' * 64, 'arm64': 'b' * 64}
        updated = updater.update(recipe, '1.0.0', hashes)
        self.assertIn("version: '1.0.0'", updated)
        self.assertIn('on arm64: sha256/' + 'b' * 64, updated)
        for bad in ('0.1.0', '1.0.0-beta', '../bad', '01.2.3'):
            with self.assertRaises(ValueError):
                updater.update(recipe, bad, hashes)
        with self.assertRaises(ValueError):
            updater.update(recipe, '0.129.0', hashes)
        with self.assertRaises(ValueError):
            updater.update(recipe.replace('linux-arm64.tar.gz', 'linux-arm64-musl.tar.gz'), '1.0.0', hashes)


if __name__ == '__main__':
    unittest.main()
