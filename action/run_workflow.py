"""Download a completed GitHub Actions run's logs and analyze them safely."""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
import zipfile
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from urllib.parse import urlparse

from dev_workflow_agent.analyzer import Finding, analyze_text
from dev_workflow_agent.report import to_json, to_markdown

MAX_DOWNLOAD_BYTES = 30 * 1024 * 1024
MAX_JOBS_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_TOTAL_LOG_BYTES = 40 * 1024 * 1024
MAX_SINGLE_LOG_BYTES = 10 * 1024 * 1024
MAX_ARCHIVE_ENTRIES = 500
MAX_REDIRECTS = 3
_REPOSITORY_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_REDIRECT_CODES = {301, 302, 303, 307, 308}


class WorkflowLogError(RuntimeError):
    """Raised when workflow logs cannot be safely retrieved or parsed."""


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Expose redirects so credentials are never forwarded to another host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _validate_request_args(repository: str, run_id: str, token: str) -> None:
    if not _REPOSITORY_PATTERN.fullmatch(repository):
        raise ValueError("repository must use owner/name format")
    if not run_id.isdigit():
        raise ValueError("run-id must be a numeric GitHub Actions run ID")
    if not token:
        raise ValueError("github-token is required")


def _github_headers(token: str) -> dict[str, str]:
    return {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "dev-workflow-agent",
    }


def download_run_logs(repository: str, run_id: str, token: str) -> bytes:
    """Download a workflow log ZIP without forwarding the API token to redirect hosts."""
    _validate_request_args(repository, run_id, token)
    url = f"https://api.github.com/repos/{repository}/actions/runs/{run_id}/logs"
    headers = _github_headers(token)
    opener = urllib.request.build_opener(_NoRedirectHandler())

    for redirect_count in range(MAX_REDIRECTS + 1):
        request = urllib.request.Request(url, headers=headers)
        try:
            with opener.open(request, timeout=45) as response:
                payload = response.read(MAX_DOWNLOAD_BYTES + 1)
            if len(payload) > MAX_DOWNLOAD_BYTES:
                raise WorkflowLogError("Workflow log archive exceeds the 30 MiB download safety limit.")
            return payload
        except urllib.error.HTTPError as exc:
            if exc.code in _REDIRECT_CODES:
                location = exc.headers.get("Location")
                exc.close()
                if not location or redirect_count >= MAX_REDIRECTS:
                    raise WorkflowLogError("GitHub log download exceeded the redirect limit.") from None
                parsed = urlparse(location)
                if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
                    raise WorkflowLogError("GitHub returned an unsafe log download redirect.") from None
                url = location
                # A signed storage URL is sufficient; never send the GitHub bearer token to it.
                headers = {"User-Agent": "dev-workflow-agent"}
                continue
            if exc.code in (401, 403):
                raise WorkflowLogError(
                    "GitHub denied access to workflow logs. Check that the token has actions:read permission."
                ) from None
            if exc.code == 404:
                raise WorkflowLogError("Workflow run was not found or its logs are unavailable.") from None
            raise WorkflowLogError(f"GitHub log download failed with HTTP {exc.code}.") from None
        except (urllib.error.URLError, TimeoutError) as exc:
            reason = exc.reason if isinstance(exc, urllib.error.URLError) else "timeout"
            raise WorkflowLogError(f"Could not reach GitHub to download workflow logs: {reason}") from None

    raise WorkflowLogError("GitHub log download exceeded the redirect limit.")


def download_run_jobs(repository: str, run_id: str, token: str) -> dict[str, object]:
    """Fetch bounded job and step metadata for a completed workflow run."""
    _validate_request_args(repository, run_id, token)
    url = f"https://api.github.com/repos/{repository}/actions/runs/{run_id}/jobs?per_page=100"
    request = urllib.request.Request(url, headers=_github_headers(token))
    opener = urllib.request.build_opener(_NoRedirectHandler())
    try:
        with opener.open(request, timeout=30) as response:
            payload = response.read(MAX_JOBS_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise WorkflowLogError(
                "GitHub denied access to workflow job details. Check actions:read permission."
            ) from None
        if exc.code == 404:
            raise WorkflowLogError("Workflow run job details were not found.") from None
        if exc.code in _REDIRECT_CODES:
            raise WorkflowLogError("Unexpected redirect while requesting workflow job details.") from None
        raise WorkflowLogError(f"GitHub job metadata request failed with HTTP {exc.code}.") from None
    except (urllib.error.URLError, TimeoutError) as exc:
        reason = exc.reason if isinstance(exc, urllib.error.URLError) else "timeout"
        raise WorkflowLogError(f"Could not retrieve workflow job details: {reason}") from None

    if len(payload) > MAX_JOBS_RESPONSE_BYTES:
        raise WorkflowLogError("Workflow job metadata exceeds the 2 MiB safety limit.")
    try:
        data = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise WorkflowLogError("GitHub returned invalid workflow job metadata.") from None
    if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
        raise WorkflowLogError("GitHub workflow job metadata has an unexpected format.")
    return data


def summarize_failed_jobs(payload: dict[str, object]) -> list[dict[str, object]]:
    """Extract failed job names and failed step names from GitHub's jobs response."""
    jobs = payload.get("jobs")
    if not isinstance(jobs, list):
        raise WorkflowLogError("GitHub workflow job metadata has an unexpected format.")

    summaries: list[dict[str, object]] = []
    for job in jobs:
        if not isinstance(job, dict) or job.get("conclusion") not in {"failure", "timed_out"}:
            continue
        raw_steps = job.get("steps")
        failed_steps = []
        if isinstance(raw_steps, list):
            for step in raw_steps:
                if isinstance(step, dict) and step.get("conclusion") in {"failure", "timed_out"}:
                    failed_steps.append(
                        {
                            "name": _bounded_text(step.get("name")),
                            "number": step.get("number"),
                            "conclusion": step.get("conclusion"),
                        }
                    )
        summaries.append(
            {
                "name": _bounded_text(job.get("name")),
                "conclusion": job.get("conclusion"),
                "url": _bounded_text(job.get("html_url")),
                "failed_steps": failed_steps,
            }
        )
    return summaries


def _bounded_text(value: object, limit: int = 200) -> str:
    """Convert untrusted GitHub labels to bounded, single-line text."""
    if value is None:
        return "unknown"
    return str(value).replace("\r", " ").replace("\n", " ")[:limit]


def add_job_context(report: str, failed_jobs: list[dict[str, object]]) -> str:
    """Prepend a readable failed-job summary to the diagnostic report."""
    lines = ["## GitHub job context", ""]
    if not failed_jobs:
        lines.extend(["GitHub did not report a failed job in the returned job metadata.", ""])
    for job in failed_jobs:
        name = _bounded_text(job.get("name")).replace("`", "'")
        conclusion = _bounded_text(job.get("conclusion"))
        lines.append(f"- Job: `{name}` — `{conclusion}`")
        steps = job.get("failed_steps")
        if isinstance(steps, list) and steps:
            for step in steps:
                if isinstance(step, dict):
                    step_name = _bounded_text(step.get("name")).replace("`", "'")
                    lines.append(f"  - Failed step: `{step_name}`")
        else:
            lines.append("  - No failed step detail was returned.")
    lines.extend(["", "---", ""])
    return "\n".join(lines) + report


def analyze_log_archive(
    archive_bytes: bytes, *, max_findings: int = 50
) -> tuple[list[Finding], list[str]]:
    """Analyze text logs from a ZIP archive without extracting files to disk."""
    if max_findings < 1:
        raise ValueError("max-findings must be at least 1")

    findings: list[Finding] = []
    analyzed_files: list[str] = []
    total_bytes = 0

    try:
        archive = zipfile.ZipFile(BytesIO(archive_bytes))
    except (zipfile.BadZipFile, OSError):
        raise WorkflowLogError("GitHub returned an invalid log archive.") from None

    with archive:
        entries = [item for item in archive.infolist() if not item.is_dir()]
        if len(entries) > MAX_ARCHIVE_ENTRIES:
            raise WorkflowLogError("Workflow log archive contains too many files.")
        for item in entries:
            if not item.filename.lower().endswith((".txt", ".log")):
                continue
            if item.file_size > MAX_SINGLE_LOG_BYTES:
                continue
            total_bytes += item.file_size
            if total_bytes > MAX_TOTAL_LOG_BYTES:
                raise WorkflowLogError("Expanded workflow logs exceed the 40 MiB safety limit.")
            try:
                raw = archive.read(item)
            except (OSError, RuntimeError, zipfile.BadZipFile):
                continue
            log_text = raw.decode("utf-8", errors="replace")
            analyzed_files.append(item.filename)
            for finding in analyze_text(log_text, max_findings=max_findings):
                findings.append(
                    replace(finding, evidence=f"[{item.filename}] {finding.evidence}")
                )
                if len(findings) >= max_findings:
                    return findings, analyzed_files

    return findings, analyzed_files



def build_step_summary(findings: list[Finding], failed_job_count: int) -> str:
    """Build a compact GitHub job summary without embedding untrusted log evidence."""
    lines = [
        "## Dev Workflow Agent",
        "",
        f"- Diagnostic signals: {len(findings)}",
        f"- Failed jobs: {max(0, int(failed_job_count))}",
        "- Analysis mode: read-only; findings are hypotheses, not confirmed root causes.",
        "",
    ]
    if not findings:
        lines.extend([
            "No known failure patterns were detected.",
            "",
            "This is not proof that the workflow is healthy; review the complete logs.",
        ])
    else:
        lines.extend(["### Findings", ""])
        for finding in findings[:10]:
            title = re.sub(r"[^A-Za-z0-9 _().:/-]", "", finding.title)[:120]
            rule_id = re.sub(r"[^a-z0-9-]", "", finding.rule_id.lower())[:80]
            severity = finding.severity.upper()
            if severity not in {"CRITICAL", "HIGH", "MEDIUM", "LOW"}:
                severity = "UNKNOWN"
            line_number = max(0, int(finding.line_number))
            lines.append(f"- **{severity}** — {title} ({rule_id}), log line {line_number}")
        if len(findings) > 10:
            lines.append(f"- … and {len(findings) - 10} additional findings in the report artifact.")
    lines.extend([
        "",
        "Detailed evidence is available in the devworkflow-ci-report artifact.",
        "Secret redaction is best-effort; review reports before sharing.",
        "",
    ])
    return "\n".join(lines)[:32_000]


def write_step_summary(summary_path: str, summary: str) -> bool:
    """Append the bounded, evidence-free summary to GitHub's job summary file."""
    if not summary_path:
        return False
    with Path(summary_path).open("a", encoding="utf-8") as handle:
        handle.write(summary)
        handle.write("\n")
    return True


def main() -> int:
    token = os.environ.get("DEVWORKFLOW_TOKEN", "")
    repository = os.environ.get("DEVWORKFLOW_REPOSITORY", "")
    run_id = os.environ.get("DEVWORKFLOW_RUN_ID", "")
    output_dir = Path(os.environ.get("DEVWORKFLOW_OUTPUT_DIR", "devworkflow-report"))
    try:
        max_findings = int(os.environ.get("DEVWORKFLOW_MAX_FINDINGS", "50"))
        if max_findings < 1:
            raise ValueError("max-findings must be at least 1")
        job_payload = download_run_jobs(repository, run_id, token)
        failed_jobs = summarize_failed_jobs(job_payload)
        archive = download_run_logs(repository, run_id, token)
        findings, analyzed_files = analyze_log_archive(archive, max_findings=max_findings)
        output_dir.mkdir(parents=True, exist_ok=True)
        report = to_markdown(
            findings,
            source=f"{repository} workflow run #{run_id}; analyzed {len(analyzed_files)} log files",
        )
        report = add_job_context(report, failed_jobs)
        (output_dir / "report.md").write_text(report, encoding="utf-8")
        summary_written = write_step_summary(
            os.environ.get("GITHUB_STEP_SUMMARY", ""),
            build_step_summary(findings, len(failed_jobs)),
        )
        (output_dir / "report.json").write_text(to_json(findings), encoding="utf-8")
        (output_dir / "metadata.json").write_text(
            json.dumps(
                {
                    "repository": repository,
                    "run_id": run_id,
                    "analyzed_log_files": analyzed_files,
                    "finding_count": len(findings),
                    "failed_job_count": len(failed_jobs),
                    "failed_jobs": failed_jobs,
                    "mode": "read-only",
                    "step_summary_written": summary_written,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        print(
            f"Dev Workflow Agent analyzed {len(analyzed_files)} log files, "
            f"found {len(findings)} matching signals, and identified {len(failed_jobs)} failed jobs."
        )
        print("Reports are being uploaded as a workflow artifact.")
        return 0
    except (OSError, ValueError, WorkflowLogError) as exc:
        print(f"dev-workflow-agent: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
