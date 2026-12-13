"""Loopback-only, read-only review UI. No HTTP endpoint can submit a decision."""
from __future__ import annotations

import argparse
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from .batch import ROOT
from .contracts import ContractError, canonical_bytes
from .guard import GuardError, assert_unchanged, protected_snapshot
from .review import ReviewStore
from .review_cli import settings, require_database
from .rss_topic_review import TopicReviewStore
from .rss_body_auxiliary import BodyAuxiliaryStore

ASSETS = Path(__file__).parent / "review_ui"
ROUTES = {"/": ("index.html", "text/html; charset=utf-8"),
          "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/style.css": ("style.css", "text/css; charset=utf-8")}
MAX_RESPONSE = 2 * 1024 * 1024
MAX_BODY_REVIEW_ITEMS = 600
SECURITY_HEADERS = {
    "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'none'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
    "Cross-Origin-Resource-Policy": "same-origin", "Connection": "close",
}


def error_response(status, code):
    return status, "application/json; charset=utf-8", canonical_bytes({"ok": False, "error": code})


def body_review_view(root, roots, *, offset=0, limit=25, source="all"):
    """Read the verified excerpt catalog; filter before paging, without writes."""
    if (type(offset) is not int or offset < 0 or type(limit) is not int
            or not 1 <= limit <= 100 or not isinstance(source, str)
            or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,99}", source)):
        raise ValueError("body_review_filter")
    items, first, cursor = [], None, 0
    with BodyAuxiliaryStore(root, repo_roots=roots, readonly=True) as store:
        for _ in range(MAX_BODY_REVIEW_ITEMS // 100 + 1):
            page = store.view(offset=cursor, limit=100)
            if (page.get("ok") is not True or page.get("readOnly") is not True
                    or page.get("publish") is not False or not isinstance(page.get("items"), list)
                    or type(page.get("total")) is not int
                    or not 0 <= page["total"] <= MAX_BODY_REVIEW_ITEMS):
                raise ContractError("rss_body_catalog_shape")
            if first is None:
                first = page
            elif (page["bodyVersion"] != first["bodyVersion"] or page["total"] != first["total"]
                  or page["receiptCount"] != first["receiptCount"]):
                raise ContractError("rss_body_catalog_changed")
            items.extend(page["items"])
            if page["nextOffset"] is None:
                break
            if (type(page["nextOffset"]) is not int or not page["items"]
                    or page["nextOffset"] != cursor + len(page["items"])):
                raise ContractError("rss_body_catalog_pagination")
            cursor = page["nextOffset"]
        else:
            raise ContractError("rss_body_catalog_limit")
    if len(items) != first["total"] or len({(i["signalId"], i["contentHash"]) for i in items}) != len(items):
        raise ContractError("rss_body_catalog_count")
    sources = {}
    for item in items:
        key = item["sourceId"]
        entry = sources.setdefault(key, {"sourceId": key, "sourceName": item["sourceName"], "count": 0})
        entry["sourceName"] = min(entry["sourceName"], item["sourceName"])
        entry["count"] += 1
    selected = [item for item in items if source == "all" or item["sourceId"] == source]
    return {"ok": True, "kind": "rss_body_review_view", "mode": "shadow", "publish": False,
            "readOnly": True, "writesPerformed": False, "liveExecuted": False,
            "bodyVersion": first["bodyVersion"], "receiptCount": first["receiptCount"],
            "catalogTotal": len(items), "sourceCounts": [sources[k] for k in sorted(sources)],
            "sourceFilter": source, "total": len(selected), "offset": offset,
            "nextOffset": offset + limit if offset + limit < len(selected) else None,
            "items": selected[offset:offset + limit]}


def attach_rss_bodies(value, root, roots, *, topics):
    """Decorate only this page with independent, read-only RSS excerpts."""
    pairs = []
    for row in value["items"]:
        doc = row if topics else row["snapshot"]["observation"]
        if topics or doc.get("platform") == "wechat":
            pairs.append({"signalId": doc["signalId"], "contentHash": doc["contentHash"]})
    pairs = [{"signalId": sid, "contentHash": content_hash}
             for sid, content_hash in dict.fromkeys((p["signalId"], p["contentHash"]) for p in pairs)]
    try:
        with BodyAuxiliaryStore(root, repo_roots=roots, readonly=True) as store:
            auxiliary = store.lookup(pairs)
        allowed = {(p["signalId"], p["contentHash"]) for p in pairs}
        found = {}
        for item in auxiliary["items"]:
            identity = item["signalId"], item["contentHash"]
            if identity not in allowed or identity in found:
                raise ContractError("rss_body_lookup_identity")
            found[identity] = item
        decorated = []
        for row in value["items"]:
            doc = row if topics else row["snapshot"]["observation"]
            body = found.get((doc["signalId"], doc["contentHash"]))
            decorated.append({**row, **({"rssBodyAuxiliary": body} if body else {})})
        return {**value, "items": decorated, "rssBodyVersion": auxiliary["bodyVersion"],
                "rssBodyReadOnly": True, "rssBodyAvailable": True}
    except Exception:
        # Supplementary excerpts cannot disable browsing of the frozen queue.
        # Fail closed for all auxiliary content, without echoing paths or data.
        return {**value, "rssBodyVersion": None, "rssBodyReadOnly": True,
                "rssBodyAvailable": False, "rssBodyError": "rss_body_snapshot_unavailable"}


def response(method, target, headers, *, root, roots, port):
    """Pure dispatch seam; exact routes only, never a filesystem path resolver."""
    lower = {key.lower(): value for key, value in headers.items()}
    authority = "127.0.0.1:" + str(port)
    if lower.get("host") != authority:
        return error_response(403, "loopback_host_required")
    if lower.get("origin") not in (None, "http://" + authority):
        return error_response(403, "cross_origin_forbidden")
    if lower.get("sec-fetch-site") not in (None, "same-origin", "none"):
        return error_response(403, "cross_site_forbidden")
    if method not in {"GET", "HEAD"}:
        return error_response(405, "read_only_service")
    if lower.get("transfer-encoding") or lower.get("content-length", "0") != "0":
        return error_response(400, "request_body_forbidden")
    if not isinstance(target, str) or len(target) > 4096 or not target.startswith("/") or target.startswith("//"):
        return error_response(400, "invalid_request_target")
    try:
        parts = urlsplit(target)
        if parts.scheme or parts.netloc or parts.fragment or "\\" in target or "%" in parts.path:
            raise ValueError
        if parts.path in ROUTES and not parts.query:
            filename, media_type = ROUTES[parts.path]
            path = ASSETS / filename
            if path.is_symlink() or ASSETS.is_symlink(): raise ValueError
            data = path.read_bytes()
        elif parts.path == "/api/queue":
            pairs = parse_qsl(parts.query, keep_blank_values=True, strict_parsing=True)
            args = dict(pairs)
            if len(args) != len(pairs) or set(args) - {"offset", "limit", "history"}:
                raise ValueError
            for key in ("offset", "limit"):
                if key in args and not re.fullmatch(r"[0-9]{1,7}", args[key]): raise ValueError
            if args.get("history", "false") not in {"true", "false"}: raise ValueError
            with ReviewStore(root, repo_roots=roots, readonly=True) as store:
                value = store.view(offset=int(args.get("offset", 0)), limit=int(args.get("limit", 50)), history=args.get("history") == "true")
            value = attach_rss_bodies(value, root, roots, topics=False)
            data, media_type = canonical_bytes(value), "application/json; charset=utf-8"
        elif parts.path == "/api/rss-topics":
            pairs = parse_qsl(parts.query, keep_blank_values=True, strict_parsing=True)
            args = dict(pairs)
            if len(args) != len(pairs) or set(args) - {"offset", "limit", "category"}:
                raise ValueError
            for key in ("offset", "limit"):
                if key in args and not re.fullmatch(r"[0-9]{1,7}", args[key]): raise ValueError
            if args.get("category", "recent-topic") not in {
                    "recent-topic", "history", "promotion", "insufficient", "all"}:
                raise ValueError
            if not 1 <= int(args.get("limit", 50)) <= 100:
                raise ValueError
            with TopicReviewStore(root, repo_roots=roots, readonly=True) as store:
                value = store.view(offset=int(args.get("offset", 0)),
                                   limit=int(args.get("limit", 50)),
                                   category=args.get("category", "recent-topic"))
            value = attach_rss_bodies(value, root, roots, topics=True)
            data, media_type = canonical_bytes(value), "application/json; charset=utf-8"
        elif parts.path == "/api/rss-bodies":
            pairs = parse_qsl(parts.query, keep_blank_values=True, strict_parsing=True)
            args = dict(pairs)
            if len(args) != len(pairs) or set(args) - {"offset", "limit", "source"}:
                raise ValueError
            for key in ("offset", "limit"):
                if key in args and not re.fullmatch(r"[0-9]{1,7}", args[key]): raise ValueError
            value = body_review_view(root, roots, offset=int(args.get("offset", 0)),
                                     limit=int(args.get("limit", 25)), source=args.get("source", "all"))
            data, media_type = canonical_bytes(value), "application/json; charset=utf-8"
        elif parts.path == "/api/rss-review-export" and not parts.query:
            from .rss_review_snapshot import export_snapshot
            data = canonical_bytes(export_snapshot(root, roots))
            media_type = "application/json; charset=utf-8"
        else:
            return error_response(404, "route_not_found")
        if len(data) > MAX_RESPONSE:
            return error_response(413, "review_response_limit")
        return 200, media_type, data
    except (ValueError, TypeError) as exc:
        if isinstance(exc, (ContractError, GuardError)):
            return error_response(409, "review_snapshot_unavailable")
        return error_response(400, "invalid_request")
    except Exception:
        return error_response(503, "review_service_unavailable")


def create_server(root, roots, *, port=8767):
    if type(port) is not int or not 0 <= port <= 65535:
        raise ContractError("review_port")
    require_database(root, roots, "reviews.sqlite3")
    # Validate read-only before binding. A missing or incompatible DB cannot be
    # initialized by visiting the UI.
    with ReviewStore(root, repo_roots=roots, readonly=True): pass

    class Handler(BaseHTTPRequestHandler):
        server_version = "VCIQ-ShadowReview"
        sys_version = ""
        def log_message(self, *_): pass
        def _dispatch(self):
            if len(self.headers.get_all("Host", [])) != 1 or any(len(self.headers.get_all(key, [])) > 1 for key in ("Origin", "Content-Length", "Transfer-Encoding", "Sec-Fetch-Site")):
                result = error_response(400, "duplicate_security_header")
            else:
                result = response(self.command, self.path, dict(self.headers), root=root, roots=roots, port=self.server.server_port)
            status, media_type, body = result
            self.send_response(status)
            self.send_header("Content-Type", media_type)
            self.send_header("Content-Length", str(len(body)))
            for key, value in SECURITY_HEADERS.items(): self.send_header(key, value)
            self.end_headers()
            self.close_connection = True
            if self.command != "HEAD": self.wfile.write(body)
        do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = do_TRACE = do_CONNECT = _dispatch
        def send_error(self, code, message=None, explain=None):
            body = canonical_bytes({"ok": False, "error": "invalid_http_request"})
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            for key, value in SECURITY_HEADERS.items(): self.send_header(key, value)
            self.end_headers()
            self.close_connection = True
            if getattr(self, "command", None) != "HEAD": self.wfile.write(body)

    class LoopbackServer(HTTPServer):
        allow_reuse_address = False
        def get_request(self):
            connection, address = super().get_request()
            connection.settimeout(5)
            return connection, address
    return LoopbackServer(("127.0.0.1", port), Handler)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--runtime-config", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8767)
    args = parser.parse_args(argv)
    before = None
    try:
        root, roots = settings(args.state_dir, args.runtime_config)
        before = protected_snapshot(ROOT)
        with create_server(root, roots, port=args.port) as server:
            print(json.dumps({"url": "http://127.0.0.1:" + str(server.server_port), "readOnly": True,
                "mode": "shadow", "publish": False, "liveExecuted": False}), flush=True)
            try: server.serve_forever(poll_interval=0.2)
            except KeyboardInterrupt: pass
        assert_unchanged(before, repo_root=ROOT)
        return 0
    except (ContractError, GuardError) as exc:
        code = exc.code
    except Exception:
        code = "review_service_start_failed"
    if before is not None:
        try: assert_unchanged(before, repo_root=ROOT)
        except GuardError: code = "production_modified"
    print(json.dumps({"ok": False, "error": code, "liveExecuted": False}), file=sys.stderr)
    return 2


if __name__ == "__main__": raise SystemExit(main())
