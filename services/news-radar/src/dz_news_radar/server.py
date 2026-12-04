from __future__ import annotations

import argparse
import uvicorn

from dz_news_radar.main import app


def main() -> None:
    parser = argparse.ArgumentParser(description="Start the local DZ MEDIA News Radar service.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    uvicorn.run(
        app,
        host=args.host,
        port=args.port,
        log_level="warning",
        access_log=False,
        workers=1,
    )


if __name__ == "__main__":
    main()
