"""Public CLI. Failures never print machine-specific exception paths."""
import argparse
import json
import sys
from datetime import date

from .classifier import ROOT
from .pipeline import run, snapshot, verify


def main():
    parser = argparse.ArgumentParser(prog="paperfathom")
    parser.add_argument("--version", action="version", version=(ROOT / "VERSION").read_text().strip())
    commands = parser.add_subparsers(dest="action")
    commands.add_parser("snapshot", help="back up the catalog and verify a temporary restore")
    scan = commands.add_parser("verify", help="check rules, storage, paths and sensitive patterns")
    scan.add_argument("--staged", action="store_true")
    get = commands.add_parser("collect", help="sample public papers and news")
    get.add_argument("--end", type=date.fromisoformat)
    get.add_argument("--days", type=int)
    get.add_argument("--pages", type=int)
    args = parser.parse_args()
    if args.action == "snapshot":
        print(*snapshot())
        return 0
    if args.action == "verify":
        print("verified", verify(staged=args.staged))
        return 0
    dest, meta = run(end=getattr(args, "end", None), days=getattr(args, "days", None),
                     pages=getattr(args, "pages", None))
    print(dest.relative_to(ROOT).as_posix())
    print(json.dumps(meta["health"], ensure_ascii=False))
    print(json.dumps(meta["totals"], ensure_ascii=False))
    return 0 if all(a["status"] == "ok" for a in meta["audits"]) else 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print("PaperFathom error:", type(exc).__name__, file=sys.stderr)
        sys.exit(1)
