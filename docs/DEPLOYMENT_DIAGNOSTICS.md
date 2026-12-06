# Deployment diagnostics

Dev Workflow Agent supports local deployment log files and optional read-only API integrations for Vercel and Render.

## Local log usage

```bash
devworkflow analyze-deploy path/to/deploy.log
devworkflow analyze-deploy path/to/deploy.log --format json --output deploy-report.json
```

The local analyzer reads only the supplied file. It does not call provider APIs, deploy services, or change configuration.

## Read-only Vercel integration

The Vercel client lists deployments using the Deployments API, selects the newest failed deployment in the requested window, then retrieves its build events.

1. Create a Vercel token with deployment read access.
2. Set the token and project context in the environment:

```bash
export VERCEL_TOKEN="your-read-only-token"
export VERCEL_PROJECT_ID="your-project-id"
export VERCEL_TEAM_ID="your-team-id"
devworkflow analyze-vercel --limit 5
```

Optional explicit arguments: `--project-id`, `--team-id`, `--limit`, `--format`, `--output`, and `--max-findings`.

The client uses the Vercel Deployments API and the deployment events endpoint. See the [List Deployments API](https://vercel.com/docs/rest-api/deployments/list-deployments) and [Get Deployment Events API](https://vercel.com/docs/rest-api/deployments/get-deployment-events).

## Read-only Render integration

The Render client lists recent deploys for a service, prefers the newest failed deploy when one exists, correlates a build ID from event metadata when the deploy record omits it, retrieves logs for the deployment time window (and narrows by build ID when available), and adds recent service event context.

1. Create a Render API key scoped to the target workspace with read access to deployment information and monitoring logs/events.
2. Set the API key, service ID, and workspace owner ID:

```bash
export RENDER_API_KEY="your-read-only-api-key"
export RENDER_SERVICE_ID="srv-your-service-id"
export RENDER_OWNER_ID="your-workspace-id"
devworkflow analyze-render --limit 5
```

Optional explicit arguments: `--service-id`, `--owner-id`, `--limit`, `--format`, `--output`, and `--max-findings`.

The Render API requires an API key. See the [Render API overview](https://render.com/docs/api), [List Deploys endpoint](https://api-docs.render.com/reference/list-deploys), [List Events endpoint](https://api-docs.render.com/reference/list-events), and [List Logs endpoint](https://api-docs.render.com/reference/list-logs).

## Optional GitHub commit correlation

Both provider commands can correlate the deployment commit SHA with GitHub Actions workflow runs and the files changed in that commit.

1. Create a fine-grained GitHub token with **Actions: read** and **Contents: read** access to the target repository.
2. Set the token and repository:

```bash
export GITHUB_TOKEN="your-read-only-github-token"
export DEVWORKFLOW_GITHUB_REPO="owner/repository"
devworkflow analyze-vercel --format json --output correlated-report.json
```

The same environment variables work with `analyze-render`. The report adds matching workflow names, statuses/conclusions, run links, and a bounded list of changed filenames with additions/deletions. It does not retrieve source patches or file contents.

Optional CLI arguments: `--github-repo`, `--github-run-limit` (1–50), and `--github-file-limit` (1–100). If `DEVWORKFLOW_GITHUB_REPO` is unset, no GitHub API calls are made.

### Opt-in source context

For additional investigation context, add `--include-source-context` to `analyze-vercel` or `analyze-render`. This requires GitHub commit correlation and fetches previews only for changed-file paths explicitly named in matched diagnostic evidence. The feature is read-only, limited to five files of at most 64 KiB each, previews at most 80 lines / 8,000 characters per file, and applies best-effort secret redaction. Source previews may contain proprietary code, so the option is off by default. The report labels previews as context only; it does not generate or apply patches.

## Reports

Both provider commands support Markdown and JSON output:

```bash
devworkflow analyze-vercel --format json --output vercel-report.json
devworkflow analyze-render --format json --output render-report.json
```

The JSON output includes a `deployment` object with provider, deployment ID, status, source, commit SHA, and commit message when available, alongside the findings. When GitHub correlation is enabled, it also includes a `github` object with workflow runs and changed-file metadata.

## Supported signatures

### Vercel and Next.js

- Missing configured output directory
- Function invocation failure
- Function bundle size limit
- Build command exits unsuccessfully
- Selected Edge Runtime compatibility errors
- TypeScript property does not exist on a declared type
- TypeScript identifier cannot be resolved
- TypeScript arithmetic operand type errors
- TypeScript expressions flagged as always truthy
- Next.js type-check failure summary

The TypeScript findings are designed to surface the source diagnostic rather than only the final generic build-exit message. A single build can produce multiple findings; review the original source line and surrounding compiler output before changing code.

### Render

- Health-check failure or timeout
- No open service port / port scan timeout
- Process exits with a non-zero status
- Dependency installation failure

### Cross-provider application startup

- Database connection refusal or startup connection failure
- Missing required environment variable

Provider detection is best-effort. If logs do not clearly identify a single provider, the report labels the source as `unknown` or `multiple`. Detection rules are signals, not proof of provider origin or root cause.

## Example

A Next.js/Vercel log containing:

```text
Type error: Property 'data' does not exist on type 'AlertItem[]'.
```

produces a finding that recommends checking the declared value shape and whether an array is being treated as an API response wrapper.

A log containing:

```text
The left-hand side of an arithmetic operation must be of type 'any', 'number', 'bigint' or an enum type.
```

produces a finding to inspect the inferred types of both arithmetic operands.

## Security and limitations

- Provider access is read-only. The clients do not trigger, cancel, roll back, or modify deployments.
- Credentials are read from environment variables, never command-line arguments, and are not included in reports.
- The HTTP client uses HTTPS, refuses redirects, applies a 20-second timeout, and caps each response body at 10 MB.
- The Vercel client retrieves up to 200 build events. The Render client retrieves up to 100 log records for the deployment time window and 50 recent service events per request.
- Provider API rate limits and log retention apply. A deployment outside provider retention may not have retrievable logs.
- The client may return an incomplete report if the provider returns no build ID or no log lines.
- Evidence is redacted using the same best-effort redaction layer as CI diagnostics. Redaction is not guaranteed. Inspect reports before sharing them.
- Unknown patterns remain unclassified; absence of findings does not mean a deployment is healthy.
- Synthetic fixtures are used for regression tests. Real-world examples should be sanitized and contributed only with permission.

## Next integration milestone

Add cross-provider timeline analysis that groups related GitHub Actions and provider events by commit SHA, highlights CI-success/deploy-failure mismatches, and ranks likely root causes using only observed evidence. Keep provider and GitHub tokens read-only and separate from any future approval or remediation credentials.


### Validate a proposed patch

A developer may supply a unified diff for validation against exact source retrieved from the deployment commit:

```bash
devworkflow analyze-vercel --patch-file proposed-fix.diff
# or
devworkflow analyze-render --patch-file proposed-fix.diff
```

This requires `GITHUB_TOKEN` and `DEVWORKFLOW_GITHUB_REPO` (or `--github-repo`). The validator only fetches files whose paths are linked to matched diagnostic evidence and changed in the deployment commit. It checks the diff in memory against the exact commit contents, with a 64 KiB limit per source file and patch and a five-file maximum. It rejects unsafe paths, unrelated files, stale context, file creation/deletion, renames, mode changes, and binary patches.

The JSON/Markdown report contains only validation status, verified paths, errors, and the source commit SHA—not the fetched source or reconstructed file contents. A valid result is **not applied**: no local file is written, no commit or pull request is created, and no deployment is triggered. Human review and approval remain mandatory. This command validates a supplied diff; it does not generate a fix.
