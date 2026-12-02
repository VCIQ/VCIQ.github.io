import hashlib
import unittest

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
        self.assertEqual(pilot.observe(self.doc, fail)["status"], "fetch-error")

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
