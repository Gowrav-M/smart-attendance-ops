"""
Hermes Local Agent Bridge Manager
Coordinates the local FastAPI/WebSocket bridge service and Ngrok secure tunnel on the Windows Laptop.
Saves connection metadata to config files for frontend discovery.
"""

import json
import time
import argparse
from pathlib import Path
import urllib.request

WORKSPACE_CONFIG = Path("D:/SmartAttendanceAgent/config").resolve()
REPO_DATA = Path("D:/mini-project/data").resolve()
WORKSPACE_CONFIG.mkdir(parents=True, exist_ok=True)
REPO_DATA.mkdir(parents=True, exist_ok=True)

BRIDGE_HOST = "127.0.0.1"
BRIDGE_PORT = 8765

def get_ngrok_tunnel_url():
    try:
        req = urllib.request.Request("http://127.0.0.1:4040/api/tunnels", headers={"User-Agent": "HermesBridge"})
        with urllib.request.urlopen(req, timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            for t in data.get("tunnels", []):
                if t.get("proto") in ("https", "http"):
                    return t.get("public_url")
    except Exception:
        pass
    return None

def write_connection_config(tunnel_url: str = None, token: str = None):
    # Load token from bridge_auth.json
    auth_file = WORKSPACE_CONFIG / "bridge_auth.json"
    pairing_token = token
    if not pairing_token and auth_file.exists():
        try:
            with open(auth_file, "r", encoding="utf-8") as f:
                pairing_token = json.load(f).get("pairing_token")
        except Exception:
            pass

    config_payload = {
        "local_http": f"http://{BRIDGE_HOST}:{BRIDGE_PORT}",
        "local_ws": f"ws://{BRIDGE_HOST}:{BRIDGE_PORT}/api/bridge/ws",
        "local_camera_ws": f"ws://{BRIDGE_HOST}:{BRIDGE_PORT}/api/bridge/camera/ws",
        "tunnel_https": tunnel_url,
        "tunnel_wss": tunnel_url.replace("https://", "wss://") + "/api/bridge/ws" if tunnel_url else None,
        "tunnel_camera_ws": tunnel_url.replace("https://", "wss://") + "/api/bridge/camera/ws" if tunnel_url else None,
        "local_url": f"http://{BRIDGE_HOST}:{BRIDGE_PORT}",
        "bridge_url": tunnel_url,
        "status": "ONLINE",
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }

    web_config_path = Path("D:/mini-project/web/src/lib/hermes/bridge_connection.json")
    local_secret_payload = {**config_payload, "pairing_token": pairing_token}

    for path, data in [
        (WORKSPACE_CONFIG / "bridge_connection.json", local_secret_payload),
        (REPO_DATA / "bridge_connection.json", local_secret_payload),
        (web_config_path, config_payload),
    ]:
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            print(f"[Bridge Manager] Connection configuration written to: {path}")
        except Exception as e:
            print(f"[Bridge Manager] Warning: could not write {path}: {e}")

    return config_payload

def status():
    # Test local bridge
    bridge_ok = False
    try:
        with urllib.request.urlopen(f"http://{BRIDGE_HOST}:{BRIDGE_PORT}/api/bridge/status", timeout=2) as resp:
            if resp.status == 200:
                bridge_ok = True
                data = json.loads(resp.read().decode("utf-8"))
                print(f"[OK] Local Hermes Bridge is ONLINE at http://{BRIDGE_HOST}:{BRIDGE_PORT}")
                print(f"     Model: {data.get('model')} | Version: {data.get('hermes_version')}")
                print(f"     Workspace: {data.get('workspace_root')}")
                print(f"     Camera: {data.get('camera', {}).get('resolution')}")
    except Exception as e:
        print(f"[OFFLINE] Local Hermes Bridge unreachable on port {BRIDGE_PORT}: {e}")

    tunnel_url = get_ngrok_tunnel_url()
    if tunnel_url:
        print(f"[OK] Secure Ngrok Tunnel is ONLINE at {tunnel_url}")
    else:
        print("[INFO] Ngrok tunnel is not currently running.")

    cfg = write_connection_config(tunnel_url)
    return bridge_ok

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Hermes Local Bridge Manager")
    parser.add_argument("--status", action="store_true", help="Check bridge and tunnel status")
    args = parser.parse_args()

    status()
