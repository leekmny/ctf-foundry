"""Explicit local factory, integrity checks and progress reset."""

import argparse
import json
import sqlite3
import sys

from . import service
from .token_factory import MAX_SEED


def _seed(text):
    seed = int(text)
    if not 0 <= seed <= MAX_SEED:
        raise argparse.ArgumentTypeError(f"expected 0..{MAX_SEED}")
    return seed


def main(argv=None):
    parser = argparse.ArgumentParser(prog="ctf-foundry", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build-all", help="compile deterministic exercises")
    build.add_argument("--seed", type=_seed, default=2026)
    build.add_argument(
        "--keep-current",
        action="store_true",
        help="reuse the saved seed if initialized",
    )
    verify = commands.add_parser(
        "verify-health", help="check SQLite, 20 artifacts and loopback sandbox"
    )
    verify.add_argument(
        "--local-only", action="store_true", help="skip the live HTTP probe"
    )
    reset = commands.add_parser(
        "reset", help="clear learner progress and submission records"
    )
    reset.add_argument(
        "--yes", required=True, action="store_true", help="confirm progress reset"
    )
    args = parser.parse_args(argv)
    try:
        if args.command == "build-all":
            previous = service.current_seed() if args.keep_current else None
            result = service.rebuild(previous if previous is not None else args.seed)
        elif args.command == "verify-health":
            result = service.verify_integrity()
            result["sandbox_reachable"] = (
                None if args.local_only else service.sandbox_reachable()
            )
            result["ok"] = result["ok"] and result["sandbox_reachable"] is not False
        else:
            if service.current_seed() is None:
                parser.error("build exercises before resetting progress")
            result = service.reset_progress()
        sys.stdout.buffer.write(
            (json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        )
        return 0 if result.get("ok", True) else 1
    except service.FoundryError as exc:
        parser.error(f"{exc.code}: {exc.message}")
    except (OSError, ValueError, sqlite3.DatabaseError):
        parser.error("Check the local database, artifact folder and exercise catalog.")


if __name__ == "__main__":
    raise SystemExit(main())
