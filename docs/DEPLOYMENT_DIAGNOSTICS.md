# Deployment diagnostics

The `analyze-deploy` command provides a local, read-only first pass over deployment logs.

## Usage

```bash
devworkflow analyze-deploy path/to/deploy.log
devworkflow analyze-deploy path/to/deploy.log --format json --output deploy-report.json
```

The analyzer does not call provider APIs, deploy services, or change configuration. It only reads a log file supplied by the user.

## Supported signatures

### Vercel

- Missing configured output directory
- Function invocation failure
- Function bundle size limit
- Build command exits unsuccessfully
- Selected Edge Runtime compatibility errors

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

A Render log containing:

```text
Render service startup
No open ports detected, continuing to scan...
```

produces a finding that recommends binding the web server to `0.0.0.0` and using the port supplied through `PORT`.

## Safety and limitations

- The command never contacts a Vercel or Render account.
- It does not execute log content, shell commands, or proposed fixes.
- Evidence is redacted using the same best-effort redaction layer as CI diagnostics.
- Redaction is not guaranteed. Inspect reports before sharing them.
- Unknown patterns remain unclassified; absence of findings does not mean a deployment is healthy.
- Synthetic fixtures are used for regression tests. Real-world examples should be sanitized and contributed only with permission.

## Next integration milestone

Add optional, read-only provider integrations using narrowly scoped credentials or webhooks. Fetch only the requested deployment metadata and logs, normalize them into the same diagnostic interface, and keep account credentials out of report content. No redeploy, rollback, environment-variable mutation, or source write permission should be requested for diagnosis.
