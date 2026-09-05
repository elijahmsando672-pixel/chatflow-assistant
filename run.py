"""Launch utility script.

Usage:
    python run.py            # start dev server
    python run.py --reload    # start with auto-reload
"""
import argparse

import uvicorn

from backend.config import get_settings


def main() -> None:
    parser = argparse.ArgumentParser(description="Chatflow Assistant dev server")
    parser.add_argument("--reload", action="store_true", help="enable auto-reload")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    settings = get_settings()
    print(f"\n  {settings.app_name} v{settings.version}")
    print(f"  Open dashboard: http://{args.host}:{args.port}")
    print("  AI suggestions require human review before sending.\n")

    uvicorn.run("backend.main:app", host=args.host, port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()