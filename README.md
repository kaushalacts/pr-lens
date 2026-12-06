# PR Lens

PR Lens is a GitHub App that reviews pull requests automatically. When a qualifying PR is opened or updated, it fetches the diff, sends it to an LLM (Groq, via an OpenAI-compatible API), and posts the findings as a comment on the PR.

Each review reports at most three actionable findings, highest severity first, with file and line, impact and a suggested fix. The diff is treated as untrusted input, so instructions written inside it are ignored.

## How it works

1. GitHub sends a signed `pull_request` webhook to PR Lens.
2. PR Lens verifies the `X-Hub-Signature-256` HMAC and filters events:
   - actions: `opened`, `reopened`, `synchronize`, `ready_for_review`
   - non-draft PRs only
   - repository in `REVIEW_REPOSITORIES` and author equal to `REVIEW_AUTHOR`
3. The job is queued and the webhook returns HTTP 202.
4. A worker mints a GitHub App JWT, exchanges it for a short-lived installation token, and fetches the diff.
5. Empty diffs and diffs over 16,000 bytes are skipped.
6. The diff goes to the model. Before posting, PR Lens checks that the PR head and base commits haven't changed, so stale reviews are skipped.

## Deployment options

| | [`pr-lens-setup/`](pr-lens-setup/) | [`pr-lens-cloudflare/`](pr-lens-cloudflare/) |
|---|---|---|
| Runtime | Python 3 on your Mac, behind an HTTPS tunnel | Cloudflare Worker + Queues |
| Queue | In memory (lost on restart) | Durable, 3 retries, dead-letter queue |
| Comments | New comment per review | Updates its own summary comment, skips revisions it has already reviewed |
| Use for | Local pilot | Always-on production |

Start with the local pilot, then cut over to Cloudflare. Each folder's README has step-by-step instructions.

## Repository layout

```
pr-lens-setup/
  server.py        Webhook receiver, GitHub App auth, job queue, comment posting
  review_pr.py     CLI that reviews a unified diff via an OpenAI-compatible endpoint
  README.md        Local pilot instructions
pr-lens-cloudflare/
  worker.mjs       Worker: webhook handler (fetch) and review consumer (queue)
  wrangler.jsonc   Worker, queue and variable configuration
  deploy.sh        Prompts for secrets and deploys with Wrangler
  README.md        Deploy and cutover instructions
```

## Configuration

| Name | Where | Purpose |
|---|---|---|
| `REVIEW_REPOSITORIES` | env / `wrangler.jsonc` | Comma-separated `owner/repo` allowlist |
| `REVIEW_AUTHOR` | env / `wrangler.jsonc` | Only PRs by this login are reviewed |
| `REVIEW_MODEL` | env / `wrangler.jsonc` | Model name (default `openai/gpt-oss-120b` on Cloudflare) |
| `GITHUB_APP_ID` | env / secret | Numeric GitHub App ID |
| `GITHUB_PRIVATE_KEY_FILE` | env (local) | Path to the App's PEM key |
| `GITHUB_PRIVATE_KEY_PKCS8_B64` | secret (Cloudflare) | PKCS#8 DER key, base64 (`deploy.sh` generates it) |
| `GITHUB_APP_BOT_LOGIN` | secret (Cloudflare) | Bot login, e.g. `pr-lens-<name>[bot]` |
| `GITHUB_WEBHOOK_SECRET` | env / secret | Must match the GitHub App's webhook secret |
| `REVIEW_BASE_URL` | env (local) | OpenAI-compatible endpoint incl. `/v1` (defaults to Groq) |
| `REVIEW_API_KEY` / `GROQ_API_KEY` | env / secret | Groq API key |

The GitHub App needs **Pull requests: Read and write** permission and must be subscribed to the **Pull request** event.

## Security notes

- Keep the App private key and all secrets out of Git.
- PR diffs are sent to a third-party model provider. Add only repositories whose code may be shared with it.
- Free-tier limits on Cloudflare Queues and Groq apply.
