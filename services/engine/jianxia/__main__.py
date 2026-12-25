from __future__ import annotations

import argparse
import threading
import time
import webbrowser


def main() -> None:
    parser = argparse.ArgumentParser(description="剑侠AI卡点工具 · 本地引擎")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    from .core.config import load_settings

    settings = load_settings()
    host = args.host or settings.host
    port = args.port or settings.port
    if not args.no_browser:
        def open_later() -> None:
            time.sleep(1.2)
            webbrowser.open(f"http://{host}:{port}/")
        threading.Thread(target=open_later, daemon=True).start()
    import uvicorn

    uvicorn.run("jianxia.main:app", host=host, port=port, log_level="info", reload=False)


if __name__ == "__main__":
    main()
