# Live Deployment Evidence Verification

The CLI queries Vercel or Render directly and verifies that a named deployment is successful and was built from the exact expected recovery commit.

## Vercel

    export VERCEL_TOKEN="..."
    devworkflow passport verify-deployment \
      --provider vercel \
      --deployment-id dpl_xxx \
      --team-id team_xxx \
      --commit-sha FULL_40_CHARACTER_RECOVERY_COMMIT_SHA

The verifier calls the Vercel deployment API and requires the returned deployment ID to match, readyState to be READY, and the Git commit SHA (from GitHub deployment metadata or gitSource.sha) to match exactly.

## Render

    export RENDER_API_KEY="..."
    devworkflow passport verify-deployment \
      --provider render \
      --deployment-id dep_xxx \
      --service-id srv_xxx \
      --commit-sha FULL_40_CHARACTER_RECOVERY_COMMIT_SHA

The verifier calls the Render deployment API and requires the returned deployment ID to match, status to be live, and commit.id to match exactly.

## Trust boundaries

- Credentials are read only from environment variables, never command-line arguments or passport JSON.
- Provider API responses are fetched live; the verifier rejects mismatched IDs, commits, and unsuccessful states.
- This verifies one named deployment. It does not prove that the deployment is receiving production traffic, healthy over time, or serving the intended domain.
- This command returns verified provider evidence but does not yet combine GitHub and deployment evidence into a signed Recovery Passport.
- No repository writes, patch application, PR creation, or deployment actions occur.