# Signed Recovery Passports (Ed25519)

Recovery Passports can be signed with an encrypted Ed25519 private key. A valid signature proves that the holder of the corresponding private key signed the exact passport bytes represented by the canonical JSON payload. It does not prove that the claims inside the passport are true.

## 1. Generate a key pair

Set a strong passphrase of at least 12 characters. It is read from the environment and is never accepted as a command-line argument.

    export DEVWORKFLOW_SIGNING_PASSPHRASE='use-a-long-unique-secret'
    devworkflow passport keygen \
      --private-key-path ~/.config/devworkflow/recovery-private.pem \
      --public-key-path ./recovery-public.pem

The private key is encrypted and written with restrictive file permissions where supported. The command refuses to overwrite existing key files. Back up the private key securely; losing it means you cannot produce new signatures with that key.

## 2. Sign a passport

    export DEVWORKFLOW_SIGNING_PASSPHRASE='use-a-long-unique-secret'
    devworkflow passport sign recovery-passport.json \
      --private-key-path ~/.config/devworkflow/recovery-private.pem \
      --key-id production-recovery-2026 \
      --output recovery-passport.signed.json

## 3. Verify integrity and signature

    devworkflow passport verify recovery-passport.signed.json \
      --public-key ./recovery-public.pem

The verifier checks the passport schema/checksum and the Ed25519 signature against the supplied public key. It reports the key ID and SHA-256 fingerprint of that public key.

## Trust model

- Keep private keys outside source repositories, CI logs, issue attachments, and shared artifacts. Never publish or commit a private key.
- Distribute trusted public keys through an authenticated channel and pin their SHA-256 fingerprints. A public key supplied alongside an untrusted passport is not sufficient to establish identity.
- Rotate keys deliberately and retain old trusted public keys for historical passport verification.
- A valid Ed25519 signature proves who signed the bundle only if the public key is already trusted. It does not authenticate GitHub/Vercel/Render API responses by itself and does not prove the validated patch is present in the recovery commit.
- Offline provider evidence remains an attested claim, not an independently re-fetched provider event.
- When working from a source checkout, install signing support from the repository root with `pip install -e '.[signing]'`. A published package install command will be documented after a PyPI release.