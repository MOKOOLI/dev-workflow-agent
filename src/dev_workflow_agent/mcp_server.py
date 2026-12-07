"""Optional local MCP server for coding-agent integrations."""

from __future__ import annotations

import json
from typing import Any

from mcp.server import MCPServer

from dev_workflow_agent.analyzer import analyze_text
from dev_workflow_agent.deployment import analyze_deployment_text, detect_deployment_provider
from dev_workflow_agent.discovery import recommend_assistants
from dev_workflow_agent.failure_memory import FailureMemory
from dev_workflow_agent.patch_validation import validate_unified_diff
from dev_workflow_agent.proposals import build_patch_proposals
from dev_workflow_agent.report import to_json
from dev_workflow_agent.triage import build_triage

MAX_LOG_BYTES = 1024 * 1024
MAX_FINDINGS = 50

server = MCPServer("Dev Workflow Agent")


def _validate_log(log_text: str, max_findings: int) -> None:
    if not isinstance(log_text, str):
        raise ValueError("log_text must be a string.")
    if len(log_text.encode("utf-8")) > MAX_LOG_BYTES:
        raise ValueError("Log input exceeds the 1 MiB MCP tool limit.")
    if not 1 <= max_findings <= MAX_FINDINGS:
        raise ValueError("max_findings must be between 1 and 50.")


def _lookup_findings(findings, provider: str) -> dict[str, Any]:
    """Attach exact-signature historical outcomes without making causal claims."""
    memory = FailureMemory()
    matches: dict[str, Any] = {}
    for finding in findings[:MAX_FINDINGS]:
        result = memory.lookup(
            rule_id=finding.rule_id,
            category=finding.category,
            limit=5,
        )
        if result["total_matches"]:
            matches[finding.rule_id] = {**result, "current_provider": provider}
    return matches



@server.tool()
def recommend_developer_ai(
    query: str = "",
    task: str = "",
    language: str = "",
    framework: str = "",
    limit: int = 5,
) -> dict[str, Any]:
    """Recommend developer AI assistants using local catalog metadata only.

    This tool makes no network or model API calls. Returned links point to
    official provider destinations; provider subscriptions are not included.
    """
    if len(query) > 2000:
        raise ValueError("query must not exceed 2000 characters.")
    if not 1 <= limit <= 10:
        raise ValueError("limit must be between 1 and 10.")
    recommendations = recommend_assistants(
        query,
        task=task or None,
        language=language or None,
        framework=framework or None,
        limit=limit,
    )
    return {
        "count": len(recommendations),
        "recommendations": [
            {
                "id": item.assistant.id,
                "name": item.assistant.name,
                "provider": item.assistant.provider,
                "description": item.assistant.description,
                "url": item.assistant.url,
                "score": item.score,
                "reasons": list(item.reasons),
                "strengths": list(item.assistant.strengths),
                "category": item.assistant.category,
                "best_for": list(item.assistant.best_for),
                "limitations": list(item.assistant.limitations),
                "interfaces": list(item.assistant.interfaces),
                "privacy": item.assistant.privacy,
                "model_control": item.assistant.model_control,
                "open_source": item.assistant.open_source,
                "languages": sorted(item.assistant.languages),
                "frameworks": sorted(item.assistant.frameworks),
                "access": item.assistant.access,
                "pricing": item.assistant.pricing,
                "notes": item.assistant.notes,
            }
            for item in recommendations
        ],
        "method": "local_metadata_matching",
        "uses_external_api": False,
        "provider_subscription_included": False,
    }


@server.tool()
def analyze_ci_log(
    log_text: str, max_findings: int = 25, include_memory: bool = False
) -> dict[str, Any]:
    """Analyze CI log text and return redacted, evidence-backed diagnostic findings."""
    _validate_log(log_text, max_findings)
    findings = analyze_text(log_text, max_findings=max_findings)
    payload = json.loads(to_json(findings))
    if include_memory:
        payload["failure_memory"] = _lookup_findings(findings, "github-actions")
    return payload


@server.tool()
def analyze_deployment_log(
    log_text: str, max_findings: int = 25, include_memory: bool = False
) -> dict[str, Any]:
    """Analyze Vercel, Render, or generic deployment logs with triage and review-only fix plans."""
    _validate_log(log_text, max_findings)
    findings = analyze_deployment_text(log_text, max_findings=max_findings)
    triage = build_triage(findings)
    proposals = build_patch_proposals(findings, triage)
    provider = detect_deployment_provider(log_text)
    result = {
        "schema_version": "1",
        "finding_count": len(findings),
        "findings": [finding.to_dict() for finding in findings],
        "triage": triage,
        "proposals": proposals,
        "limitations": [
            "Findings are heuristic signals, not confirmed root causes.",
            "Priority scores are investigation order, not probabilities.",
            "No repository, deployment, or file changes are performed.",
        ],
    }
    if include_memory:
        result["failure_memory"] = _lookup_findings(findings, provider)
    return result


@server.tool()
def validate_patch_proposal(
    patch_text: str,
    source_files: dict[str, str],
    evidence_linked_paths: list[str],
) -> dict[str, Any]:
    """Validate a supplied unified diff against exact source in memory; never apply it.

    Only pass source for files already linked to diagnostic evidence. The result
    intentionally excludes reconstructed file contents and contains no write action.
    """
    result = validate_unified_diff(patch_text, source_files, evidence_linked_paths)
    return {
        "valid": result["valid"],
        "validated_paths": [item["path"] for item in result["files"]],
        "errors": result["errors"],
        "applied": False,
        "written_to_disk": False,
        "requires_human_approval": True,
    }



@server.tool()
def lookup_failure_memory(
    rule_id: str,
    category: str,
    context_fingerprint: str = "",
    repository: str = "",
    limit: int = 10,
) -> dict[str, Any]:
    """Look up exact recurring failure signatures and previously recorded outcomes.

    The local ledger stores no raw logs. A match is a historical lead, not proof
    of a shared root cause and never an instruction to apply a previous fix.
    """
    return FailureMemory().lookup(
        rule_id=rule_id,
        category=category,
        context_fingerprint=context_fingerprint,
        repository=repository,
        limit=limit,
    )


@server.tool()
def record_failure_outcome(
    rule_id: str,
    category: str,
    provider: str,
    outcome: str,
    repository: str = "",
    context_fingerprint: str = "",
    remediation_summary: str = "",
    fix_commit: str = "",
    evidence_refs: list[str] | None = None,
) -> dict[str, Any]:
    """Record a user-confirmed failure outcome in the local SQLite memory.

    Use verified_fixed only after a human has checked the fix and provide at
    least one HTTPS CI/deployment/test evidence reference. Raw logs are never
    stored; no repository or deployment changes are made.
    """
    return FailureMemory().record(
        rule_id=rule_id,
        category=category,
        provider=provider,
        outcome=outcome,
        repository=repository,
        context_fingerprint=context_fingerprint,
        remediation_summary=remediation_summary,
        fix_commit=fix_commit,
        evidence_refs=evidence_refs,
    )


def main() -> None:
    """Run the local stdio MCP server."""
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
