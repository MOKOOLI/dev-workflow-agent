"""Ed25519 signing for portable Recovery Passports.

A valid signature authenticates possession of a trusted private key and protects
the signed bundle from modification. It does not independently prove provider
claims; trust in the public key must be established out of band.
"""
from __future__ import annotations

import base64
import hashlib
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from dev_workflow_agent.recovery_passport import PassportError, _canonical_json, verify_passport


def _crypto():
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PrivateKey,
            Ed25519PublicKey,
        )
    except ImportError as exc:
        raise RuntimeError(
            "Ed25519 support requires the signing extra: pip install -e '.[signing]' from the repository root"
        ) from exc
    return serialization, Ed25519PrivateKey, Ed25519PublicKey


def _public_key_fingerprint(public_key: Any) -> str:
    serialization, _, _ = _crypto()
    raw = public_key.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return hashlib.sha256(raw).hexdigest()


def generate_keypair(
    private_key_path: str | Path,
    public_key_path: str | Path,
    passphrase: str,
) -> dict[str, str]:
    """Create a new encrypted Ed25519 private key and a public key file."""
    serialization, Ed25519PrivateKey, _ = _crypto()
    private_path = Path(private_key_path)
    public_path = Path(public_key_path)
    if private_path.resolve() == public_path.resolve():
        raise ValueError("Private and public key paths must be different.")
    if not isinstance(passphrase, str) or len(passphrase) < 12:
        raise ValueError("Signing passphrase must contain at least 12 characters.")
    if private_path.exists() or public_path.exists():
        raise FileExistsError("Refusing to overwrite an existing signing key file.")

    private_path.parent.mkdir(parents=True, exist_ok=True)
    public_path.parent.mkdir(parents=True, exist_ok=True)
    private_key = Ed25519PrivateKey.generate()
    private_bytes = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.BestAvailableEncryption(passphrase.encode("utf-8")),
    )
    public_bytes = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )

    private_fd = os.open(private_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(private_fd, "wb") as stream:
            stream.write(private_bytes)
    except Exception:
        private_path.unlink(missing_ok=True)
        raise
    public_created = False
    try:
        public_fd = os.open(public_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        public_created = True
        with os.fdopen(public_fd, "wb") as stream:
            stream.write(public_bytes)
    except Exception:
        private_path.unlink(missing_ok=True)
        if public_created:
            public_path.unlink(missing_ok=True)
        raise
    try:
        private_path.chmod(0o600)
        public_path.chmod(0o644)
    except OSError:
        pass

    return {
        "algorithm": "Ed25519",
        "public_key_sha256": _public_key_fingerprint(private_key.public_key()),
        "private_key_path": str(private_path),
        "public_key_path": str(public_path),
        "private_key_encrypted": "true",
    }


def sign_passport(
    passport: dict[str, Any],
    private_key_path: str | Path,
    passphrase: str,
    key_id: str,
) -> dict[str, Any]:
    """Sign the complete passport payload with an encrypted Ed25519 private key."""
    serialization, _, _ = _crypto()
    validation = verify_passport(passport)
    if not validation.get("valid"):
        raise PassportError("Refusing to sign an invalid Recovery Passport.")
    if not isinstance(key_id, str) or not key_id.strip() or len(key_id) > 128:
        raise ValueError("key_id must be a non-empty string of at most 128 characters.")
    try:
        private_key = serialization.load_pem_private_key(
            Path(private_key_path).read_bytes(),
            password=passphrase.encode("utf-8"),
        )
    except (ValueError, TypeError):
        raise ValueError("Could not unlock the private key; check the passphrase and key file.") from None
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    if not isinstance(private_key, Ed25519PrivateKey):
        raise ValueError("The supplied private key is not an Ed25519 key.")

    public_key = private_key.public_key()
    metadata = {
        "algorithm": "Ed25519",
        "key_id": key_id.strip(),
        "public_key_sha256": _public_key_fingerprint(public_key),
        "signed_at": datetime.now(UTC).isoformat(),
    }
    signing_payload = {key: value for key, value in passport.items() if key != "signature"}
    signing_payload["signature"] = metadata
    signature = private_key.sign(_canonical_json(signing_payload))
    return {
        **signing_payload,
        "signature": {**metadata, "value": base64.b64encode(signature).decode("ascii")},
    }


def verify_passport_signature(
    passport: dict[str, Any],
    public_key_path: str | Path,
) -> dict[str, Any]:
    """Verify Ed25519 signature using an explicitly trusted public key file."""
    serialization, _, _ = _crypto()
    signature_record = passport.get("signature") if isinstance(passport, dict) else None
    if not isinstance(signature_record, dict):
        return {"signature_present": False, "signature_valid": False, "errors": ["Passport has no signature."]}
    if signature_record.get("algorithm") != "Ed25519":
        return {"signature_present": True, "signature_valid": False, "errors": ["Unsupported signature algorithm."]}
    try:
        public_key = serialization.load_pem_public_key(Path(public_key_path).read_bytes())
    except (OSError, ValueError):
        return {"signature_present": True, "signature_valid": False, "errors": ["Could not load trusted public key."]}
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    if not isinstance(public_key, Ed25519PublicKey):
        return {"signature_present": True, "signature_valid": False, "errors": ["Trusted key is not Ed25519."]}
    fingerprint = _public_key_fingerprint(public_key)
    if fingerprint != signature_record.get("public_key_sha256"):
        return {"signature_present": True, "signature_valid": False, "errors": ["Public key fingerprint does not match the signer record."]}

    value = signature_record.get("value")
    if not isinstance(value, str) or len(value) > 256:
        return {"signature_present": True, "signature_valid": False, "errors": ["Signature value is malformed."]}
    try:
        signature = base64.b64decode(value, validate=True)
        metadata = {
            "algorithm": signature_record.get("algorithm"),
            "key_id": signature_record.get("key_id"),
            "public_key_sha256": signature_record.get("public_key_sha256"),
            "signed_at": signature_record.get("signed_at"),
        }
        signing_payload = {key: item for key, item in passport.items() if key != "signature"}
        signing_payload["signature"] = metadata
        public_key.verify(signature, _canonical_json(signing_payload))
    except (ValueError, TypeError):
        return {"signature_present": True, "signature_valid": False, "errors": ["Signature encoding or signed content is invalid."]}
    except Exception:
        return {"signature_present": True, "signature_valid": False, "errors": ["Ed25519 signature verification failed."]}
    return {
        "signature_present": True,
        "signature_valid": True,
        "key_id": signature_record.get("key_id"),
        "public_key_sha256": fingerprint,
        "algorithm": "Ed25519",
        "errors": [],
    }
