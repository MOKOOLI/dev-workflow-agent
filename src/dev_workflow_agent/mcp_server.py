"""Optional local MCP server for coding-agent integrations."""

from __future__ import annotations

import json
from typing import Any

from mcp.server import MCPServer

from dev_workflow_agent.analyzer import analyze_text
from dev_workflow_agent.deployment import analyze_deployment_text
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


@server.tool()
def analyze_ci_log(log_text: str, max_findings: int = 25) -> dict[str, Any]:
    """Analyze CI log text and return redacted, evidence-backed diagnostic findings."""
    _validate_log(log_text, max_findings)
    findings = analyze_text(log_text, max_findings=max_findings)
    return json.loads(to_json(findings))


@server.tool()
def analyze_deployment_log(log_text: str, max_findings: int = 25) -> dict[str, Any]:
    """Analyze Vercel, Render, or generic deployment logs with triage and review-only fix plans."""
    _validate_log(log_text, max_findings)
    findings = analyze_deployment_text(log_text, max_findings=max_findings)
    triage = build_triage(findings)
    proposals = build_patch_proposals(findings, triage)
    return {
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
