# ESP32 Security Key

ESP32-S3 USB security-key firmware based on **LibreFido 2.2.5**, with
reproducible 4 MiB build configurations and notes from hardware testing.

The firmware sources come from
[Felix3322/LibreFidoGUI](https://github.com/Felix3322/LibreFidoGUI) at
`e07ba1b4591b233446dd4146531318bef7979ce5`. Original copyright notices,
licenses and dependency commits are preserved. See [UPSTREAM.md](UPSTREAM.md)
and [VENDORED.md](VENDORED.md).

## Build

Install and activate **ESP-IDF 5.5.x**, then:

```sh
git clone --recurse-submodules https://github.com/victorstoica114/esp32-security-key.git
cd esp32-security-key
./scripts/build-esp32s3.sh standard-4mb
```

For a chip that **already has** the matching owner-managed Secure Boot V2,
AES-XTS-256 release-mode flash encryption and HMAC eFuse protection:

```sh
./scripts/build-esp32s3.sh owner-secure-4mb
```

Both commands only compile. They do not access a board, flash firmware or
program eFuses. The secure build produces **unsigned local build outputs**;
it is not a ready-to-flash image. Its prerequisites and partition layout are
described in [docs/OWNER_SECURE_4MB.md](docs/OWNER_SECURE_4MB.md).

## Board and profile settings

The tested boards use BOOT on GPIO0 and a WS2812 RGB LED on GPIO48.
Install the management tools into a virtual environment:

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install ./tools/librefido
librefido list
librefido info
```

With only the intended board connected, set a blue profile and approximately
5% peak LED output:

```sh
librefido profile set 1 --name "Security Key" --color 0000ff
librefido board --led-brightness 58
```

LibreFido applies a squared brightness curve. A control value of 58 produces
a peak channel value of 13/255; a control value of 13 rounds down to zero.
Read [docs/VALIDATION.md](docs/VALIDATION.md) for the tested behavior and
the distinction between service classification and manufacturer attestation.

## Experimental capacitive touch

Native ESP32-S3 touch on GPIO12, with BOOT as a physical fallback, is available
as a separate build configuration:

```sh
./scripts/build-esp32s3.sh standard-touch-4mb
# For an already-provisioned owner-secure board:
./scripts/build-esp32s3.sh owner-secure-touch-4mb
```

See [docs/CAPACITIVE_TOUCH.md](docs/CAPACITIVE_TOUCH.md) for wiring,
calibration, read-only diagnostics and validation status.

## Source-only publication

This repository contains source code, build settings and documentation.
Device dumps, keys, credential stores, encrypted backups, signed images,
build outputs and personal deployment reports must stay outside Git.

Install the local commit/push checks after cloning:

```sh
./scripts/install-hooks.sh
```

The checks require Python 3 and [Gitleaks](https://github.com/gitleaks/gitleaks).
They inspect the staged Git blobs and the complete reachable commit history,
including files added with `git add -f`. CI performs the same source checks
without publishing firmware artifacts. See [SECURITY.md](SECURITY.md).

## License and scope

The upstream licenses continue to apply; see [LICENSE](LICENSE), component
licenses and file headers. This project is independent of Yubico and is not
FIDO certified. It uses self attestation, not a Yubico manufacturer certificate.
