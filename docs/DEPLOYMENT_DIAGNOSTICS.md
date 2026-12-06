# Deployment diagnostics

The `analyze-deploy` command provides a local, read-only first pass over deployment logs.

## Usage

```bash
devworkflow analyze-deploy path/to/deploy.log
devworkflow analyze-deploy path/to/deploy.log --format json --output deploy-report.json
```

The analyzer does not call provider APIs, deploy services, or change configuration. It only reads a log file supplied by the user.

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

## Safety and limitations

- The command never contacts a Vercel or Render account.
- It does not execute log content, shell commands, or proposed fixes.
- Evidence is redacted using the same best-effort redaction layer as CI diagnostics.
- Redaction is not guaranteed. Inspect reports before sharing them.
- Unknown patterns remain unclassified; absence of findings does not mean a deployment is healthy.
- Synthetic fixtures are used for regression tests. Real-world examples should be sanitized and contributed only with permission.

## Next integration milestone

Add optional, read-only provider integrations using narrowly scoped credentials or webhooks. Fetch only the requested deployment metadata and logs, normalize them into the same diagnostic interface, and keep account credentials out of report content. No redeploy, rollback, environment-variable mutation, or source write permission should be requested for diagnosis.
