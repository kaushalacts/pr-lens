"""Receive signed GitHub App webhooks and review pull requests."""
import base64
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import os
from pathlib import Path
from queue import Full, Queue
import subprocess
import sys
import threading
import time
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

API = "https://api.github.com"
REVIEWER = Path(__file__).with_name("review_pr.py")
LOG = logging.getLogger("pr-lens")


def github(path, token, data=None, accept="application/vnd.github+json"):
    request = Request(
        API + path,
        data=None if data is None else json.dumps(data).encode(),
        headers={
            "Accept": accept,
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "PR-Lens",
        },
    )
    with urlopen(request, timeout=20) as response:
        return response.read(16001) if accept.endswith(".diff") else json.load(response)


def app_jwt(app_id, key_file):
    def encode(value):
        return base64.urlsafe_b64encode(value).rstrip(b"=")

    now = int(time.time())
    header = encode(b'{"alg":"RS256","typ":"JWT"}')
    claims = encode(json.dumps({"iat": now - 60, "exp": now + 540, "iss": app_id}).encode())
    message = header + b"." + claims
    result = subprocess.run(
        ["openssl", "dgst", "-sha256", "-sign", key_file],
        input=message, capture_output=True, check=True, timeout=10,
    )
    return (message + b"." + encode(result.stdout)).decode("ascii")


def review_pr(event, app_id, key_file):
    pr = event["pull_request"]
    repo = event["repository"]
    installation = int(event["installation"]["id"])
    repo_path = quote(repo["full_name"], safe="/")
    number = int(pr["number"])
    path = f"/repos/{repo_path}/pulls/{number}"
    head = pr["head"]["sha"]
    base = pr["base"]["sha"]

    token = github(
        f"/app/installations/{installation}/access_tokens",
        app_jwt(app_id, key_file),
        {"repository_ids": [repo["id"]], "permissions": {"pull_requests": "write"}},
    )["token"]

    def is_current():
        current = github(path, token)
        return (current["state"] == "open" and current["head"]["sha"] == head
                and current["base"]["sha"] == base)

    if not is_current():
        return

    diff = github(path, token, accept="application/vnd.github.diff")
    if not diff.strip() or len(diff) > 16000:
        LOG.info("Skipped empty or oversized diff for %s#%s", repo_path, number)
        return

    result = subprocess.run(
        [sys.executable, str(REVIEWER), "-"],
        input=diff, capture_output=True, timeout=135,
    )
    if result.returncode:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        api_key = os.getenv("REVIEW_API_KEY", "")
        if api_key:
            detail = detail.replace(api_key, "[redacted]")
        LOG.warning("Model review failed for %s#%s (exit %s): %s",
                    repo_path, number, result.returncode, detail[:500])
        return

    if is_current():
        review = result.stdout.decode().strip()
        if review:
            github(
                f"/repos/{repo_path}/issues/{number}/comments",
                token,
                {"body": f"## PR Lens\n\nReviewed commit `{head[:12]}`\n\n{review[:24000]}"},
            )
            LOG.info("Posted review for %s#%s", repo_path, number)


def main():
    required = ("GITHUB_APP_ID", "GITHUB_PRIVATE_KEY_FILE", "GITHUB_WEBHOOK_SECRET",
                "REVIEW_API_KEY", "REVIEW_REPOSITORIES")
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise SystemExit("Set " + ", ".join(missing))

    app_id = os.environ["GITHUB_APP_ID"]
    key_file = os.environ["GITHUB_PRIVATE_KEY_FILE"]
    app_jwt(app_id, key_file)
    secret = os.environ["GITHUB_WEBHOOK_SECRET"].encode()
    author = os.getenv("REVIEW_AUTHOR", "kaushalacts").casefold()
    repositories = {value.strip().casefold() for value in os.environ["REVIEW_REPOSITORIES"].split(",")}
    os.environ.setdefault("REVIEW_BASE_URL", "https://api.groq.com/openai/v1")
    os.environ.setdefault("REVIEW_MODEL", "openai/gpt-oss-120b")
    jobs = Queue(maxsize=16)

    def worker():
        while True:
            event = jobs.get()
            try:
                review_pr(event, app_id, key_file)
            except HTTPError as error:
                LOG.warning("GitHub API returned HTTP %s", error.code)
            except Exception as error:
                LOG.warning("Review failed (%s)", type(error).__name__)
            finally:
                jobs.task_done()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.finish_response(200 if urlsplit(self.path).path == "/health" else 404)

        def do_POST(self):
            if self.path != "/github/webhook":
                return self.finish_response(404)
            try:
                size = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return self.finish_response(400)
            if not 0 < size <= 1024 * 1024:
                return self.finish_response(413)

            body = self.rfile.read(size)
            signature = "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()
            supplied = self.headers.get("X-Hub-Signature-256", "").encode("utf-8")
            if not hmac.compare_digest(signature.encode(), supplied):
                return self.finish_response(401)
            if self.headers.get("X-GitHub-Event") != "pull_request":
                return self.finish_response(204)

            try:
                event = json.loads(body)
                pr = event["pull_request"]
                if (event["action"] not in {"opened", "reopened", "synchronize", "ready_for_review"}
                        or pr["draft"] or pr["user"]["login"].casefold() != author
                        or event["repository"]["full_name"].casefold() not in repositories):
                    return self.finish_response(204)
                jobs.put_nowait(event)
            except (ValueError, KeyError, TypeError, AttributeError):
                return self.finish_response(400)
            except Full:
                return self.finish_response(503)
            return self.finish_response(202)

        def finish_response(self, status):
            self.send_response(status)
            self.send_header("Content-Length", "0")
            self.end_headers()

    logging.basicConfig(level=logging.INFO)
    threading.Thread(target=worker, daemon=True).start()
    address = (os.getenv("BIND_HOST", "127.0.0.1"), int(os.getenv("PORT", "8000")))
    with ThreadingHTTPServer(address, Handler) as server:
        LOG.info("Listening on %s:%s", *address)
        server.serve_forever()


if __name__ == "__main__":
    main()
