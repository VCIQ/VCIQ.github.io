import { homepageMaterialUrl } from "./homepage-event-identity";
import type { LiveIntelligenceEvent } from "./use-articles";
import { acquisitionSourceUrls } from "./venture-acquisitions";
import { ventureActivity } from "./venture-activity";
import type { VentureDirectory } from "./venture-directory";
import type { VentureDisclosure } from "./venture-disclosures";
import { projectKey } from "./venture-fit";
import { isMarketing } from "./venture-marketing";
import { ventureWindow } from "./venture-network";
import { roundKey, ventureStage } from "./venture-preferences";
import { isNonDurableWeChatArticleUrl } from "./wechat-link-policy";

type Deal = Extract<VentureDisclosure, { kind: "investment" }>;
type Round = { key: string; deal: Deal; names: string[] };
type Update = { title: string; date: string; url: string; publisher: string; project?: string };
const day = 86_400_000;
const compact = (s: string) => s.normalize("NFKC").toLowerCase().replace(/\s+/gu, "");
const aliases = (name: string) => name.normalize("NFKC").split(/[()]/u).map(x => x.trim()).filter(Boolean);
const source = (url: string) => isNonDurableWeChatArticleUrl(url) ? "" : homepageMaterialUrl(url);

function disclosureDay(raw: string) {
  if (/^\d{4}-\d\d-\d\d$/u.test(raw)) return raw;
  const time = Date.parse(raw);
  if (!Number.isFinite(time) || !/^\d{4}-\d\d-\d\dT.*(?:Z|[+-]\d\d:\d\d)$/u.test(raw)) return "";
  if (new Date(Date.parse(raw.slice(0, 10))).toISOString().slice(0, 10) !== raw.slice(0, 10)) return "";
  return new Date(time + 8 * 3_600_000).toISOString().slice(0, 10);
}

const advertising = /广告|AI\s*(?:4\s*)?营销|营销(?:科技|自动化|平台|智能体)|生成式引擎优化|品牌可见度|\b(?:adtech|martech|advertising|AI marketing|AI ads|GEO|generative engine optimization)\b/iu;
const activity = /发布|上线|推出|接入|升级|签约|合作|商用|开放|落地|拓展|\b(?:launch(?:es|ed)?|partner(?:s|ship)|introduc(?:es|ed)|rolls? out|integrat(?:es|ed|ion)|release[sd]?)\b/iu;
const excluded = /投融资|融资|募资|投资|领投|参投|跟投|收购|并购|增资|入股|拟推出|传闻|传言|否认|盘点|早报|晚报|\b(?:funding|raise[sd]?|series [a-h]|invest(?:ment|s|ed)?|acqui(?:res?|sition)|rumou?rs?)\b/iu;

// Match only literal company names in a product or partnership headline.
// A common English word or a project tag on a generic story is insufficient.
function headlines(samples: Round[], news: readonly LiveIntelligenceEvent[], data: VentureDirectory,
  window: ReturnType<typeof ventureWindow>, blocked: Set<string>) {
  const mentions = new Map<string, string>();
  for (const { deal } of samples) for (const name of aliases(deal.title)) {
    if (name.length >= 2) mentions.set(name, deal.title);
  }
  const names = [...mentions.keys()].sort((a, b) => b.length - a.length)
    .map(name => (/^[A-Za-z0-9]/u.test(name) ? "(?<![A-Za-z0-9])" : "") +
      name.replace(/[.*+?^$(){}|[\]\\]/gu, "\\$&") + (/[A-Za-z0-9]$/u.test(name) ? "(?![A-Za-z0-9])" : ""));
  const pattern = names.length ? new RegExp(names.join("|"), "u") : null;
  const rows: Update[] = [];
  const titles = new Set<string>();
  const add = (item: Update) => {
    const title = item.title.normalize("NFKC").trim();
    if (!advertising.test(title) || !activity.test(title) || excluded.test(title)) return;
    const key = source(item.url);
    if (!key || blocked.has(key) || titles.has(compact(title)) || !window.includes(item.date)) return;
    blocked.add(key);
    titles.add(compact(title));
    const name = pattern?.exec(title)?.[0];
    rows.push({ ...item, project: name ? mentions.get(name) : undefined });
  };
  for (const item of news) {
    if (item.qualityStatus === "低可信" || !["产品发布", "公司动态", "技术突破", "商业进展"].includes(item.type)) continue;
    add({ title: item.title, date: disclosureDay(item.publishedAt), url: item.source.url, publisher: item.source.name });
  }
  for (const item of data.sourceArchive ?? []) if (item.kind !== "call") add(item);
  return rows.sort((a, b) => b.date.localeCompare(a.date));
}

export function adWatch(data: VentureDirectory, news: readonly LiveIntelligenceEvent[], now: number, days: 30 | 90 | 365) {
  const current = ventureWindow(now, days);
  const previous = ventureWindow(now - days * day, days);
  const year = ventureWindow(now, 365);
  const horizon = ventureWindow(now, 730);
  const acquisitionUrls = new Set(acquisitionSourceUrls(data.acquisitions));
  const blocked = new Set(acquisitionUrls);
  const rounds = new Map<string, Round>();
  const checked = new Set<string>();
  const { investments } = ventureActivity(data, [], new Map(), "");
  // Use named parties from the reviewed activity ledger, not the publisher.
  // Group before applying the date window so a later recap cannot move a round.
  for (const card of investments) {
    const d = card.disclosure;
    if (d?.kind !== "investment" || d.automatic || !horizon.includes(d.date)) continue;
    const url = source(d.url);
    if (!url || acquisitionUrls.has(url)) continue;
    blocked.add(url);
    if (d.confirmation) blocked.add(source(d.confirmation));
    const round = roundKey(d.round);
    for (const name of aliases(d.title)) checked.add(JSON.stringify([compact(name), round]));
    const key = JSON.stringify([projectKey(d), round, ventureStage(d.round) === "未分类" ? d.dealId ?? url : null]);
    const prior = rounds.get(key);
    const names = [...new Set([...(prior?.names ?? []), ...card.names])];
    rounds.set(key, { key, deal: prior && prior.deal.date <= d.date ? prior.deal : d, names });
  }
  const sorted = [...rounds.values()].sort((a, b) => b.deal.date.localeCompare(a.deal.date));
  const marketing = sorted.filter(row => isMarketing(row.deal));
  const samples = marketing.filter(row => year.includes(row.deal.date));
  const firms = new Set(samples.flatMap(row => row.names));
  const projects = new Set(samples.map(row => projectKey(row.deal)));
  const ads = samples.filter(row => current.includes(row.deal.date));
  const previousAds = marketing.filter(row => previous.includes(row.deal.date)).length;
  // Compare the same institution cohort in both windows, once per financing.
  const other = sorted.flatMap(row => {
    if (isMarketing(row.deal) || projects.has(projectKey(row.deal))) return [];
    const names = row.names.filter(name => firms.has(name));
    return names.length ? [{ ...row, names }] : [];
  });
  const related = other.filter(row => current.includes(row.deal.date));
  const previousOther = other.filter(row => previous.includes(row.deal.date)).length;
  const known = new Set(samples.flatMap(row => aliases(row.deal.title).map(compact)));
  const leads = (data.automatic ?? []).filter(row => {
    const url = source(row.url);
    const key = JSON.stringify([compact(row.project), roundKey(row.round)]);
    if (!url || blocked.has(url) || checked.has(key) || !current.includes(row.date)) return false;
    if (!advertising.test([row.sector, row.headline].join(" ")) && !known.has(compact(row.project))) return false;
    checked.add(key);
    blocked.add(url);
    return true;
  }).sort((a, b) => b.date.localeCompare(a.date));
  const updates = headlines(samples, news, data, current, blocked);
  return { current, previous, ads, previousAds, leads, updates, related, previousOther,
    firms: firms.size, projects: projects.size, active: new Set(related.flatMap(r => r.names)).size };
}
