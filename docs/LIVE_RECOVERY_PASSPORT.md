# Build a Recovery Passport from Live Provider Evidence

`devworkflow passport create-live` accepts a small input JSON file containing the original failure, source commit, validated patch metadata, and recovery commit. It then fetches the named GitHub Actions run and deployment directly from their provider APIs.

## Input file

    {
      "failure": {
        "fingerprint": "64-character SHA-256 failure fingerprint",
        "provider": "vercel",
        "run_url": "https://vercel.com/team/project/deploy/failed"
      },
      "source": {
        "repository": "owner/repository",
        "commit_sha": "40-character source commit SHA"
      },
      "patch_validation": {
        "valid": true,
        "based_on_commit": "same source commit SHA",
        "patch_sha256": "64-character SHA-256 of validated diff",
        "paths": ["src/app.py"]
      },
      "recovery": {
        "commit_sha": "40-character recovery commit SHA"
      }
    }

## Render example

    export GITHUB_TOKEN="..."
    export RENDER_API_KEY="..."
    devworkflow passport create-live evidence-input.json \
      --ci-run-id 123456789 \
      --deployment-provider render \
      --deployment-id dep_xxx \
      --service-id srv_xxx \
      --output recovery-passport.json

## Vercel example

    export GITHUB_TOKEN="..."
    export VERCEL_TOKEN="..."
    devworkflow passport create-live evidence-input.json \
      --ci-run-id 123456789 \
      --deployment-provider vercel \
      --deployment-id dpl_xxx \
      --team-id team_xxx \
      --output recovery-passport.json

The command requires both live provider checks to succeed and both provider commit SHAs to equal recovery.commit_sha. It records provider, run/deployment identifiers, canonical/API evidence URLs, status, commit, verifier identity, and observation timestamp.

## Status semantics

- `complete_provider_checked_unattested`: both provider API calls succeeded and exact commit equality was checked while creating the bundle.
- `complete_unverified`: metadata claims provider API origin but the bundle does not record successful live checks.
- `complete_user_supplied`: fields are internally consistent but user-supplied.
- `incomplete`: one or more success/commit conditions do not line up.

Offline verification checks schema, linkage, and the SHA-256 checksum. It cannot authenticate who created the file or independently re-contact providers. The provider-checked status is therefore explicitly unattested until a future signing and trusted-key distribution workflow is implemented.

The command does not prove that the validated diff is present in the recovery commit. It does not apply patches, write to repositories, create PRs, or deploy.