import type { LiveIntelligenceEvent } from "./use-articles";

// Bounded cross-channel pilot on an existing published archive row. The
// independent publisher's announcement verifies the planned billing change:
// https://www.microsoft.com/en-us/licensing/news/d365agents-copilot-credits
// Announcement 2026-12-03, reporting 2026-12-10, future rollout 2027-01/02.
// This is a recent analysis, not a newly completed operating event.
const REVIEW = Object.freeze({
  id: "professional-media-computerworld-6a1f5c3a804c7a85",
  sourceId: "professional-media-computerworld",
  sourceName: "Computerworld",
  url: "https://www.computerworld.com/article/4259212/ai-agents-are-breaking-the-software-pricing-model-microsoft-is-adjusting-its-meter-2.html",
  title: "AI agents are breaking the software pricing model; Microsoft is adjusting its meter",
  day: "2026-12-10",
});
const DAY = 86400000, HOUR = 3600000;

// Input must be the existing admitted, active archive projection; never a
// raw discovery result or a new feed. Keep the same object, source, date,
// primary sector and importance. No synthetic metadata, scoring or RSS item.
export function projectBusinessArchive(
  admittedArchive: readonly LiveIntelligenceEvent[],
  enabledTracks: readonly string[],
  now: number,
): LiveIntelligenceEvent[] {
  if (!enabledTracks.includes("商业模式创新") || !Number.isFinite(now)) return [];
  const dayStart = Date.parse(REVIEW.day + "T00:00:00Z");
  // Unknown publisher timezone: conservatively require every possible
  // timestamp on that date to lie within the existing seven-day window.
  if (dayStart - 14 * HOUR < now - 7 * DAY || dayStart + 36 * HOUR > now) return [];
  const matches = admittedArchive.filter(item =>
    item.id === REVIEW.id && item.sourceId === REVIEW.sourceId &&
    item.source?.name === REVIEW.sourceName && item.source?.url === REVIEW.url &&
    item.source.level === "媒体报道" && item.publishedAt === REVIEW.day &&
    item.title === REVIEW.title && item.qualityStatus !== "低可信" &&
    item.summary.includes("tying Copilot Credit consumption to task complexity") &&
    !("reviewedRss" in item && item.reviewedRss),
  );
  return matches.length === 1 ? matches : [];
}
