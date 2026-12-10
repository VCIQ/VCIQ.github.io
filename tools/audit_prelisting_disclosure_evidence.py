#!/usr/bin/env python3
"""Read-only recheck of six explicitly reviewed CNINFO disclosure documents.

PDF byte fingerprints and page-reviewed facts are distinct observations.
This tool checks transport and byte identity against a pinned fetch; it is
not a PDF text parser, a financing event adjudicator, or a publication route.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import socket
import ssl
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener

try:
    from .audit_prelisting_direct_evidence import SameDocumentRedirect, watched_names
    from .article_candidate_ledger import private_ledger_path, write_private_ledger
    from . import crawl_with_tracking as tracking
except ImportError:
    from audit_prelisting_direct_evidence import SameDocumentRedirect, watched_names
    from article_candidate_ledger import private_ledger_path, write_private_ledger
    import crawl_with_tracking as tracking


MAX_BYTES = 8_000_000
REVIEW_DATE = "2026-12-02"
SOURCE_REF = "35162b54328963c36441d2be64940bf7fb23c8db"


def disclosure(source_id, company, code, announcement, document_id,
               path_date, signature_date, pages, reviewed_pages, size, sha256, **facts):
    return {
        "sourceId": source_id, "company": company, "issuerCode": code,
        "announcementNumber": announcement,
        "url": f"https://static.cninfo.com.cn/finalpage/{path_date}/{document_id}.PDF",
        "disclosurePathDate": path_date, "documentSignatureDate": signature_date,
        "pageCountAsReviewed": pages, "reviewedPagesOneBased": reviewed_pages,
        "pinnedByteCount": size, "pinnedPdfSha256": sha256,
        "reviewedFacts": facts,
    }


DOCUMENTS = (
    disclosure("sunwoda_c", "欣旺达动力", "300207", "2026-040", "1225332076",
               "2026-05-27", "2026-05-26", 25, [1, 2, 25], 257141,
               "b3bf4fdbc1b441cba6b4a449d00e4598cee1d1b80abf6efb072ec3c5ec2ae3bc",
               roundAsDisclosed="C", stageAtDisclosure="proposed-investment",
               cashContributionProposedCny=1679800000, direction="inbound",
               exactPaymentDate=None, exactClosingDate=None),
    disclosure("sunwoda_cplus", "欣旺达动力", "300207", "2026-068", "1225441674",
               "2026-07-24", "2026-07-24", 17, [1, 2, 17], 219286,
               "67cde3eb8b4b24bef7cbdb0baf0c7f914f138b433fcea8d26482d9e00ebe69b8",
               roundAsDisclosed="C+", stageAtDisclosure="proposed-investment",
               cashContributionProposedCny=805000000, direction="inbound",
               exactPaymentDate=None, exactClosingDate=None),
    disclosure("sunwoda_cpp", "欣旺达动力", "300207", "2026-087", "1225549478",
               "2026-09-05", "2026-09-04", 14, [1, 2, 14], 213475,
               "a83d0d95fbeebe6a93a3ecca4c91657e25143b989951bb1e0b0671898e6c9e4f",
               roundAsDisclosed="C++", stageAtDisclosure="proposed-investment",
               cashContributionProposedCny=2650000000, direction="inbound",
               exactPaymentDate=None, exactClosingDate=None),
    disclosure("sunwoda_cppp", "欣旺达动力", "300207", "2026-099", "1225643820",
               "2026-10-30", "2026-10-30", 13, [1, 2, 13], 201318,
               "95e3ea5aa057a1fe09861670f253ea5eaf1ef395af0e8840fa1691120015d968",
               roundAsDisclosed="C+++", stageAtDisclosure="signed-pending-shareholder-approval",
               cashContributionProposedCny=1700000000, direction="inbound",
               investorAsDisclosed="瀚星创业投资有限公司",
               exactPaymentDate=None, exactClosingDate=None),
    disclosure("sunwoda_progress", "欣旺达动力", "300207", "2026-114", "1225691694",
               "2026-11-27", "2026-11-27", 3, [1, 3], 85643,
               "3944b3fb5f0cacdfe8b85ec72e6e56bfbdad1f01f5059cdd69b8d03b3e4a6213",
               stageAtDisclosure="payment-reported-received-and-registration-completed",
               relatesToSourceId="sunwoda_cppp", relationKind="subsequent-progress",
               investorAsDisclosed="瀚星创业投资有限公司", direction="inbound",
               cashContributionProposedCny=None, paymentReceivedBy="2026-11-27",
               registrationDate="2026-11-27", exactPaymentDate=None, exactClosingDate=None),
    disclosure("xinfeng_outbound_restructuring_primary", "芯峰光电", "000632", "2026-129",
               "1225665118", "2026-11-11", "2026-11-11", 9, [1, 2, 9], 238686,
               "33d4ecdf700cbdf2b23dc2320a9f950dafbff1f4e5b0ed6c4a6a3e88a289e1e8",
               stageAtDisclosure="restructuring-agreement-signed-not-completed",
               direction="outbound", financingRecipient="福建三木集团股份有限公司",
               agreementDate="2026-11-07", cashContributionProposedCny=None,
               exactPaymentDate=None, exactClosingDate=None),
)


def fetch_pdf(url):
    if url not in {document["url"] for document in DOCUMENTS}:
        raise ValueError("unreviewed disclosure URL")
    opener = build_opener(SameDocumentRedirect(url))
    request = Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/pdf"})
    try:
        with opener.open(request, timeout=10) as response:
            if response.geturl() != url:
                raise ValueError("unexpected disclosure URL")
            return response.read(MAX_BYTES + 1)
    except URLError as exc:
        # Python on some Macs lacks the system trust store. System curl still
        # verifies the peer certificate; do not fall back for 403/429, DNS,
        # proxy, handshake, HTTP, or any unrelated failure. Never use -k.
        if not isinstance(exc.reason, ssl.SSLCertVerificationError):
            raise
        return fetch_pdf_with_system_tls(url)


def fetch_pdf_with_system_tls(url):
    """Bounded same-document curl GET with independent, verified system TLS."""
    if url not in {document["url"] for document in DOCUMENTS}:
        raise ValueError("unreviewed disclosure URL")
    try:
        run = subprocess.run([
            "curl", "--silent", "--show-error", "--proto", "=https",
            "--connect-timeout", "5", "--max-time", "12",
            "--max-filesize", str(MAX_BYTES),
            "--user-agent", "Mozilla/5.0", "--header", "Accept: application/pdf",
            "--write-out", "\n%{http_code}\t%{content_type}", url,
        ], capture_output=True, timeout=15, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ConnectionError("verified system TLS transport unavailable") from exc
    payload, delim, trailer = run.stdout.rpartition(b"\n")
    status, tab, content_type = trailer.partition(b"\t")
    if (run.returncode != 0 or not delim or not tab or status != b"200"
            or b"application/pdf" not in content_type.lower()
            or not payload.startswith(b"%PDF-") or len(payload) > MAX_BYTES):
        raise ConnectionError("verified system TLS document fetch rejected")
    # Do not follow redirects, do not add credentials or cookies, and never
    # waive the independent pinned fingerprint check in observe().
    return payload


def transport_failure(exc):
    """Safe error classes only: never emit proxy URLs, request headers or error text."""
    cause = exc.reason if isinstance(exc, URLError) else exc
    if isinstance(cause, ssl.SSLCertVerificationError):
        category = "tls_certificate_verification"
    elif isinstance(cause, ssl.SSLError):
        category = "tls_handshake"
    elif isinstance(cause, (TimeoutError, socket.timeout)):
        category = "timeout"
    elif isinstance(cause, socket.gaierror):
        category = "dns_resolution"
    elif isinstance(cause, HTTPError):
        category = "http_status"
    elif isinstance(cause, ConnectionError):
        category = "connection"
    else:
        category = "other_transport_error"
    return {"errorType": type(exc).__name__, "causeType": type(cause).__name__,
            "transportFailureClass": category}


def observe(document, fetch):
    row = {key: document[key] for key in (
        "sourceId", "company", "issuerCode", "announcementNumber", "url",
        "disclosurePathDate", "documentSignatureDate", "pageCountAsReviewed",
        "reviewedPagesOneBased",
    )}
    row.update(pageReviewDate=REVIEW_DATE, sourceResearchRef=SOURCE_REF,
               automaticBodyVerification=False, reviewOnly=True, goldEligible=False)
    try:
        data = fetch(document["url"])
    except Exception as exc:
        row.update(status="fetch-error", **transport_failure(exc))
        return row
    row["bytes"] = len(data)
    if len(data) > MAX_BYTES or not data.startswith(b"%PDF-"):
        row["status"] = "invalid-or-oversized-pdf"
        return row
    row["pdfSha256"] = hashlib.sha256(data).hexdigest()
    if len(data) != document["pinnedByteCount"] or row["pdfSha256"] != document["pinnedPdfSha256"]:
        row["status"] = "pdf-fingerprint-changed-needs-review"
        return row
    row.update(status="pinned-pdf-fingerprint-observed",
               priorPageReviewedFacts=dict(document["reviewedFacts"]))
    return row


def summarize(rows):
    matched = [r for r in rows if r["status"] == "pinned-pdf-fingerprint-observed"]
    return {
        "attemptedDocuments": len(rows), "matchedPdfFingerprints": len(matched),
        "companiesWithMatchedPdf": len({r["company"] for r in matched}),
        "automaticBodyVerifiedDocuments": 0,
        "newFinancingEvents": 0, "actualFinancingAmountCny": None,
        "snapshotPublished": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    output = parser.add_mutually_exclusive_group(required=True)
    output.add_argument("--stdout-only", action="store_true")
    output.add_argument("--report", type=Path)
    parser.add_argument("--company", action="append", default=[])
    args = parser.parse_args()
    target = private_ledger_path(args.report) if args.report else None
    if target is not None and target.exists():
        parser.error("use a new diagnostic report filename")
    companies = set(args.company)
    available = {row["company"] for row in DOCUMENTS}
    if companies - available:
        parser.error("unknown reviewed disclosure company")
    selected = [row for row in DOCUMENTS if not companies or row["company"] in companies]
    if not available.issubset(watched_names(tracking.load_tracking())):
        raise ValueError("selected disclosure company outside current watchlist")
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(lambda doc: observe(doc, fetch_pdf), selected))
    report = {
        "kind": "prelisting-disclosure-fingerprint-shadow",
        "observedAt": datetime.now(UTC).isoformat(),
        "note": "Pinned transport fingerprints and separate prior page review; not automatic PDF body extraction or financing adjudication. The web-rendered review and byte fetch were separate requests.",
        "summary": summarize(rows), "observations": rows,
        "reportPersisted": target is not None,
    }
    if target is not None:
        write_private_ledger(target, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(report["summary"]["matchedPdfFingerprints"] != len(selected))


if __name__ == "__main__":
    raise SystemExit(main())
