#!/usr/bin/env python3
"""One-time YouTube OAuth flow for the faceless-video pipeline.

Reads GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET from ../.env, opens the consent
URL, catches the redirect on localhost:8765, exchanges the code for tokens,
and appends YOUTUBE_REFRESH_TOKEN to ../.env.

Stdlib only — no pip installs needed.
"""
import http.server
import json
import os
import secrets
import sys
import threading
import urllib.parse
import urllib.request
import webbrowser

ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env")
REDIRECT_PORT = 8765
REDIRECT_URI = f"http://localhost:{REDIRECT_PORT}"
SCOPES = " ".join([
    "https://www.googleapis.com/auth/youtube.upload",      # upload videos
    "https://www.googleapis.com/auth/youtube.force-ssl",   # set thumbnails, metadata, playlists
    "https://www.googleapis.com/auth/yt-analytics.readonly",  # CTR / retention / traffic data
])


def read_env():
    env = {}
    with open(ENV_PATH) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k] = v
    return env


def main():
    env = read_env()
    client_id = env.get("GOOGLE_CLIENT_ID")
    client_secret = env.get("GOOGLE_CLIENT_SECRET")
    if not client_id or not client_secret:
        sys.exit("GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET not found in .env — add them first.")

    state = secrets.token_urlsafe(16)
    auth_url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": client_id,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": SCOPES,
        "access_type": "offline",   # <-- gives us the refresh token
        "prompt": "consent",        # <-- forces refresh token even on re-auth
        "state": state,
    })

    code_holder = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if q.get("state", [None])[0] == state and "code" in q:
                code_holder["code"] = q["code"][0]
                body = b"<h2>Authorized - you can close this tab and go back to Claude.</h2>"
            else:
                body = b"<h2>Missing/invalid code. Try again.</h2>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    server = http.server.HTTPServer(("localhost", REDIRECT_PORT), Handler)
    threading.Thread(target=server.handle_request, daemon=True).start()

    print("Opening Google consent screen in your browser...")
    print("If it doesn't open, paste this URL manually:\n\n" + auth_url + "\n")
    webbrowser.open(auth_url)

    # handle_request returns after one request; wait for it
    import time
    for _ in range(600):  # wait up to 10 minutes
        if "code" in code_holder:
            break
        time.sleep(1)
    server.server_close()
    if "code" not in code_holder:
        sys.exit("Timed out waiting for authorization (10 min). Run again.")

    data = urllib.parse.urlencode({
        "code": code_holder["code"],
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": REDIRECT_URI,
        "grant_type": "authorization_code",
    }).encode()
    resp = json.load(urllib.request.urlopen(
        urllib.request.Request("https://oauth2.googleapis.com/token", data=data)))

    refresh = resp.get("refresh_token")
    if not refresh:
        sys.exit(f"No refresh token in response: {resp}")

    with open(ENV_PATH, "a") as f:
        f.write(f"YOUTUBE_REFRESH_TOKEN={refresh}\n")
    print("\n✅ Refresh token saved to .env. The pipeline can now upload to YouTube indefinitely.")

    # quick smoke test: who am I?
    access = resp["access_token"]
    req = urllib.request.Request(
        "https://www.googleapis.com/youtube/v3/channels?part=snippet,statistics&mine=true",
        headers={"Authorization": f"Bearer {access}"})
    ch = json.load(urllib.request.urlopen(req))
    for item in ch.get("items", []):
        s = item["snippet"]; st = item["statistics"]
        print(f"Authorized channel: {s['title']} — {st.get('subscriberCount','?')} subs, "
              f"{st.get('videoCount','?')} videos, {st.get('viewCount','?')} views")


if __name__ == "__main__":
    main()
