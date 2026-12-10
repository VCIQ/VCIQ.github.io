import hashlib
import ssl
import subprocess
import unittest
from unittest.mock import Mock, patch
from urllib.error import URLError

from tools import audit_prelisting_disclosure_evidence as pilot


class DisclosureEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.data = b"%PDF-1.7\nsynthetic transport fixture\n%%EOF"
        self.doc = {
            **pilot.DOCUMENTS[0],
            "pinnedByteCount": len(self.data),
            "pinnedPdfSha256": hashlib.sha256(self.data).hexdigest(),
        }

    def test_exact_bytes_not_automatic_body_validation(self):
        row = pilot.observe(self.doc, lambda _: self.data)
        self.assertEqual(row["status"], "pinned-pdf-fingerprint-observed")
        self.assertFalse(row["automaticBodyVerification"])
        self.assertFalse(row["goldEligible"])
        self.assertEqual(row["priorPageReviewedFacts"]["stageAtDisclosure"], "proposed-investment")

    def test_changed_bytes_hold_previous_facts(self):
        row = pilot.observe(self.doc, lambda _: self.data + b"changed")
        self.assertEqual(row["status"], "pdf-fingerprint-changed-needs-review")
        self.assertNotIn("priorPageReviewedFacts", row)
        self.assertEqual(pilot.summarize([row])["matchedPdfFingerprints"], 0)

    def test_non_pdf_and_transport_failure_are_not_observations(self):
        row = pilot.observe(self.doc, lambda _: b"<html>error</html>")
        self.assertEqual(row["status"], "invalid-or-oversized-pdf")
        def fail(_):
            raise TimeoutError()
        failed = pilot.observe(self.doc, fail)
        self.assertEqual(failed["status"], "fetch-error")
        self.assertEqual(failed["transportFailureClass"], "timeout")
        self.assertNotIn("priorPageReviewedFacts", failed)

    def test_transport_failure_is_safe_and_categorized(self):
        exc = URLError(ssl.SSLCertVerificationError("private connection details"))
        row = pilot.observe(self.doc, lambda _: (_ for _ in ()).throw(exc))
        self.assertEqual(row["transportFailureClass"], "tls_certificate_verification")
        self.assertEqual(row["causeType"], "SSLCertVerificationError")
        self.assertNotIn("private connection details", repr(row))

    def test_certificate_only_fallback_preserves_tls_and_document_scope(self):
        opener = Mock()
        opener.open.side_effect = URLError(ssl.SSLCertVerificationError("untrusted python CA"))
        completed = subprocess.CompletedProcess([], 0, stdout=self.data + b"\n200\tapplication/pdf", stderr=b"")
        with patch.object(pilot, "build_opener", return_value=opener), \
             patch.object(pilot.subprocess, "run", return_value=completed) as curl:
            self.assertEqual(pilot.fetch_pdf(self.doc["url"]), self.data)
            args = curl.call_args.args[0]
            self.assertIn("--proto", args)
            self.assertIn("=https", args)
            self.assertIn("--max-filesize", args)
            self.assertEqual(args[-1], self.doc["url"])
            self.assertNotIn("--location", args)
            self.assertNotIn("--insecure", args)
            self.assertNotIn("-k", args)

    def test_no_fallback_for_non_certificate_failures(self):
        opener = Mock()
        opener.open.side_effect = URLError("HTTP 403 forbidden")
        with patch.object(pilot, "build_opener", return_value=opener), \
             patch.object(pilot.subprocess, "run") as curl:
            with self.assertRaises(URLError):
                pilot.fetch_pdf(self.doc["url"])
            curl.assert_not_called()

    def test_bad_fallback_response_never_yields_pdf_evidence(self):
        completed = subprocess.CompletedProcess([], 0, stdout=self.data + b"\n302\tapplication/pdf", stderr=b"")
        with patch.object(pilot.subprocess, "run", return_value=completed):
            with self.assertRaises(ConnectionError):
                pilot.fetch_pdf_with_system_tls(self.doc["url"])

    def test_publication_signature_and_transaction_dates_are_separate(self):
        docs = {r["sourceId"]: r for r in pilot.DOCUMENTS}
        self.assertEqual(docs["sunwoda_c"]["documentSignatureDate"], "2026-05-26")
        self.assertEqual(docs["sunwoda_c"]["disclosurePathDate"], "2026-05-27")
        self.assertIsNone(docs["sunwoda_c"]["reviewedFacts"]["exactClosingDate"])
        progress = docs["sunwoda_progress"]["reviewedFacts"]
        self.assertEqual(progress["relatesToSourceId"], "sunwoda_cppp")
        self.assertIsNone(progress["cashContributionProposedCny"])
        self.assertIsNone(progress["exactPaymentDate"])
        outbound = docs["xinfeng_outbound_restructuring_primary"]["reviewedFacts"]
        self.assertEqual(outbound["direction"], "outbound")
        self.assertNotEqual(outbound["financingRecipient"], "芯峰光电")
        self.assertIsNone(outbound["cashContributionProposedCny"])

    def test_company_counts_do_not_become_financing_counts(self):
        rows = [pilot.observe({**d, "pinnedByteCount": len(self.data),
                               "pinnedPdfSha256": hashlib.sha256(self.data).hexdigest()},
                              lambda _: self.data) for d in pilot.DOCUMENTS]
        result = pilot.summarize(rows)
        self.assertEqual(result["matchedPdfFingerprints"], 6)
        self.assertEqual(result["companiesWithMatchedPdf"], 2)
        self.assertEqual(result["automaticBodyVerifiedDocuments"], 0)
        self.assertEqual(result["newFinancingEvents"], 0)
        self.assertIsNone(result["actualFinancingAmountCny"])

    def test_unreviewed_url_fails_before_network(self):
        with self.assertRaises(ValueError):
            pilot.fetch_pdf("https://example.com/test.pdf")
