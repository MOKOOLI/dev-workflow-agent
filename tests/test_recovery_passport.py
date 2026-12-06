import copy

import pytest

from dev_workflow_agent.recovery_passport import PassportError, create_passport, verify_passport


def sample_payload():
    base = "a" * 40
    recovery = "b" * 40
    return {
        "failure": {"fingerprint": "c" * 64, "provider": "vercel", "run_url": "https://vercel.com/team/project/deploy/1?token=secret"},
        "source": {"repository": "acme/app", "commit_sha": base},
        "patch_validation": {"valid": True, "based_on_commit": base, "patch_sha256": "d" * 64, "paths": ["src/app.py"]},
        "recovery": {"commit_sha": recovery},
        "ci": {"provider": "github-actions", "run_id": "123", "url": "https://github.com/acme/app/actions/runs/123", "conclusion": "success", "commit_sha": recovery, "evidence_origin": "user_supplied"},
        "deployment": {"provider": "render", "deployment_id": "dep-1", "url": "https://dashboard.render.com/web/srv/deploys/dep-1", "status": "live", "commit_sha": recovery, "evidence_origin": "user_supplied"},
    }


def test_creates_complete_but_explicitly_unverified_passport():
    passport = create_passport(sample_payload())
    assert passport["evidence_status"] == "complete_user_supplied"
    assert verify_passport(passport)["valid"] is True
    assert verify_passport(passport)["independently_verified"] is False
    assert "?token=" not in passport["failure"]["run_url"]


def test_provider_api_provenance_is_not_mislabeled_as_independent_verification():
    payload = sample_payload()
    payload["ci"]["evidence_origin"] = "provider_api"
    payload["deployment"]["evidence_origin"] = "provider_api"
    passport = create_passport(payload)
    assert passport["evidence_status"] == "complete_unverified"
    assert verify_passport(passport)["independently_verified"] is False


@pytest.mark.parametrize("field,value", [
    ("ci", {"provider": "github-actions", "run_id": "123", "url": "https://github.com/acme/app/actions/runs/123", "conclusion": "failure", "commit_sha": "b" * 40, "evidence_origin": "user_supplied"}),
    ("deployment", {"provider": "render", "deployment_id": "dep-1", "url": "https://dashboard.render.com/deploy/1", "status": "build_failed", "commit_sha": "b" * 40, "evidence_origin": "user_supplied"}),
])
def test_failure_outcomes_are_incomplete(field, value):
    payload = sample_payload()
    payload[field] = value
    assert create_passport(payload)["evidence_status"] == "incomplete"


def test_rejects_mismatched_ci_or_deployment_commit():
    payload = sample_payload()
    payload["ci"]["commit_sha"] = "d" * 40
    assert create_passport(payload)["evidence_status"] == "incomplete"


def test_rejects_patch_based_on_different_source_commit():
    payload = sample_payload()
    payload["patch_validation"]["based_on_commit"] = "d" * 40
    with pytest.raises(PassportError, match="exact source commit"):
        create_passport(payload)


def test_rejects_unsafe_urls_and_paths():
    payload = sample_payload()
    payload["ci"]["url"] = "https://user:password@example.com/run"
    with pytest.raises(PassportError, match="credential-free HTTPS"):
        create_passport(payload)
    payload = sample_payload()
    payload["patch_validation"]["paths"] = ["../secrets.env"]
    with pytest.raises(PassportError, match="normalized"):
        create_passport(payload)


def test_detects_tampering():
    passport = create_passport(sample_payload())
    tampered = copy.deepcopy(passport)
    tampered["deployment"]["status"] = "failed"
    result = verify_passport(tampered)
    assert result["valid"] is False
    assert any("digest mismatch" in error for error in result["errors"])


def test_rejects_invalid_patch_and_bad_fingerprint():
    payload = sample_payload()
    payload["patch_validation"]["valid"] = False
    with pytest.raises(PassportError):
        create_passport(payload)
    payload = sample_payload()
    payload["failure"]["fingerprint"] = "not-a-hash"
    with pytest.raises(PassportError):
        create_passport(payload)



def test_records_live_provider_checks_without_claiming_signed_attestation():
    payload = sample_payload()
    payload["ci"].update({
        "evidence_origin": "provider_api",
        "verified": True,
        "verified_by": "github_api",
        "verified_at": "2026-12-06T18:00:00+00:00",
    })
    payload["deployment"].update({
        "evidence_origin": "provider_api",
        "verified": True,
        "verified_by": "render_api",
        "verified_at": "2026-12-06T18:01:00+00:00",
    })
    passport = create_passport(payload)
    result = verify_passport(passport)
    assert passport["evidence_status"] == "complete_provider_checked_unattested"
    assert passport["ci"]["verified_by"] == "github_api"
    assert passport["deployment"]["verified_by"] == "render_api"
    assert result["valid"] is True
    assert result["provider_checks_recorded"] is True
    assert result["independently_verified"] is False


def test_rejects_provider_check_metadata_with_wrong_issuer():
    payload = sample_payload()
    payload["ci"].update({
        "evidence_origin": "provider_api",
        "verified": True,
        "verified_by": "render_api",
        "verified_at": "2026-12-06T18:00:00+00:00",
    })
    with pytest.raises(PassportError, match="does not match the supported provider"):
        create_passport(payload)
