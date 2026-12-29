"""`python -m sonora` starts the studio and opens it in the browser."""

import argparse
import socket
import threading
import webbrowser

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(prog="sonora", description="Sonora audiobook studio")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true", help="don't open a browser window")
    options = parser.parse_args()

    port = options.port
    for candidate in range(port, port + 20):
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", candidate)) != 0:
                port = candidate
                break
    address = f"http://127.0.0.1:{port}"
    print(f"\n  Sonora is starting at {address}\n  Keep this window open while you use it. Press Ctrl+C to stop.\n")
    if not options.no_browser:
        threading.Timer(1.5, webbrowser.open, (address,)).start()
    from .api.app import create_app
    uvicorn.run(create_app(), host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
