import json
import zipfile
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError

import pytest

from action.run_workflow import (
    WorkflowLogError,
    add_job_context,
    analyze_log_archive,
    build_step_summary,
    download_run_jobs,
    download_run_logs,
    summarize_failed_jobs,
    write_step_summary,
)


def make_archive(files: dict[str, str]) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def test_analyzes_multiple_job_logs_and_keeps_filename_evidence():
    archive = make_archive(
        {
            "job-1.txt": "ModuleNotFoundError: No module named 'requests'\n",
            "job-2.txt": "error TS2322: Type mismatch\n",
            "metadata.json": "{}",
        }
    )
    findings, names = analyze_log_archive(archive)
    assert len(findings) == 2
    assert names == ["job-1.txt", "job-2.txt"]
    assert "[job-1.txt]" in findings[0].evidence
    assert {item.rule_id for item in findings} == {"python-missing-module", "typescript-error"}


def test_redacts_secrets_before_returning_evidence():
    archive = make_archive({"job.txt": "npm ERR! API_KEY=super-secret-value\n"})
    findings, _ = analyze_log_archive(archive)
    assert len(findings) == 1
    assert "super-secret-value" not in findings[0].evidence
    assert "[REDACTED]" in findings[0].evidence


def test_rejects_invalid_archive():
    with pytest.raises(WorkflowLogError, match="invalid log archive"):
        analyze_log_archive(b"not-a-zip")


def test_rejects_zero_findings_limit():
    with pytest.raises(ValueError, match="max-findings"):
        analyze_log_archive(make_archive({"job.txt": "npm ERR!"}), max_findings=0)


def test_download_run_jobs_uses_authenticated_actions_read_endpoint():
    response = BytesIO(json.dumps({"jobs": []}).encode("utf-8"))

    class FakeOpener:
        request = None

        def open(self, request, timeout):
            self.request = request
            return response

    fake_opener = FakeOpener()
    with patch("action.run_workflow.urllib.request.build_opener", return_value=fake_opener):
        payload = download_run_jobs("owner/repo", "123", "test-token")

    headers = {key.lower(): value for key, value in fake_opener.request.header_items()}
    assert payload == {"jobs": []}
    assert fake_opener.request.full_url.endswith("/actions/runs/123/jobs?per_page=100")
    assert headers["authorization"] == "Bearer test-token"


def test_summarizes_only_failed_jobs_and_failed_steps():
    payload = {
        "jobs": [
            {
                "name": "Unit tests",
                "conclusion": "failure",
                "html_url": "https://github.com/example/repo/actions/runs/1/jobs/2",
                "steps": [
                    {"name": "Install dependencies", "number": 2, "conclusion": "success"},
                    {"name": "Run pytest", "number": 3, "conclusion": "failure"},
                ],
            },
            {"name": "Lint", "conclusion": "success", "steps": []},
        ]
    }
    summaries = summarize_failed_jobs(payload)
    assert len(summaries) == 1
    assert summaries[0]["name"] == "Unit tests"
    assert summaries[0]["failed_steps"] == [
        {"name": "Run pytest", "number": 3, "conclusion": "failure"}
    ]


def test_job_context_is_added_to_markdown_report():
    summary = [
        {
            "name": "Unit tests",
            "conclusion": "failure",
            "failed_steps": [{"name": "Run pytest", "number": 3, "conclusion": "failure"}],
        }
    ]
    report = add_job_context("# CI failure analysis", summary)
    assert "## GitHub job context" in report
    assert "Unit tests" in report
    assert "Run pytest" in report
    assert "# CI failure analysis" in report


def test_untrusted_job_labels_are_bounded_and_single_line():
    summary = summarize_failed_jobs(
        {
            "jobs": [
                {
                    "name": "job\nwith\nnewlines",
                    "conclusion": "failure",
                    "steps": [{"name": "step\nname", "conclusion": "failure"}],
                }
            ]
        }
    )
    report = add_job_context("report", summary)
    assert "job with newlines" in report
    assert "step name" in report
    assert "\nwith\n" not in report


def test_rejects_invalid_job_metadata():
    with pytest.raises(WorkflowLogError, match="unexpected format"):
        summarize_failed_jobs({"jobs": "not-a-list"})


def test_does_not_forward_github_token_to_redirected_storage():
    redirect = HTTPError(
        "https://api.github.com/repos/owner/repo/actions/runs/123/logs",
        302,
        "Found",
        {"Location": "https://storage.example.test/signed-archive"},
        BytesIO(),
    )

    class FakeOpener:
        def __init__(self):
            self.requests = []

        def open(self, request, timeout):
            self.requests.append(request)
            if len(self.requests) == 1:
                raise redirect
            return BytesIO(b"archive-bytes")

    fake_opener = FakeOpener()
    with patch("action.run_workflow.urllib.request.build_opener", return_value=fake_opener):
        payload = download_run_logs("owner/repo", "123", "sensitive-github-token")

    assert payload == b"archive-bytes"
    first_headers = {key.lower(): value for key, value in fake_opener.requests[0].header_items()}
    second_headers = {key.lower(): value for key, value in fake_opener.requests[1].header_items()}
    assert first_headers["authorization"] == "Bearer sensitive-github-token"
    assert "authorization" not in second_headers


def test_rejects_non_https_redirect():
    redirect = HTTPError(
        "https://api.github.com/repos/owner/repo/actions/runs/123/logs",
        302,
        "Found",
        {"Location": "http://insecure.example.test/logs"},
        BytesIO(),
    )

    class FakeOpener:
        def open(self, request, timeout):
            raise redirect

    with patch("action.run_workflow.urllib.request.build_opener", return_value=FakeOpener()):
        with pytest.raises(WorkflowLogError, match="unsafe log download redirect"):
            download_run_logs("owner/repo", "123", "token")


@pytest.mark.parametrize(
    "repository,run_id,token",
    [
        ("bad-format", "123", "token"),
        ("owner/repo?x=1", "123", "token"),
        ("owner/repo", "not-a-number", "token"),
        ("owner/repo", "123", ""),
    ],
)
def test_validates_download_arguments(repository, run_id, token):
    with pytest.raises(ValueError):
        download_run_logs(repository, run_id, token)



def test_step_summary_is_compact_and_does_not_embed_untrusted_log_evidence():
    from dev_workflow_agent.analyzer import analyze_text

    findings = analyze_text(
        "ModuleNotFoundError: No module named 'requests' API_KEY=super-secret-value"
    )
    summary = build_step_summary(findings, 2)
    assert "## Dev Workflow Agent" in summary
    assert "Diagnostic signals: 1" in summary
    assert "Failed jobs: 2" in summary
    assert "Python dependency or module is missing" in summary
    assert "super-secret-value" not in summary
    assert "Evidence:" not in summary
    assert len(summary) < 32_000


def test_step_summary_explains_that_no_findings_is_not_proof_of_health():
    summary = build_step_summary([], 0)
    assert "No known failure patterns were detected." in summary
    assert "not proof that the workflow is healthy" in summary


def test_write_step_summary_appends_without_overwriting_existing_content(tmp_path):
    summary_file = tmp_path / "step-summary.md"
    summary_file.write_text("Existing job summary\n", encoding="utf-8")
    assert write_step_summary(str(summary_file), "Dev Workflow Agent summary")
    assert summary_file.read_text(encoding="utf-8") == (
        "Existing job summary\nDev Workflow Agent summary\n"
    )


def test_write_step_summary_is_disabled_without_github_summary_path():
    assert write_step_summary("", "summary") is False
