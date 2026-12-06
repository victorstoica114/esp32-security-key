# Already-provisioned 4 MiB ESP32-S3

This overlay reproduces the build configuration validated on an owner-managed
chip with Secure Boot V2 (RSA-3072), AES-XTS-256 flash encryption in Release
mode, restricted ROM download mode, disabled JTAG and an existing protected
HMAC_UP key. The tested board used HMAC key block 3. That selection must be
checked against the target chip; it is not a universal provisioning default.

The LibreFido build profile remains `standard`. The device uses a separately
created **secure profile**, which prohibits export/import and automatic user
presence. This differs from the upstream `hardened` build, which additionally
requires anti-rollback. The overlay does not enable anti-rollback or automatic
HMAC-key provisioning.

## Build and layout

```sh
./scripts/build-esp32s3.sh owner-secure-4mb
```

The partition table is at `0x10000`. Both application slots are `0xc0000`
bytes. Validate the final signed application against that limit; validate the
signed bootloader against the space before the partition table. The remaining
layout is in
[partitions_owner_secure_4mb.csv](../config/esp32/partitions_owner_secure_4mb.csv).

No signing key, encryption key, public-key fingerprint, device identifier,
credential or encrypted device image is included. Generated build files remain
under the ignored `build/` directory.

## Deployment boundary

The output is unsigned and must not be flashed directly to a protected chip.
Owner-authorized deployment requires the matching external signing and flash
encryption keys. Keep those keys and all intermediate images in private storage
outside this repository. Signed application and bootloader images must verify
against the enrolled public-key digest. Encryption must use each region's exact
flash address; application/OTA data and explicitly encrypted partitions have
different handling from plain NVS. A raw dump is not a deployable source file.

When using the Secure Download ROM API, set the known physical capacity
explicitly to 4 MiB before a full-device write. The ROM cannot detect capacity
and defaults to 2 MiB. Readback is restricted, so offline checks and verified
boot are required. No deployment script in this repository overrides a chip's
security settings.

Changing a partition layout reinitializes device storage unless a separately
validated migration is implemented. The hardware validation for this layout
explicitly allowed replacing the old credentials. Ordinary firmware updates
should use LibreFido's supported A/B update path instead.

For the upstream provisioning model, read
[PROVISIONING.md](PROVISIONING.md) and
[ESP32S3_HARDENING.md](ESP32S3_HARDENING.md). Espressif documents
[Secure Boot V2](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32s3/security/secure-boot-v2.html),
[flash encryption](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32s3/security/flash-encryption.html)
and [Secure Download limitations](https://docs.espressif.com/projects/esptool/en/latest/esp32s3/troubleshooting.html#secure-download-mode-limitations).
