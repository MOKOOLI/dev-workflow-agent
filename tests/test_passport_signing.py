import copy
import os
import stat

import pytest

from dev_workflow_agent.passport_signing import (
    generate_keypair,
    sign_passport,
    verify_passport_signature,
)
from dev_workflow_agent.recovery_passport import create_passport, verify_passport


def sample_passport():
    source = "a" * 40
    recovery = "b" * 40
    return create_passport({
        "failure": {
            "fingerprint": "c" * 64,
            "provider": "vercel",
            "run_url": "https://vercel.com/team/project/deploy/1",
        },
        "source": {"repository": "acme/app", "commit_sha": source},
        "patch_validation": {
            "valid": True,
            "based_on_commit": source,
            "patch_sha256": "d" * 64,
            "paths": ["src/app.py"],
        },
        "recovery": {"commit_sha": recovery},
        "ci": {
            "provider": "github-actions",
            "run_id": "123",
            "url": "https://github.com/acme/app/actions/runs/123",
            "conclusion": "success",
            "commit_sha": recovery,
            "evidence_origin": "user_supplied",
        },
        "deployment": {
            "provider": "render",
            "deployment_id": "dep_1",
            "url": "https://dashboard.render.com/deploy/dep_1",
            "status": "live",
            "commit_sha": recovery,
            "evidence_origin": "user_supplied",
        },
    })


def test_generates_encrypted_ed25519_keypair_with_restrictive_private_permissions(tmp_path):
    private_path = tmp_path / "signing-private.pem"
    public_path = tmp_path / "signing-public.pem"
    result = generate_keypair(private_path, public_path, "a-long-test-passphrase")
    assert result["algorithm"] == "Ed25519"
    assert result["private_key_encrypted"] == "true"
    assert len(result["public_key_sha256"]) == 64
    if os.name == "posix":
        assert stat.S_IMODE(private_path.stat().st_mode) == 0o600
        assert stat.S_IMODE(public_path.stat().st_mode) == 0o644


def test_signs_and_verifies_recovery_passport(tmp_path):
    private_path = tmp_path / "private.pem"
    public_path = tmp_path / "public.pem"
    generate_keypair(private_path, public_path, "a-long-test-passphrase")
    signed = sign_passport(sample_passport(), private_path, "a-long-test-passphrase", "release-key-1")
    assert verify_passport(signed)["valid"] is True
    result = verify_passport_signature(signed, public_path)
    assert result["signature_valid"] is True
    assert result["key_id"] == "release-key-1"


def test_signature_detects_modified_passport_content(tmp_path):
    private_path = tmp_path / "private.pem"
    public_path = tmp_path / "public.pem"
    generate_keypair(private_path, public_path, "a-long-test-passphrase")
    signed = sign_passport(sample_passport(), private_path, "a-long-test-passphrase", "release-key-1")
    modified = copy.deepcopy(signed)
    modified["deployment"]["status"] = "failed"
    assert verify_passport(modified)["valid"] is False
    assert verify_passport_signature(modified, public_path)["signature_valid"] is False


def test_signature_requires_the_trusted_public_key(tmp_path):
    private_path = tmp_path / "private.pem"
    public_path = tmp_path / "public.pem"
    other_private = tmp_path / "other-private.pem"
    other_public = tmp_path / "other-public.pem"
    generate_keypair(private_path, public_path, "a-long-test-passphrase")
    generate_keypair(other_private, other_public, "another-long-passphrase")
    signed = sign_passport(sample_passport(), private_path, "a-long-test-passphrase", "release-key-1")
    result = verify_passport_signature(signed, other_public)
    assert result["signature_valid"] is False
    assert "fingerprint" in result["errors"][0]


def test_refuses_wrong_passphrase_and_overwriting_key_files(tmp_path):
    private_path = tmp_path / "private.pem"
    public_path = tmp_path / "public.pem"
    generate_keypair(private_path, public_path, "a-long-test-passphrase")
    with pytest.raises(ValueError, match="unlock"):
        sign_passport(sample_passport(), private_path, "incorrect-passphrase", "release-key-1")
    with pytest.raises(FileExistsError):
        generate_keypair(private_path, public_path, "another-long-passphrase")


def test_requires_distinct_key_paths_and_strong_passphrase(tmp_path):
    key_path = tmp_path / "same.pem"
    with pytest.raises(ValueError, match="different"):
        generate_keypair(key_path, key_path, "a-long-test-passphrase")
    with pytest.raises(ValueError, match="12 characters"):
        generate_keypair(tmp_path / "private.pem", tmp_path / "public.pem", "short")
