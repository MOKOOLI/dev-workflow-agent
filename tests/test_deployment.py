from pathlib import Path

import pytest

from dev_workflow_agent.deployment import (
    analyze_deployment_text,
    detect_deployment_provider,
)


@pytest.mark.parametrize(
    "fixture_name,expected_rule,provider",
    [
        ("vercel-output-directory.log", "vercel-missing-output-directory", "vercel"),
        ("vercel-function-invocation.log", "vercel-function-invocation", "vercel"),
        ("vercel-edge-runtime.log", "vercel-edge-runtime", "vercel"),
        ("render-health-check.log", "render-health-check", "render"),
        ("render-no-open-port.log", "render-no-open-port", "render"),
        ("render-process-exit.log", "render-process-exit", "render"),
        ("render-dependency-install.log", "render-dependency-install", "render"),
        ("deployment-database-connection.log", "deployment-database-connection", "unknown"),
        ("deployment-missing-environment.log", "deployment-missing-environment", "unknown"),
        ("vercel-typescript-property.log", "typescript-property-not-found", "vercel"),
        ("vercel-typescript-identifier.log", "typescript-unknown-identifier", "vercel"),
        ("vercel-typescript-arithmetic.log", "typescript-arithmetic-type", "vercel"),
        ("vercel-typescript-truthy.log", "typescript-always-truthy", "vercel"),
        ("vercel-nextjs-typecheck.log", "nextjs-typecheck-failed", "vercel"),
    ],
)
def test_deployment_regression_corpus(fixture_name, expected_rule, provider):
    fixture = Path(__file__).parent / "fixtures" / "deployment_logs" / fixture_name
    log_text = fixture.read_text(encoding="utf-8")
    findings = analyze_deployment_text(log_text)

    assert len(findings) == 1
    assert findings[0].rule_id == expected_rule
    assert findings[0].category == "deployment"
    assert detect_deployment_provider(log_text) == provider


def test_unknown_deployment_log_does_not_create_false_positive():
    assert analyze_deployment_text("Deployment started\nService is ready\n") == []


def test_redacts_secrets_in_deployment_evidence():
    findings = analyze_deployment_text(
        "Render deploy failed: Missing required environment variable API_KEY=super-secret-value"
    )
    assert findings
    assert "super-secret-value" not in findings[0].evidence
    assert "[REDACTED]" in findings[0].evidence


def test_provider_detection_is_conservative_for_mixed_logs():
    assert detect_deployment_provider("Vercel build; Render deploy") == "multiple"


def test_rejects_invalid_max_findings():
    with pytest.raises(ValueError, match="max_findings"):
        analyze_deployment_text("Build failed", max_findings=0)
