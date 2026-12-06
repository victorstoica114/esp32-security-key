# Source publication policy

Keep device-specific material outside this repository, including:

- Secure Boot signing keys, flash encryption keys and HMAC/root key material;
- enrolled device certificates, PIN files, authenticator exports and backups;
- flash dumps, credential stores, signed/pre-encrypted images and archives;
- private deployment reports, browser captures, tokens and machine configuration.

Encryption does not make a credential backup suitable for Git. Binary and
encrypted artifacts are rejected even when force-added, and removed files are
still checked in commit history. The guard accepts text source/documentation,
known build settings and pinned public dependency references. It rejects private
key containers and generated data; Gitleaks adds secret-pattern checks.

Upstream cryptography tests retain their already-public synthetic test vectors.
The scanner exceptions list exact public enums, model AAGUIDs, dependency
commits and test-vector values, scoped to their source files. They do not exempt
entire test directories or disable a secret-detection rule.

```sh
./scripts/install-hooks.sh
python3 tools/check_repository.py --staged
python3 tools/check_repository.py --history
gitleaks git --log-opts="--all --full-history" --redact=100 --ignore-gitleaks-allow .
```

Set `GITLEAKS_BIN` when the scanner is installed outside `PATH`. Scanner reports
must be written outside the repository. Hooks are local and must be installed
after cloning; CI checks each push and pull request. Checks reduce accidental
publication risk and do not replace reviewing the staged diff.

The source import uses a fresh Git history and the public upstream commit listed
in [source-provenance.toml](source-provenance.toml). The old experiment folders,
device storage, keys and local Git history were not imported. Upstream automatic
release workflows and an unused RP2350 boot-key preset were omitted.

For firmware vulnerabilities and the upstream security model, also read
[docs/SECURITY_MODES.md](docs/SECURITY_MODES.md) and
[docs/SECURITY_ARCHITECTURE.md](docs/SECURITY_ARCHITECTURE.md).
