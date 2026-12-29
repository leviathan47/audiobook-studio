"""`python -m sonora` starts the studio and opens it in the browser."""

import argparse
import socket
import threading
import webbrowser

import uvicorn


def check() -> int:
    """Used by the automatic tests, on a computer that has nothing installed."""
    import json
    import time
    import urllib.request

    from .api.app import create_app
    from .audio import ffmpeg
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.1)

    def get(path: str) -> str:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        return opener.open(f"http://127.0.0.1:{port}{path}", timeout=60).read().decode("utf-8")

    results = {"interface": '<div id="root">' in get("/"), "api": "version" in json.loads(get("/api/system")),
               "ffmpeg": ffmpeg.status()["ready"]}
    server.should_exit = True
    print(results, ffmpeg.find())
    return 0 if all(results.values()) else 1


def main() -> None:
    parser = argparse.ArgumentParser(prog="sonora", description="Sonora audiobook studio")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true", help="don't open a browser window")
    parser.add_argument("--check", action="store_true", help="start, make sure everything answers, and stop")
    options = parser.parse_args()
    if options.check:
        raise SystemExit(check())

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
