"""Synthetic gate tests only; no third-party article text or live network fixture."""
from datetime import date
import hashlib
import unittest
from unittest.mock import patch
from html import escape

from tools import audit_prelisting_direct_evidence as evidence
from tools import prelisting_direct_sources as direct


def fixture(stamp="2026-11-18T02:00:00+00:00", title=evidence.ANDES_HOUMO_TITLE):
    # Artificial fixture, not a copy of the publisher's article.
    sample = "后摩智能 正式达成战略合作 AX46MPV 170余项。" + " synthetic evidence " * 12
    region = (f'<h1>{escape(title)}</h1>'
              f'<div class="elementor-widget-theme-post-content">{sample}</div>')
    html = ('<html><head>'
            f'<link rel="canonical" href="{evidence.ANDES_HOUMO_URL}">'
            f'<meta property="og:url" content="{evidence.ANDES_HOUMO_URL}">'
            f'<meta property="article:published_time" content="{stamp}">'
            f'</head><body><main id="main">{region}</main></body></html>')
    return html, region


def spec():
    return next(row for row in direct.load_registry() if row["kind"] == "houmoandes")


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class HoumoAndesTests(unittest.TestCase):
    def bind_synthetic(self, html, region):
        self.enterContext(patch.object(evidence, "ANDES_HOUMO_HTML_SHA256", digest(html)))
        self.enterContext(patch.object(evidence, "ANDES_HOUMO_BODY_SHA256",
                            digest(evidence.scoped_text(region, "elementor-widget-theme-post-content"))))


    def test_exact_gate_and_window(self):
        html, region = fixture()
        # Unreviewed artificial bytes cannot satisfy the real production lock.
        assert direct.verify_reviewed_document(spec(), html, date(2026, 12, 29))["status"] == "held"
        self.bind_synthetic(html, region)
        checked = direct.verify_reviewed_document(spec(), html, date(2027, 1, 2))
        assert checked["status"] == "review_candidate"
        assert checked["publishedAt"] == "2026-11-18"
        assert direct.verify_reviewed_document(spec(), html, date(2027, 1, 3))["status"] == "outside_window"
        article = direct._make_reviewed_document_article(spec(), checked, "2027-01-02T12:00:00+00:00")
        assert article["company"] == "后摩智能"
        assert article["type"] == "公司动态"
        assert "canonicalEventId" not in article
        assert direct.verified_company_attribution(article)
        article["collectionEvidence"]["bodySha256"] = "0" * 64
        assert not direct.verified_company_attribution(article)


    def test_content_and_metadata_drift(self):
        html, region = fixture()
        self.bind_synthetic(html, region)
        assert direct.verify_reviewed_document(spec(), html.replace("synthetic", "changed"), date(2026, 12, 29))["status"] == "held"
        wrong_date, wrong_region = fixture(stamp="2026-12-29T02:00:00+00:00")
        self.bind_synthetic(wrong_date, wrong_region)
        assert direct.verify_reviewed_document(spec(), wrong_date, date(2026, 12, 29))["status"] == "held"
        wrong_title, wrong_region = fixture(title="无关文章")
        self.bind_synthetic(wrong_title, wrong_region)
        assert direct.verify_reviewed_document(spec(), wrong_title, date(2026, 12, 29))["status"] == "held"
        wrong_url = html.replace(evidence.ANDES_HOUMO_URL, "https://example.com/other")
        self.bind_synthetic(wrong_url, region)
        assert direct.verify_reviewed_document(spec(), wrong_url, date(2026, 12, 29))["status"] == "held"
