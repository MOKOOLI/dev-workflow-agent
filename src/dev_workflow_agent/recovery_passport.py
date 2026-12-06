"""Portable recovery evidence bundles with an offline integrity verifier.

The checksum detects accidental modification when compared with a trusted copy.
It is not a digital signature and does not authenticate provider claims.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit, urlunsplit

_SCHEMA_VERSION = "1.0"
_SHA_PATTERN = re.compile(r"^[0-9a-fA-F]{40,64}$")
_FINGERPRINT_PATTERN = re.compile(r"^[0-9a-fA-F]{64}$")
_MAX_PATHS = 5
_MAX_URL = 2048
_SUCCESS_DEPLOYMENT_STATES = {"READY", "LIVE", "SUCCESS", "SUCCEEDED", "DEPLOYED"}


class PassportError(ValueError):
    """A recovery passport input is malformed or internally inconsistent."""


def _required_text(value: Any, field: str, limit: int = 500) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise PassportError(f"{field} must be a non-empty string of at most {limit} characters.")
    return value.strip()


def _commit(value: Any, field: str) -> str:
    result = _required_text(value, field, 64).lower()
    if not _SHA_PATTERN.fullmatch(result):
        raise PassportError(f"{field} must be a full 40- to 64-character Git commit SHA.")
    return result


def _https_url(value: Any, field: str) -> str:
    raw = _required_text(value, field, _MAX_URL)
    try:
        parts = urlsplit(raw)
        if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
            raise ValueError
        if parts.port is not None and not 1 <= parts.port <= 65535:
            raise ValueError
    except ValueError:
        raise PassportError(f"{field} must be a credential-free HTTPS URL.") from None
    return urlunsplit(("https", parts.netloc, parts.path, "", ""))


def _canonical_json(value: dict[str, Any]) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _origin(value: Any, field: str) -> str:
    result = _required_text(value, field, 40).lower()
    if result not in {"provider_api", "user_supplied"}:
        raise PassportError(f"{field} must be provider_api or user_supplied.")
    return result


def _provider_verification(
    item: dict[str, Any],
    field: str,
    origin: str,
    allowed_issuers: dict[str, str],
) -> tuple[bool, str | None, str | None]:
    verified = item.get("verified", False)
    if verified is not True:
        if "verified_by" in item or "verified_at" in item:
            raise PassportError(f"{field} verification metadata requires verified=true.")
        return False, None, None
    if origin != "provider_api":
        raise PassportError(f"{field}.verified requires provider_api evidence origin.")
    provider = _required_text(item.get("provider"), f"{field}.provider", 80).lower()
    expected_issuer = allowed_issuers.get(provider)
    verified_by = _required_text(item.get("verified_by"), f"{field}.verified_by", 40)
    if expected_issuer is None or verified_by != expected_issuer:
        raise PassportError(f"{field}.verified_by does not match the supported provider.")
    verified_at = _required_text(item.get("verified_at"), f"{field}.verified_at", 64)
    return True, verified_by, verified_at


def _validate_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise PassportError("Passport input must be a JSON object.")
    failure, source, patch, recovery, ci, deployment = (
        payload.get("failure"), payload.get("source"), payload.get("patch_validation"),
        payload.get("recovery"), payload.get("ci"), payload.get("deployment"),
    )
    if not all(isinstance(item, dict) for item in (failure, source, patch, recovery, ci, deployment)):
        raise PassportError("failure, source, patch_validation, recovery, ci and deployment objects are required.")

    fingerprint = _required_text(failure.get("fingerprint"), "failure.fingerprint", 64).lower()
    if not _FINGERPRINT_PATTERN.fullmatch(fingerprint):
        raise PassportError("failure.fingerprint must be a 64-character SHA-256 hex digest.")
    failure_provider = _required_text(failure.get("provider"), "failure.provider", 80).lower()
    failure_url = _https_url(failure.get("run_url"), "failure.run_url")

    repository = _required_text(source.get("repository"), "source.repository", 200)
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise PassportError("source.repository must use owner/repository format.")
    source_commit = _commit(source.get("commit_sha"), "source.commit_sha")

    if patch.get("valid") is not True:
        raise PassportError("patch_validation.valid must be true.")
    patch_commit = _commit(patch.get("based_on_commit"), "patch_validation.based_on_commit")
    patch_digest = _required_text(patch.get("patch_sha256"), "patch_validation.patch_sha256", 64).lower()
    if not _FINGERPRINT_PATTERN.fullmatch(patch_digest):
        raise PassportError("patch_validation.patch_sha256 must be a 64-character SHA-256 hex digest.")
    if patch_commit != source_commit:
        raise PassportError("Patch validation must reference the exact source commit.")
    paths = patch.get("paths")
    if not isinstance(paths, list) or not 1 <= len(paths) <= _MAX_PATHS:
        raise PassportError("patch_validation.paths must contain between one and five paths.")
    safe_paths: list[str] = []
    for path in paths:
        path = _required_text(path, "patch_validation.paths[]", 500)
        if path.startswith("/") or "\\" in path or any(part in {"", ".", ".."} for part in path.split("/")):
            raise PassportError("Patch paths must be normalized repository-relative paths.")
        if path in safe_paths:
            raise PassportError("Patch paths must be unique.")
        safe_paths.append(path)

    recovery_commit = _commit(recovery.get("commit_sha"), "recovery.commit_sha")
    ci_provider = _required_text(ci.get("provider"), "ci.provider", 80).lower()
    ci_run_id = _required_text(ci.get("run_id"), "ci.run_id", 200)
    ci_url = _https_url(ci.get("url"), "ci.url")
    ci_conclusion = _required_text(ci.get("conclusion"), "ci.conclusion", 40).lower()
    ci_commit = _commit(ci.get("commit_sha"), "ci.commit_sha")
    ci_origin = _origin(ci.get("evidence_origin"), "ci.evidence_origin")
    ci_verified, ci_verified_by, ci_verified_at = _provider_verification(
        ci, "ci", ci_origin, {"github-actions": "github_api"}
    )

    deploy_provider = _required_text(deployment.get("provider"), "deployment.provider", 80).lower()
    deploy_id = _required_text(deployment.get("deployment_id"), "deployment.deployment_id", 200)
    deploy_url = _https_url(deployment.get("url"), "deployment.url")
    deploy_status = _required_text(deployment.get("status"), "deployment.status", 40).upper()
    deploy_commit = _commit(deployment.get("commit_sha"), "deployment.commit_sha")
    deploy_origin = _origin(deployment.get("evidence_origin"), "deployment.evidence_origin")
    deploy_verified, deploy_verified_by, deploy_verified_at = _provider_verification(
        deployment, "deployment", deploy_origin,
        {"vercel": "vercel_api", "render": "render_api"},
    )

    complete = ci_commit == recovery_commit == deploy_commit and ci_conclusion == "success" and deploy_status in _SUCCESS_DEPLOYMENT_STATES
    origins = {ci_origin, deploy_origin}
    evidence_status = (
        "complete_provider_checked_unattested"
        if complete and ci_verified and deploy_verified
        else "complete_unverified" if complete and origins == {"provider_api"}
        else "complete_user_supplied" if complete
        else "incomplete"
    )
    return {
        "schema_version": _SCHEMA_VERSION,
        "created_at": _required_text(payload.get("created_at") or datetime.now(UTC).isoformat(), "created_at", 64),
        "failure": {"fingerprint": fingerprint, "provider": failure_provider, "run_url": failure_url},
        "source": {"repository": repository, "commit_sha": source_commit},
        "patch_validation": {"valid": True, "based_on_commit": patch_commit, "patch_sha256": patch_digest, "paths": safe_paths},
        "recovery": {"commit_sha": recovery_commit},
        "ci": {
            "provider": ci_provider, "run_id": ci_run_id, "url": ci_url,
            "conclusion": ci_conclusion, "commit_sha": ci_commit,
            "evidence_origin": ci_origin, "verified": ci_verified,
            **({"verified_by": ci_verified_by, "verified_at": ci_verified_at} if ci_verified else {}),
        },
        "deployment": {
            "provider": deploy_provider, "deployment_id": deploy_id, "url": deploy_url,
            "status": deploy_status.lower(), "commit_sha": deploy_commit,
            "evidence_origin": deploy_origin, "verified": deploy_verified,
            **({"verified_by": deploy_verified_by, "verified_at": deploy_verified_at} if deploy_verified else {}),
        },
        "evidence_status": evidence_status,
    }


def create_passport(payload: dict[str, Any]) -> dict[str, Any]:
    """Create a deterministic, bounded passport; never claims independent verification."""
    passport = _validate_payload(payload)
    passport["integrity"] = {"algorithm": "sha256", "digest": hashlib.sha256(_canonical_json(passport)).hexdigest()}
    passport["verification_limits"] = [
        "The checksum detects changes only when compared with a trusted copy; it is not a digital signature.",
        "Offline verification validates structure and consistency, not provider authenticity.",
        "provider_api is a provenance claim unless the live builder fetched and checked the provider record.",
        "complete_provider_checked_unattested records successful API checks but is not signed; offline readers cannot authenticate the issuer.",
        "The bundle does not prove that the recovery commit contains the validated patch; no patch is applied by this tool.",
        "No repository, CI, or deployment action is performed.",
    ]
    return passport


def verify_passport(passport: dict[str, Any]) -> dict[str, Any]:
    """Verify schema, commit linkage and checksum without trusting embedded claims."""
    if not isinstance(passport, dict):
        return {"valid": False, "errors": ["Passport must be a JSON object."], "independently_verified": False}
    integrity = passport.get("integrity")
    if not isinstance(integrity, dict) or integrity.get("algorithm") != "sha256":
        return {"valid": False, "errors": ["Missing supported SHA-256 integrity record."], "independently_verified": False}
    supplied = integrity.get("digest")
    unsigned = {key: value for key, value in passport.items() if key not in {"integrity", "verification_limits", "signature"}}
    errors: list[str] = []
    try:
        normalized = _validate_payload(unsigned)
    except PassportError as exc:
        errors.append(str(exc))
        normalized = {}
    if normalized and unsigned != normalized:
        errors.append("Passport contains unknown, altered, or non-canonical schema fields.")
    actual = hashlib.sha256(_canonical_json(normalized)).hexdigest() if normalized else ""
    if not isinstance(supplied, str) or not re.fullmatch(r"[0-9a-f]{64}", supplied):
        errors.append("Integrity digest is malformed.")
    elif actual != supplied:
        errors.append("Integrity digest mismatch: passport content was changed or is malformed.")
    valid = not errors
    return {
        "valid": valid, "errors": errors, "integrity_valid": valid,
        "evidence_status": normalized.get("evidence_status") if normalized else "invalid",
        "independently_verified": False,
        "provider_checks_recorded": normalized.get("evidence_status") == "complete_provider_checked_unattested" if normalized else False,
        "signature_present": isinstance(passport.get("signature"), dict),
        "limitations": ["A valid checksum is not a digital signature.", "Offline verification cannot authenticate GitHub, Vercel, or Render events."],
    }
