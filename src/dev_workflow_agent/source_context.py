"""Opt-in, bounded source context retrieval for evidence-linked GitHub files."""

from __future__ import annotations

import base64
import binascii
import re
import urllib.parse
from typing import Any

from dev_workflow_agent.analyzer import redact_secrets
from dev_workflow_agent.providers import ProviderAPIError, _get_json

_REPOSITORY_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_COMMIT_PATTERN = re.compile(r"^[0-9a-fA-F]{7,64}$")
_MAX_FILE_BYTES = 64 * 1024
_MAX_FILES = 5
_MAX_PREVIEW_CHARS = 8_000
_MAX_PREVIEW_LINES = 80


def _validate_path(path: str) -> str:
    """Accept repository-relative POSIX paths only."""
    if (
        not isinstance(path, str)
        or not path
        or len(path) > 500
        or path.startswith("/")
        or "\\" in path
        or "\x00" in path
        or any(part in {"", ".", ".."} for part in path.split("/"))
    ):
        raise ValueError("Source path must be a normalized repository-relative path.")
    return path


def fetch_github_source_context(
    token: str,
    repository: str,
    commit_sha: str,
    paths: list[str],
) -> list[dict[str, Any]]:
    """Fetch small text previews for exact, evidence-linked changed files.

    This is opt-in and read-only. File contents are never executed or turned into
    a patch. Unavailable, binary, and oversized files are reported without failing
    the entire diagnostic report.
    """
    if not _REPOSITORY_PATTERN.fullmatch(repository) or any(
        part in {".", ".."} for part in repository.split("/")
    ):
        raise ValueError("Repository must use the owner/repository format.")
    if not _COMMIT_PATTERN.fullmatch(commit_sha):
        raise ValueError("Invalid Git commit SHA.")

    unique_paths = list(dict.fromkeys(_validate_path(path) for path in paths))[:_MAX_FILES]
    encoded_repo = urllib.parse.quote(repository, safe="/")
    results: list[dict[str, Any]] = []

    for path in unique_paths:
        encoded_path = urllib.parse.quote(path, safe="/")
        try:
            payload = _get_json(
                "https://api.github.com",
                f"/repos/{encoded_repo}/contents/{encoded_path}",
                {"ref": commit_sha},
                token,
            )
            if not isinstance(payload, dict) or payload.get("type") != "file":
                raise ValueError("GitHub did not return a regular file.")
            size = payload.get("size")
            if not isinstance(size, int) or size < 0 or size > _MAX_FILE_BYTES:
                raise ValueError("File exceeds the 64 KiB source-context limit.")
            encoded = payload.get("content")
            if payload.get("encoding") != "base64" or not isinstance(encoded, str):
                raise ValueError("GitHub did not return base64 file content.")
            try:
                raw = base64.b64decode(encoded, validate=True)
            except (binascii.Error, ValueError):
                raise ValueError("GitHub returned invalid base64 file content.") from None
            if len(raw) > _MAX_FILE_BYTES:
                raise ValueError("File exceeds the 64 KiB source-context limit.")
            source = raw.decode("utf-8")
            safe_lines = redact_secrets(source).splitlines()
            preview = "\n".join(safe_lines[:_MAX_PREVIEW_LINES])[:_MAX_PREVIEW_CHARS]
            results.append(
                {
                    "path": path,
                    "status": "available",
                    "commit_sha": commit_sha,
                    "preview": preview,
                    "preview_lines": min(len(safe_lines), _MAX_PREVIEW_LINES),
                    "truncated": len(safe_lines) > _MAX_PREVIEW_LINES
                    or len("\n".join(safe_lines[:_MAX_PREVIEW_LINES])) > _MAX_PREVIEW_CHARS,
                    "redaction_applied": preview != source[:_MAX_PREVIEW_CHARS],
                    "patch_generated": False,
                }
            )
        except ProviderAPIError:
            results.append(
                {
                    "path": path,
                    "status": "unavailable",
                    "reason": "GitHub could not provide this source file with the current access.",
                    "patch_generated": False,
                }
            )
        except ValueError:
            results.append(
                {
                    "path": path,
                    "status": "unavailable",
                    "reason": "File is not eligible for bounded UTF-8 source preview.",
                    "patch_generated": False,
                }
            )
    return results


def source_context_to_markdown(items: list[dict[str, Any]]) -> str:
    """Render bounded source previews with explicit non-patch semantics."""
    if not items:
        return ""
    lines = ["", "## Optional source context", ""]
    lines.append(
        "Read-only previews of files named by exact diagnostic evidence. "
        "These are context only, not proposed edits."
    )
    for item in items:
        lines.extend(["", f"### {item['path']}", ""])
        if item.get("status") != "available":
            lines.append(f"- Source unavailable: {item.get('reason', 'not accessible')}")
            continue
        lines.append(f"- Commit: {item['commit_sha']}")
        lines.append(f"- Preview lines: {item['preview_lines']}")
        lines.append(f"- Truncated: {'yes' if item['truncated'] else 'no'}")
        lines.append("")
        lines.extend(f"    {line}" if line else "    " for line in item["preview"].splitlines())
    return "\n".join(lines)



def fetch_github_source_files(
    token: str,
    repository: str,
    commit_sha: str,
    paths: list[str],
) -> dict[str, str]:
    """Fetch exact, bounded UTF-8 source for in-memory patch validation only.

    The returned source must stay in memory and must never be included in reports.
    Any unavailable or oversized candidate fails the operation closed.
    """
    if not _REPOSITORY_PATTERN.fullmatch(repository) or any(
        part in {".", ".."} for part in repository.split("/")
    ):
        raise ValueError("Repository must use the owner/repository format.")
    if not _COMMIT_PATTERN.fullmatch(commit_sha):
        raise ValueError("Invalid Git commit SHA.")

    unique_paths = list(dict.fromkeys(_validate_path(path) for path in paths))
    if len(unique_paths) > _MAX_FILES:
        raise ValueError("At most five evidence-linked files can be validated.")
    encoded_repo = urllib.parse.quote(repository, safe="/")
    source_files: dict[str, str] = {}

    for path in unique_paths:
        encoded_path = urllib.parse.quote(path, safe="/")
        try:
            payload = _get_json(
                "https://api.github.com",
                f"/repos/{encoded_repo}/contents/{encoded_path}",
                {"ref": commit_sha},
                token,
            )
            if not isinstance(payload, dict) or payload.get("type") != "file":
                raise ValueError("GitHub did not return a regular file.")
            size = payload.get("size")
            if not isinstance(size, int) or size < 0 or size > _MAX_FILE_BYTES:
                raise ValueError("Source file exceeds the 64 KiB validation limit.")
            encoded = payload.get("content")
            if payload.get("encoding") != "base64" or not isinstance(encoded, str):
                raise ValueError("GitHub did not return base64 source content.")
            try:
                raw = base64.b64decode(encoded, validate=True)
            except (binascii.Error, ValueError):
                raise ValueError("GitHub returned invalid base64 source content.") from None
            if len(raw) > _MAX_FILE_BYTES:
                raise ValueError("Source file exceeds the 64 KiB validation limit.")
            source_files[path] = raw.decode("utf-8")
        except (ProviderAPIError, UnicodeDecodeError) as exc:
            raise ValueError(
                f"Exact source for {path} is unavailable at the deployment commit."
            ) from exc
    return source_files
