"""Starts MyTutor: python -m mytutor.main"""

import os
import socket
import sys
import threading
import webbrowser
from pathlib import Path

import uvicorn

from .adapters.certificate import ensure_certificate, local_address
from .app.config import load_settings
from .compose import build

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    settings = load_settings(ROOT)
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", settings.server.port)) == 0:
            sys.exit(f"\n  Port {settings.server.port} is already in use. MyTutor may be open in another window:"
                     "\n  close that one first. Or change server.port in config/mytutor.yaml.")
    app, server, files = build(settings, os.environ, background=True), settings.server, None
    if server.https:
        address = local_address()
        cert, key = ensure_certificate(settings.paths.certificates, address)
        files = (str(cert), str(key))
        print(f"\n  On your phone (same Wi-Fi), open:  https://{address}:{server.port}")
        print("  The phone warns once about the certificate. It is this computer's own, so continue.\n")
    url = f"http{'s' if server.https else ''}://localhost:{server.port}"
    print(f"  On this computer, open:  {url}\n  Keep this window open. Close it to stop MyTutor.\n", flush=True)
    if server.open_browser:
        opener = threading.Timer(2, webbrowser.open, [url])
        opener.daemon = True
        opener.start()
    uvicorn.run(app, host=server.host, port=server.port, log_level="warning",
                ssl_certfile=files[0] if files else None, ssl_keyfile=files[1] if files else None)


if __name__ == "__main__":
    main()
