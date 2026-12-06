# Dev Workflow Agent

**Turn failed CI and deployment failures into evidence-backed, reviewable fixes.**

Dev Workflow Agent is an open-source developer workflow assistant. It starts with CI failure triage and includes deterministic deployment diagnostics for Vercel and Render logs, with framework-aware checks for common Next.js TypeScript build failures.

> Status: early alpha. Findings are heuristic signals, not confirmed root causes. Analysis is read-only and does not modify repositories or execute generated fixes.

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

Analyze a deployment log:

```bash
devworkflow analyze-deploy path/to/deploy.log
devworkflow analyze-deploy path/to/deploy.log --format json --output deploy-report.json
```

The deployment analyzer recognizes selected Vercel and Render signatures, including output-directory errors, function invocation failures, Edge Runtime compatibility, Next.js TypeScript type-check failures, health-check failures, missing open ports, unsuccessful process exits, dependency installation problems, database connection failures, and missing environment variables.

It does not connect to Vercel or Render accounts yet; supply a log file you are authorized to analyze. Provider detection is conservative and may return `unknown`.

## GitHub Actions integration

Automatically analyze a failed workflow run and receive a report artifact:

1. Copy [the example workflow](.github/workflows/analyze-failed-workflow.example.yml) into your repository as `.github/workflows/analyze-failed-workflow.yml`.
2. Change `workflows: ["CI"]` if your workflow has a different display name.
3. Commit it to the default branch.

See the [GitHub Actions setup and security guide](docs/GITHUB_ACTIONS.md).

The action retrieves failed job and step metadata, analyzes the associated logs, and uploads `report.md`, `report.json`, and `metadata.json` as a GitHub Actions artifact. It requests `actions: read` and does not need permission to write code, comments, or pull requests.

## Current capabilities

- Detects Python dependency/import/syntax/test issues, Node.js module and heap failures, npm lockfile problems, TypeScript errors, Git authentication failures, Docker image pull errors, disk exhaustion, permissions, timeouts, and network failures.
- Detects selected Vercel and Render deployment failure signatures, including Next.js TypeScript property, identifier, arithmetic, and condition diagnostics.
- Includes matching log evidence, source log filename, and line number in findings.
- Identifies failed GitHub Actions jobs and steps alongside log findings.
- Produces Markdown and JSON reports plus structured workflow metadata.
- Redacts several common token and secret formats before including evidence in reports.
- Runs locally without an API key or external AI service.
- Includes synthetic regression corpora for CI and deployment diagnostics.

Secret redaction is best-effort. Review reports before sharing them, especially when logs contain private infrastructure details.

## Product direction

The goal is a developer workflow agent that correlates repository changes, CI logs, and deployment telemetry to produce evidence-backed diagnostics and opt-in fixes. Provider account integrations will be added only with scoped permissions and explicit user authorization.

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
- [ ] Expand regression coverage with sanitized, consented real-world examples
- [ ] Read-only Vercel and Render account integrations
- [ ] Deeper framework-specific diagnostics
- [ ] Optional AI explanations with explicit cost and privacy controls
- [ ] Opt-in patch proposals and pull requests

## Design principles

1. **Evidence first:** every finding includes the log excerpt that triggered it.
2. **No silent changes:** analysis is read-only; no automatic commits, merges, or deployments.
3. **Privacy by default:** redact common credential patterns before writing reports.
4. **Fail safely:** unknown failures are reported as unknown, not guessed.
5. **Portable:** support local logs and GitHub Actions without vendor lock-in.

## Security

Do not upload private logs to third-party services unless you have permission. Redaction cannot guarantee that logs contain no secrets. Never paste production credentials into issue reports. Please report security issues privately rather than opening a public issue with exploit details.

## License

MIT. See [LICENSE](LICENSE).
