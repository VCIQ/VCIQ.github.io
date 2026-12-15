import { companies } from "@/lib/catalog-data";
import {
  listedCompanyDisclosures,
  listedDisclosureGeneratedAt,
  type ListedDisclosureEvent,
} from "@/lib/listed-company-disclosure-data";
import { homepageMaterialUrl } from "@/lib/homepage-event-identity";
import type {
  LiveIntelligenceEvent,
  Region,
} from "@/lib/use-articles";

const MAX_DISCLOSURE_AGE_DAYS = 400;
const DEFAULT_DISCLOSURE_LIMIT = 48;

const MATERIAL_RULES: Record<
  string,
  { type: LiveIntelligenceEvent["type"]; importance: number }
> = {
  招股与上市: { type: "IPO", importance: 96 },
  定期报告与业绩: { type: "财报", importance: 92 },
  证券发行与融资: { type: "融资", importance: 90 },
  并购与资产交易: { type: "并购", importance: 95 },
  股权激励: { type: "公司动态", importance: 84 },
  股份回购: { type: "公司动态", importance: 89 },
  重大经营与风险: { type: "监管文件", importance: 90 },
};

const MATERIAL_BUSINESS_SIGNAL_RE = /(?:重大合同|重大事项|战略合作|合作协议|订单|中标|交付|量产|扩产|停产|复产|处罚|诉讼|仲裁|调查|风险|控制权|重组|收购|并购|出售资产|交易进展|盈利|亏损|收入|利润|业绩|回购|发行|融资|募资|上市|签署|终止上市|破产|清算)|\b(?:business update|trading update|inside information|strategic partnership|material contract|major transaction|acquisition|disposal|litigation|investigation|revenue|profit|loss|guidance|repurchase|financing|offering)\b/iu;

const ROUTINE_DISCLOSURE_RE = /(?:股东大会通知|董事会会议通知|监事会会议通知|独立董事|会计师事务所|审计机构|章程修订|制度修订|日常关联交易预计|年度股东大会|一般性授权)|\b(?:notice of annual general meeting|notice of meeting|monthly return|re-election of directors|re-appointment of auditor|general mandate)\b/iu;

const companyBySlug = new Map(companies.map((company) => [company.slug, company]));

function normalizedRegion(event: ListedDisclosureEvent): Region {
  const company = companyBySlug.get(event.companySlug);
  if (company?.region === "中国" || company?.region === "美国" || company?.region === "全球") {
    return company.region;
  }
  return event.market === "美股" ? "美国" : "中国";
}

function materialRule(event: ListedDisclosureEvent) {
  // An English redirect notice does not establish financing or another material
  // event. Keep the original evidence in the archive, not in the homepage feed.
  if (/an announcement has just been published by the issuer in the Chinese section/iu.test(event.title)) return null;
  const rule = MATERIAL_RULES[event.documentType];
  if (!rule) return null;
  if (event.source.level !== "监管文件" || event.fallback) return null;

  if (event.documentType === "重大经营与风险") {
    const text = `${event.title} ${event.summary}`;
    if (ROUTINE_DISCLOSURE_RE.test(text) && !MATERIAL_BUSINESS_SIGNAL_RE.test(text)) {
      return null;
    }
    if (!MATERIAL_BUSINESS_SIGNAL_RE.test(text)) return null;
  }

  return rule;
}

function disclosureCutoff() {
  const anchor = Date.parse(listedDisclosureGeneratedAt);
  if (!Number.isFinite(anchor)) return Number.NEGATIVE_INFINITY;
  return anchor - MAX_DISCLOSURE_AGE_DAYS * 86_400_000;
}

function adjustedImportance(event: ListedDisclosureEvent, base: number) {
  const title = event.title;
  if (/(?:年度报告|半年度报告|季度报告|业绩预告|业绩快报)|\b(?:annual report|interim report|quarterly results|profit warning)\b/iu.test(title)) {
    return Math.max(base, 93);
  }
  if (/(?:重大资产重组|收购|并购|控制权|重大合同)|\b(?:acquisition|major transaction|material contract)\b/iu.test(title)) {
    return Math.max(base, 95);
  }
  return base;
}

function disclosureQualitySignals(event: ListedDisclosureEvent) {
  const signals = ["正式公司档案", "官方监管披露"];
  if (/cninfo/iu.test(event.discoveredVia) || event.source.name.includes("巨潮")) {
    signals.push("CNINFO 结构化披露");
  } else if (event.market === "美股") {
    signals.push("SEC 官方披露");
  } else {
    signals.push("交易所官方披露");
  }
  return signals;
}

function projectDisclosureEvent(event: ListedDisclosureEvent): LiveIntelligenceEvent | null {
  const company = companyBySlug.get(event.companySlug);
  const rule = materialRule(event);
  if (!company || !rule) return null;
  const publishedAtMs = Date.parse(event.publishedAt);
  if (Number.isFinite(publishedAtMs) && publishedAtMs < disclosureCutoff()) return null;

  return {
    id: `listed-disclosure:${event.id}`,
    title: event.title,
    summary: `${event.exchange} · ${event.documentType}。${event.summary}`,
    type: rule.type,
    region: normalizedRegion(event),
    sector: company.sector,
    company: company.name,
    companySlug: company.slug,
    sourceId: "listed-company-disclosures",
    publishedAt: event.publishedAt,
    importance: adjustedImportance(event, rule.importance),
    source: {
      name: event.source.name,
      url: event.source.url,
      level: "监管文件",
      platform: event.exchange,
    },
    curated: true,
    qualityStatus: "高可信",
    qualitySignals: disclosureQualitySignals(event),
    duplicateCount: 1,
    mentionedCompanies: [company.name],
    matchedTrackingTerms: [company.name, event.ticker, event.documentType, event.exchange],
  };
}

export function projectHomepageCompanyDisclosureEvents(
  limit = DEFAULT_DISCLOSURE_LIMIT,
): LiveIntelligenceEvent[] {
  const events = listedCompanyDisclosures
    .flatMap((company) => company.events)
    .map(projectDisclosureEvent)
    .filter((event): event is LiveIntelligenceEvent => Boolean(event))
    .sort(
      (left, right) =>
        right.publishedAt.localeCompare(left.publishedAt) ||
        right.importance - left.importance ||
        left.title.localeCompare(right.title, "zh-CN"),
    );

  const result: LiveIntelligenceEvent[] = [];
  const seenUrls = new Set<string>();
  for (const event of events) {
    const key = homepageMaterialUrl(event.source.url);
    if (!key || seenUrls.has(key)) continue;
    seenUrls.add(key);
    result.push(event);
  }
  return groupDisclosurePlanAttachments(result).slice(0, limit);
}

export function groupDisclosurePlanAttachments(events: readonly LiveIntelligenceEvent[]): LiveIntelligenceEvent[] {
  const output: LiveIntelligenceEvent[] = [];
  const groups = new Map<string, LiveIntelligenceEvent>();
  for (const event of events) {
    // Only the same named plan, issuer and original calendar date may group.
    // Later approvals/closings and different plans remain separate events.
    const plan = event.title.match(/20\d{2}年(?:A股|H股)?(?:第[一二三四五六七八九十\d]+期)?员工持股计划/u)?.[0];
    const attachment = /草案|摘要|管理办法|法律意见|核查意见|合规性说明/u.test(event.title);
    const milestone = /获批|审议通过|批准|交割|实施完成|购买完成|终止实施/u.test(event.title);
    if (!plan || !attachment || milestone || !event.companySlug || !/^\d{4}-\d{2}-\d{2}/u.test(event.publishedAt)) {
      output.push(event); continue;
    }
    const key = `disclosure-plan:${event.companySlug}:${event.publishedAt.slice(0, 10)}:${plan}`;
    const existing = groups.get(key);
    if (!existing) {
      const first = { ...event, eventClusterId: key, relatedSources: [...(event.relatedSources ?? [])] };
      groups.set(key, first); output.push(first); continue;
    }
    const urls = new Set([existing.source.url, ...(existing.relatedSources ?? []).map((source) => source.url)]);
    if (!urls.has(event.source.url)) {
      existing.relatedSources!.push({ ...event.source, platform: "监管披露", title: event.title, publishedAt: event.publishedAt });
      existing.duplicateCount = 1 + existing.relatedSources!.length;
    }
  }
  return output;
}

// Preserve the public API for existing consumers and full projection tests.
export {
  mergeHomepageCompanyChannelEvents,
  interleaveHomepageCompanyDisclosureEvents,
  isOfficialCompanyDisclosureEvent,
} from "./homepage-company-disclosure-merge";
