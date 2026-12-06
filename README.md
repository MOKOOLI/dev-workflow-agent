# Dev Workflow Agent

**Turn failed CI runs into evidence-backed, reviewable fixes.**

Dev Workflow Agent is an open-source developer workflow assistant. Its first milestone focuses on CI failure triage: identify likely root causes from build logs, show the matching evidence, redact common secrets, and produce a Markdown report that developers can use in an issue or pull request.

> Status: early development. Findings are heuristic and must be reviewed by a developer. The project does not execute generated fixes or modify repositories automatically.

## Why this project?

CI failures often require developers to switch between logs, recent changes, dependency files, and test output. This project aims to make the first diagnostic pass faster without hiding evidence or taking control away from the developer.

## MVP roadmap

- [x] Public project foundation and product scope
- [ ] Local CI log analyzer with evidence-backed findings
- [ ] Markdown and JSON reports
- [ ] Secret redaction in reports
- [ ] GitHub Actions integration
- [ ] Regression test corpus for common Python and Node.js failures
- [ ] Optional AI explanations with explicit cost and privacy controls
- [ ] Opt-in patch proposals and pull requests (later milestone)

## Quick start

The CLI and installation instructions will be added in the first implementation milestone.

## Design principles

1. **Evidence first:** every finding should include the log excerpt that triggered it.
2. **No silent changes:** analysis is read-only; no automatic commits, merges, or deployments.
3. **Privacy by default:** redact common credential patterns before writing reports.
4. **Fail safely:** unknown failures are reported as unknown, not guessed.
5. **Portable:** start with local log files and GitHub Actions; avoid vendor lock-in.

## Security

Do not upload private logs to third-party services unless you have permission. Redaction is best-effort and is not a guarantee that logs contain no secrets. Never paste production credentials into issue reports.

## License

MIT. See [LICENSE](LICENSE).
