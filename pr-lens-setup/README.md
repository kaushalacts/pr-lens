# PR Lens GitHub App pilot

Run this on your Mac with Python 3, curl, and OpenSSL. Use a dummy PR in a repository whose diff may be sent to Groq.

1. Open GitHub Apps settings, edit PR Lens, and note the App ID. Generate or locate the App private key. Keep its PEM file outside Git repositories.
2. Install the app on the Vyom repository with Pull requests read and write permission.
3. From this extracted folder, run the following in macOS Terminal. Replace the App ID and PEM path. Change the repository value if your GitHub repo has a different name.

```bash
export GITHUB_APP_ID='YOUR_APP_ID'
export GITHUB_PRIVATE_KEY_FILE="$HOME/Downloads/YOUR_APP_KEY.pem"
export REVIEW_REPOSITORIES='kaushalacts/Vyom'
export REVIEW_AUTHOR='kaushalacts'
export GITHUB_WEBHOOK_SECRET="$(openssl rand -hex 32)"
printf 'Groq key: '
read -rs REVIEW_API_KEY
printf '\n'
export REVIEW_API_KEY
printf '%s' "$GITHUB_WEBHOOK_SECRET" | pbcopy
python3 server.py
```

4. In another terminal, check `curl -i http://127.0.0.1:8000/health` for HTTP 200. Use an HTTPS tunnel or reverse proxy that forwards to localhost port 8000.
5. Edit the GitHub App. Set its active Webhook URL to the HTTPS tunnel URL plus `/github/webhook`. Paste the generated webhook secret from your clipboard. Under **Permissions & events**, subscribe to **Pull request** and save.
6. Open a non-draft dummy PR from `kaushalacts` in Vyom. In **Advanced → Recent Deliveries**, a qualifying pull request should return HTTP 202. Then look for a PR Lens bot comment under **Conversation** and for a posted review in the service terminal.

The service reviews opened, reopened, synchronized, and newly ready PRs. It skips empty diffs and diffs above 16,000 bytes. It checks the head and base commit before posting so stale results are normally skipped. It posts a new comment per successful job. Its in-memory queue is for a local pilot, and restarting can lose pending jobs. Duplicate deliveries can create duplicate comments. Keep the Mac and tunnel running for the test. Add other approved repositories to the comma-separated REVIEW_REPOSITORIES list and restart after the pilot.
