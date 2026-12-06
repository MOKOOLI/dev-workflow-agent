# GitHub Actions integration

Dev Workflow Agent analyzes completed GitHub Actions runs and uploads a Markdown/JSON report as a workflow artifact.

## Quick setup

1. Ensure the repository's workflow has a stable name, for example `CI`.
2. Copy [the example workflow](../.github/workflows/analyze-failed-workflow.example.yml) into your repository as `.github/workflows/analyze-failed-workflow.yml`.
3. Change `workflows: ["CI"]` if your workflow has a different display name.
4. Commit it to the default branch.

The analyzer automatically runs after the selected workflow completes with a failure. It retrieves the failed job and step metadata, downloads the completed run's logs, writes a concise findings summary to GitHub's job summary, and uploads `report.md`, `report.json`, and `metadata.json` as the `devworkflow-ci-report` artifact.

## Run it manually

The example also supports a manual diagnostic run:

1. Open the repository's **Actions** tab.
2. Select **Analyze failed CI** and choose **Run workflow**.
3. Enter the numeric run ID of a completed workflow.
4. Start the workflow and open its `devworkflow-ci-report` artifact when it finishes.

This is useful for analyzing an older failed run or validating the integration before waiting for a new CI failure.

## What's in the artifact?

- `report.md`: failed job and step summary followed by evidence-backed log findings.
- `report.json`: machine-readable findings, including rule IDs, severity, confidence, line numbers, and evidence.
- `metadata.json`: repository/run identifiers, analyzed log filenames, structured failed-job/step details, and whether the job summary was written.

The GitHub job summary shows finding titles, severity, rule IDs, and log line numbers without embedding raw log evidence. The full evidence remains in the artifact.

## Required permissions

The analysis workflow requests only:

- `actions: read` to retrieve workflow logs and job metadata.
- `contents: read` as a conservative default; the current integration does not read or modify repository contents.

No pull-request write, issue write, or contents write permission is needed. The action does not post comments, create branches, or change source files.

## Security model

- The analysis workflow is triggered by `workflow_run`, so keep its workflow definition on the trusted default branch.
- Do not check out or execute code from the triggering pull request in this privileged workflow.
- The action downloads logs as data; it does not run commands found in logs.
- The GitHub bearer token is used only for the API request. Redirects are handled explicitly and the token is never forwarded to the signed log-storage URL.
- Job and step labels are treated as untrusted text and bounded before being placed in the Markdown report.
- The analyzer applies best-effort redaction to common credential formats before writing report evidence.
- Reports may still contain sensitive information. Limit artifact access and review reports before sharing.
- The log download and archive parser enforce compressed and expanded size limits.
- Pin the action to a reviewed commit SHA for production use. The `@main` reference in the example is convenient for evaluation, not an immutable supply-chain pin.

## Limitations

This integration detects known log patterns and reports evidence. It does not claim to identify every root cause, and it does not generate or apply fixes. Unknown errors remain unknown.
