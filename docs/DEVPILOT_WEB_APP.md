# DevPilot web discovery app

The first web experience lives in `web/` and is intentionally static. It has no server-side runtime, account system, analytics SDK, provider API calls, model inference, or payment flow.

## Run locally

From the repository root:

```bash
python -m http.server 8000 --directory web
```

Open [http://localhost:8000](http://localhost:8000).

## Included interactions

- Search by task description and catalog metadata.
- Filter by workflow, programming language, and framework.
- Explain matches using the matched catalog attributes.
- Save tools in browser-local storage.
- Compare up to three tools in a shortlist dialog.
- Open official provider destinations in a new tab.
- Browse reusable engineering playbooks and copy prompts to the clipboard.

The saved list stays in the current browser profile. It is not synced to an account or sent to a server. If local storage is unavailable, the rest of the app remains usable.

## Catalog ownership and limitations

`web/catalog.json` is a static presentation copy of the Python discovery catalog. Keep IDs, official URLs, supported tasks, languages, frameworks, provider descriptions, access labels, and pricing labels aligned when editing either catalog. Detail-page metadata currently lives in the web catalog. The UI filters and ranks only the metadata it receives; it does not call an LLM, crawl providers, verify live prices, or claim objective quality rankings. The initial directory contains 30 entries with editorial detail fields (best-fit scenarios, limitations, interfaces, privacy notes, model control, and review date). These are discovery notes, not independent product certifications; users should verify current capabilities and terms on provider sites. Pricing labels are broad catalog descriptors and must be rechecked against official provider pages.

## Static hosting

The directory can be published from the repository's `web/` folder using a static host. No secrets or environment variables are required. A production rollout should add automated catalog parity checks, accessibility checks, and a scheduled human review process for provider URLs and plan changes before being advertised as a live directory.

## Prompt library

The initial playbook set covers CI investigation, Next.js/TypeScript build failures, pull-request review, regression test planning, architecture decisions, and technical research. Prompts are static templates; users provide their own context and run them in the provider they choose. DevPilot does not transmit prompt content or execute these workflows on a model.
