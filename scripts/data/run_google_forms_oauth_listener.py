import json
import os
import sys
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from google_auth_oauthlib.flow import InstalledAppFlow

HERMES_HOME = Path(os.environ.get("LOCALAPPDATA", r"C:\Users\gowra\AppData\Local")) / "hermes"
FORMS_CLIENT_SECRET_PATH = HERMES_HOME / "google_client_secret.json"
FORMS_TOKEN_PATH = HERMES_HOME / "google_forms_token.json"
FORMS_SCOPES = ["https://www.googleapis.com/auth/forms.body"]
AUTH_URL_FILE = Path("scripts/data/auth_url.txt")
PORT = 8088

if not FORMS_CLIENT_SECRET_PATH.exists():
    print(f"ERROR: Client secrets file not found: {FORMS_CLIENT_SECRET_PATH}", flush=True)
    sys.exit(1)

flow = InstalledAppFlow.from_client_secrets_file(
    str(FORMS_CLIENT_SECRET_PATH),
    scopes=FORMS_SCOPES,
)
flow.redirect_uri = f"http://localhost:{PORT}/"
auth_url, state = flow.authorization_url(prompt="consent", access_type="offline")

AUTH_URL_FILE.write_text(auth_url, encoding="utf-8")
print(f"CLEAN_AUTH_URL: {auth_url}", flush=True)

# Automatically launch default browser on the Windows laptop
try:
    webbrowser.open(auth_url)
    print("DEFAULT_BROWSER_OPENED", flush=True)
except Exception as e:
    print(f"BROWSER_OPEN_ERROR: {e}", flush=True)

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
                    "scopes": list(creds.scopes) if creds.scopes else FORMS_SCOPES,
                    "expiry": creds.expiry.isoformat() if creds.expiry else None,
                }
                with open(FORMS_TOKEN_PATH, "w", encoding="utf-8") as f:
                    json.dump(tdata, f, indent=2)

                print("OAUTH_SAVED_SUCCESSFULLY", flush=True)

                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                html = """
                <html>
                <body style="font-family: sans-serif; display: flex; flex-direction: column; align-items: center; justify-content: center; height: 90vh; background: #09090b; color: #fff;">
                    <h1 style="color: #10b981;">Google Forms Authorization Complete!</h1>
                    <p style="color: #a1a1aa;">Hermes Agent is now authorized to create and manage Google Forms.</p>
                    <p style="color: #71717a;">You may close this browser tab and return to the chat.</p>
                </body>
                </html>
                """
                self.wfile.write(html.encode("utf-8"))

                # Exit server in a short moment
                def shutdown():
                    import time
                    time.sleep(1)
                    os._exit(0)
                import threading
                threading.Thread(target=shutdown, daemon=True).start()

            except Exception as e:
                print(f"TOKEN_FETCH_ERROR: {e}", flush=True)
                self.send_response(500)
                self.end_headers()
                self.wfile.write(f"Error fetching token: {e}".encode("utf-8"))
        else:
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b"No code parameter found in callback.")

    def log_message(self, format, *args):
        pass

server = HTTPServer(("127.0.0.1", PORT), OAuthCallbackHandler)
print(f"HTTP_SERVER_LISTENING on http://127.0.0.1:{PORT}", flush=True)
server.serve_forever()
