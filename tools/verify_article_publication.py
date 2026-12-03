#!/usr/bin/env python3
"""Read-only verification of a specific published article snapshot.

This checks public file bytes, deployment provenance and static HTML links.
It does not publish data, prove browser interaction, or establish that rolling
retention is enabled. The homepage may also merge a separate ranked projection.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, build_opener

from . import article_candidate_ledger as audit
from . import adaptive_public_sources as transport
from .audit_prelisting_direct_evidence import SameDocumentRedirect
from .audit_site_bounded_recall import MAX_BYTES, decode_document_payload
from .snapshot_retention import canonical_article_url

BASE = 'https://vciq.github.io'
PROVENANCE = BASE + '/build-provenance.json'
SNAPSHOT = BASE + '/data/articles.json'
HOMEPAGE = BASE + '/'
PROJECTION = BASE + '/data/ranked-intelligence.json'
ENDPOINTS = frozenset({PROVENANCE, SNAPSHOT, HOMEPAGE, PROJECTION})
COMMIT = re.compile(r'[0-9a-f]{40}')
DIGEST = re.compile(r'[0-9a-f]{64}')


class VerificationError(ValueError):
    """A fixed, non-sensitive diagnostic code."""


def fetch_public_bytes(url):
    if url not in ENDPOINTS:
        raise VerificationError('endpoint-out-of-scope')
    request = Request(url, headers={'User-Agent': transport.BROWSER_USER_AGENT,
        'Accept-Encoding': 'identity', 'Cache-Control': 'no-cache'})
    with build_opener(SameDocumentRedirect(url)).open(request, timeout=6) as response:
        if response.geturl() != url or response.status != 200:
            raise VerificationError('unexpected-public-response')
        wire = response.read(MAX_BYTES + 1)
        encoding = (response.headers.get('Content-Encoding') or 'identity').strip().lower()
        # Reuse the reviewed transfer decoder to enforce encoding signatures and
        # both wire/expanded byte limits. Keep original decoded entity bytes for
        # hashing rather than re-encoding its decoded text.
        decode_document_payload(wire, url, encoding,
                                response.headers.get_content_charset())
        if encoding == 'gzip':
            with gzip.GzipFile(fileobj=io.BytesIO(wire)) as compressed:
                data = compressed.read(MAX_BYTES + 1)
        else:
            data = wire
        if len(data) > MAX_BYTES:
            raise VerificationError('public-document-too-large')
        return data


def _capture(fetch, url):
    data = fetch(url)
    if not isinstance(data, bytes):
        raise VerificationError('non-byte-public-document')
    if len(data) > MAX_BYTES:
        raise VerificationError('public-document-too-large')
    return data, {'path': url.removeprefix(BASE), 'sizeBytes': len(data),
                  'sha256': hashlib.sha256(data).hexdigest()}


def _json(data):
    try:
        payload = json.loads(data)
    except (ValueError, UnicodeError):
        raise VerificationError('invalid-public-json') from None
    if not isinstance(payload, dict):
        raise VerificationError('public-json-not-object')
    return payload


def _timestamp(value):
    if not isinstance(value, str) or len(value) > 40:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return value if parsed.tzinfo is not None else None
    except ValueError:
        return None


def _provenance(payload, expected_commit):
    required = {
        'schemaVersion': 1, 'repository': 'VCIQ/VCIQ.github.io',
        'jobId': 'pages-deploy', 'sourceRef': 'refs/heads/main',
        'qualityGate': 'passed', 'failurePolicy': 'retain-last-good',
    }
    if (type(payload.get('schemaVersion')) is not int
            or any(payload.get(k) != v for k, v in required.items())):
        raise VerificationError('invalid-deployment-provenance')
    sha, run = payload.get('sourceSha'), payload.get('runId')
    if (not isinstance(sha, str) or not COMMIT.fullmatch(sha)
            or not isinstance(run, str)
            or not re.fullmatch(r'gha:[1-9][0-9]*:[1-9][0-9]*:pages-deploy', run)):
        raise VerificationError('invalid-deployment-identity')
    if sha != expected_commit:
        raise VerificationError('unexpected-deployed-commit')
    return {'sourceSha': sha, 'runId': run,
            'generatedAt': _timestamp(payload.get('generatedAt'))}


def _url(value):
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parts = urlsplit(value.strip())
        if (parts.scheme.lower() not in {'http', 'https'} or not parts.hostname
                or parts.username is not None or parts.password is not None):
            return None
        parts.port
    except ValueError:
        return None
    return canonical_article_url({'source': {'url': value}})


def _snapshot(payload, expected_count):
    rows = payload.get('articles')
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise VerificationError('invalid-article-array')
    count = payload.get('articleCount')
    if type(count) is not int or count != len(rows) or count != expected_count:
        raise VerificationError('article-count-mismatch')
    ids, urls = [], []
    for row in rows:
        article_id = row.get('id')
        source = row.get('source')
        if not isinstance(article_id, str) or not article_id.strip():
            raise VerificationError('empty-or-invalid-article-id')
        if not isinstance(source, dict) or not (url := _url(source.get('url'))):
            raise VerificationError('empty-or-invalid-article-url')
        ids.append(article_id.strip())
        urls.append(url)
    if len(set(ids)) != count:
        raise VerificationError('duplicate-article-ids')
    if len(set(urls)) != count:
        raise VerificationError('duplicate-canonical-urls')
    refresh = payload.get('refreshAudit')
    refresh = refresh if isinstance(refresh, dict) else {}
    return set(urls), {
        'articleCount': count, 'uniqueIds': len(set(ids)),
        'uniqueCanonicalUrls': len(set(urls)),
        'generatedAt': _timestamp(payload.get('generatedAt')),
        'lastNewsCrawlAt': _timestamp(refresh.get('lastNewsCrawlAt')),
        'pipelineCompleted': refresh.get('pipelineCompleted') is True,
    }


class HomepageLinks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = set()
        self.text = []
        self.ignored = 0

    def handle_starttag(self, tag, attrs):
        if tag in {'script', 'style'}:
            self.ignored += 1
        if tag == 'a' and not self.ignored:
            href = dict(attrs).get('href')
            if isinstance(href, str):
                key = _url(urljoin(HOMEPAGE, href))
                if key:
                    self.links.add(key)

    def handle_endtag(self, tag):
        if tag in {'script', 'style'} and self.ignored:
            self.ignored -= 1

    def handle_data(self, data):
        if not self.ignored:
            self.text.append(data)


def verify_publication(expected_commit, expected_snapshot_sha256, expected_article_count,
                       *, fetch=fetch_public_bytes, include_projection=True):
    if (not isinstance(expected_commit, str) or not COMMIT.fullmatch(expected_commit)
            or not isinstance(expected_snapshot_sha256, str)
            or not DIGEST.fullmatch(expected_snapshot_sha256)
            or type(expected_article_count) is not int or expected_article_count < 1):
        raise VerificationError('invalid-expectations')
    report = {
        'schemaVersion': 1, 'kind': 'article-publication-verification',
        'observedAt': datetime.now(UTC).isoformat(),
        'expected': {'sourceSha': expected_commit,
                     'snapshotSha256': expected_snapshot_sha256,
                     'articleCount': expected_article_count},
        'publicationAuthorized': False, 'rollingRetentionEnabledVerified': False,
        'browserInteractionTested': False, 'canonicalSnapshotVerified': False,
        'stableDeploymentVerified': False, 'errors': [],
    }
    errors = report['errors']
    before_bytes = after_bytes = None
    before_identity = after_identity = None
    urls = None

    def failure(stage, error):
        code = str(error) if isinstance(error, VerificationError) else 'request-or-parse-failed'
        errors.append(stage + ':' + code)

    try:
        before_bytes, meta = _capture(fetch, PROVENANCE)
        before_identity = _provenance(_json(before_bytes), expected_commit)
        report['deploymentBefore'] = {**meta, **before_identity}
    except Exception as error:
        failure('provenance-before', error)
    try:
        data, meta = _capture(fetch, SNAPSHOT)
        urls, summary = _snapshot(_json(data), expected_article_count)
        report['snapshot'] = {**meta, **summary}
        if meta['sha256'] != expected_snapshot_sha256:
            raise VerificationError('snapshot-byte-hash-mismatch')
        report['canonicalSnapshotVerified'] = True
    except Exception as error:
        failure('snapshot', error)
    try:
        data, meta = _capture(fetch, HOMEPAGE)
        page = HomepageLinks()
        page.feed(decode_document_payload(data, HOMEPAGE, charset='utf-8'))
        display = re.search(r'滚动情报库\s*([0-9]+)', ' '.join(page.text))
        matches = len(page.links & urls) if urls is not None else 0
        report['homepage'] = {
            **meta, 'staticLinkCount': len(page.links),
            'matchingSnapshotArticleLinks': matches,
            'displayedCombinedArticleCount': int(display.group(1)) if display else None,
            'displayedCountComparedToCanonicalCount': False,
            'browserInteractionTested': False,
        }
        if matches == 0:
            raise VerificationError('no-matching-static-article-links')
    except Exception as error:
        failure('homepage', error)
    if include_projection:
        try:
            data, meta = _capture(fetch, PROJECTION)
            projection = _json(data)
            if (projection.get('schemaVersion') != 1
                    or projection.get('source') != 'google-alerts-rss'
                    or not isinstance(projection.get('items'), list)):
                raise VerificationError('invalid-projection-schema')
            report['projection'] = {
                **meta, 'status': 'observed', 'itemCount': len(projection['items']),
                'generatedAt': _timestamp(projection.get('generatedAt')),
                'includedInCanonicalLedgerCount': False,
            }
        except Exception:
            # The site's existing projection loader also permits its absence.
            report['projection'] = {'path': '/data/ranked-intelligence.json',
                'status': 'unavailable-or-invalid', 'includedInCanonicalLedgerCount': False}
    try:
        after_bytes, meta = _capture(fetch, PROVENANCE)
        after_identity = _provenance(_json(after_bytes), expected_commit)
        report['deploymentAfter'] = {**meta, **after_identity}
    except Exception as error:
        failure('provenance-after', error)
    if before_identity is not None and after_identity is not None:
        if before_identity != after_identity or before_bytes != after_bytes:
            errors.append('deployment-provenance-changed-during-capture')
        else:
            report['stableDeploymentVerified'] = True
    report['passed'] = not errors
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expected-commit', required=True)
    parser.add_argument('--expected-snapshot-sha256', required=True)
    parser.add_argument('--expected-article-count', required=True, type=int)
    parser.add_argument('--report', type=Path)
    parser.add_argument('--skip-projection', action='store_true')
    args = parser.parse_args()
    try:
        target = audit.private_ledger_path(args.report) if args.report else None
        result = verify_publication(args.expected_commit, args.expected_snapshot_sha256,
            args.expected_article_count, include_projection=not args.skip_projection)
        if target:
            audit.write_private_ledger(target, result)
    except (OSError, ValueError):
        print(json.dumps({'kind': 'article-publication-verification', 'passed': False,
                          'errors': ['invalid-arguments-or-private-report-write-failed']}))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(not result['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
