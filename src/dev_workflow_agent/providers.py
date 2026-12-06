"""Read-only Vercel and Render deployment log retrieval."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

_MAX_RESPONSE_BYTES = 10 * 1024 * 1024
_TIMEOUT_SECONDS = 20
_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,200}$")


class ProviderAPIError(RuntimeError):
    """A safe, non-secret-bearing provider API error."""


@dataclass(frozen=True)
class DeploymentLogBundle:
    """Normalized deployment metadata and log text from a provider."""

    provider: str
    deployment_id: str
    status: str
    source: str
    commit_sha: str | None
    commit_message: str | None
    log_text: str


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        """Refuse redirects so bearer credentials cannot cross origins."""
        return None


def _validate_id(value: str, label: str) -> str:
    if not _ID_PATTERN.fullmatch(value):
        raise ValueError(f"Invalid {label}.")
    return value


def _get_json(
    base_url: str,
    path: str,
    params: dict[str, str | int | list[str]],
    token: str,
) -> Any:
    if not token.strip():
        raise ValueError("A provider API token is required.")
    query = urllib.parse.urlencode(params, doseq=True)
    url = f"{base_url}{path}?{query}" if query else f"{base_url}{path}"
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "Authorization": f"Bearer {token}",
            "User-Agent": "dev-workflow-agent/0.1",
        },
        method="GET",
    )
    opener = urllib.request.build_opener(_NoRedirectHandler())
    try:
        with opener.open(request, timeout=_TIMEOUT_SECONDS) as response:
            payload = response.read(_MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        if 300 <= exc.code < 400:
            raise ProviderAPIError("Provider API redirect refused for credential safety.") from None
        if exc.code in (401, 403):
            raise ProviderAPIError(
                f"Provider API authorization failed (HTTP {exc.code}); check token and read permissions."
            ) from None
        if exc.code == 404:
            raise ProviderAPIError("Provider resource was not found or is not accessible.") from None
        if exc.code == 429:
            raise ProviderAPIError("Provider API rate limit reached; retry later.") from None
        raise ProviderAPIError(f"Provider API request failed (HTTP {exc.code}).") from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ProviderAPIError("Could not reach the provider API.") from None

    if len(payload) > _MAX_RESPONSE_BYTES:
        raise ProviderAPIError("Provider API response exceeded the 10 MB safety limit.")
    try:
        return json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ProviderAPIError("Provider API returned an invalid JSON response.") from None


def _extract_log_lines(payload: Any) -> list[str]:
    if isinstance(payload, dict):
        entries = payload.get("events") or payload.get("logs") or payload.get("data") or []
    else:
        entries = payload
    if not isinstance(entries, list):
        raise ProviderAPIError("Provider log response had an unexpected format.")

    lines: list[str] = []
    for entry in entries:
        if isinstance(entry, str):
            lines.append(entry)
            continue
        if not isinstance(entry, dict):
            continue
        message = (
            entry.get("text")
            or entry.get("message")
            or entry.get("log")
            or entry.get("output")
        )
        if isinstance(message, str) and message:
            lines.append(message)
    return lines


def fetch_vercel_failed_deployment(
    token: str,
    project_id: str,
    team_id: str,
    *,
    limit: int = 5,
) -> DeploymentLogBundle:
    """Fetch the newest failed Vercel deployment and its build events."""
    _validate_id(project_id, "Vercel project ID")
    _validate_id(team_id, "Vercel team ID")
    if not 1 <= limit <= 20:
        raise ValueError("limit must be between 1 and 20")

    deployments = _get_json(
        "https://api.vercel.com",
        "/v7/deployments",
        {"projectId": project_id, "teamId": team_id, "state": "ERROR", "limit": limit},
        token,
    )
    if not isinstance(deployments, dict) or not isinstance(deployments.get("deployments"), list):
        raise ProviderAPIError("Vercel deployment response had an unexpected format.")
    candidates = deployments["deployments"]
    if not candidates:
        raise ProviderAPIError(f"No failed Vercel deployments found in the latest {limit} results.")

    deployment = candidates[0]
    if not isinstance(deployment, dict):
        raise ProviderAPIError("Vercel deployment record had an unexpected format.")
    deployment_id = deployment.get("id")
    if not isinstance(deployment_id, str):
        raise ProviderAPIError("Vercel deployment record did not include an ID.")
    _validate_id(deployment_id, "Vercel deployment ID")

    events = _get_json(
        "https://api.vercel.com",
        f"/v3/deployments/{urllib.parse.quote(deployment_id, safe='')}/events",
        {"builds": 1, "limit": 200, "teamId": team_id},
        token,
    )
    lines = _extract_log_lines(events)
    meta = deployment.get("meta") if isinstance(deployment.get("meta"), dict) else {}
    return DeploymentLogBundle(
        provider="vercel",
        deployment_id=deployment_id,
        status=str(deployment.get("state") or "unknown"),
        source=str(deployment.get("url") or deployment_id),
        commit_sha=meta.get("githubCommitSha") if isinstance(meta.get("githubCommitSha"), str) else None,
        commit_message=meta.get("githubCommitMessage") if isinstance(meta.get("githubCommitMessage"), str) else None,
        log_text="\n".join(lines),
    )


def _render_timestamp(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _render_event_entries(payload: Any) -> list[dict[str, Any]]:
    """Normalize Render's cursor-wrapped and direct event response shapes."""
    entries = payload.get("events", payload.get("data", [])) if isinstance(payload, dict) else payload
    if not isinstance(entries, list):
        raise ProviderAPIError("Render event response had an unexpected format.")
    normalized: list[dict[str, Any]] = []
    for item in entries:
        if not isinstance(item, dict):
            continue
        event = item.get("event", item)
        if isinstance(event, dict):
            normalized.append(event)
    return normalized


def _find_render_build_id(
    events: list[dict[str, Any]], deployment_id: str, commit_sha: str | None
) -> str | None:
    """Find a build ID from deployment-linked event metadata when the deploy omits it."""
    for event in events:
        details = event.get("details")
        if not isinstance(details, dict):
            continue
        build_id = details.get("buildId")
        if not isinstance(build_id, str) or not build_id:
            continue
        if details.get("deployId") == deployment_id:
            return build_id
        trigger = details.get("trigger")
        if commit_sha and isinstance(trigger, dict) and trigger.get("newCommit") == commit_sha:
            return build_id
    return None


def _render_event_lines(events: list[dict[str, Any]]) -> list[str]:
    """Keep only bounded status metadata from Render events."""
    lines: list[str] = []
    for event in events:
        event_type = event.get("type")
        details = event.get("details")
        if not isinstance(event_type, str):
            continue
        if not isinstance(details, dict):
            lines.append(f"Render event {event_type}")
            continue
        statuses = [
            f"{key}={details[key]}"
            for key in ("buildStatus", "deployStatus", "status")
            if isinstance(details.get(key), (str, int))
        ]
        suffix = f": {', '.join(statuses)}" if statuses else ""
        lines.append(f"Render event {event_type}{suffix}")
    return lines


def fetch_render_latest_deployment(
    token: str,
    service_id: str,
    owner_id: str,
    *,
    limit: int = 5,
) -> DeploymentLogBundle:
    """Fetch the newest failed Render deployment (or latest deployment) and build logs."""
    _validate_id(service_id, "Render service ID")
    _validate_id(owner_id, "Render workspace ID")
    if not 1 <= limit <= 20:
        raise ValueError("limit must be between 1 and 20")

    deploy_payload = _get_json(
        "https://api.render.com",
        f"/v1/services/{urllib.parse.quote(service_id, safe='')}/deploys",
        {"limit": limit},
        token,
    )
    if not isinstance(deploy_payload, list):
        raise ProviderAPIError("Render deploy response had an unexpected format.")
    deploys = [
        item.get("deploy", item)
        for item in deploy_payload
        if isinstance(item, dict) and isinstance(item.get("deploy", item), dict)
    ]
    if not deploys:
        raise ProviderAPIError(f"No Render deployments found in the latest {limit} results.")

    failed_statuses = {"build_failed", "update_failed", "pre_deploy_failed"}
    deployment = next(
        (item for item in deploys if str(item.get("status", "")).lower() in failed_statuses),
        deploys[0],
    )
    deployment_id = deployment.get("id")
    if not isinstance(deployment_id, str):
        raise ProviderAPIError("Render deployment record did not include an ID.")
    _validate_id(deployment_id, "Render deployment ID")

    commit = deployment.get("commit") if isinstance(deployment.get("commit"), dict) else {}
    commit_sha = commit.get("id") if isinstance(commit.get("id"), str) else None

    event_payload = _get_json(
        "https://api.render.com",
        f"/v1/services/{urllib.parse.quote(service_id, safe='')}/events",
        {"limit": 50},
        token,
    )
    events = _render_event_entries(event_payload)
    build_id = deployment.get("buildId")
    if not isinstance(build_id, str) or not build_id:
        build_id = _find_render_build_id(events, deployment_id, commit_sha)

    params: dict[str, str | int | list[str]] = {
        "ownerId": owner_id,
        "resource": [service_id],
        "limit": 100,
    }
    if isinstance(build_id, str) and build_id:
        params["build"] = [build_id]
    start_time = _render_timestamp(deployment.get("createdAt"))
    end_time = _render_timestamp(deployment.get("finishedAt"))
    if start_time:
        params["startTime"] = start_time
    if end_time:
        params["endTime"] = end_time
    log_payload = _get_json("https://api.render.com", "/v1/logs", params, token)
    log_lines = _extract_log_lines(log_payload)
    log_lines.extend(_render_event_lines(events))

    return DeploymentLogBundle(
        provider="render",
        deployment_id=deployment_id,
        status=str(deployment.get("status") or "unknown"),
        source=service_id,
        commit_sha=commit_sha,
        commit_message=commit.get("message") if isinstance(commit.get("message"), str) else None,
        log_text="\n".join(log_lines),
    )



def _validate_expected_commit(commit_sha: str) -> str:
    if not isinstance(commit_sha, str) or not re.fullmatch(r"[0-9a-fA-F]{40,64}", commit_sha):
        raise ValueError("Expected commit must be a full 40- to 64-character Git SHA.")
    return commit_sha.lower()


def verify_vercel_deployment(
    token: str,
    deployment_id: str,
    team_id: str,
    expected_commit_sha: str,
) -> dict[str, Any]:
    """Verify a Vercel deployment's ready state and Git commit via its API."""
    _validate_id(deployment_id, "Vercel deployment ID")
    _validate_id(team_id, "Vercel team ID")
    expected = _validate_expected_commit(expected_commit_sha)
    payload = _get_json(
        "https://api.vercel.com",
        f"/v13/deployments/{urllib.parse.quote(deployment_id, safe='')}",
        {"teamId": team_id},
        token,
    )
    if not isinstance(payload, dict):
        raise ProviderAPIError("Vercel deployment response had an unexpected format.")
    actual_id = payload.get("id") or payload.get("uid")
    if actual_id != deployment_id:
        raise ProviderAPIError("Vercel API returned a different deployment ID.")
    meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
    git_source = payload.get("gitSource") if isinstance(payload.get("gitSource"), dict) else {}
    actual_commit = meta.get("githubCommitSha") or git_source.get("sha")
    if not isinstance(actual_commit, str) or actual_commit.lower() != expected:
        raise ProviderAPIError("Vercel deployment commit does not match the recovery commit.")
    state = payload.get("readyState")
    if state != "READY":
        raise ProviderAPIError(f"Vercel deployment is not READY; observed state={state!r}.")
    return {
        "provider": "vercel",
        "deployment_id": deployment_id,
        "status": "ready",
        "commit_sha": expected,
        "verified": True,
        "verified_by": "vercel_api",
        "team_id": team_id,
        "observed_at": datetime.now(UTC).isoformat(),
    }


def verify_render_deployment(
    token: str,
    service_id: str,
    deployment_id: str,
    expected_commit_sha: str,
) -> dict[str, Any]:
    """Verify a Render deployment's live state and Git commit via its API."""
    _validate_id(service_id, "Render service ID")
    _validate_id(deployment_id, "Render deployment ID")
    expected = _validate_expected_commit(expected_commit_sha)
    payload = _get_json(
        "https://api.render.com",
        f"/v1/services/{urllib.parse.quote(service_id, safe='')}/deploys/{urllib.parse.quote(deployment_id, safe='')}",
        {},
        token,
    )
    if isinstance(payload, dict) and isinstance(payload.get("deploy"), dict):
        payload = payload["deploy"]
    if not isinstance(payload, dict):
        raise ProviderAPIError("Render deployment response had an unexpected format.")
    if payload.get("id") != deployment_id:
        raise ProviderAPIError("Render API returned a different deployment ID.")
    commit = payload.get("commit") if isinstance(payload.get("commit"), dict) else {}
    actual_commit = commit.get("id")
    if not isinstance(actual_commit, str) or actual_commit.lower() != expected:
        raise ProviderAPIError("Render deployment commit does not match the recovery commit.")
    status = payload.get("status")
    if status != "live":
        raise ProviderAPIError(f"Render deployment is not live; observed status={status!r}.")
    return {
        "provider": "render",
        "deployment_id": deployment_id,
        "service_id": service_id,
        "status": "live",
        "commit_sha": expected,
        "verified": True,
        "verified_by": "render_api",
        "observed_at": datetime.now(UTC).isoformat(),
    }
