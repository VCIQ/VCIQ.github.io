"""Bounded loopback HTTP acceptance against existing private review databases.

Starts an ephemeral local server, reads the real HTTP routes, then closes it.
No external request, collector, decision, synchronization or database write runs.
"""
from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import sys
import threading
from pathlib import Path

from .batch import ROOT
from .contracts import ContractError
from .guard import GuardError, assert_unchanged, output_path, protected_snapshot
from .review_cli import settings
from .review_web import create_server, MAX_RESPONSE


def _files(root, roots):
    result = {}
    for name in ("signals.sqlite3", "reviews.sqlite3", "topic-reviews.sqlite3", "runtime.json", "shadow.stop"):
        path = output_path(root, name, repo_roots=roots)
        with path.open("rb") as source:
            result[name] = hashlib.file_digest(source, "sha256").hexdigest()
    auxiliary = output_path(root, "rss-body-auxiliary.sqlite3", repo_roots=roots)
    if auxiliary.exists():
        with auxiliary.open("rb") as source:
            result[auxiliary.name] = hashlib.file_digest(source, "sha256").hexdigest()
    return result


def check(root, roots):
    before = _files(root, roots)
    routes = []
    with create_server(root, roots, port=0) as server:
        thread = threading.Thread(target=lambda: server.serve_forever(poll_interval=0.05), daemon=True)
        thread.start()
        def get(path, expected=200, *, method="GET", headers=None):
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
            try:
                connection.request(method, path, headers=headers or {})
                response = connection.getresponse()
                data = response.read(MAX_RESPONSE + 1)
                if (response.status != expected or len(data) > MAX_RESPONSE
                        or response.getheader("Cache-Control") != "no-store"
                        or response.getheader("Access-Control-Allow-Origin") is not None):
                    raise ContractError("review_http_acceptance")
                routes.append({"path": path, "method": method, "status": response.status,
                               "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
                return data
            finally:
                connection.close()

        def pages(path, version_key):
            items, offset, first, seen = [], 0, None, set()
            for _ in range(100):
                separator = "&" if "?" in path else "?"
                value = json.loads(get(path + separator + "limit=100&offset=" + str(offset)))
                if not value.get("ok") or value.get("publish") is not False or value.get("mode") != "shadow":
                    raise ContractError("review_http_page_shape")
                if first is None: first = value
                if (value[version_key] != first[version_key] or value["total"] != first["total"]
                        or value.get("rssBodyVersion") != first.get("rssBodyVersion")
                        or not isinstance(value["items"], list)):
                    raise ContractError("review_http_page_changed")
                items.extend(value["items"])
                next_offset = value["nextOffset"]
                if next_offset is None:
                    if len(items) != first["total"]: raise ContractError("review_http_count")
                    return {**first, "items": items, "offset": 0, "nextOffset": None}
                if type(next_offset) is not int or next_offset <= offset or next_offset in seen:
                    raise ContractError("review_http_pagination")
                seen.add(next_offset); offset = next_offset
            raise ContractError("review_http_page_limit")

        try:
            html = get("/")
            if b'id="topic-category"' not in html: raise ContractError("review_topic_ui_missing")
            get("/app.js"); get("/style.css")
            main = pages("/api/queue", "queueVersion")
            topics = pages("/api/rss-topics?category=all", "topicVersion")
            identities = {(row["signalId"], row["contentHash"]) for row in topics["items"]}
            if len(identities) != len(topics["items"]): raise ContractError("review_topic_duplicate")
            categories = {}
            for category in ("recent-topic", "history", "promotion", "insufficient"):
                selected = pages("/api/rss-topics?category=" + category, "topicVersion")
                if any(row["category"] != category for row in selected["items"]):
                    raise ContractError("review_topic_filter")
                expected_keys = {(r["signalId"], r["contentHash"]) for r in topics["items"] if r["category"] == category}
                if {(r["signalId"], r["contentHash"]) for r in selected["items"]} != expected_keys:
                    raise ContractError("review_topic_filter_difference")
                categories[category] = selected["total"]
            if categories != topics["categoryCounts"] or sum(categories.values()) != topics["catalogTotal"]:
                raise ContractError("review_topic_category_counts")
            body_items = [row['rssBodyAuxiliary'] for row in topics['items'] if 'rssBodyAuxiliary' in row]
            for row in topics['items']:
                if 'rssBodyAuxiliary' not in row: continue
                body = row['rssBodyAuxiliary']
                if (body['signalId'] != row['signalId'] or body['contentHash'] != row['contentHash']
                        or body['contentOrigin'] != 'rss-aggregator' or body['linkageScope'] != 'article-identity'
                        or not 0 < len(body['excerpt']) <= 240
                        or any(body[k] is not False for k in ('originalVerified', 'factVerified', 'entityConfirmed', 'publish', 'fullBodyRetained', 'fullBodyReplayable'))):
                    raise ContractError('review_rss_body_evidence_boundary')
            body_catalog = pages('/api/rss-bodies?source=all', 'bodyVersion')
            bodies_by_key = {(row['signalId'], row['contentHash']): row for row in body_catalog['items']}
            if (len(bodies_by_key) != body_catalog['catalogTotal']
                    or body_catalog['bodyVersion'] != topics.get('rssBodyVersion')
                    or any(bodies_by_key.get((row['signalId'], row['contentHash'])) != row for row in body_items)):
                raise ContractError('review_body_catalog_difference')
            body_source_counts = {}
            for source in body_catalog['sourceCounts']:
                source_id = source['sourceId']
                selected = pages('/api/rss-bodies?source=' + source_id, 'bodyVersion')
                expected = [row for row in body_catalog['items'] if row['sourceId'] == source_id]
                if (selected['items'] != expected or selected['total'] != source['count']
                        or selected['sourceCounts'] != body_catalog['sourceCounts']
                        or selected['bodyVersion'] != body_catalog['bodyVersion']):
                    raise ContractError('review_body_source_filter_difference')
                body_source_counts[source_id] = selected['total']
            empty_body = pages('/api/rss-bodies?source=source-not-in-catalog', 'bodyVersion')
            if (empty_body['items'] or empty_body['total'] != 0
                    or empty_body['bodyVersion'] != body_catalog['bodyVersion']
                    or empty_body['sourceCounts'] != body_catalog['sourceCounts']):
                raise ContractError('review_body_empty_filter_difference')
            if sum(body_source_counts.values()) != body_catalog['catalogTotal']:
                raise ContractError('review_body_source_counts')
            get('/api/rss-bodies', 405, method='POST')
            get('/api/rss-bodies?source=../', 400)
            get("/api/rss-topics", 405, method="POST")
            get("/api/rss-topics", 403, headers={"Host": "outside.invalid"})
            get("/runtime.json", 404)
            get("/api/rss-topics?category=../", 400)
        finally:
            server.shutdown(); thread.join(timeout=5)
    after = _files(root, roots)
    if before != after: raise ContractError("review_http_state_changed")
    return {"ok": True, "kind": "rss_review_http_acceptance", "mode": "shadow", "publish": False,
            "writesPerformed": False, "externalNetworkRequests": 0, "loopbackRequests": len(routes),
            "serverClosed": True, "privateStateUnchanged": True, "privateFileHashes": after,
            "mainQueueCount": main["total"], "mainQueueVersion": main["queueVersion"],
            "rssBodyItemCount": len(body_items), "rssBodyVersion": topics.get('rssBodyVersion'),
            "rssBodyAvailable": topics.get('rssBodyAvailable'),
            "bodyReviewCatalog": body_catalog, "bodyReviewSourceCounts": body_source_counts,
            "bodyReviewReadOnly": True,
            "topicCatalog": topics, "routes": routes}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--runtime-config", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        root, roots = settings(args.state_dir, args.runtime_config)
        protected = protected_snapshot(ROOT)
        result = check(root, roots)
        assert_unchanged(protected, repo_root=ROOT)
    except (ContractError, GuardError) as exc:
        print(json.dumps({"ok": False, "error": exc.code, "mode": "shadow", "publish": False}), file=sys.stderr)
        return 2
    except Exception:
        print(json.dumps({"ok": False, "error": "review_http_check_failed", "mode": "shadow", "publish": False}), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
