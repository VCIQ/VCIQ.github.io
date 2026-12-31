import type { LiveIntelligenceEvent } from "./use-articles";
import { homepageMaterialUrl } from "./homepage-event-identity";
import { isNonDurableWeChatArticleUrl } from "./wechat-link-policy";
import { peerIds2026, securityDeals, securityFirms, securitySources } from "./venture-security-data";

const sector = /网络安全保险|网安险|数据安全保险|网络风险量化|安全运营智能体|安全智能体|智能体安全|模型安全|AI\s*(?:4\s*)?(?:安全|治理)|人工智能安全|安泉数智|智汇华清|链式反应科技|源堡科技|亿格云|白泽驭智|瑞莱智慧|众智维科技|云起无垠|君同未来|\b(?:cyber insurance|AI security|agent security|cyber risk|AI governance|At-Bay|CyberCube|Cyera|Zenity|Exaforce|HiddenLayer|WitnessAI|Cogent Security|Rein Security|DELTIC AI|Risk Ledger|Aurascape|QBE Ventures|Forgepoint Capital)\b/iu;
const action = /融资|增资|领投|投资|并购|收购|中标|采购|试点|财报|签约|发布|上线|合作|入股|\b(?:series [a-h]|funding|raised?|investment|acquisition|acquires?|launch(?:ed|es)?|partnership)\b/iu;
const day = 86400000;
const date = (ms: number) => new Date(ms).toISOString().slice(0,10);
export const chinaDay = (ms: number) => date(ms + 8 * 3600000);
const valid = (s: string) => /^\d{4}-\d\d-\d\d$/u.test(s) && Number.isFinite(Date.parse(s)) && date(Date.parse(s)) === s;
export function securitySignals(news: readonly LiveIntelligenceEvent[], now: number) {
  const seen = new Set(Object.values(securitySources).map(homepageMaterialUrl));
  const titles = new Set<string>();
  const rows: { title: string; url: string; date: string; publisher: string }[] = [];
  if (!Number.isFinite(now)) return rows;
  const first = chinaDay(now - 89*day);
  for (const item of news) {
    const title = item.title.normalize("NFKC").trim();
    if (item.qualityStatus === "低可信" || !sector.test(title) || !action.test(title)) continue;
    if (/传言|传闻|辟谣|谣言|否认|早报|周报|盘点|rumou?r/iu.test(title)) continue;
    const stamp = item.publishedAt || "";
    if (!valid(stamp.slice(0,10))) continue;
    const ms = Date.parse(stamp);
    if (!Number.isFinite(ms) || (stamp.length > 10 && (!/T.*(?:Z|[+-]\d\d:\d\d)$/u.test(stamp) || ms > now))) continue;
    const published = stamp.length === 10 ? stamp : chinaDay(ms);
    if (published < first || published > chinaDay(now)) continue;
    const key = homepageMaterialUrl(item.source.url);
    const headline = title.toLowerCase().replace(/\s+/gu, "");
    if (!key || isNonDurableWeChatArticleUrl(item.source.url) || seen.has(key) || titles.has(headline)) continue;
    seen.add(key);
    titles.add(headline);
    rows.push({ title, date: published, url: item.source.url, publisher: item.source.name });
  }
  return rows.sort((a,b) => b.date.localeCompare(a.date));
}

export const progressLabels = ["已联系", "等待反馈", "已回复", "待补材料", "已经约谈", "暂缓"] as const;
export type Touch = { firm: string; status: string; day: string; proof: string; next: string; due: string };
export const securityStore = "vciq.venture.security.events.v1";
function validTouch(row: Touch) {
  const bounded = (value: string, max: number) => typeof value === "string" && value.trim().length > 0 && value.length <= max;
  return !!row && securityFirms.some(x => x.name === row.firm) && progressLabels.some(x => x === row.status)
    && valid(row.day) && bounded(row.proof, 80) && bounded(row.next, 100)
    && (row.due === "" || (valid(row.due) && row.due >= row.day));
}
export function parseTouches(raw: string | null): Touch[] | null {
  if (raw === null) return [];
  try {
    const rows = JSON.parse(raw);
    return Array.isArray(rows) && rows.every(validTouch) ? rows : null;
  } catch { return null; }
}

export function securityWeek(rows: Touch[], today: string) {
  const ms = Date.parse(today);
  const start = date(ms - ((new Date(ms).getUTCDay()+6)%7)*day);
  const monday = date(Date.parse(start)+7*day);
  const after = date(Date.parse(start)+14*day);
  const events = rows.filter(t => validTouch(t) && t.day <= today).sort((a,b) => a.day.localeCompare(b.day));
  // Same-day corrections follow entry order. Do not turn elapsed time into a reply status.
  const latest = new Map(events.map(t => [t.firm, t]));
  const current = [...latest.values()];
  const week = events.filter(t => t.day >= start);
  return { start, latest, week, unknown: securityFirms.length - latest.size,
    active: new Set(week.map(t => t.firm)).size,
    counts: progressLabels.map(label => ({ label, count: current.filter(t => t.status === label).length })),
    risk: current.filter(t => !t.due || t.due < today),
    tasks: current.filter(t => t.due >= monday && t.due < after).sort((a,b) => a.due.localeCompare(b.due)) };
}

const normalized = (str: string) => str.normalize("NFKC").toLowerCase().replace(/\s+/gu, "");

export const securityPeers = securityDeals.filter(d => peerIds2026.has(d.id));
export const securityCohort = {
  disclosures: securityPeers.length,
  companies: new Set(securityPeers.map(d => d.company)).size,
  sectors: ["模型与智能体", "数据与权限", "安全运营", "风险量化与保险"].map(name => ({
    name, count: securityPeers.filter(d => d.sector === name).length,
  })),
};

export function securitySelection(filter: string, query: string, peersOnly = false) {
  const q = normalized(query);
  return (peersOnly ? securityPeers : securityDeals).filter(row =>
    (!filter || [row.kind, row.sector, row.company].includes(filter))
    && normalized([row.company, row.investors, row.amount, row.sector, row.round, row.publisher, row.note].join(" ")).includes(q));
}

export function findSecurityFirms(group: string, query: string, deal = "") {
  const q = normalized(query);
  return securityFirms.filter(f => {
    if ((group && group !== f.group) || (deal && !f.deals.includes(deal))) return false;
    const projects = securityDeals.filter(d => f.deals.includes(d.id)).map(d => d.company);
    return normalized([f.name, f.display, f.people, f.group, f.history, f.route, f.basis, ...projects].join(" ")).includes(q);
  });
}

export function firmFromFacet(facet: string) {
  return securityFirms.find(f => facet === "firm-" + f.slug);
}
