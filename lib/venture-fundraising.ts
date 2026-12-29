import { homepageMaterialUrl } from "./homepage-event-identity";
import { admitHomepageEvents } from "./homepage-publication-quality";
import type { LiveIntelligenceEvent } from "./use-articles";
import type { VentureDirectory } from "./venture-directory";

export type FundLead = {
  key: string; headline: string; stage: string; date: string; url: string;
  publisher: string; evidenceId?: string; name?: string; amount?: string;
};

const fold = (s: string) => s.normalize("NFKC").toLowerCase().replace(/\s+/gu, "");
const denied = /否认|澄清|传闻|据传|辟谣|撤回|更正|不实|未(?:能|曾)?完成|尚未|失败|终止|取消|延期|\b(?:denies|denied|rumou?rs?|cancelled|retracted|not closed)\b/iu;
const excluded = /拟|计划|将|筹备|预计|预期|有望|寻求|力争|冲刺|启动|募集期|基金投资|基金出资|被投|参投|领投|出资人|或已|公募|证券投资基金|慈善|公益|股票|债券|二级市场|混合型|理财产品|货币基金|指数基金|募集资金|募投项目|增发|定增|融资|征集|招募|遴选|招标|首关备案|月报|周报|年报|日报|汇总|盘点|合计|累计|系列基金|[二两三四五六七八九十多2-9][支只个].{0,15}基金|[;?]|ETF|REITs?|IPO|\b(?:plans?|intends?|seeks?|targets?|may|expects?|debt|financing|mutual fund|funds)\b/iu;
const close = /(?:完成|实现|达成|迎来)[^,。!]{0,36}(?:首关|二关|终关|首次关闭|最终关闭|关账|募集|募资)|(?:募集|募资)(?:已|正式|顺利|圆满)?(?:完成|落地)|(?:首关|二关|终关)(?:已|正式|顺利|圆满)?(?:落地|完成|达[到至]?\d|超?\d|[,。!]|$)|\b(?:first|second|final) clos(?:e|ing)\b|\bclos(?:es|ed)\b.{0,60}\bfund\b|\bfund\b.{0,40}\bclos(?:es|ed)\b/iu;
const money = /(?:完成|募集|募资|首关|终关|二关)(?:了|达|达到)?\s*((?:近|超|约|逾)?\d+(?:\.\d+)?(?:千万|百万|亿|万)(?:美元|美金|港元|欧元|人民币|元(?:人民币)?)?)(?=[^0-9]|$)/u;

// Alternate reports of the already reviewed Legend Star VI and Huakong closes.
const reviewedLinks = new Set([
  "https://news.pedaily.cn/202612/573526.shtml",
  "https://news.pedaily.cn/202611/572556.shtml",
]);

// Match these individual announcements only. The sponsor of the green
// technology fund is distinct from its manager (SIIC release 656).
const managerBySource = new Map([
  ["https://news.pedaily.cn/202608/568183.shtml", "上实科技"],
  ["https://news.pedaily.cn/202608/567290.shtml", "上实资本"],
  ["https://news.pedaily.cn/202608/567298.shtml", "杭州比邻星创新投资管理合伙企业（有限合伙）"],
]);

function stageOf(title: string) {
  if (!/基金|(?:创投|资本).{0,26}(?:首关|终关|二关|关账)|\bfund\b/iu.test(title) ||
    excluded.test(title) || !close.test(title) || /(?:募资|募集)(?:工作)?(?:准备|启动|目标)|(?:基金|资本|创投).{0,10}[及与和、].{1,18}(?:基金|资本|创投)/u.test(title)) return;
  const stages = [
    [/首关|首次关闭|first clos/iu, "首关"],
    [/二关|second clos/iu, "二关"],
    [/终关|最终关闭|final clos/iu, "终关"],
  ] as const;
  const matched = stages.filter(([pattern]) => pattern.test(title));
  if (matched.length > 1) return;
  return matched.length ? matched[0][1] : "募集完成";
}

// Merge syndication of a named vehicle within a stage. Never deduplicate
// different numbered vehicles, or use the manager alone as fund identity.
function fundKey(title: string, stage: string) {
  const normalized = fold(title.split("|").at(-1)!).replace(/^(?:独家|首发|快讯)[:!]?/u, "");
  const subject = normalized.match(/^([^,]{2,55}基金(?:第?[一二三四五六七八九十\d]+期)?)(?:宣布|已|近日|成功|正式|顺利|圆满)*(?:完成|实现|首关|二关|终关|募资|募集)/u)?.[1];
  const vehicle = subject && /第?[一二三四五六七八九十\d]+期|[一二三四五六七八九十\d]+号/u.test(subject) ? subject : normalized;
  return JSON.stringify([vehicle, stage]);
}

function managerResolver(data: VentureDirectory) {
  const names = new Map<string, Set<string>>();
  const byId = new Map(data.directory.map(d => [d.researchId, d.name]));
  for (const entry of [...data.directory, ...data.research]) {
    const name = "id" in entry ? byId.get(entry.id) ?? entry.name : entry.name;
    for (const alias of [entry.name, ...entry.aliases]) {
      const token = fold(alias);
      if (token.length < 3) continue;
      const group = names.get(token) ?? new Set<string>();
      group.add(name);
      names.set(token, group);
    }
  }
  return (title: string) => {
    const subjects = title.split(/[|,:]/u).map(fold);
    const candidates = new Set<string>();
    for (const [alias, group] of names) {
      if (subjects.some(s => s.startsWith(alias) &&
        !/^(?:参投|领投|出资|作为|入股|投资的|支持|旗下公司|被投|联合|与|和|及)/u.test(s.slice(alias.length)) &&
        !/^[a-z0-9]/u.test(s.slice(alias.length)))) {
        for (const name of group) candidates.add(name);
      }
    }
    return candidates.size === 1 ? [...candidates][0] : undefined;
  };
}

export function retainedFunds(data: VentureDirectory, previous: readonly FundLead[], fresh: readonly LiveIntelligenceEvent[],
  removed: (url: string, id?: string) => boolean, nowMs = Date.now()) {
  const today = new Date(nowMs + 8 * 3600_000).toISOString().slice(0, 10);
  const resolved = managerResolver(data);
  const reviewed = data.disclosures.filter(d => d.kind === "fund");
  const seen = new Set([...reviewedLinks, ...data.disclosures.map(d => homepageMaterialUrl(d.url))]);
  const activeIds = new Set(fresh.map(r => r.id));
  const leads = new Map<string, FundLead>();
  function consider(headline: string, url: string, date: string, publisher: string, evidenceId?: string) {
    const normalized = headline.normalize("NFKC").trim();
    if (!publisher.trim() || !normalized || normalized.length > 240 || denied.test(normalized) ||
      !/^\d{4}-\d\d-\d\d$/u.test(date) || date > today || !Number.isFinite(Date.parse(date)) ||
      new Date(date).toISOString().slice(0, 10) !== date || removed(url, evidenceId)) return;
    const stage = stageOf(normalized);
    if (!stage || reviewed.some(d => fold(normalized).includes(fold(d.title)) &&
      (d.stage === stage || (stage === "募集完成" && d.stage === "终关")))) return;
    const key = fundKey(normalized, stage);
    const prior = leads.get(key);
    if (prior && prior.date <= date) return;
    const name = managerBySource.get(homepageMaterialUrl(url)) ?? resolved(normalized);
    const amount = /目标|计划|拟募|总规模|认缴|实缴|上限|target/iu.test(normalized) ? undefined : money.exec(normalized)?.[1];
    leads.set(key, { key, date, headline, publisher, url, stage, evidenceId, name, amount });
  }
  // Seeing a corrected or rejected version invalidates the previous headline,
  // even when the new one is no longer eligible for automatic extraction.
  const incoming = new Set(fresh.map(item => homepageMaterialUrl(item.source.url)));
  for (const item of admitHomepageEvents(fresh)) {
    const url = homepageMaterialUrl(item.source.url);
    if (!url || seen.has(url)) continue;
    seen.add(url);
    if (denied.test(item.summary ?? "") || item.qualityStatus === "低可信" || ["论文", "IPO"].includes(item.type) ||
      ["qualityStatus", "reviewStatus", "verificationStatus", "publicationTier"].some(k => Reflect.get(item, k) === "rejected")) continue;
    const raw = item.publishedAt;
    if (!/^\d{4}-\d\d-\d\d(?:T|$)/u.test(raw) || !Number.isFinite(Date.parse(raw)) ||
      new Date(raw.slice(0, 10)).toISOString().slice(0, 10) !== raw.slice(0, 10)) continue;
    const date = new Date(Date.parse(raw) + 8 * 3600_000).toISOString().slice(0, 10);
    consider(item.title, item.source.url, date, item.source.name, item.id);
  }
  for (const row of previous) {
    const url = homepageMaterialUrl(row.url);
    if (!url || seen.has(url) || incoming.has(url) || (row.evidenceId && activeIds.has(row.evidenceId))) continue;
    seen.add(url);
    consider(row.headline, row.url, row.date, row.publisher, row.evidenceId);
  }
  return [...leads.values()].sort((a, b) => b.date.localeCompare(a.date) || a.url.localeCompare(b.url));
}
