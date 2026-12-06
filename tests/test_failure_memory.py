from pathlib import Path

import pytest

from dev_workflow_agent.failure_memory import FailureMemory


def test_failure_memory_reuses_exact_signature_across_providers(tmp_path: Path):
    memory = FailureMemory(tmp_path / "memory.sqlite3")
    first = memory.record(
        rule_id="typescript-property-not-found",
        category="code",
        provider="github-actions",
        outcome="verified_fixed",
        repository="acme/web",
        remediation_summary="Corrected the API response type.",
        fix_commit="a" * 40,
        evidence_refs=["https://github.com/acme/web/actions/runs/123"],
    )
    second = memory.record(
        rule_id="typescript-property-not-found",
        category="code",
        provider="vercel",
        outcome="regressed",
        repository="acme/web",
    )

    result = memory.lookup(
        rule_id="typescript-property-not-found",
        category="code",
        repository="acme/web",
    )
    assert first["fingerprint"] == second["fingerprint"] == result["fingerprint"]
    assert result["total_matches"] == 2
    assert result["verified_fix_count"] == 1
    assert result["provider_counts"] == {"github-actions": 1, "vercel": 1}
    assert result["same_repository_match_count"] == 2
    assert result["other_repository_match_count"] == 0
    assert result["verified_fix_history"][0]["fix_commit"] == "a" * 40
    assert result["limitations"]


def test_failure_memory_context_fingerprint_prevents_false_matches(tmp_path: Path):
    memory = FailureMemory(tmp_path / "memory.sqlite3")
    memory.record(
        rule_id="typescript-property-not-found",
        category="code",
        provider="vercel",
        outcome="unknown",
        context_fingerprint="node-22-lockfile-A",
    )
    different = memory.lookup(
        rule_id="typescript-property-not-found",
        category="code",
        context_fingerprint="node-20-lockfile-B",
    )
    same = memory.lookup(
        rule_id="typescript-property-not-found",
        category="code",
        context_fingerprint="node-22-lockfile-A",
    )
    assert different["total_matches"] == 0
    assert same["total_matches"] == 1


def test_verified_fix_requires_https_evidence_reference(tmp_path: Path):
    memory = FailureMemory(tmp_path / "memory.sqlite3")
    with pytest.raises(ValueError, match="evidence reference"):
        memory.record(
            rule_id="typescript-property-not-found",
            category="code",
            provider="vercel",
            outcome="verified_fixed",
        )


def test_failure_memory_redacts_summary_and_never_stores_raw_logs(tmp_path: Path):
    database = tmp_path / "memory.sqlite3"
    memory = FailureMemory(database)
    memory.record(
        rule_id="python-missing-module",
        category="dependency",
        provider="github-actions",
        outcome="unresolved",
        remediation_summary="Investigated API_KEY=super-secret-value",
    )
    raw_database = database.read_bytes()
    assert b"super-secret-value" not in raw_database
    result = memory.lookup(rule_id="python-missing-module", category="dependency")
    assert result["recent_events"][0]["remediation_summary"].endswith("[REDACTED]")


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"provider": "unknown-provider"}, "provider must be one of"),
        ({"outcome": "maybe-fixed"}, "outcome must be one of"),
        ({"fix_commit": "not-a-sha"}, "fix_commit must be"),
        ({"evidence_refs": ["http://example.com/run"]}, "HTTPS URL"),
    ],
)
def test_failure_memory_rejects_invalid_metadata(tmp_path: Path, kwargs, message):
    memory = FailureMemory(tmp_path / "memory.sqlite3")
    arguments = {
        "rule_id": "python-missing-module",
        "category": "dependency",
        "provider": "generic",
        "outcome": "unknown",
    }
    arguments.update(kwargs)
    with pytest.raises(ValueError, match=message):
        memory.record(**arguments)


def test_failure_memory_database_permissions_are_restricted(tmp_path: Path):
    database = tmp_path / "private" / "memory.sqlite3"
    FailureMemory(database)
    assert database.exists()
    assert database.stat().st_mode & 0o077 == 0



def test_evidence_reference_query_and_fragment_are_not_persisted(tmp_path: Path):
    memory = FailureMemory(tmp_path / "memory.sqlite3")
    memory.record(
        rule_id="python-missing-module",
        category="dependency",
        provider="github-actions",
        outcome="verified_fixed",
        evidence_refs=[
            "https://github.com/acme/web/actions/runs/123?token=private-value#summary"
        ],
    )
    result = memory.lookup(
        rule_id="python-missing-module",
        category="dependency",
    )
    saved = result["verified_fix_history"][0]["evidence_refs"][0]
    assert saved == "https://github.com/acme/web/actions/runs/123"
    assert "private-value" not in saved


def test_evidence_reference_rejects_embedded_credentials(tmp_path: Path):
    memory = FailureMemory(tmp_path / "memory.sqlite3")
    with pytest.raises(ValueError, match="credential-free HTTPS"):
        memory.record(
            rule_id="python-missing-module",
            category="dependency",
            provider="github-actions",
            outcome="verified_fixed",
            evidence_refs=["https://user:password@example.com/run/123"],
        )
