# PR Lens on Cloudflare Workers + Queues

One Worker receives signed GitHub webhooks and consumes review jobs. The main queue holds pending reviews and the dead-letter queue retains jobs that exhaust their retries. Keep the Mac pilot running until the cloud cutover succeeds.

## Deploy once

1. From this folder, run the commands below with Node.js, npm/npx and OpenSSL installed. Select the intended personal Cloudflare account during login. If Wrangler prompts you to register a workers.dev subdomain, complete that prompt or create it in the Cloudflare dashboard. Create each queue only once.
2. Set the approved repositories in `wrangler.jsonc` as a comma-separated list. The package starts with `kaushalacts/Vyom`. Copy the exact bot login from an existing PR Lens comment.
3. Run:

```bash
npx --yes wrangler@4 login
npx --yes wrangler@4 queues create pr-lens-reviews
npx --yes wrangler@4 queues create pr-lens-failed
bash deploy.sh
```

The deploy script prompts for the numeric App ID, absolute PEM path, full bot login, Groq key and current webhook secret. Use the same webhook secret configured on the GitHub App. If you no longer have it, generate a new secret locally and set it in both places at cutover. The script puts the secrets in Cloudflare and removes its temporary local secrets file.

## Cut over and verify

1. Open the deployed Worker URL with `/health` appended and confirm HTTP 200.
2. In GitHub App → General, set **Webhook URL** to the Worker URL plus `/github/webhook`. Keep **Active** and the **Pull request** subscription enabled.
3. Run `npx --yes wrangler@4 tail` in this folder, open or update a small non-draft PR authored by `kaushalacts` in Vyom, and leave it open. In GitHub Recent Deliveries expect HTTP 202, then in PR Conversation expect the PR Lens comment.
4. Stop the Mac server and Quick Tunnel. Push another small change to the same PR and confirm the cloud Worker updates its summary comment. If cutover fails, restore the still-running tunnel's webhook URL and matching secret.

The cloud version skips empty diffs and diffs over 16,000 bytes. It updates comments it previously created and skips a revision already recorded in its summary, so comments from the Mac pilot can remain as separate entries. Only approved repositories should be included because their diffs go to Groq. Queue and model free-tier limits apply.
