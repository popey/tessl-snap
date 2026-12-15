# Tessl Snap

Packages the native [Tessl CLI](https://tessl.io) with classic confinement on core24.
The recipe declares amd64 and arm64; current runtime validation covers amd64 only.

## Verified releases

The daily update workflow reads the stable channel at
https://install.tessl.io/.well-known/tessl/latest.txt, also used by Tessl's own
installer. Beta, nightly and head versions are rejected. It verifies each release's
`SHA256SUMS.sig` with `snap/local/release-key.pem`, then updates the version and both
architecture-specific SHA-256 checksums in one pull request. Downgrades and checksum
changes for an unchanged version are rejected. Signing-key rotation needs review.

The key was obtained from the official https://get.tessl.io installer and confirmed
against the integrity-verified `@tessl/cli` 0.129.0 npm installer. Its signature verifies
the 0.129.0 manifest. The feed is a discovery source; the signed manifest supplies
asset integrity. Snapcraft checks the pinned archive checksum before extraction.

Rehearse release discovery without changing the recipe:

```sh
python3 scripts/update-release.py --check
```

## Build and validation

```sh
snapcraft --use-lxd
```

Pull requests run an LXD build, official Store review, classic installation and
version/help checks in a disposable account with networking disabled. Evidence
includes installed metadata, original and packaged binary SHA-256 receipts, ELF
loader/library paths and captured command output. The native executable is patched
to use the core24 loader and libraries.
The build pins patchelf 0.19.3 because core24's 0.18.0 corrupts this executable's
program-header coverage when growing the interpreter and RPATH. The tool is built
from its checksum-pinned release archive and excluded from the final snap.
These tests do not log in or exercise account-backed operations. Runtime checks
require `TESSL_DISPOSABLE_TEST=1` and refuse an existing `~/.tessl` profile.

The snap disables Tessl self-updates so the installed executable remains managed
by snapd. Main-branch publication builds and validates its own exact artifact through
the same checks before publishing only to edge using the existing scoped repository
credential. Stable promotion remains manual.

ARM runtime validation is deferred until suitable hardware is available; an
architecture declaration or checksum alone is not runtime evidence.
