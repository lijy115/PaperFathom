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
    from . import board
    board.register(commands)
    commands.add_parser("recover", help="verify a snapshot in a separate directory").add_argument("batch")
    commands.add_parser("snapshot", help="back up the catalog and verify a temporary restore")
    scan = commands.add_parser("verify", help="check rules, storage, paths and sensitive patterns")
    scan.add_argument("--staged", action="store_true")
    get = commands.add_parser("collect", help="sample public papers and news")
    get.add_argument("--end", type=date.fromisoformat)
    get.add_argument("--days", type=int)
    get.add_argument("--pages", type=int)
    from .publisher import publish, restore
    build = commands.add_parser("publish", help="build public site from the catalog")
    build.add_argument("--archive", action="store_true")
    commands.add_parser("restore", help="reconstruct an absent catalog from public metadata")
    commands.add_parser("digest", help="compile the Beijing bulletin and RSS from the latest verified batch")
    commands.add_parser("targets", help="one bounded proceedings and journal catch-up")
    commands.add_parser("papers", help="refresh the paper sources only")
    commands.add_parser("news", help="refresh only research RSS feeds")
    commands.add_parser("supplement", help="resume gaps or refresh today's paper deltas").add_argument(
        "--slot", choices=["retry","delta"],default="retry")
    commands.add_parser("update", help="refresh seven days and pending windows")
    serve = commands.add_parser("serve", help="preview the static build on loopback")
    serve.add_argument("--port", type=int, default=8765)
    reading = commands.add_parser("review", help="audit title clues with optional local ranking")
    reading.add_argument("--model")
    reading.add_argument("--port", type=int, default=8080)
    reading.add_argument("--budget", type=int, default=0)
    args = parser.parse_args()
    if args.action == "board":
        try:
            return board.run(args)
        except KeyboardInterrupt:
            print("PaperFathom · 管理操作已中止。")
            return 130
    if args.action == "review":
        from contextlib import closing
        from .catalog import connect
        from .classifier import load_rules
        from .reading import review
        path = ROOT/"data"/"paperfathom.sqlite3"
        if not path.is_file():
            raise ValueError("missing catalog")
        with closing(connect(path)) as db, db:
            print(review(db,load_rules(),args.model,args.port,args.budget))
        return 0
    if args.action == "digest":
        publish()
        issues = json.loads((ROOT/"site"/"catalog.json").read_bytes())["issues"]
        if not issues:
            print("no eligible issue")
            return 0
        print("digest",issues[0]["day"],"revision",issues[0]["revision"])
        return 0
    if args.action == "publish":
        publish(persist=args.archive)
        return 0
    if args.action == "restore":
        restore()
        return 0
    if args.action == "serve":
        from functools import partial
        from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
        from .static import public_base

        class Preview(SimpleHTTPRequestHandler):
            def send_error(self, code, *args):
                missing = ROOT/"site"/"404.html"
                if code != 404 or not missing.exists():
                    return super().send_error(code,*args)
                html = missing.read_bytes().replace(public_base().encode(), b"/")
                self.send_response(404)
                self.send_header("Content-Type","text/html; charset=utf-8")
                self.send_header("Content-Length",str(len(html)))
                self.end_headers()
                if self.command!="HEAD":
                    self.wfile.write(html)

        Preview.extensions_map[".svg"] = "image/svg+xml"
        with ThreadingHTTPServer(("127.0.0.1", args.port),
                                 partial(Preview, directory=ROOT/"site")) as server:
            server.serve_forever()
    if args.action in ("update","targets","supplement"):
        args.days, args.pages = 7, 1
    if args.action == "recover":
        from .pipeline import recover
        print(recover(args.batch))
        return 0
    if args.action == "snapshot":
        print(*snapshot())
        return 0
    if args.action == "verify":
        print("verified", verify(staged=args.staged))
        return 0
    dest, meta = run(end=getattr(args, "end", None), days=getattr(args, "days", None),
                     pages=getattr(args, "pages", None), daily=args.action in ("update","papers","supplement"),
                     supplement=getattr(args,"slot",None),paper_only=args.action in ("papers","supplement"),
                     news_only=args.action=="news",targets_only=args.action=="targets")
    if dest is None:
        return 0
    print(dest.relative_to(ROOT).as_posix())
    if args.action=="news":
        from collections import Counter
        print("Feed outcomes",dict(Counter(a["status"] for a in meta["audits"])))
    else:
        print(json.dumps({k:{field:h[field] for field in ("state","returned","added","requests","gaps","errors")
                             if field in h} for k,h in meta["health"].items()},ensure_ascii=False))
    print(json.dumps(meta["totals"], ensure_ascii=False))
    if args.action in ("news","supplement") and not any(a["status"] in ("ok","unchanged") for a in meta["audits"]):
        from .pipeline import isolated_failure
        from .publisher import read_archive
        folder=ROOT/"data"/"public"
        if (folder/"manifest.json").exists() and isolated_failure(meta["health"],read_archive(folder)[2]["meta"]["health"]):
            print("No successful new pages. Retaining the last verified archive and pending windows.")
            return 0
    if args.action in ("news","papers","targets","supplement"):
        return 0 if any(a["status"] in ("ok","unchanged") for a in meta["audits"]) else 1
    if args.action == "update":
        from contextlib import closing
        from .catalog import connect
        from .resources import refresh, track_cards
        with closing(connect(ROOT/"data"/"paperfathom.sqlite3")) as db, db:
            print("public repositories", refresh(db))
            print("resource cards",track_cards(db))
        print("pending windows", meta["gaps"])
        return 0 if any(a["status"] == "ok" for a in meta["audits"]) else 1
    return 0 if all(a["status"] == "ok" for a in meta["audits"]) else 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        import traceback
        frames = traceback.extract_tb(exc.__traceback__)
        trace = " > ".join(f"{f.name}:{f.lineno}" for f in frames[-6:])
        print("PaperFathom error:", type(exc).__name__, trace, file=sys.stderr)
        sys.exit(1)
