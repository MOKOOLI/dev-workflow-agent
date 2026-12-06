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



def test_vercel_cli_adds_optional_github_commit_context(monkeypatch, tmp_path):
    output = tmp_path / "correlated-report.json"
    monkeypatch.setenv("VERCEL_TOKEN", "vercel-secret")
    monkeypatch.setenv("VERCEL_PROJECT_ID", "prj_123")
    monkeypatch.setenv("VERCEL_TEAM_ID", "team_123")
    monkeypatch.setenv("GITHUB_TOKEN", "github-secret")
    monkeypatch.setenv("DEVWORKFLOW_GITHUB_REPO", "owner/repo")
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
        commit_sha="abcdef1234567",
        commit_message="failed typecheck",
        log_text="Type error: Property 'data' does not exist on type 'AlertItem[]'.",
    )
    github_context = {
        "repository": "owner/repo",
        "commit_sha": "abcdef1234567",
        "workflow_runs": [
            {
                "name": "CI",
                "status": "completed",
                "conclusion": "failure",
                "html_url": "https://github.com/owner/repo/actions/runs/42",
                "created_at": "2026-12-06T12:00:00Z",
            }
        ],
        "changed_files": [
            {
                "filename": "src/app.ts",
                "status": "modified",
                "additions": 4,
                "deletions": 2,
                "changes": 6,
            }
        ],
        "total_changed_files": 1,
    }
    from dev_workflow_agent.github_context import GitHubCommitContext

    with (
        patch("dev_workflow_agent.cli.fetch_vercel_failed_deployment", return_value=bundle),
        patch(
            "dev_workflow_agent.cli.fetch_github_commit_context",
            return_value=GitHubCommitContext(**github_context),
        ) as fetch_context,
    ):
        assert main() == 0

    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["github"]["repository"] == "owner/repo"
    assert payload["github"]["workflow_runs"][0]["conclusion"] == "failure"
    assert payload["github"]["changed_files"][0]["filename"] == "src/app.ts"
    assert "vercel-secret" not in output.read_text(encoding="utf-8")
    assert "github-secret" not in output.read_text(encoding="utf-8")
    assert fetch_context.call_args.args[1] == "owner/repo"
    assert fetch_context.call_args.args[2] == "abcdef1234567"
