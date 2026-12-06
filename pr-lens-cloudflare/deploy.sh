#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

read -rp 'GitHub App numeric ID: ' app_id
[[ "$app_id" =~ ^[0-9]+$ ]] || { echo 'Enter the numeric App ID.' >&2; exit 1; }
read -rp 'PR Lens PEM file path (absolute): ' pem
[[ -r "$pem" ]] || { echo 'Cannot read PEM file.' >&2; exit 1; }
read -rp 'GitHub App bot login (e.g. pr-lens-kaushalacts[bot]): ' bot_login
[[ "$bot_login" =~ ^[a-zA-Z0-9-]+\[bot\]$ ]] || { echo 'Enter the full bot login.' >&2; exit 1; }

npx --yes wrangler@4 whoami
read -rsp 'Groq API key: ' groq
printf '\n'
read -rsp 'Current GitHub webhook secret: ' webhook
printf '\n'
[[ -n "$groq" && -n "$webhook" ]] || { echo 'Both secrets are required.' >&2; exit 1; }
key="$(openssl pkcs8 -topk8 -nocrypt -in "$pem" -outform DER | openssl base64 -A)"
umask 077
secrets="$(mktemp)"
trap 'rm -f "$secrets"' EXIT
PR_LENS_APP="$app_id" PR_LENS_BOT="$bot_login" PR_LENS_KEY="$key" PR_LENS_GROQ="$groq" PR_LENS_WEBHOOK="$webhook" \
  node -e 'const e = process.env; process.stdout.write(JSON.stringify({
    GITHUB_APP_ID: e.PR_LENS_APP, GITHUB_APP_BOT_LOGIN: e.PR_LENS_BOT,
    GITHUB_PRIVATE_KEY_PKCS8_B64: e.PR_LENS_KEY,
    GROQ_API_KEY: e.PR_LENS_GROQ, GITHUB_WEBHOOK_SECRET: e.PR_LENS_WEBHOOK
  }));' > "$secrets"
unset groq webhook key
npx --yes wrangler@4 deploy --secrets-file "$secrets"
