"""Privacy-minimal counts of observed tracking-quality rejection evidence.

Input evidence belongs to an already exact-snapshot-bound candidate ledger.
This module never returns titles, URLs, identities, scores or raw reason codes.
"""

from collections import defaultdict

SCOPE = "observed-tracking-quality-rejection-evidence-not-publication-verdict"
FIELDS = ("irrelevantOnlyCount", "belowMinimumOnlyCount", "bothCount", "unknownCount")


def _reason_bucket(candidate):
    """Treat absent, inconsistent or mixed evaluations as unknown, not a verdict."""
    observations = candidate.get("trackingQualityEvaluations")
    if not isinstance(observations, list) or not observations:
        return "unknownCount"
    buckets = set()
    for item in observations:
        if not isinstance(item, dict):
            return "unknownCount"
        score, minimum = item.get("score"), item.get("minimumScore")
        relevant, applicable = item.get("relevant"), item.get("gateApplicable")
        codes, occurrences = item.get("reasonCodes"), item.get("occurrences")
        if (type(score) is not int or not 0 <= score <= 100
                or type(minimum) is not int or not 0 <= minimum <= 100
                or type(relevant) is not bool or applicable is not True
                or item.get("decision") != "rejected"
                or type(occurrences) is not int or occurrences <= 0
                or not isinstance(codes, list)
                or any(not isinstance(code, str) for code in codes)
                or len(set(codes)) != len(codes)):
            return "unknownCount"
        expected = set()
        if not relevant:
            expected.add("irrelevant-to-track")
        if score < minimum:
            expected.add("below-minimum-score")
        if not expected or set(codes) != expected:
            return "unknownCount"
        buckets.add("bothCount" if len(expected) == 2 else
                    "irrelevantOnlyCount" if not relevant else "belowMinimumOnlyCount")
    return next(iter(buckets)) if len(buckets) == 1 else "unknownCount"


def summarize_quality_reasons(bound, accepted, dispositions, removal_stages, *,
                              ledger_key, first_removal_stage):
    """Reconcile per-company quality buckets to already validated stage totals."""
    if bound is None:
        return {}
    by_identity = defaultdict(list)
    for row in bound.get("candidates", []):
        if isinstance(row, dict) and row.get("origin") == "crawl-accepted":
            key = ledger_key(row)
            if key is not None:
                by_identity[key].append(row)
    result = {}
    for company, disposition in dispositions.items():
        stage = removal_stages.get(company)
        number = (stage.get("counts", {}).get("tracking-quality")
                  if isinstance(stage, dict) and isinstance(stage.get("counts"), dict)
                  else None)
        if (not isinstance(disposition, dict) or type(number) is not int or number < 0):
            result[company] = None
            continue
        counts = dict.fromkeys(FIELDS, 0)
        for key in accepted.get(company, ()):
            rows = by_identity.get(key, ())
            if (not rows or not all(row.get("snapshotOutcome") == "not-retained-by-crawler"
                                    and first_removal_stage(row) == "tracking-quality"
                                    for row in rows)):
                continue
            buckets = {_reason_bucket(row) for row in rows}
            bucket = next(iter(buckets)) if len(buckets) == 1 else "unknownCount"
            counts[bucket] += 1
        result[company] = ({"scope": SCOPE, "counts": counts}
                           if sum(counts.values()) == number else None)
    return result


def public_projection(value, disposition, stages):
    """Return only fixed nonnegative counts backed by the audited stage count."""
    if (not isinstance(value, dict) or set(value) != {"scope", "counts"}
            or value.get("scope") != SCOPE or not isinstance(value.get("counts"), dict)
            or set(value["counts"]) != set(FIELDS)
            or any(type(value["counts"][field]) is not int or
                   value["counts"][field] < 0 for field in FIELDS)
            or not isinstance(disposition, dict) or not isinstance(stages, dict)
            or not isinstance(stages.get("counts"), dict)
            or type(stages["counts"].get("tracking-quality")) is not int
            or sum(value["counts"].values()) != stages["counts"]["tracking-quality"]):
        return None
    return {"scope": SCOPE, "counts": {field: value["counts"][field] for field in FIELDS}}
