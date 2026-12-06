from dev_workflow_agent.analyzer import Finding
from dev_workflow_agent.proposals import build_patch_proposals, proposals_to_markdown


def make_finding(rule_id="typescript-error"):
    return Finding(
        rule_id=rule_id,
        title="TypeScript compilation error",
        category="code",
        severity="high",
        confidence="high",
        explanation="Inspect the compiler location.",
        evidence="src/app.ts:10: error TS2322",
        line_number=10,
    )


def test_proposal_is_review_only_and_links_only_triaged_files():
    finding = make_finding()
    triage = {
        "ranked_findings": [{
            "rule_id": finding.rule_id,
            "priority": "high",
            "priority_score": 85,
            "related_changed_files": ["src/app.ts"],
        }]
    }
    proposal = build_patch_proposals([finding], triage)[0]
    assert proposal["candidate_files"] == ["src/app.ts"]
    assert proposal["patch_available"] is False
    assert proposal["requires_human_approval"] is True
    assert proposal["auto_apply"] is False
    assert proposal["auto_commit"] is False
    assert proposal["auto_merge"] is False


def test_proposal_does_not_invent_file_path_or_diff():
    proposal = build_patch_proposals([make_finding()], {"ranked_findings": []})[0]
    assert proposal["candidate_files"] == []
    assert proposal["patch_available"] is False
    assert "source checkout" in proposal["patch_unavailable_reason"]


def test_markdown_explains_review_and_validation():
    proposal = build_patch_proposals([make_finding()], {"ranked_findings": []})
    markdown = proposals_to_markdown(proposal)
    assert "Safe remediation proposals" in markdown
    assert "no automatic changes" in markdown
    assert "TypeScript check" in markdown
