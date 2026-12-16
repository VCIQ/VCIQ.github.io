import { homepageMaterialUrl, homepageSourceEvidence } from "./homepage-event-identity";
import type { LiveIntelligenceEvent } from "./use-articles";
import { isNonDurableWeChatArticleUrl } from "./wechat-link-policy";

// These URLs remain useful crawl entry points. A release on a broker domain
// must still survive, even if its summary contains the broker's boilerplate.
const BROKER_HOST = /(?:^|\.)(?:cs\.ecitic\.com|htsc\.com(?:\.cn)?)$/iu;
const LANDING_PATH = /^\/(?:newsite|site-services|about(?:-us)?|index\.(?:html?|shtml))?$/iu;
const BROKER_TITLE = /^(?:中信证券|中信建投(?:证券)?|中金公司|国泰海通(?:证券)?|华泰(?:联合)?证券|广发证券)(?:股份有限公司|有限责任公司)?(?:官方网站|官网|首页|公司(?:介绍|概况|简介)|关于我们)?(?:citicsecurities|huataisecurities|htsc)*$/iu;

function isNonEvent(item: LiveIntelligenceEvent, url: URL): boolean {
  const title = item.title.normalize("NFKC");
  const broker = item.sourceId?.startsWith("innovation-listing-primary-broker-") || BROKER_HOST.test(url.hostname);
  if (broker && !url.search && LANDING_PATH.test(url.pathname)
    && BROKER_TITLE.test(title.replace(/[\s|·_—-]/gu, ""))) return true;

  // Both a staff shop and merchandise must be explicit in the headline.
  return item.type === "公司动态"
    && /员工(?:专属|内部)?(?:商店|商城|福利店)|\bemployee[- ]only (?:shop|store)\b/iu.test(title)
    && /积木|纪念品|周边商品|\b(?:lego|souvenirs?|merchandise)\b/iu.test(title)
    && !/融资|并购|收购|签约|上市申请|\b(?:acqui(?:res?|sition)|funding|merger|ipo)\b/iu.test(title);
}

function sameReleaseKey(item: LiveIntelligenceEvent): string | null {
  const day = item.publishedAt.match(/^\d{4}-\d{2}-\d{2}(?=T|$)/u)?.[0];
  const title = item.title.normalize("NFKC").replace(/\s+/gu, " ").trim();
  const company = item.companySlug?.trim() || item.company?.trim();
  // A shared issuer or topic alone cannot identify an event. Keep the full
  // headline (including numbers and stage) even for a shared cluster ID.
  if (!day || title.length < 12 || isNonDurableWeChatArticleUrl(item.source.url)) return null;
  if (!item.eventClusterId && (!company || company === "科技产业"
    || item.entityResolutionStatus === "ambiguous" || item.entityResolutionStatus === "unresolved")) return null;
  return JSON.stringify([item.eventClusterId || "", company, day, item.type, title]);
}

/** Apply only to already-admitted, filtered, ranked innovation rows, before pagination. */
export function groupInnovationEvents(ranked: readonly LiveIntelligenceEvent[]): LiveIntelligenceEvent[] {
  const groups: LiveIntelligenceEvent[][] = [];
  const keyed = new Map<string, LiveIntelligenceEvent[]>();
  for (const item of ranked) {
    const url = homepageMaterialUrl(item.source.url);
    if (!url || isNonEvent(item, new URL(url))) continue;
    const key = sameReleaseKey(item);
    const existing = key && keyed.get(key);
    if (existing) {
      existing.push(item);
    } else {
      const group = [item];
      groups.push(group);
      if (key) keyed.set(key, group);
    }
  }
  return groups.map(([first, ...others]) => {
    if (!others.length) return first;
    const relatedSources = [...(first.relatedSources ?? [])];
    for (const row of others) {
      relatedSources.push({
        ...row.source, platform: row.source.platform ?? "",
        title: row.title, publishedAt: row.publishedAt,
      }, ...(row.relatedSources ?? []));
    }
    // Keep the representative's original date, trust level and score. Two
    // links from the same publisher are not independent confirmations.
    const evidence = homepageSourceEvidence({ ...first, relatedSources });
    return {
      ...first,
      relatedSources: evidence.additionalLinks,
      duplicateCount: Math.max(evidence.totalLinks, first.duplicateCount ?? 1),
    };
  });
}
