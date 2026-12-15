// Client-safe helpers operate exclusively on the bounded rows passed by the
// server. Keep the full disclosure snapshot and company registry out of this module.
import { homepageMaterialUrl } from "@/lib/homepage-event-identity";
import type { LiveIntelligenceEvent } from "@/lib/use-articles";

const COMPANY_FIRST_PAGE_DISCLOSURE_TARGET = 6;
const COMPANY_DISCLOSURE_PROMOTION_WINDOW_DAYS = 45;

function uniqueStrings(values: readonly (string | undefined)[]) {
  const result: string[] = [];
  const seen = new Set<string>();
  for (const raw of values) {
    const value = String(raw ?? "").trim();
    const key = value.normalize("NFKC").toLocaleLowerCase("zh-CN");
    if (!value || seen.has(key)) continue;
    seen.add(key);
    result.push(value);
  }
  return result;
}

function normalizedTitle(value: string) {
  return value
    .normalize("NFKC")
    .toLocaleLowerCase("zh-CN")
    .replace(/[^a-z0-9\u3400-\u9fff]+/gu, "")
    .slice(0, 180);
}

function titleIdentity(event: LiveIntelligenceEvent) {
  const title = normalizedTitle(event.title);
  if (!title) return "";
  return `${event.companySlug ?? event.company ?? "unknown"}:${title}`;
}

function enrichCanonicalCompanyEvent(
  canonical: LiveIntelligenceEvent,
  disclosure: LiveIntelligenceEvent,
): LiveIntelligenceEvent {
  return {
    ...canonical,
    company: canonical.company || disclosure.company,
    companySlug: canonical.companySlug ?? disclosure.companySlug,
    qualityStatus: canonical.qualityStatus ?? disclosure.qualityStatus,
    qualitySignals: uniqueStrings([
      ...(canonical.qualitySignals ?? []),
      ...(disclosure.qualitySignals ?? []),
    ]),
    mentionedCompanies: uniqueStrings([
      ...(canonical.mentionedCompanies ?? []),
      ...(disclosure.mentionedCompanies ?? []),
    ]),
    matchedTrackingTerms: uniqueStrings([
      ...(canonical.matchedTrackingTerms ?? []),
      ...(disclosure.matchedTrackingTerms ?? []),
    ]),
    importance: Math.max(canonical.importance, disclosure.importance),
  };
}

/**
 * Keep the canonical article pool authoritative when an article already points
 * at the same official filing. Otherwise admit a bounded, material subset of
 * official listed-company disclosures into the homepage company channel only.
 */
export function mergeHomepageCompanyChannelEvents(
  articleEvents: readonly LiveIntelligenceEvent[],
  disclosureEvents: readonly LiveIntelligenceEvent[],
  canonicalArticleEvents: readonly LiveIntelligenceEvent[] = articleEvents,
): LiveIntelligenceEvent[] {
  const merged = [...articleEvents];
  const canonicalByUrl = new Map<string, LiveIntelligenceEvent>();
  for (const article of canonicalArticleEvents) {
    const key = homepageMaterialUrl(article.source.url);
    if (key && !canonicalByUrl.has(key)) canonicalByUrl.set(key, article);
  }
  const seenUrls = new Set(
    articleEvents.map((event) => homepageMaterialUrl(event.source.url)).filter(Boolean),
  );
  const seenTitles = new Set(
    articleEvents.map(titleIdentity).filter(Boolean),
  );

  for (const event of disclosureEvents) {
    const urlKey = homepageMaterialUrl(event.source.url);
    const titleKey = titleIdentity(event);
    const canonical = urlKey ? canonicalByUrl.get(urlKey) : undefined;
    if (canonical) {
      const existingIndex = merged.findIndex((item) =>
        item.id === canonical.id ||
        (urlKey && homepageMaterialUrl(item.source.url) === urlKey),
      );
      const base = existingIndex >= 0 ? merged[existingIndex] : canonical;
      const enriched = enrichCanonicalCompanyEvent(base, event);
      if (existingIndex >= 0) merged[existingIndex] = enriched;
      else merged.push(enriched);
      if (urlKey) seenUrls.add(urlKey);
      if (titleKey) seenTitles.add(titleKey);
      continue;
    }

    if ((urlKey && seenUrls.has(urlKey)) || (titleKey && seenTitles.has(titleKey))) continue;
    merged.push(event);
    if (urlKey) seenUrls.add(urlKey);
    if (titleKey) seenTitles.add(titleKey);
  }

  return merged;
}

export function isOfficialCompanyDisclosureEvent(event: LiveIntelligenceEvent) {
  return event.sourceId === "listed-company-disclosures" ||
    event.qualitySignals?.includes("官方监管披露") === true;
}

/**
 * The company channel is primarily a recency feed, but a pure newest-first sort
 * can bury the official filings that make the channel materially different from
 * the generic recommendation feed. Promote a bounded set of recent, material
 * regulatory disclosures into the first page without changing their timestamps
 * or removing any ordinary company events.
 */
export function interleaveHomepageCompanyDisclosureEvents(
  rankedEvents: readonly LiveIntelligenceEvent[],
  firstPageLimit = 24,
): LiveIntelligenceEvent[] {
  const result = [...rankedEvents];
  if (firstPageLimit <= 0 || result.length <= 1) return result;

  const timestamps = result
    .map((event) => Date.parse(event.publishedAt))
    .filter(Number.isFinite);
  const anchor = timestamps.length ? Math.max(...timestamps) : Number.NaN;
  const cutoff = Number.isFinite(anchor)
    ? anchor - COMPANY_DISCLOSURE_PROMOTION_WINDOW_DAYS * 86_400_000
    : Number.NEGATIVE_INFINITY;
  const eligible = (event: LiveIntelligenceEvent) => {
    if (!isOfficialCompanyDisclosureEvent(event)) return false;
    const timestamp = Date.parse(event.publishedAt);
    return !Number.isFinite(timestamp) || timestamp >= cutoff;
  };

  const pageSize = Math.min(firstPageLimit, result.length);
  const eligibleCount = result.filter(eligible).length;
  const target = Math.min(
    COMPANY_FIRST_PAGE_DISCLOSURE_TARGET,
    eligibleCount,
    pageSize,
  );
  const currentCount = result.slice(0, pageSize).filter(eligible).length;
  const needed = Math.max(0, target - currentCount);
  if (!needed) return result;

  const promotions = result.slice(pageSize).filter(eligible).slice(0, needed);
  if (!promotions.length) return result;
  const promotionIds = new Set(promotions.map((event) => event.id));
  const mixed = result.filter((event) => !promotionIds.has(event.id));
  const slots = Array.from({ length: target }, (_, index) =>
    Math.min(
      pageSize - 1,
      Math.max(0, Math.floor(((index + 1) * pageSize) / (target + 1))),
    ),
  );

  let slotCursor = 0;
  for (const promotion of promotions) {
    while (
      slotCursor < slots.length &&
      isOfficialCompanyDisclosureEvent(mixed[slots[slotCursor]] as LiveIntelligenceEvent)
    ) {
      slotCursor += 1;
    }
    const slot = slots[slotCursor] ?? pageSize - 1;
    mixed.splice(Math.min(slot, mixed.length), 0, promotion);
    slotCursor += 1;
  }

  return mixed;
}
