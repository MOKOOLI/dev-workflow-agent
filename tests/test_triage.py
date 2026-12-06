from dev_workflow_agent.analyzer import Finding
from dev_workflow_agent.triage import build_triage, triage_to_markdown


def finding(*, evidence: str, severity: str = "high", confidence: str = "high", line: int = 4):
    return Finding(
        rule_id="typescript-error",
        title="TypeScript compilation error",
        category="code",
        severity=severity,
        confidence=confidence,
        explanation="Inspect the compiler location.",
        evidence=evidence,
        line_number=line,
    )


def test_changed_file_evidence_raises_priority_and_is_explicitly_linked():
    triage = build_triage(
        [finding(evidence="src/components/Alert.tsx:12: Property missing")],
        [{"filename": "src/components/Alert.tsx"}],
        [{"status": "completed", "conclusion": "failure"}],
    )
    item = triage["ranked_findings"][0]
    assert item["priority_score"] == 85
    assert item["priority"] == "high"
    assert item["related_changed_files"] == ["src/components/Alert.tsx"]
    assert triage["workflow_signal"] == "failure"


def test_does_not_link_changed_file_when_path_is_absent_from_evidence():
    triage = build_triage(
        [finding(evidence="Type error: incompatible property")],
        [{"filename": "src/unrelated.ts"}],
        [],
    )
    item = triage["ranked_findings"][0]
    assert item["related_changed_files"] == []
    assert item["priority_score"] == 60
    assert triage["workflow_signal"] == "unknown"


def test_rank_order_is_deterministic_and_markdown_states_limitations():
    findings = [
        finding(evidence="generic compiler error", severity="medium", confidence="low", line=9),
        finding(evidence="src/app.ts:2: type mismatch", line=2),
    ]
    triage = build_triage(findings, [{"filename": "src/app.ts"}], [])
    assert triage["ranked_findings"][0]["line_number"] == 2
    markdown = triage_to_markdown(triage)
    assert "Evidence-ranked triage" in markdown
    assert "not probabilities of root cause" in markdown


def test_workflow_signal_is_success_only_when_all_runs_completed_successfully():
    triage = build_triage(
        [],
        [],
        [
            {"status": "completed", "conclusion": "success"},
            {"status": "completed", "conclusion": "success"},
        ],
    )
    assert triage["workflow_signal"] == "success"
