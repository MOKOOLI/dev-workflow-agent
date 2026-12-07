# Dev Workflow Agent

**Turn failed CI and deployment failures into evidence-backed, reviewable fixes.**

Dev Workflow Agent is an open-source developer workflow assistant. It starts with CI failure triage and includes deterministic deployment diagnostics for Vercel and Render logs, with framework-aware checks for common Next.js TypeScript build failures.

> Status: early alpha. Findings are heuristic signals, not confirmed root causes. Analysis is read-only and does not modify repositories or execute generated fixes.


## Developer AI discovery (DevPilot foundation)

Dev Workflow Agent also includes an offline discovery engine for developers choosing an AI assistant for a specific task. The catalog currently covers ChatGPT, Claude, GitHub Copilot, Cursor, Gemini, Perplexity, v0, and Stack Overflow.

The recommendation engine ranks tools by task, programming language, framework, and query terms, and explains each match. It does not call an AI model or send code, logs, or repository data to an external service.

To use discovery from an MCP-compatible coding assistant, install the optional MCP extra and call the `recommend_developer_ai` tool. See [MCP setup and tools](docs/MCP.md).

This is a discovery layer, not a reseller: provider subscriptions and usage are separate, and recommendations are metadata matches rather than universal quality rankings. The existing CI/deployment diagnostics remain available alongside this capability.

## Quick start

Requires Python 3.11+.

```bash
git clone https://github.com/MOKOOLI/dev-workflow-agent.git
cd dev-workflow-agent
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
python -m pip install -e .
devworkflow analyze path/to/ci.log
```

Analyze a deployment log file:

```bash
devworkflow analyze-deploy path/to/deploy.log
devworkflow analyze-deploy path/to/deploy.log --format json --output deploy-report.json
```

## Read-only provider integrations

The CLI can retrieve recent deployment metadata and build logs directly from Vercel or Render. It uses standard-library HTTP clients; no extra runtime dependencies are required.

### Vercel

Create a Vercel access token with deployment read access, then set:

```bash
export VERCEL_TOKEN="your-read-only-token"
export VERCEL_PROJECT_ID="your-project-id"
export VERCEL_TEAM_ID="your-team-id"
devworkflow analyze-vercel --limit 5
```

The command selects the newest failed deployment in the requested result window and retrieves its build events. You can also pass `--project-id` and `--team-id` explicitly. The report includes deployment status and Git commit metadata when available.

### Render

Create a Render API key with read access to deployment information and monitoring logs/events for the target workspace. Set:

```bash
export RENDER_API_KEY="your-read-only-api-key"
export RENDER_SERVICE_ID="srv-your-service-id"
export RENDER_OWNER_ID="your-workspace-id"
devworkflow analyze-render --limit 5
```

The command prefers the newest failed deployment in the requested window, correlates a build ID from deploy events when necessary, retrieves service logs scoped to the deployment time window, and adds recent event context. The owner ID is the Render workspace ID. You can also pass `--service-id` and `--owner-id` explicitly.

Optionally correlate the deployment commit with GitHub Actions and changed files. For an additional, explicitly opt-in preview of evidence-linked changed files, add `--include-source-context` to `analyze-vercel` or `analyze-render`; this reads bounded source previews from the exact deployment commit and never generates or applies patches:

```bash
export GITHUB_TOKEN="your-read-only-github-token"
export DEVWORKFLOW_GITHUB_REPO="owner/repository"
devworkflow analyze-vercel --format json --output correlated-report.json
```

The GitHub token needs only Actions read and Contents read access to that repository. The report adds matching workflow run outcomes and a bounded changed-file summary. This correlation is optional; without `DEVWORKFLOW_GITHUB_REPO`, the provider commands work without a GitHub token.

All commands support `--format json` and `--output report.json`. Credentials are read only from environment variables, never from command-line arguments, and are not included in reports. Keep tokens out of shell history where possible; use your operating system secret manager or CI secret store for persistent use.

See [deployment diagnostics and provider setup](docs/DEPLOYMENT_DIAGNOSTICS.md).

The local-file analyzer recognizes selected Vercel and Render signatures, including output-directory errors, function invocation failures, Edge Runtime compatibility, Next.js TypeScript type-check failures, health-check failures, missing open ports, unsuccessful process exits, dependency installation problems, database connection failures, and missing environment variables. An optional local Failure Memory can recall prior outcomes for matching diagnostic signatures across GitHub Actions, Vercel, and Render.

## Verified Recovery Passport

Create a portable JSON record linking the original failure, validated source commit, recovery commit, successful CI run, and subsequent deployment. The offline verifier checks schema, commit consistency, and a SHA-256 integrity digest; it does not authenticate provider events or claim independent verification. See [Recovery Passport and trust model](docs/RECOVERY_PASSPORT.md).

```bash
devworkflow passport create evidence-input.json --output recovery-passport.json
devworkflow passport verify recovery-passport.json

# Verify one real GitHub Actions run against the exact recovery commit
export GITHUB_TOKEN="..."  # read-only Actions access; never put the token in JSON
 devworkflow passport verify-github-ci --repository owner/repository --run-id 123456789 --commit-sha FULL_COMMIT_SHA
```

Live GitHub evidence checks repository identity, exact commit SHA, completed status, and successful conclusion. See [live evidence verification and trust boundaries](docs/LIVE_EVIDENCE_VERIFICATION.md).

Verify a specific live deployment directly with Vercel or Render:

```bash
export VERCEL_TOKEN="..."
devworkflow passport verify-deployment --provider vercel --deployment-id dpl_xxx --team-id team_xxx --commit-sha FULL_COMMIT_SHA

export RENDER_API_KEY="..."
devworkflow passport verify-deployment --provider render --deployment-id dep_xxx --service-id srv_xxx --commit-sha FULL_COMMIT_SHA
```

See [live deployment verification](docs/LIVE_DEPLOYMENT_VERIFICATION.md) for the API checks and limitations.

Build one Recovery Passport by fetching and checking both GitHub CI and a Vercel/Render deployment live:

```bash
export GITHUB_TOKEN="..."
export RENDER_API_KEY="..."
devworkflow passport create-live evidence-input.json --ci-run-id 123456789 --deployment-provider render --deployment-id dep_xxx --service-id srv_xxx --output recovery-passport.json
```

This records `complete_provider_checked_unattested` only after both live API checks succeed and both commits match. Install the project from its source checkout with the signing extra (`pip install -e '.[signing]'`), then sign the resulting bundle with Ed25519 and verify it against a trusted public key:

```bash
export DEVWORKFLOW_SIGNING_PASSPHRASE='use-a-long-unique-secret'
devworkflow passport keygen --private-key-path ~/.config/devworkflow/recovery-private.pem --public-key-path ./recovery-public.pem
devworkflow passport sign recovery-passport.json --private-key-path ~/.config/devworkflow/recovery-private.pem --key-id production-recovery-2026 --output recovery-passport.signed.json
devworkflow passport verify recovery-passport.signed.json --public-key ./recovery-public.pem
```

See [live Recovery Passport builder](docs/LIVE_RECOVERY_PASSPORT.md) and [Ed25519 signing and trust model](docs/SIGNED_RECOVERY_PASSPORTS.md). A signature authenticates the signing key, not the truth of provider claims; distribute and pin public keys through a trusted channel.

## GitHub Actions integration

Automatically analyze a failed workflow run and receive a report artifact:

1. Copy [the example workflow](.github/workflows/analyze-failed-workflow.example.yml) into your repository as `.github/workflows/analyze-failed-workflow.yml`.
2. Change `workflows: ["CI"]` if your workflow has a different display name.
3. Commit it to the default branch.

See the [GitHub Actions setup and security guide](docs/GITHUB_ACTIONS.md). A local MCP server is also available for coding assistants; see [MCP setup](docs/MCP.md).

The action retrieves failed job and step metadata, analyzes the associated logs, writes a concise evidence-free findings summary directly into the GitHub Actions job page, and uploads `report.md`, `report.json`, and `metadata.json` as a GitHub Actions artifact. It requests `actions: read` and does not need permission to write code, comments, or pull requests.

## Current capabilities

- Detects Python dependency/import/syntax/test issues, Node.js module and heap failures, npm lockfile problems, TypeScript errors, Git authentication failures, Docker image pull errors, disk exhaustion, permissions, timeouts, and network failures.
- Detects selected Vercel and Render deployment failure signatures, including Next.js TypeScript property, identifier, arithmetic, and condition diagnostics.
- Fetches recent Vercel and Render deployment data through optional read-only API credentials.
- Correlates deployment commits with GitHub Actions workflow outcomes and changed-file summaries.
- Includes matching log evidence, source log filename, and line number in findings.
- Identifies failed GitHub Actions jobs and steps alongside log findings.
- Produces Markdown and JSON reports plus structured workflow metadata.
- Redacts several common token and secret formats before including evidence in reports.
- Runs locally without an AI API key or external AI service.
- Includes synthetic regression corpora for CI and deployment diagnostics.
- Offers opt-in cross-provider Failure Memory: exact diagnostic fingerprints, environment-context digests, and user-recorded fixed/regressed/unresolved/unknown outcomes.
- Keeps Failure Memory local in SQLite; it stores no raw logs or source code and is exposed through explicit MCP tools.
- Can optionally attach matching historical outcomes to MCP CI/deployment analysis results.

Secret redaction is best-effort. Review reports before sharing them, especially when logs contain private infrastructure details.

## Product direction

The goal is a developer workflow agent that correlates repository changes, CI logs, and deployment telemetry to produce evidence-backed diagnostics and opt-in fixes. Its differentiating loop is Failure-to-Outcome Memory: identify a recurring failure signature, inspect prior outcomes across providers, validate a proposed fix, then explicitly record what happened after CI/deployment. See [Failure Memory](docs/FAILURE_MEMORY.md) and [competitive positioning](docs/COMPETITIVE_POSITIONING.md). Provider access is read-only; any future remediation capability will require separate, explicit authorization.

## Roadmap

- [x] Public project foundation and product scope
- [x] Local CI log analyzer with evidence-backed findings
- [x] Markdown and JSON reports
- [x] Best-effort secret redaction
- [x] Python package and CLI
- [x] GitHub Actions integration
- [x] Synthetic CI failure regression corpus
- [x] Failed job and step context in CI reports
- [x] Initial Vercel and Render deployment log diagnostics
- [x] Next.js TypeScript deployment diagnostics
- [x] Read-only Vercel and Render API clients
- [ ] Expand regression coverage with sanitized, consented real-world examples
- [x] Correlate deployment commits with GitHub Actions runs and changed files
- [ ] Deeper framework-specific diagnostics
- [ ] Optional AI explanations with explicit cost and privacy controls
- [x] In-memory validation of supplied patch diffs against exact deployment-commit source
- [x] Optional local MCP server for CI, deployment, and patch diagnostics
- [x] Local cross-provider failure fingerprint and outcome memory
- [x] MCP lookup/record tools for fixed, regressed, unresolved, and unknown outcomes
- [x] Optional historical-memory enrichment for MCP diagnostics
- [ ] Human-approved patch application and pull-request workflow
- [x] Portable Recovery Passport JSON bundle and offline integrity verifier (provider authentication/signing remain future work)

## Design principles

1. **Evidence first:** every finding includes the log excerpt that triggered it.
2. **No silent changes:** analysis is read-only; no automatic commits, merges, or deployments.
3. **Privacy by default:** redact common credential patterns before writing reports.
4. **Fail safely:** unknown failures are reported as unknown, not guessed.
5. **Portable:** support local logs and GitHub Actions without vendor lock-in.

## Security

Use least-privilege read-only tokens. Credentials are read from environment variables and are never written to report content. The HTTP client refuses redirects to prevent forwarding bearer credentials to another host. Response bodies are size-limited. Redaction cannot guarantee that logs contain no secrets, so review reports before sharing them. Never commit production credentials or paste them into issues.

## License

MIT. See [LICENSE](LICENSE).


## DevPilot web discovery

The repository also includes a lightweight static discovery experience in [web/](web/). Run it locally with `python -m http.server 8000 --directory web` and open `http://localhost:8000`. It supports metadata search, workflow/language/framework filters, browser-local saved tools, side-by-side comparison, 30 curated tool profiles with limitations and privacy notes, and a searchable library of reusable engineering prompts. It makes no model API calls and stores no user profile on a server. See [the web app guide](docs/DEVPILOT_WEB_APP.md).
