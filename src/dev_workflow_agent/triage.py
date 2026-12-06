"""Deterministic evidence ranking across deployment logs and commit metadata."""

from __future__ import annotations

from typing import Any

from dev_workflow_agent.analyzer import Finding

_SEVERITY_SCORE = {"critical": 50, "high": 40, "medium": 25, "low": 10}
_CONFIDENCE_SCORE = {"high": 20, "medium": 12, "low": 5}


def build_triage(
    findings: list[Finding],
    changed_files: list[dict[str, Any]] | None = None,
    workflow_runs: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Rank findings without claiming that temporal correlation proves causation."""
    changed_files = changed_files or []
    workflow_runs = workflow_runs or []
    safe_files = [
        item
        for item in changed_files
        if isinstance(item, dict) and isinstance(item.get("filename"), str)
    ]
    failed_runs = [
        run for run in workflow_runs
        if isinstance(run, dict) and run.get("conclusion") in {"failure", "timed_out", "cancelled"}
    ]
    completed_runs = [
        run for run in workflow_runs
        if isinstance(run, dict) and run.get("status") == "completed"
    ]

    ranked: list[dict[str, Any]] = []
    for finding in findings:
        evidence = finding.evidence.replace("\\", "/")
        related_files = [
            item["filename"]
            for item in safe_files
            if item["filename"].replace("\\", "/") in evidence
        ]
        score = _SEVERITY_SCORE.get(finding.severity, 10)
        score += _CONFIDENCE_SCORE.get(finding.confidence, 5)
        rationale = [
            f"{finding.severity} severity signal",
            f"{finding.confidence} diagnostic confidence",
        ]
        if related_files:
            score += 25
            rationale.append("log evidence names a file changed by the deployment commit")
        priority = "high" if score >= 70 else "medium" if score >= 45 else "low"
        ranked.append(
            {
                **finding.to_dict(),
                "priority_score": min(score, 100),
                "priority": priority,
                "related_changed_files": related_files,
                "ranking_rationale": rationale,
            }
        )

    ranked.sort(key=lambda item: (-item["priority_score"], item["line_number"], item["rule_id"]))
    workflow_signal = (
        "failure" if failed_runs else
        "success" if completed_runs and len(completed_runs) == len(workflow_runs) else
        "in_progress" if workflow_runs else
        "unknown"
    )
    return {
        "workflow_signal": workflow_signal,
        "failed_workflow_count": len(failed_runs),
        "changed_file_count": len(safe_files),
        "ranked_findings": ranked,
        "limitations": [
            "A failed workflow on the same commit is contextual evidence, not proof that it caused the deployment failure.",
            "A changed file is linked only when its path appears in the matched log evidence.",
            "Priority scores order investigation work; they are not probabilities of root cause.",
        ],
    }


def triage_to_markdown(triage: dict[str, Any]) -> str:
    """Render a concise, injection-resistant triage section."""
    lines = [
        "",
        "## Evidence-ranked triage",
        "",
        f"- **CI signal for this commit:** {triage['workflow_signal']}",
        f"- **Failed workflow runs:** {triage['failed_workflow_count']}",
        f"- **Changed files inspected:** {triage['changed_file_count']}",
        "",
    ]
    ranked = triage["ranked_findings"]
    if not ranked:
        lines.append("No known findings were available to rank.")
    else:
        for index, item in enumerate(ranked, start=1):
            title = str(item["title"]).replace("\n", " ")[:160]
            lines.extend(
                [
                    f"### {index}. {title}",
                    "",
                    f"- **Priority:** {item['priority']} ({item['priority_score']}/100)",
                    f"- **Evidence line:** {item['line_number']}",
                ]
            )
            if item["related_changed_files"]:
                for filename in item["related_changed_files"]:
                    safe_name = str(filename).replace("\n", " ").replace("`", "'")[:300]
                    lines.append(f"- **Changed file named in evidence:** `{safe_name}`")
            else:
                lines.append("- **Changed-file link:** none established from this log line")
            lines.append("")
    lines.extend(["### Interpretation limits", ""])
    lines.extend(f"- {note}" for note in triage["limitations"])
    return "\n".join(lines)
