"""Safe, review-only remediation proposals derived from diagnostic findings."""

from __future__ import annotations

from typing import Any

from dev_workflow_agent.analyzer import Finding

_CHECKS = {
    "typescript-error": [
        "Open the exact compiler diagnostic and inspect the surrounding type definitions.",
        "Run the project's TypeScript check using its documented script.",
        "Add or update a focused regression test for the affected behavior.",
    ],
    "python-missing-module": [
        "Verify the import name against the installed distribution name.",
        "Check the dependency manifest and lockfile used by the failing environment.",
        "Re-run dependency installation and the failing test in a clean environment.",
    ],
    "npm-lockfile-mismatch": [
        "Use the repository's declared package manager and version.",
        "Regenerate the lockfile without changing unrelated dependencies.",
        "Run a clean install and the production build.",
    ],
    "python-syntax-error": [
        "Inspect the exact file and line in the traceback.",
        "Run the formatter or parser on the affected module.",
        "Run the focused test suite and full CI checks.",
    ],
    "render-health-check": [
        "Verify the configured health-check path and expected HTTP status.",
        "Confirm the application binds to the platform-provided port.",
        "Reproduce the health check against a staging deployment.",
    ],
    "vercel-output-directory": [
        "Compare the configured output directory with the framework build output.",
        "Run the production build locally using the same build command.",
        "Verify the output directory exists before changing deployment settings.",
    ],
}


def build_patch_proposals(
    findings: list[Finding],
    triage: dict[str, Any],
) -> list[dict[str, Any]]:
    """Create review plans; never fabricate a diff without source context."""
    ranked = {
        item["rule_id"]: item for item in triage.get("ranked_findings", [])
    }
    proposals: list[dict[str, Any]] = []
    for finding in findings:
        ranked_item = ranked.get(finding.rule_id, {})
        paths = ranked_item.get("related_changed_files", [])
        checks = _CHECKS.get(
            finding.rule_id,
            [
                finding.explanation,
                "Inspect the surrounding source and configuration before editing.",
                "Run the smallest relevant test, then the full CI workflow.",
            ],
        )
        proposals.append(
            {
                "proposal_id": f"review-{finding.rule_id}-{finding.line_number}",
                "rule_id": finding.rule_id,
                "title": f"Review remediation for: {finding.title}",
                "priority": ranked_item.get("priority", "unranked"),
                "priority_score": ranked_item.get("priority_score"),
                "evidence": finding.evidence,
                "evidence_line": finding.line_number,
                "candidate_files": paths,
                "recommended_checks": checks,
                "patch_available": False,
                "patch_unavailable_reason": (
                    "A source checkout and exact file contents are required to create a "
                    "grounded diff; log evidence alone is insufficient."
                ),
                "requires_human_approval": True,
                "auto_apply": False,
                "auto_commit": False,
                "auto_merge": False,
            }
        )
    return proposals


def proposals_to_markdown(proposals: list[dict[str, Any]]) -> str:
    lines = ["", "## Safe remediation proposals", ""]
    if not proposals:
        return "\\n".join(lines + ["No remediation proposals were generated."])
    for index, proposal in enumerate(proposals, start=1):
        lines.extend(
            [
                f"### {index}. {proposal['title']}",
                "",
                f"- **Priority:** {proposal['priority']}",
                f"- **Evidence line:** {proposal['evidence_line']}",
                f"- **Candidate files:** {', '.join(proposal['candidate_files']) if proposal['candidate_files'] else 'not established'}",
                "- **Patch:** not generated; source context is required",
                "- **Approval:** required; no automatic changes are made",
                "",
                "**Recommended validation**",
            ]
        )
        lines.extend(f"- {check}" for check in proposal["recommended_checks"])
        lines.append("")
    return "\\n".join(lines)
