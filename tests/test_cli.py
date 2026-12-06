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



def test_vercel_source_context_is_opt_in_and_added_to_report(monkeypatch, tmp_path):
    output = tmp_path / "source-context.json"
    monkeypatch.setenv("VERCEL_TOKEN", "vercel-secret")
    monkeypatch.setenv("VERCEL_PROJECT_ID", "prj_123")
    monkeypatch.setenv("VERCEL_TEAM_ID", "team_123")
    monkeypatch.setenv("GITHUB_TOKEN", "github-secret")
    monkeypatch.setenv("DEVWORKFLOW_GITHUB_REPO", "owner/repo")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "devworkflow",
            "analyze-vercel",
            "--format",
            "json",
            "--output",
            str(output),
            "--include-source-context",
        ],
    )
    bundle = DeploymentLogBundle(
        provider="vercel",
        deployment_id="dpl_123",
        status="ERROR",
        source="preview.example.vercel.app",
        commit_sha="a" * 40,
        commit_message="type error",
        log_text="src/app.ts:10: Property 'data' does not exist on type 'AlertItem[]'.",
    )
    from dev_workflow_agent.github_context import GitHubCommitContext

    context = GitHubCommitContext(
        repository="owner/repo",
        commit_sha="a" * 40,
        workflow_runs=[],
        changed_files=[{"filename": "src/app.ts", "status": "modified"}],
        total_changed_files=1,
    )
    preview = [{
        "path": "src/app.ts",
        "status": "available",
        "commit_sha": "a" * 40,
        "preview": "const app = true;",
        "preview_lines": 1,
        "truncated": False,
        "patch_generated": False,
    }]
    with (
        patch("dev_workflow_agent.cli.fetch_vercel_failed_deployment", return_value=bundle),
        patch("dev_workflow_agent.cli.fetch_github_commit_context", return_value=context),
        patch("dev_workflow_agent.cli.fetch_github_source_context", return_value=preview) as fetch_source,
    ):
        assert main() == 0

    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["source_context"][0]["path"] == "src/app.ts"
    assert payload["source_context"][0]["patch_generated"] is False
    assert "github-secret" not in output.read_text(encoding="utf-8")
    assert fetch_source.call_args.args[3] == ["src/app.ts"]


def test_source_context_flag_requires_github_repository(monkeypatch, capsys):
    monkeypatch.setenv("VERCEL_TOKEN", "vercel-secret")
    monkeypatch.setenv("VERCEL_PROJECT_ID", "prj_123")
    monkeypatch.setenv("VERCEL_TEAM_ID", "team_123")
    monkeypatch.setenv("GITHUB_TOKEN", "github-secret")
    monkeypatch.delenv("DEVWORKFLOW_GITHUB_REPO", raising=False)
    monkeypatch.setattr(
        sys, "argv", ["devworkflow", "analyze-vercel", "--include-source-context"]
    )
    assert main() == 2
    assert "--github-repo" in capsys.readouterr().err



def test_vercel_cli_validates_patch_against_exact_deployment_commit(
    monkeypatch, tmp_path
):
    output = tmp_path / "patch-validation.json"
    patch_file = tmp_path / "proposal.diff"
    patch_file.write_text(
        "--- a/src/app.ts\n"
        "+++ b/src/app.ts\n"
        "@@ -1 +1 @@\n"
        "-const data = 1;\n"
        "+const data = 2;\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("VERCEL_TOKEN", "vercel-secret")
    monkeypatch.setenv("VERCEL_PROJECT_ID", "prj_123")
    monkeypatch.setenv("VERCEL_TEAM_ID", "team_123")
    monkeypatch.setenv("GITHUB_TOKEN", "github-secret")
    monkeypatch.setenv("DEVWORKFLOW_GITHUB_REPO", "owner/repo")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "devworkflow",
            "analyze-vercel",
            "--format",
            "json",
            "--output",
            str(output),
            "--patch-file",
            str(patch_file),
        ],
    )
    bundle = DeploymentLogBundle(
        provider="vercel",
        deployment_id="dpl_123",
        status="ERROR",
        source="preview.example.vercel.app",
        commit_sha="a" * 40,
        commit_message="type error",
        log_text="src/app.ts:1: Property 'data' does not exist on type 'AlertItem[]'.",
    )
    from dev_workflow_agent.github_context import GitHubCommitContext

    context = GitHubCommitContext(
        repository="owner/repo",
        commit_sha="a" * 40,
        workflow_runs=[],
        changed_files=[{"filename": "src/app.ts", "status": "modified"}],
        total_changed_files=1,
    )
    with (
        patch("dev_workflow_agent.cli.fetch_vercel_failed_deployment", return_value=bundle),
        patch("dev_workflow_agent.cli.fetch_github_commit_context", return_value=context),
        patch(
            "dev_workflow_agent.cli.fetch_github_source_files",
            return_value={"src/app.ts": "const data = 1;\n"},
        ) as fetch_sources,
    ):
        assert main() == 0

    report_text = output.read_text(encoding="utf-8")
    payload = json.loads(report_text)
    assert payload["patch_validation"]["valid"] is True
    assert payload["patch_validation"]["paths"] == ["src/app.ts"]
    assert payload["patch_validation"]["source_commit"] == "a" * 40
    assert payload["patch_validation"]["applied"] is False
    assert payload["patch_validation"]["written_to_disk"] is False
    assert payload["patch_validation"]["requires_human_approval"] is True
    assert "const data = 1;" not in report_text
    assert "github-secret" not in report_text
    assert fetch_sources.call_args.args[3] == ["src/app.ts"]



def test_create_live_passport_fetches_both_providers_and_writes_attested_claim(monkeypatch, tmp_path):
    input_path = tmp_path / "live-input.json"
    output_path = tmp_path / "live-passport.json"
    recovery = "b" * 40
    source = "a" * 40
    input_path.write_text(json.dumps({
        "failure": {
            "fingerprint": "c" * 64,
            "provider": "vercel",
            "run_url": "https://vercel.com/team/project/deploy/failed",
        },
        "source": {"repository": "acme/app", "commit_sha": source},
        "patch_validation": {
            "valid": True,
            "based_on_commit": source,
            "patch_sha256": "d" * 64,
            "paths": ["src/app.py"],
        },
        "recovery": {"commit_sha": recovery},
    }), encoding="utf-8")
    monkeypatch.setenv("GITHUB_TOKEN", "github-secret")
    monkeypatch.setenv("RENDER_API_KEY", "render-secret")
    monkeypatch.setattr(sys, "argv", [
        "devworkflow", "passport", "create-live", str(input_path),
        "--ci-run-id", "123",
        "--deployment-provider", "render",
        "--deployment-id", "dep_123",
        "--service-id", "srv_123",
        "--output", str(output_path),
    ])
    ci = {
        "provider": "github-actions",
        "repository": "acme/app",
        "run_id": "123",
        "url": "https://github.com/acme/app/actions/runs/123",
        "commit_sha": recovery,
        "status": "completed",
        "conclusion": "success",
        "verified": True,
        "verified_by": "github_api",
        "observed_at": "2026-12-06T18:00:00+00:00",
    }
    deployment = {
        "provider": "render",
        "deployment_id": "dep_123",
        "service_id": "srv_123",
        "status": "live",
        "commit_sha": recovery,
        "verified": True,
        "verified_by": "render_api",
        "observed_at": "2026-12-06T18:01:00+00:00",
    }
    with (
        patch("dev_workflow_agent.cli.verify_github_actions_run", return_value=ci) as verify_ci,
        patch("dev_workflow_agent.cli.verify_render_deployment", return_value=deployment) as verify_deploy,
    ):
        assert main() == 0

    passport = json.loads(output_path.read_text(encoding="utf-8"))
    assert passport["evidence_status"] == "complete_provider_checked_unattested"
    assert passport["ci"]["verified"] is True
    assert passport["deployment"]["verified"] is True
    assert passport["ci"]["commit_sha"] == recovery
    assert passport["deployment"]["commit_sha"] == recovery
    assert verify_ci.call_args.args[1:] == ("acme/app", "123", recovery)
    assert verify_deploy.call_args.args[1:] == ("srv_123", "dep_123", recovery)
    assert "github-secret" not in output_path.read_text(encoding="utf-8")
    assert "render-secret" not in output_path.read_text(encoding="utf-8")



def test_passport_cli_keygen_sign_and_verify(monkeypatch, tmp_path, capsys):
    private_path = tmp_path / "recovery-private.pem"
    public_path = tmp_path / "recovery-public.pem"
    input_path = tmp_path / "passport.json"
    signed_path = tmp_path / "passport.signed.json"
    source = "a" * 40
    recovery = "b" * 40
    from dev_workflow_agent.recovery_passport import create_passport

    passport = create_passport({
        "failure": {"fingerprint": "c" * 64, "provider": "vercel", "run_url": "https://vercel.com/team/project/deploy/1"},
        "source": {"repository": "acme/app", "commit_sha": source},
        "patch_validation": {"valid": True, "based_on_commit": source, "patch_sha256": "d" * 64, "paths": ["src/app.py"]},
        "recovery": {"commit_sha": recovery},
        "ci": {"provider": "github-actions", "run_id": "123", "url": "https://github.com/acme/app/actions/runs/123", "conclusion": "success", "commit_sha": recovery, "evidence_origin": "user_supplied"},
        "deployment": {"provider": "render", "deployment_id": "dep_1", "url": "https://dashboard.render.com/deploy/dep_1", "status": "live", "commit_sha": recovery, "evidence_origin": "user_supplied"},
    })
    input_path.write_text(json.dumps(passport), encoding="utf-8")
    monkeypatch.setenv("DEVWORKFLOW_SIGNING_PASSPHRASE", "a-long-test-passphrase")

    monkeypatch.setattr(sys, "argv", [
        "devworkflow", "passport", "keygen",
        "--private-key-path", str(private_path),
        "--public-key-path", str(public_path),
    ])
    assert main() == 0
    keygen_output = json.loads(capsys.readouterr().out)
    assert keygen_output["algorithm"] == "Ed25519"
    assert private_path.exists() and public_path.exists()

    monkeypatch.setattr(sys, "argv", [
        "devworkflow", "passport", "sign", str(input_path),
        "--private-key-path", str(private_path),
        "--key-id", "test-release-key",
        "--output", str(signed_path),
    ])
    assert main() == 0
    assert json.loads(signed_path.read_text(encoding="utf-8"))["signature"]["key_id"] == "test-release-key"

    monkeypatch.setattr(sys, "argv", [
        "devworkflow", "passport", "verify", str(signed_path),
        "--public-key", str(public_path),
    ])
    assert main() == 0
    verify_output = json.loads(capsys.readouterr().out)
    assert verify_output["valid"] is True
    assert verify_output["signature"]["signature_valid"] is True
