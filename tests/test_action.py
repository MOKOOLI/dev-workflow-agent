from io import BytesIO
import zipfile

import pytest

from action.run_workflow import WorkflowLogError, analyze_log_archive, download_run_logs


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
