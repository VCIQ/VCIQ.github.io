import { readFileSync } from "node:fs";
import { join } from "node:path";

export type FallbackCoverageTarget = {
  targetSourceId: string;
  alternateCount: number;
  observed: number;
  shadowEligible: number;
};
export type FallbackCoverageStates = {
  blocked: number;
  waf_challenge: number;
  identity_pending: number;
  date_unverified: number;
  stale: number;
  listing_only: number;
  shadow_eligible: number;
};
export type FallbackCoverageSummary = {
  observed: number;
  observedAt: string;
  ignored: number;
  shadowEligible: number;
  states: FallbackCoverageStates;
  targets: FallbackCoverageTarget[];
};

const FALLBACK_STATES = [
  "blocked", "waf_challenge", "identity_pending", "date_unverified",
  "stale", "listing_only", "shadow_eligible",
] as const;

function obj(value: unknown): Record<string, unknown> | null {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? value as Record<string, unknown> : null;
}

function count(value: unknown): number | null {
  return typeof value === "number" && Number.isSafeInteger(value)
    && value >= 0 ? value : null;
}

/**
 * Parse only the aggregate, non-publishing projection, never raw source feeds.
 * Null means NO VERIFIED OBSERVATION, not a healthy fallback or zero failures.
 */
export function parseFallbackCoverage(
  value: unknown,
  knownTargetIds: ReadonlySet<string>,
  now = new Date(),
): FallbackCoverageSummary | null {
  const raw = obj(value);
  if (!raw || raw.schemaVersion !== 1
    || raw.kind !== "alternate-source-shadow-coverage"
    || raw.publicationEnabled !== false
    || raw.originalSourceRecoveryUpdated !== false) return null;
  // A stale observation must not be presented as current fallback coverage.
  const observedTime = typeof raw.observedAt === "string" ? Date.parse(raw.observedAt) : NaN;
  if (!Number.isFinite(observedTime) || !Number.isFinite(now.getTime())
      || observedTime > now.getTime() + 60_000
      || now.getTime() - observedTime > 48 * 60 * 60_000) return null;
  const observed = count(raw.observed);
  const ignored = count(raw.ignored);
  const eligible = count(raw.shadowEligible);
  const states = obj(raw.states);
  if (observed === null || ignored === null || eligible === null
    || !states || !Array.isArray(raw.targets)) return null;
  let sumStates = 0;
  const stateCounts = {} as FallbackCoverageStates;
  for (const name of FALLBACK_STATES) {
    const value = count(states[name]);
    if (value === null) return null;
    stateCounts[name] = value;
    sumStates += value;
  }
  if (sumStates !== observed || eligible !== states.shadow_eligible) return null;
  const targets: FallbackCoverageTarget[] = [];
  const seen = new Set<string>();
  let targetObserved = 0;
  let targetEligible = 0;
  for (const entry of raw.targets) {
    const row = obj(entry);
    const target = row?.targetSourceId;
    const nObserved = count(row?.observed);
    const nEligible = count(row?.shadowEligible);
    const alternateIds = row?.alternateSourceIds;
    if (typeof target !== "string" || !knownTargetIds.has(target)
      || seen.has(target) || nObserved === null || nEligible === null
      || nEligible > nObserved || !Array.isArray(alternateIds)
      || alternateIds.some(x => typeof x !== "string" || !x.trim())
      || new Set(alternateIds).size !== alternateIds.length) return null;
    seen.add(target);
    targets.push({
      targetSourceId: target,
      alternateCount: alternateIds.length,
      observed: nObserved,
      shadowEligible: nEligible,
    });
    targetObserved += nObserved;
    targetEligible += nEligible;
  }
  if (targetObserved !== observed || targetEligible !== eligible) return null;
  return { observed, observedAt: new Date(observedTime).toISOString(),
    ignored, shadowEligible: eligible, states: stateCounts, targets };
}

/**
 * The backend projection is keyed by runtime sourceStatus IDs, whereas
 * /sources/ uses Source Entity IDs (for example feed:... or paper:...).
 * Resolve only unambiguous observed runtime endpoints. Never equate the two.
 */
export function fallbackRuntimeLabels(
  sources: ReadonlyArray<{
    name: string;
    endpoints: ReadonlyArray<{ sourceIds: ReadonlyArray<string> }>;
  }>,
): Map<string, string> {
  const names = new Map<string, string>();
  // Distinct Source Entities can share a display name. Compare ownership by
  // entity position, not label text, and never guess on a shared runtime ID.
  const owners = new Map<string, number>();
  const ambiguous = new Set<string>();
  for (const [sourceIndex, source] of sources.entries()) {
    for (const endpoint of source.endpoints) {
      for (const runtimeId of endpoint.sourceIds) {
        if (!runtimeId?.trim() || ambiguous.has(runtimeId)) continue;
        const currentOwner = owners.get(runtimeId);
        if (currentOwner !== undefined && currentOwner !== sourceIndex) {
          names.delete(runtimeId);
          owners.delete(runtimeId);
          ambiguous.add(runtimeId);
        } else if (currentOwner === undefined) {
          owners.set(runtimeId, sourceIndex);
          names.set(runtimeId, source.name);
        }
      }
    }
  }
  return names;
}

/** The public file contains no fallbackCoverage until an approved pipeline writes it. */
export function loadFallbackCoverage(
  knownTargetIds: ReadonlySet<string>,
  filePath = join(process.cwd(), "public", "data", "source_health.json"),
): FallbackCoverageSummary | null {
  try {
    const payload = obj(JSON.parse(readFileSync(filePath, "utf8")));
    return parseFallbackCoverage(payload?.fallbackCoverage, knownTargetIds, new Date());
  } catch {
    return null;
  }
}
