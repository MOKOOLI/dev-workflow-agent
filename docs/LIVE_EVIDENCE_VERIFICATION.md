# Live GitHub CI Evidence Verification

This feature asks the GitHub REST API for one Actions run and checks the
repository, exact recovery commit SHA, completed status, successful conclusion,
and canonical GitHub run URL. It is read-only.

## CLI

Set a read-only GitHub token in the environment. The token must have permission
to read Actions runs for the target repository; never place it in command-line
arguments or passport JSON.

    export GITHUB_TOKEN="..."
    devworkflow passport verify-github-ci \
      --repository owner/repository \
      --run-id 123456789 \
      --commit-sha FULL_40_CHARACTER_RECOVERY_COMMIT_SHA

The command returns provider-sourced metadata only if all checks pass. It
returns a non-zero exit code on mismatched repositories, mismatched commits,
in-progress runs, failed runs, malformed IDs, or API errors.

## Scope and trust boundaries

- The command verifies one GitHub Actions run against one exact commit.
- It does not infer that every required workflow passed; callers must select
  the required run(s) or use branch protection/check aggregation separately.
- It does not verify Vercel/Render deployment state.
- It does not prove that the validated patch is present in the recovery commit.
- A successful CI run is not proof of a successful production deployment.
- No repository writes, patch application, PR creation, or deployment occur.
