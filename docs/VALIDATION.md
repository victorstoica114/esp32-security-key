# Hardware validation

Validated on two ESP32-S3 boards using LibreFido 2.2.5 standard sources. One
board was already protected by Secure Boot V2, Release-mode AES-XTS-256 flash
encryption and an HMAC eFuse key; its replacement profile was verified as
non-exportable. These are recorded observations, not a certification.

The local tests checked PIN verification, physical BOOT presence, WebAuthn
registration, packed self-attestation signatures over authenticator data,
ES256 signatures, rejection of a changed challenge,
normal software restart and credential persistence. Temporary local credentials
were removed. Hardware protections and profile policy remained active after
restart.

## OpenAI compatibility observation

On 2026-12-06, both tested boards registered and authenticated with OpenAI.
The service's display classification varied with profile AAGUID metadata at
enrollment. Both boards authenticated after restoring LibreFido's default
AAGUID. The protected board's authentication was tested with the other security
keys physically disconnected. This is a compatibility observation for those
tests, not a guarantee of how any service will classify or accept another key.

The public AAGUID is metadata, not a secret or a manufacturer signing key.
Changing it does not produce a Yubico certificate or clone a YubiKey's
cryptographic identity. The local attestation remained `packed` self
attestation, without a manufacturer certificate chain. A service's display name
or classification is not proof of secure-element protection or certification.
Future service policies may differ.

No account data, credential IDs,
authenticator serials, PINs, certificates from enrolled devices or authenticated
browser captures are included in this repository.

## LED output

For the GPIO48 WS2812 LED, `--led-brightness 58` produced visible, subdued blue
light. The firmware squares the control ratio before converting it to an
8-bit output. At full status brightness, `58` gives channel value `13/255`
(approximately 5% of the digital output range). This is a calculation of the
output value, not a photometric measurement.
