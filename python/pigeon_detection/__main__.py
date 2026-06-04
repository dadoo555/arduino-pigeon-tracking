"""
CLI entry points for pigeon detection.

Usage from repo root (with venv active):
  cd python && python -m pigeon_detection serve
  cd python && python -m pigeon_detection serve --no-serial
  cd python && python -m pigeon_detection track
  cd python && python -m pigeon_detection track --no-serial
"""

from __future__ import annotations

import argparse
import sys

import cv2
import uvicorn

from .api.app import create_app
from .pipeline import TrackingPipeline
from .settings import DEFAULT_CONFIG_PATH, load_config


def _cmd_serve(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    server_cfg = cfg.get("server", {})
    host = args.host or server_cfg.get("host", "0.0.0.0")
    port = args.port or int(server_cfg.get("port", 8000))

    app = create_app(
        config_path=args.config,
        use_serial=not args.no_serial,
        auto_start_pipeline=not args.no_auto_start,
    )
    uvicorn.run(app, host=host, port=port, log_level="info")
    return 0


def _cmd_track(args: argparse.Namespace) -> int:
    """Local OpenCV window preview (legacy CLI). Press Q to quit."""
    pipeline = TrackingPipeline(config_path=args.config, use_serial=not args.no_serial)
    pipeline.start()
    try:
        while pipeline.is_running():
            jpeg = pipeline.get_latest_jpeg()
            if jpeg is not None:
                import numpy as np

                arr = np.frombuffer(jpeg, dtype=np.uint8)
                frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                if frame is not None:
                    cv2.imshow("track", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
            st = pipeline.status
            if not st.running and st.last_error:
                print(st.last_error, file=sys.stderr)
                return 1
    finally:
        pipeline.stop()
        cv2.destroyAllWindows()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pigeon detection: API server and tracking CLI.")
    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help=f"Path to config YAML (default: {DEFAULT_CONFIG_PATH})",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    serve_p = sub.add_parser("serve", help="Run FastAPI + tracking pipeline")
    serve_p.add_argument("--host", type=str, default=None)
    serve_p.add_argument("--port", type=int, default=None)
    serve_p.add_argument("--no-serial", action="store_true", help="Do not open serial port")
    serve_p.add_argument(
        "--no-auto-start",
        action="store_true",
        help="Do not start pipeline until POST /api/pipeline/start",
    )

    track_p = sub.add_parser("track", help="Local OpenCV preview (no HTTP)")
    track_p.add_argument("--no-serial", action="store_true")

    args = parser.parse_args(argv)
    if args.command == "serve":
        return _cmd_serve(args)
    if args.command == "track":
        return _cmd_track(args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
