# Cross-provider failure memory

Dev Workflow Agent can optionally remember how a diagnostic pattern ended across CI and deployment providers.

## The workflow

1. Analyze a CI or deployment log and identify deterministic diagnostic rule IDs.
2. Opt in to include_memory through the local MCP analysis tool to retrieve prior outcomes for exact rule/category/context signatures.
3. After a human reviews a remediation and its test/deployment result, explicitly record the outcome.
4. On a later occurrence, the agent receives prior outcome counts, providers, repositories, evidence references, and reviewed remediation notes as investigation leads.

This creates a feedback loop across GitHub Actions, Vercel, Render, and generic logs. A recurring signature may appear in one provider and have a useful history from another.

## MCP tools

- lookup_failure_memory: retrieve history for a rule ID, category, and optional context fingerprint.
- record_failure_outcome: explicitly record verified_fixed, regressed, unresolved, or unknown.
- analyze_ci_log(..., include_memory=true): attach matching history to CI findings.
- analyze_deployment_log(..., include_memory=true): attach matching history to deployment findings.

Example record:

    {
      "rule_id": "typescript-property-not-found",
      "category": "deployment",
      "provider": "github-actions",
      "outcome": "verified_fixed",
      "repository": "acme/web",
      "remediation_summary": "Corrected the API response type.",
      "fix_commit": "0123456789abcdef0123456789abcdef01234567",
      "evidence_refs": ["https://github.com/acme/web/actions/runs/123"]
    }

A verified_fixed outcome requires at least one HTTPS evidence reference. This is a user-recorded outcome with a link, not an independently authenticated claim. The tool does not fetch or verify the linked page.

## Fingerprints and matching

The fingerprint is SHA-256 over a versioned canonical representation of the diagnostic rule ID, category, and SHA-256 digest of an optional caller-provided context fingerprint. Provider and repository are deliberately excluded from the signature so a recurring diagnostic pattern can be found across provider boundaries. Provider and repository counts remain visible in the returned history.

The context fingerprint can represent a stable, non-secret environment identifier such as a runtime/lockfile digest. Never pass secrets, raw logs, source code, customer data, or credentials as context. Only the digest is stored.

Matching is exact, not fuzzy. The same rule/category without a context fingerprint is a broad diagnostic family, not proof of the same root cause. Use a context fingerprint to narrow matching when environment differences matter.

## Privacy and safety

- The SQLite database is local to the MCP host by default at ~/.devworkflow/failure-memory.sqlite3.
- Override the location with DEVWORKFLOW_MEMORY_DB.
- Directory and database permissions are restricted on platforms that support POSIX permissions.
- Raw logs, source files, and patch contents are never stored.
- Remediation summaries are bounded and pass through best-effort secret redaction.
- Only HTTPS evidence references are accepted; the database does not fetch them.
- No network calls, commits, patch application, pull requests, or deployments are performed.
- Recording an outcome is an explicit MCP tool call, not automatic telemetry or background learning.

## Interpretation rules

A prior successful outcome is a lead, not a recommendation to copy blindly. Historical outcomes are not independently re-run. The agent must inspect current evidence, commit, dependencies, runtime, and provider context before proposing a remediation. It must never auto-apply a remembered fix.

## Limitations

This is a local, single-user/team-host memory on one machine. It is not yet a shared cloud knowledge base, similarity search engine, statistically calibrated model, or proof that a fix caused a later success. Cross-device/team sync and independently verified outcome ingestion are future work.
