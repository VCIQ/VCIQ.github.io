import { homepageMaterialUrl } from "./homepage-event-identity";
import { assessHomepagePublication } from "./homepage-publication-quality";
import { isNonDurableWeChatArticleUrl } from "./wechat-link-policy";
import { byCompany, dossiers, type Dossier, type SignalKind } from "./venture-intel";
import type { LiveIntelligenceEvent } from "./use-articles";
import type { VentureDirectory } from "./venture-directory";
import type { VentureSource } from "./venture-retention";
import type { Peer } from "./venture-peers";
import { ventureWindow } from "./venture-network";
import { roundKey } from "./venture-preferences";
import { acquisitionSourceUrls } from "./venture-acquisitions";

export type Signal = {
  name: string; date: string; kind: SignalKind; title: string; url: string;
  publisher: string; origin: "已核对披露" | "官网线索" | "报道线索";
};
const fold = (s: string) => s.normalize("NFKC").replace(/\s+/gu, "").toLowerCase();
const escape = (s: string) => s.replace(/[.*+?^$(){}|[\]\\]/gu, "\\$&").replace(/\s+/gu, "\\s+");
const matchers = dossiers.map(doc => {
  const terms = [doc.name, ...doc.aliases].map(a => escape(a.normalize("NFKC")));
  // A short homonym (Halo, BOOT, Ryze, GrowX) on its own is never a match.
  const pattern = new RegExp("(?<![a-z0-9])(?:" + terms.join("|") + ")(?![a-z0-9])", "iu");
  return { doc, pattern };
});
const reject = /传言|传闻|辟谣|否认|拟(?:推|与|于|签|融资|获|任)|计划(?:推|与|签|融资)|有望|或将|即将|将于|未签|暂未|尚未|招聘|荣获|入围|获奖|获评|榜单|盘点|(?:早|晚|周|月)报|融资租赁|再融资|募资|收购|并购|\b(?:rumou?rs?|denies|denied|plans? to|seeking|coming soon|hiring|acqui\w+|awards?|webinar)\b/iu;
function action(title: string): SignalKind | null {
  if (reject.test(title) || /闭门会|举办|回顾|白皮书|报告发布|活动预告|大赛|联合主办|研讨会|大会发言|获评/u.test(title)) return null;
  if (/任命|出任|离任|离职|履新|升任|辞任|接任|晋升|\b(?:appoints?|appointed|promotes?|joins? as|steps down|resigns?|named (?:as )?(?:CEO|CFO|CRO|CTO|president))\b/iu.test(title)) return "团队";
  if (/完成.{0,22}融资|获得?.{1,20}轮(?:投资|融资)|完成.{0,10}轮投资|\braise[sd]?\s+(?:US)?[$€£\d]|\bcloses?\s+(?:a\s+)?(?:series|seed|[$€£])/iu.test(title)) return "融资";
  if (/融资|投资|基金|\b(?:funding|investment|series [a-z])\b/iu.test(title)) return null;
  if (/签约|中标|签署|签订|成为.{1,22}(?:供应商|服务商|合作伙伴)|达成.{0,10}合作|客户案例|客户实践|案例分享|携手|续约|\b(?:selects?|partners? with|partnership with|teams? up with|case study|renews?)\b/iu.test(title)) return "客户";
  if (/发布.{0,16}(?:白皮书|报告|榜单|财报|公告|倡议|趋势)/u.test(title)) return null;
  if (/发布|上线|推出|接入|升级|新增|更名|开放.{1,10}(?:功能|接口)|正式启用|\b(?:introduc(?:es|ing|ed)|unveils?|releases?|launch(?:ed|es)?|rolls? out|now supports?|now available|adds?|integrates?|rebrands?|upgrades?)\b/iu.test(title)) return "产品";
  return null;
}

function publicLink(url: string) {
  return !isNonDurableWeChatArticleUrl(url) && homepageMaterialUrl(url);
}
function firstParty(doc: Dossier, url: string) {
  const host = new URL(url).hostname;
  // Only trust site attribution from the bounded newsroom collector.
  return doc.sources.some(s => new URL(s.url).hostname === host);
}
export function discover(row: VentureSource, newsroom = false): Signal | null {
  const title = row.title.normalize("NFKC").trim();
  const changelog = newsroom && row.kind === "official" && row.publisher === "Madgicx" &&
    row.url.startsWith("https://madgicx.com/changelog/");
  const kind = changelog && !reject.test(title) ? "产品" : action(title);
  if (row.kind === "call" || !kind || !row.publisher.trim() || title.length > 240 || !publicLink(row.url)) return null;
  if (!assessHomepagePublication({ title, summary: "", type: "公司动态", source: { url: row.url } }).admitted) return null;
  const official = newsroom && row.kind === "official" ? byCompany.get(row.publisher) : undefined;
  if (official && !firstParty(official, row.url)) return null;
  const matches = matchers.filter(m => m.pattern.test(title));
  if (official?.name === "LeapMind Growth" && !/Growth\s?GPT|\bHalo\b|LeapMind Growth/iu.test(title)) return null;
  if (!official && matches.length !== 1) return null;
  const doc = official || matches[0].doc;
  if (!official && doc.name === "Skai" && !/广告|营销|零售|\b(?:media|ads?|marketing|advertising|retail|celeste)\b/iu.test(title)) return null;
  return { name: doc.name, date: row.date, title, kind, url: row.url, publisher: row.publisher,
    origin: official ? "官网线索" : "报道线索" };
}

export function fromArticle(item: LiveIntelligenceEvent): VentureSource | null {
  if (item.qualityStatus === "低可信" || !["融资", "产业投资", "产品发布", "技术突破", "公司动态", "商业进展"].includes(item.type)) return null;
  const stamp = item.publishedAt;
  if (!/^\d{4}-\d\d-\d\d(?:T\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]\d\d:\d\d))?$/u.test(stamp)) return null;
  const ms = Date.parse(stamp);
  if (!Number.isFinite(ms) || new Date(stamp.slice(0, 10)).toISOString().slice(0, 10) !== stamp.slice(0, 10)) return null;
  return { kind: "media", date: ventureWindow(ms).end, title: item.title, publisher: item.source.name,
    url: item.source.url, evidenceId: item.id, eventKey: item.eventClusterId || item.id };
}

export function peerEvents(peers: Peer[], data: VentureDirectory, news: readonly LiveIntelligenceEvent[], now: number) {
  const period = ventureWindow(now, 365);
  const events: Signal[] = [];
  const blocked = new Set(acquisitionSourceUrls(data.acquisitions));
  const urls = new Set<string>();
  const titles = new Set<string>();
  function add(event: Signal) {
    const url = publicLink(event.url);
    if (!url || blocked.has(url) || !period.includes(event.date)) return;
    const title = event.name + "|" + event.kind + "|" + fold(event.title);
    // Reviewed entries may share an announcement across rounds, or use one dated changelog.
    if (event.origin !== "已核对披露" && (urls.has(url) || titles.has(title))) return;
    urls.add(url);
    titles.add(title);
    events.push(event);
  }
  for (const d of dossiers) {
    for (const e of d.events) {
      const src = d.sources[e.source - 1];
      add({ name: d.name, kind: e.kind, title: e.title, date: e.date, publisher: src.label,
        url: src.url, origin: "已核对披露" });
    }
  }
  const known = new Set<string>();
  for (const peer of peers.filter(p => byCompany.has(p.name))) {
    for (const { deal, firms } of peer.rounds) {
      if (deal.round) known.add(peer.name + "|" + roundKey(deal.round));
      add({ name: peer.name, date: deal.date, kind: "融资", url: deal.url, publisher: deal.publisher,
        title: [deal.round || "轮次未披露", deal.roundAmount, ...firms.keys()].filter(Boolean).join(" · "), origin: "已核对披露" });
      if (deal.confirmation) blocked.add(homepageMaterialUrl(deal.confirmation));
    }
  }
  for (const d of data.automatic ?? []) {
    const doc = dossiers.find(p => [p.name, ...p.aliases].some(a => fold(a) === fold(d.project)));
    if (!doc || reject.test(d.headline)) continue;
    if (d.round && known.has(doc.name + "|" + roundKey(d.round))) {
      blocked.add(homepageMaterialUrl(d.url));
      continue;
    }
    add({ name: doc.name, kind: "融资", title: d.headline, date: d.date, url: d.url, publisher: d.publisher, origin: "报道线索" });
  }
  function candidate(row: VentureSource | null, official = false) {
    if (!row || !period.includes(row.date)) return;
    const event = discover(row, official);
    if (!event) return;
    if (event.kind === "融资") {
      const round = /(?:pre[- ]?)?(?:[a-h]\d?|天使|种子|战略)\+?\s*轮|series [a-h]\d?\+?/iu.exec(event.title)?.[0];
      if (round && known.has(event.name + "|" + roundKey(round))) return;
    }
    // Public reposts sometimes recast a joint product release as a partnership.
    // Require a distinctive shared name and the same disclosure date.
    const parties = (s: string): string[] => s.toLowerCase().match(/[a-z][a-z0-9.-]{4,}/gu) ?? [];
    const names = parties(event.title).filter(n => !["marketing", "advertising", "media", "launches", "product"].includes(n) &&
      !matchers.some(m => m.doc.name === event.name && m.pattern.test(n)));
    if (names.length && ["客户", "产品"].includes(event.kind) && events.some(e =>
      ["客户", "产品"].includes(e.kind) && e.name === event.name && e.date === event.date &&
      e.origin === "已核对披露" && names.some(n => parties(e.title).includes(n)))) return;
    add(event);
  }
  for (const row of data.peerItems ?? []) candidate(row, true);
  for (const item of news) candidate(fromArticle(item));
  for (const row of data.sourceArchive ?? []) candidate(row);
  return events.sort((a, b) => b.date.localeCompare(a.date));
}
