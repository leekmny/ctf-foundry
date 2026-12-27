"""Solve generated classroom archives. Print counts by default. Never submit automatically."""

import argparse
import json
import os
import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))

from app.solver import solve_package

IDS = tuple(
    f"{track}-{n:02}" for track in ("WEB", "FOR", "REV", "CRY") for n in range(1, 6)
)


def read(path):
    check = path.lstat()
    if not stat.S_ISREG(check.st_mode) or not 0 < check.st_size <= 1024 * 1024:
        raise ValueError
    with path.open("rb") as handle:
        if not os.path.samestat(os.fstat(handle.fileno()), check):
            raise ValueError
        return handle.read(1024 * 1024 + 1)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    selection = cli.add_mutually_exclusive_group()
    selection.add_argument(
        "--all", action="store_true", help="check all 20 ZIP files (default)"
    )
    selection.add_argument("--id", choices=IDS, help="inspect one lesson")
    cli.add_argument(
        "--artifacts",
        type=Path,
        default=Path(
            os.getenv("CTFFOUNDRY_ARTIFACT_DIR") or ROOT / "challenges" / "artifacts"
        ),
    )
    cli.add_argument(
        "--show-token", action="store_true", help="include one local receipt with --id"
    )
    args = cli.parse_args(argv)
    if args.show_token and not args.id:
        cli.error("choose a single lesson with --id to display a receipt")
    ids = (args.id,) if args.id else IDS
    items = []
    for cid in ids:
        try:
            item = solve_package(read(args.artifacts / (cid + ".zip")), cid)
        except (ValueError, OSError):
            cli.error(f"{cid} is missing, malformed or inconsistent")
        if not args.show_token:
            item.pop("token")
        if not args.id:
            item.pop("label")
        items.append(item)
    report = {"solved": len(items), "total": len(ids), "items": items}
    sys.stdout.buffer.write(
        (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )


if __name__ == "__main__":
    main()
