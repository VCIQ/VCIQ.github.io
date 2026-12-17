"""Isolated Pages fixture acceptance using already recorded real snapshots.

This test is not a publisher or a historical article approval. Historical rows
are test inputs only; their current live publication eligibility is not inferred.
No fixture is committed, uploaded, or deployed. Never run on a main writer.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from tools import tracking_quality
from tools.prelisting_company_scope import configured_companies, classified_company
from tools.prelisting_independent_index import build_index
from tools.prelisting_index_governance import governance_sha256
from tools.verify_prelisting_company_display import StaticPage

HISTORIC = "6adefe0b6e6208fcaf8ec0d20e55e3dd460195d4"
ARTICLES = Path("public/data/articles.json")
INDEX = Path("public/data/prelisting_independent_index.json")
OUT_ARTICLES = Path("out/data/articles.json")
OUT_INDEX = Path("out/data/prelisting_independent_index.json")


def require_isolation():
    if (os.environ.get("GITHUB_EVENT_NAME") != "pull_request"
            or os.environ.get("GITHUB_HEAD_REF") != "feat/prelisting-independent-retention-20261217"):
        raise ValueError("fixture is restricted to the independent PR checkout")
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    if event.get("number") != 908:
        raise ValueError("fixture requires PR 908")


def stage():
    if INDEX.exists():
        raise ValueError("will not overwrite any existing index")
    snapshot = ARTICLES.read_bytes()
    current = json.loads(snapshot)
    historic_bytes = subprocess.check_output(["git", "show", HISTORIC + ":public/data/articles.json"])
    historic = json.loads(historic_bytes)
    if (historic.get("qualityGate", {}).get("passed") is not True
            or historic.get("articleCount") != len(historic["articles"])):
        raise ValueError("historical test snapshot failed its original quality contract")
    companies = configured_companies()
    # Test the UI's supplemental-row path with real earlier rows, not newly
    # discovered articles. This is intentionally NOT a restoration decision.
    # Avoid obvious same-event collisions. Use the actual date window and
    # current structured attribution; never alter the row's publication date.
    fixture_history = []
    for row in historic["articles"]:
        if not classified_company(row, companies):
            continue
        if any(tracking_quality._same_event(row, other)
               for other in [*current["articles"], *fixture_history]):
            continue
        fixture_history.append(row)
    disabled = {s["id"] for s in current.get("sourceStatus", [])
                if s.get("status") == "disabled"}
    result = build_index(snapshot, approved_capacity_rows=[],
                         revalidated_history=fixture_history,
                         companies=companies, as_of=datetime.now(UTC).date(),
                         governance_sha256=governance_sha256(),
                         disabled_sources=disabled)
    counts = {origin: sum(row["origin"] == origin for row in result["rows"])
              for origin in ("snapshot", "history")}
    if not all(counts.values()):
        raise ValueError("fixture must exercise both snapshot and supplemental rows")
    with INDEX.open("x", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, separators=(",", ":"))
    if ARTICLES.read_bytes() != snapshot:
        raise ValueError("fixture changed the article snapshot")
    print(json.dumps({"testOnly": True, "snapshotRows": counts["snapshot"],
                      "historicalFixtureRows": counts["history"],
                      "snapshotSha256": result["snapshotSha256"],
                      "indexSha256": hashlib.sha256(INDEX.read_bytes()).hexdigest()}))


def verify():
    raw = INDEX.read_bytes()
    index = json.loads(raw)
    snapshot = ARTICLES.read_bytes()
    if (OUT_ARTICLES.read_bytes() != snapshot
            or hashlib.sha256(snapshot).hexdigest() != index["snapshotSha256"]
            or OUT_INDEX.read_bytes() != raw):
        raise ValueError("built snapshot/index bytes do not match the fixture")
    companies = configured_companies()
    by_company = {company["company"]: company for company in companies}
    pages = {}
    def links(route):
        if route not in pages:
            path = Path("out") / route / "index.html"
            parser = StaticPage("https://vciq.github.io/" + route + "/")
            parser.feed(path.read_text(encoding="utf-8"))
            pages[route] = parser.links
        return pages[route]
    # Every configured company has either a dedicated page or its actual
    # watchlist track route. Check both track pages for all indexed rows.
    for company in companies:
        route = ("companies/" + company["companySlug"] if company["companySlug"]
                 else "technology/" + company["trackSlug"])
        links(route)
    for row in index["rows"]:
        company = by_company[row["company"]]
        url = row["article"]["source"]["url"]
        routes = ["technology/" + company["trackSlug"]]
        if company["companySlug"]:
            routes.append("companies/" + company["companySlug"])
        if any(url not in links(route) for route in routes):
            raise ValueError("indexed original link missing from rendered company/track route")
    # Exercise the *actual export* stale-file guard after the valid artifact
    # has passed the existing build, storage, static-link and route budgets.
    # Change only the disposable export copy, not the source index.
    stale = {**index, "governanceSha256": "0" * 64}
    OUT_INDEX.write_text(json.dumps(stale, ensure_ascii=False), encoding="utf-8")
    subprocess.run(["node", "--import", "tsx", "scripts/guard-prelisting-index-export.ts"], check=True)
    if OUT_INDEX.exists() or INDEX.read_bytes() != raw or ARTICLES.read_bytes() != snapshot:
        raise ValueError("stale export guard did not isolate the fixture")
    INDEX.unlink()
    print(json.dumps({"testOnly": True, "companyRoutesChecked": len(companies),
                      "distinctRoutesChecked": len(pages), "linksChecked": len(index["rows"]),
                      "fixtureCompanyCoverage": len({r["company"] for r in index["rows"]}),
                      "indexSha256": hashlib.sha256(raw).hexdigest(),
                      "snapshotSha256": index["snapshotSha256"],
                      "staleExportRemoved": True, "browserInteractionTested": False}))


if __name__ == "__main__":
    require_isolation()
    if sys.argv[1:] == ["stage"]:
        stage()
    elif sys.argv[1:] == ["verify"]:
        verify()
    else:
        raise SystemExit("expected stage or verify")
