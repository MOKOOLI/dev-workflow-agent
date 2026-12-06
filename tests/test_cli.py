import json
import sys
from unittest.mock import patch

from dev_workflow_agent.cli import main
from dev_workflow_agent.providers import DeploymentLogBundle


def test_vercel_cli_reads_credentials_from_environment_and_writes_json(
    monkeypatch, tmp_path
):
    output = tmp_path / "report.json"
    monkeypatch.setenv("VERCEL_TOKEN", "test-token")
    monkeypatch.setenv("VERCEL_PROJECT_ID", "prj_123")
    monkeypatch.setenv("VERCEL_TEAM_ID", "team_123")
    monkeypatch.setattr(
        sys,
        "argv",
        ["devworkflow", "analyze-vercel", "--format", "json", "--output", str(output)],
    )
    bundle = DeploymentLogBundle(
        provider="vercel",
        deployment_id="dpl_123",
        status="ERROR",
        source="preview.example.vercel.app",
        commit_sha="abc123",
        commit_message="broken type",
        log_text="Type error: Property 'data' does not exist on type 'AlertItem[]'.",
    )
    with patch("dev_workflow_agent.cli.fetch_vercel_failed_deployment", return_value=bundle):
        assert main() == 0

    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["deployment"]["deployment_id"] == "dpl_123"
    assert payload["deployment"]["commit_sha"] == "abc123"
    assert payload["findings"][0]["rule_id"] == "typescript-property-not-found"
    assert "test-token" not in output.read_text(encoding="utf-8")


def test_render_cli_requires_api_key_without_printing_credentials(monkeypatch, capsys):
    monkeypatch.delenv("RENDER_API_KEY", raising=False)
    monkeypatch.setattr(sys, "argv", ["devworkflow", "analyze-render"])
    assert main() == 2
    error = capsys.readouterr().err
    assert "RENDER_API_KEY" in error
    assert "Bearer" not in error
