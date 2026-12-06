"""Read-only GitHub commit and workflow context for deployment correlation."""

from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass
from typing import Any

from dev_workflow_agent.providers import _get_json

_REPOSITORY_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_COMMIT_PATTERN = re.compile(r"^[0-9a-fA-F]{7,64}$")


@dataclass(frozen=True)
class GitHubCommitContext:
    """CI workflow outcomes and changed-file summary for one commit."""

    repository: str
    commit_sha: str
    workflow_runs: list[dict[str, Any]]
    changed_files: list[dict[str, Any]]
    total_changed_files: int


def fetch_github_commit_context(
    token: str,
    repository: str,
    commit_sha: str,
    *,
    run_limit: int = 10,
    file_limit: int = 50,
) -> GitHubCommitContext:
    """Fetch read-only workflow and changed-file context for a deployment commit."""
    if (
        not _REPOSITORY_PATTERN.fullmatch(repository)
        or any(part in {".", ".."} for part in repository.split("/"))
    ):
        raise ValueError("Repository must use the owner/repository format.")
    if not _COMMIT_PATTERN.fullmatch(commit_sha):
        raise ValueError("Invalid Git commit SHA.")
    if not 1 <= run_limit <= 50:
        raise ValueError("run_limit must be between 1 and 50")
    if not 1 <= file_limit <= 100:
        raise ValueError("file_limit must be between 1 and 100")

    encoded_repo = urllib.parse.quote(repository, safe="/")
    encoded_sha = urllib.parse.quote(commit_sha, safe="")
    runs_payload = _get_json(
        "https://api.github.com",
        f"/repos/{encoded_repo}/actions/runs",
        {"head_sha": commit_sha, "per_page": run_limit},
        token,
    )
    if not isinstance(runs_payload, dict) or not isinstance(runs_payload.get("workflow_runs"), list):
        raise ValueError("GitHub Actions response had an unexpected format.")

    workflow_runs: list[dict[str, Any]] = []
    for run in runs_payload["workflow_runs"]:
        if not isinstance(run, dict):
            continue
        workflow_runs.append(
            {
                "name": run.get("name") if isinstance(run.get("name"), str) else "Workflow",
                "status": run.get("status") if isinstance(run.get("status"), str) else "unknown",
                "conclusion": (
                    run.get("conclusion") if isinstance(run.get("conclusion"), str) else None
                ),
                "html_url": run.get("html_url") if isinstance(run.get("html_url"), str) else None,
                "created_at": run.get("created_at") if isinstance(run.get("created_at"), str) else None,
            }
        )

    commit_payload = _get_json(
        "https://api.github.com",
        f"/repos/{encoded_repo}/commits/{encoded_sha}",
        {},
        token,
    )
    raw_files = commit_payload.get("files", []) if isinstance(commit_payload, dict) else []
    if not isinstance(raw_files, list):
        raise ValueError("GitHub commit response had an unexpected file list.")

    changed_files: list[dict[str, Any]] = []
    for item in raw_files[:file_limit]:
        if not isinstance(item, dict):
            continue
        filename = item.get("filename")
        if not isinstance(filename, str):
            continue
        changed_files.append(
            {
                "filename": filename[:500],
                "status": item.get("status") if isinstance(item.get("status"), str) else "modified",
                "additions": item.get("additions") if isinstance(item.get("additions"), int) else 0,
                "deletions": item.get("deletions") if isinstance(item.get("deletions"), int) else 0,
                "changes": item.get("changes") if isinstance(item.get("changes"), int) else 0,
            }
        )

    return GitHubCommitContext(
        repository=repository,
        commit_sha=commit_sha,
        workflow_runs=workflow_runs,
        changed_files=changed_files,
        total_changed_files=len(raw_files),
    )
