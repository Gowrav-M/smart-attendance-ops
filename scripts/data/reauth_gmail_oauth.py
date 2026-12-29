"""
Google Workspace OAuth 2.0 Re-authentication Helper for Hermes Agent.
Launches the local browser to refresh the central Google account authorization
for Gmail dispatch, Drive, Classroom, and Forms integration.
"""

import json
import os
import sys
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

HERMES_HOME = Path(os.environ.get("LOCALAPPDATA", r"C:\Users\gowra\AppData\Local")) / "hermes"
CLIENT_SECRET_PATH = HERMES_HOME / "google_client_secret.json"
TOKEN_PATH = HERMES_HOME / "google_token.json"
PORT = 8089

ALL_SCOPES = [
    "https://www.googleapis.com/auth/contacts.readonly",
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/calendar",
    "https://www.googleapis.com/auth/documents",
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/forms.body",
]

def main():
    if not CLIENT_SECRET_PATH.exists():
        print(f"ERROR: Google Client Secret not found at {CLIENT_SECRET_PATH}", file=sys.stderr)
        sys.exit(1)

    print("====================================================================")
    print("Hermes Google Workspace Re-authentication")
    print("====================================================================")
    print(f"Loading client secrets from: {CLIENT_SECRET_PATH}")

    flow = InstalledAppFlow.from_client_secrets_file(
        str(CLIENT_SECRET_PATH),
        scopes=ALL_SCOPES,
    )
    flow.redirect_uri = f"http://localhost:{PORT}/"
    auth_url, _ = flow.authorization_url(prompt="consent", access_type="offline")

    print(f"\nOpening browser for authorization:\n{auth_url}\n")
    try:
        webbrowser.open(auth_url)
    except Exception as e:
        print(f"Could not open browser automatically: {e}")

    class OAuthCallbackHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)

            if "code" in qs:
                code = qs["code"][0]
                try:
                    flow.fetch_token(code=code)
                    creds = flow.credentials

                    HERMES_HOME.mkdir(parents=True, exist_ok=True)
                    tdata = {
                        "token": creds.token,
                        "refresh_token": creds.refresh_token,
                        "token_uri": creds.token_uri,
                        "client_id": creds.client_id,
                        "client_secret": creds.client_secret,
                        "scopes": list(creds.scopes) if creds.scopes else ALL_SCOPES,
                        "universe_domain": "googleapis.com",
                        "account": "",
                        "expiry": creds.expiry.isoformat() if creds.expiry else None,
                        "type": "authorized_user",
                    }
                    with open(TOKEN_PATH, "w", encoding="utf-8") as f:
                        json.dump(tdata, f, indent=2)

                    print("\n✅ GOOGLE OAUTH TOKEN SAVED SUCCESSFULLY!\n", flush=True)

                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    html = """
                    <html>
                    <body style="font-family: sans-serif; display: flex; flex-direction: column; align-items: center; justify-content: center; height: 90vh; background: #06090e; color: #fff;">
                        <h1 style="color: #05df72;">Google Authorization Successful!</h1>
                        <p style="color: #94a3b8;">Hermes Agent is now authorized to dispatch live emails and manage Google Workspace.</p>
                        <p style="color: #64748b;">You may safely close this browser window and return to your application.</p>
                    </body>
                    </html>
                    """
                    self.wfile.write(html.encode("utf-8"))

                    def shutdown_server():
                        import time
                        time.sleep(1)
                        server.shutdown()

                    import threading
                    threading.Thread(target=shutdown_server, daemon=True).start()

                except Exception as ex:
                    print(f"OAuth token exchange failed: {ex}", file=sys.stderr)
                    self.send_response(500)
                    self.end_headers()
                    self.wfile.write(f"Token exchange error: {ex}".encode("utf-8"))
            else:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b"No code parameter found in callback.")

        def log_message(self, format, *args):
            pass

    server = HTTPServer(("localhost", PORT), OAuthCallbackHandler)
    print(f"Waiting for authorization callback on http://localhost:{PORT}/ ...")
    server.serve_forever()
    print("Authorization server shut down cleanly.")

if __name__ == "__main__":
    main()
