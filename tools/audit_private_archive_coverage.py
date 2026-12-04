"""Read-only, aggregate audit of raw-parser identity coverage.

An adapter link is diagnostic evidence, never a substitute for an exact
parser identity. This report neither edits the archived ledger nor upgrades
its coverage/publication flags. Source IDs are hashed; article identities,
titles, URLs, candidate records and raw errors never leave the private client.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
import hashlib
import json
from pathlib import Path
import re
import sys

from .article_candidate_ledger import private_ledger_path
from .finalize_candidate_ledger import _ledger_key
from .inspect_candidate_ledger_archive import _read_private_file
from .private_candidate_archive_store import restore_archive_row
from .upload_private_candidate_ledger import PsqlArchiveClient


DIGEST = re.compile(r"[0-9a-f]{64}")
GAP_KINDS = (
    "explicit-adapter-path-from-parser", "same-source-url-different-identity",
    "adapter-observed-without-parser-path", "no-recorded-identity-evidence",
)


def adapter_key(row):
    # Discovery-only records can have no article ID; keep them as observations,
    # not accepted article identities. Do not infer a link from an empty ID.
    if not isinstance(row, dict) or not isinstance(row.get("articleId"), str):
        raise ValueError("invalid adapter identity")
    if not isinstance(row.get("sourceId"), str) or not isinstance(row.get("urlSha256"), str):
        raise ValueError("invalid adapter identity")
    if not DIGEST.fullmatch(row["urlSha256"]):
        raise ValueError("invalid adapter identity")
    return row["articleId"], row["sourceId"], row["urlSha256"]


def summarize(ledger: dict) -> dict:
    if not isinstance(ledger, dict) or ledger.get("schemaVersion") != 2:
        raise ValueError("invalid ledger schema")
    candidates = ledger.get("candidates")
    raw = ledger.get("rawCandidates")
    adapters = ledger.get("adapterDecisions", [])
    if not all(isinstance(x, list) for x in (candidates, raw, adapters)):
        raise ValueError("invalid candidate arrays")

    accepted = set()
    for row in candidates:
        key = _ledger_key(row)
        if row.get("origin") not in {"baseline", "crawl-accepted"}:
            raise ValueError("invalid candidate origin")
        if row["origin"] == "crawl-accepted":
            accepted.add(key)
    parser = set()
    for row in raw:
        if not isinstance(row, dict):
            raise ValueError("invalid parser row")
        if "acceptedIdentity" in row:
            parser.add(_ledger_key(row["acceptedIdentity"]))
    direct = accepted & parser
    missing = accepted - parser
    expected = {
        "uniqueCrawlAcceptedIdentities": len(accepted),
        "matchedRawParserIdentities": len(direct),
        "unmatchedRawParserIdentities": len(missing),
    }
    stored = ledger.get("rawParserIdentityCoverage")
    if (not isinstance(stored, dict) or set(stored) != set(expected)
            or any(type(stored[k]) is not int or stored[k] != v for k, v in expected.items())):
        raise ValueError("stored coverage does not match recomputation")
    binding = ledger.get("publicationBinding")
    if binding is not None and (not isinstance(binding, dict)
            or type(binding.get("rawParserCoverageComplete")) is not bool
            or binding["rawParserCoverageComplete"] != (not missing)):
        raise ValueError("binding coverage does not match recomputation")

    # Directed, explicitly recorded representative links only. Do not join by
    # article title, URL normalization, destination hash, or reverse edge.
    graph = defaultdict(set)
    adapter_seen = set()
    for row in adapters:
        if not isinstance(row, dict):
            raise ValueError("invalid adapter row")
        source = adapter_key(row.get("inputIdentity"))
        adapter_seen.add(source)
        if "representativeIdentity" in row:
            target = adapter_key(row["representativeIdentity"])
            adapter_seen.add(target)
            if source[0] and target[0] and source != target:
                graph[source].add(target)
    reachable = set(parser)
    queue = deque(parser)
    while queue:
        for target in graph.get(queue.popleft(), ()):
            if target not in reachable:
                reachable.add(target)
                queue.append(target)
    parser_source_urls = {(key[1], key[2]) for key in parser}
    classifications = Counter()
    sources = defaultdict(Counter)
    for key in accepted:
        source_hash = hashlib.sha256(key[1].encode("utf-8")).hexdigest()
        row = sources[source_hash]
        row["accepted"] += 1
        if key in direct:
            row["exactParserMatch"] += 1
            continue
        row["missingExactParserMatch"] += 1
        if key in reachable:
            category = GAP_KINDS[0]
        elif (key[1], key[2]) in parser_source_urls:
            category = GAP_KINDS[1]
        elif key in adapter_seen:
            category = GAP_KINDS[2]
        else:
            category = GAP_KINDS[3]
        classifications[category] += 1
        row[category] += 1

    # Only sources with gaps; source names can be resolved against the public
    # configured registry by the authorized operator. No candidate hashes.
    source_rows = [
        {"sourceIdSha256": digest, "accepted": counts["accepted"],
         "exactParserMatch": counts["exactParserMatch"],
         "missingExactParserMatch": counts["missingExactParserMatch"],
         "gapKinds": {kind: counts[kind] for kind in GAP_KINDS}}
        for digest, counts in sources.items() if counts["missingExactParserMatch"]
    ]
    source_rows.sort(key=lambda row: (-row["missingExactParserMatch"], row["sourceIdSha256"]))
    return {"schemaVersion": 1, "kind": "private-archive-parser-coverage-audit",
            "coverage": expected, "exactParserCoverageComplete": not missing,
            "rawOccurrences": len(raw), "adapterOccurrences": len(adapters),
            "gapKinds": {kind: classifications[kind] for kind in GAP_KINDS},
            "gapSourceCount": len(source_rows), "gapSources": source_rows,
            "archiveModified": False, "publicationVerified": False}


def read_archived(digest: str, *, client=None) -> dict:
    if not isinstance(digest, str) or not DIGEST.fullmatch(digest):
        raise ValueError("invalid archive digest")
    client = PsqlArchiveClient() if client is None else client
    # read() performs the existing dedicated-identity and capacity guard.
    # No preflight write-budget requirement for an existing archive read.
    row = client.read(digest)
    restored = restore_archive_row(row)
    if row["raw_sha256"] != digest or hashlib.sha256(restored).hexdigest() != digest:
        raise ValueError("archive digest mismatch")
    result = summarize(json.loads(restored))
    result["archiveExactBytesVerified"] = True
    result["databaseContacted"] = True
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--ledger", type=Path)
    modes.add_argument("--archive-sha256")
    parser.add_argument("--require-complete", action="store_true",
                        help="Return nonzero after the safe report unless exact parser coverage is complete")
    args = parser.parse_args(argv)
    try:
        if args.ledger:
            result = summarize(json.loads(_read_private_file(private_ledger_path(args.ledger))))
            result["archiveExactBytesVerified"] = False
            result["databaseContacted"] = False
        else:
            result = read_archived(args.archive_sha256)
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        print("Private coverage audit failed: invalid or unavailable evidence", file=sys.stderr)
        return 1
    # Historical diagnosis remains successful when it finds a gap. Production
    # callers opt into a strict gate, after receiving the same safe summary.
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return int(args.require_complete and result.get("exactParserCoverageComplete") is not True)


if __name__ == "__main__":
    raise SystemExit(main())
