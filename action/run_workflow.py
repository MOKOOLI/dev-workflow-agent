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


def download_run_logs(repository: str, run_id: str, token: str) -> bytes:
    """Download a workflow log ZIP without forwarding the API token to redirect hosts."""
    if not _REPOSITORY_PATTERN.fullmatch(repository):
        raise ValueError("repository must use owner/name format")
    if not run_id.isdigit():
        raise ValueError("run-id must be a numeric GitHub Actions run ID")
    if not token:
        raise ValueError("github-token is required")

    url = f"https://api.github.com/repos/{repository}/actions/runs/{run_id}/logs"
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "dev-workflow-agent",
    }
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


def main() -> int:
    token = os.environ.get("DEVWORKFLOW_TOKEN", "")
    repository = os.environ.get("DEVWORKFLOW_REPOSITORY", "")
    run_id = os.environ.get("DEVWORKFLOW_RUN_ID", "")
    output_dir = Path(os.environ.get("DEVWORKFLOW_OUTPUT_DIR", "devworkflow-report"))
    try:
        max_findings = int(os.environ.get("DEVWORKFLOW_MAX_FINDINGS", "50"))
        if max_findings < 1:
            raise ValueError("max-findings must be at least 1")
        archive = download_run_logs(repository, run_id, token)
        findings, analyzed_files = analyze_log_archive(archive, max_findings=max_findings)
        output_dir.mkdir(parents=True, exist_ok=True)
        report = to_markdown(
            findings,
            source=f"{repository} workflow run #{run_id}; analyzed {len(analyzed_files)} log files",
        )
        (output_dir / "report.md").write_text(report, encoding="utf-8")
        (output_dir / "report.json").write_text(to_json(findings), encoding="utf-8")
        (output_dir / "metadata.json").write_text(
            json.dumps(
                {
                    "repository": repository,
                    "run_id": run_id,
                    "analyzed_log_files": analyzed_files,
                    "finding_count": len(findings),
                    "mode": "read-only",
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        print(
            f"Dev Workflow Agent analyzed {len(analyzed_files)} log files "
            f"and found {len(findings)} matching signals."
        )
        print("Reports are being uploaded as a workflow artifact.")
        return 0
    except (OSError, ValueError, WorkflowLogError) as exc:
        print(f"dev-workflow-agent: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
