from pathlib import Path

import pytest

from dev_workflow_agent.analyzer import analyze_text, redact_secrets


def test_detects_python_missing_module_with_line_evidence():
    findings = analyze_text("step 1\nModuleNotFoundError: No module named 'requests'\n")
    assert len(findings) == 1
    assert findings[0].rule_id == "python-missing-module"
    assert findings[0].line_number == 2
    assert "requests" in findings[0].evidence


def test_detects_multiple_ecosystem_failures():
    findings = analyze_text("npm ERR! code ERESOLVE\nerror TS2322: Type mismatch\n")
    assert {item.rule_id for item in findings} == {"npm-install-failure", "typescript-error"}


@pytest.mark.parametrize(
    "fixture_name,expected_rule",
    [
        ("python-package-resolution.log", "python-package-resolution"),
        ("python-no-tests.log", "python-no-tests"),
        ("npm-lockfile-mismatch.log", "npm-lockfile-mismatch"),
        ("node-heap-out-of-memory.log", "node-heap-out-of-memory"),
        ("git-authentication.log", "git-authentication"),
        ("disk-space.log", "disk-space"),
        ("docker-image-pull.log", "docker-image-pull"),
        ("network-resolution.log", "network-resolution"),
    ],
)
def test_synthetic_regression_corpus(fixture_name, expected_rule):
    fixture = Path(__file__).parent / "fixtures" / "ci_logs" / fixture_name
    findings = analyze_text(fixture.read_text(encoding="utf-8"))
    assert findings
    assert {finding.rule_id for finding in findings} == {expected_rule}


def test_redacts_bearer_tokens_and_github_tokens():
    redacted = redact_secrets("Authorization: Bearer abcdef123456 ghp_abcdefghijklmnopqrstuvwxyz123456")
    assert "abcdef123456" not in redacted
    assert "ghp_abcdefghijklmnopqrstuvwxyz123456" not in redacted


def test_redacts_key_value_secrets():
    assert "supersecret123" not in redact_secrets("API_KEY=supersecret123")


def test_unknown_log_returns_no_false_positive():
    assert analyze_text("Build started\nAll good\n") == []


def test_rejects_invalid_max_findings():
    with pytest.raises(ValueError):
        analyze_text("failure", max_findings=0)
