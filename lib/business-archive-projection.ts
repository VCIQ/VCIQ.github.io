import type { LiveIntelligenceEvent } from "./use-articles";

// Bounded cross-channel pilot on explicitly reviewed published archive rows. The
// independent publisher's announcement verifies the planned billing change:
// https://www.microsoft.com/en-us/licensing/news/d365agents-copilot-credits
// Announcement 2026-12-03, reporting 2026-12-10, future rollout 2027-01/02.
// This is a recent analysis, not a newly completed operating event.
const REVIEWS = Object.freeze([{
  label: "计费模式分析（计划）",
  evidence: ["tying Copilot Credit consumption to task complexity"],
  id: "professional-media-computerworld-6a1f5c3a804c7a85",
  sourceId: "professional-media-computerworld",
  sourceName: "Computerworld",
  url: "https://www.computerworld.com/article/4259212/ai-agents-are-breaking-the-software-pricing-model-microsoft-is-adjusting-its-meter-2.html",
  title: "AI agents are breaking the software pricing model; Microsoft is adjusting its meter",
  day: "2026-12-10",
},
{
  // Written testimony published by Punchbowl, corroborated by Axios. The
  // official House calendar verifies the December 10 hearing, not its full
  // contents. This is a proposal for certain regional cloud providers.
  // https://docs.house.gov/Committee/Calendar/ByEvent.aspx?EventID=119632
  // https://punchbowl.news/wp-content/uploads/2026.12.10-Statement-of-Jensen-Huang.pdf
  label: "资产运营模式分析（计划）",
  evidence: ["stop selling advanced AI systems outright", "to certain customers"],
  id: "professional-media-wired-4466085ff41904d3",
  sourceId: "professional-media-wired",
  sourceName: "WIRED",
  url: "https://www.wired.com/story/the-nvidia-scandal-is-reshaping-the-chipmakers-business-model",
  title: "The Nvidia Scandal Is Reshaping the Chipmaker’s Business Model",
  day: "2026-12-10",
},
{
  // December 12 publisher analysis; conference December 9, independently
  // reported by Red Star News and 21st Century Business Herald.
  // https://static.cdsb.com/micropub/Articles/202612/8774ceb9d8eb1a7ed313c8a38c4fd455.html
  // https://m.21jingji.com/article/20261211/herald/f81e403492e194e32c20d81ec379d897.html
  // Reports describe procurement and adoption practices, not audited ROI.
  label: "企业AI采购与运营研究",
  evidence: ["面向组织级场景的AI办公智能体WPS Comate", "采购方式、付费逻辑和服务模式也在发生变化"],
  id: "leiphone-7aee1044440c7dc8",
  sourceId: "leiphone",
  sourceName: "雷峰网",
  url: "https://www.leiphone.com/category/industrynews/J5rGIiYgmY53kRig.html",
  title: "AI办公进企业，WPS Comate的To B生意怎么做？",
  day: "2026-12-12",
}]);
const DAY = 86400000, HOUR = 3600000;

// A label is display-only; it neither admits an article nor changes its score.
export function businessArchiveLabel(id: string): string | undefined {
  return REVIEWS.find(review => review.id === id)?.label;
}

// Input must be the existing admitted, active archive projection; never a
// raw discovery result or a new feed. Keep the same object, source, date,
// primary sector and importance. No synthetic metadata, scoring or RSS item.
export function projectBusinessArchive(
  admittedArchive: readonly LiveIntelligenceEvent[],
  enabledTracks: readonly string[],
  now: number,
): LiveIntelligenceEvent[] {
  if (!enabledTracks.includes("商业模式创新") || !Number.isFinite(now)) return [];
  return REVIEWS.flatMap(review => {
    const dayStart = Date.parse(review.day + "T00:00:00Z");
    // Unknown publisher timezone: conservatively require every possible
    // timestamp on that date to lie within the existing seven-day window.
    if (dayStart - 14 * HOUR < now - 7 * DAY || dayStart + 36 * HOUR > now) return [];
    const matches = admittedArchive.filter(item =>
      item.id === review.id && item.sourceId === review.sourceId &&
      item.source?.name === review.sourceName && item.source?.url === review.url &&
      item.source.level === "媒体报道" && item.publishedAt === review.day &&
      item.title === review.title && item.qualityStatus !== "低可信" &&
      review.evidence.every(fragment => item.summary.includes(fragment)) &&
      !("reviewedRss" in item && item.reviewedRss),
    );
    return matches.length === 1 ? matches : [];
  });
}
