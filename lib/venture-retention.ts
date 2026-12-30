import type { FundLead } from "./venture-fundraising";
import { createHash } from "node:crypto";
import { homepageMaterialUrl } from "./homepage-event-identity";
import { acquisitionSourceUrls } from "./venture-acquisitions";
import { assessHomepagePublication } from "./homepage-publication-quality";
import { rssArticleIdentityHref } from "./reviewed-rss";
import { classifyWeChatArticleUrl } from "./wechat-link-policy";
import type { LiveIntelligenceEvent } from "./use-articles";
import type { VentureDirectory } from "./venture-directory";
import { extractVentureInvestments, investmentKey, projectValid, type ExtractedInvestment } from "./venture-extraction";

export type VentureSource = {
  kind: "official" | "wechat" | "media" | "call";
  evidenceId?: string; eventKey?: string;
  title: string; publisher: string; date: string; url: string; deadline?: string; roles?: string;
};
export type VentureBatch = {
  checked: string;
  peerItems?: VentureSource[];
  peerScans?: { publisher: string; count: number; ok: boolean }[];
  sources: { channel: VentureSource["kind"]; publisher: string; count: number; ok: boolean }[];
  items: VentureSource[];
};
export type VentureArchive = VentureBatch & {
  version: 1; checkpoint: string; funds?: FundLead[]; investments: ExtractedInvestment[];
};
const date = (s: string) => /^\d{4}-\d\d-\d\d$/u.test(s) && Number.isFinite(Date.parse(s)) &&
  new Date(s).toISOString().slice(0, 10) === s;
const newest = (a: { date: string; url: string }, b: { date: string; url: string }) =>
  b.date.localeCompare(a.date) || (a.url < b.url ? -1 : a.url === b.url ? 0 : 1);

export function withdrawals(ids: Set<string>, urls: Set<string>) {
  return (url: string, id = "") => {
    const key = homepageMaterialUrl(url);
    if (!key || urls.has(key) || ids.has(id)) return true;
    const kind = classifyWeChatArticleUrl(url);
    if (kind === "other") return false;
    if (kind !== "durable") return true;
    const rssId = "rss-" + createHash("sha256").update(rssArticleIdentityHref(url)).digest("hex").slice(0, 24);
    return ids.has(rssId);
  };
}

export function mergeSources(old: VentureSource[], incoming: VentureSource[], day: string,
  removed: ReturnType<typeof withdrawals>) {
  const result = new Map<string, VentureSource>();
  for (const row of [...old, ...incoming]) {
    if (!date(row.date) || row.date > day || !row.url.startsWith("https://") || removed(row.url, row.evidenceId) ||
      !row.publisher.trim() || row.title.length > 240 || !["official", "wechat", "media", "call"].includes(row.kind) ||
      (row.kind === "wechat" && classifyWeChatArticleUrl(row.url) !== "durable")) continue;
    if (!assessHomepagePublication({ title: row.title, summary: "", type: "公司动态", source: { url: row.url } }).admitted) continue;
    const key = homepageMaterialUrl(row.url);
    const prior = result.get(key);
    const item: VentureSource = { kind: row.kind, title: row.title, date: row.date, url: row.url, publisher: row.publisher };
    if (row.kind === "media" && row.evidenceId) item.evidenceId = row.evidenceId;
    if (row.kind === "media" && row.eventKey) item.eventKey = row.eventKey;
    if (row.kind === "media" && row.roles && row.roles.length <= 80) item.roles = row.roles;
    const deadline = row.deadline ?? (prior?.title === row.title ? prior.deadline : undefined);
    if (item.kind === "call" && deadline && /^\d{4}-\d\d-\d\d(?: (?:[01]\d|2[0-3]):[0-5]\d)?$/u.test(deadline)
        && date(deadline.slice(0, 10)) && deadline >= item.date) item.deadline = deadline;
    result.set(key, item);
  }
  return [...result.values()].sort(newest);
}

// These lists supply leads only. Publication by a fund does not imply it
// participated in the reported round, or that it supplied the whole amount.
export function sourceEvents(rows: VentureSource[]): LiveIntelligenceEvent[] {
  return rows.filter(row => row.kind !== "call").map(row => ({
    id: "venture-" + createHash("sha256").update(homepageMaterialUrl(row.url)).digest("hex").slice(0, 24),
    title: row.title, summary: row.roles ? "本轮由" + row.roles + "。" : "", type: "公司动态", company: "", region: "中国", sector: "风险投资",
    publishedAt: row.date, importance: 0,
    source: { url: row.url, name: row.publisher, level: "待交叉验证" },
  }));
}

// Re-run extraction for every source still visible. A correction or withdrawal
// must supersede a retained record, while disappearance from a rolling feed must not.
export function retainedInvestments(data: VentureDirectory, previous: ExtractedInvestment[],
  fresh: LiveIntelligenceEvent[], removed: ReturnType<typeof withdrawals>) {
  const current = new Set(fresh.map(row => homepageMaterialUrl(row.source.url)));
  for (const url of acquisitionSourceUrls(data.acquisitions)) current.add(url);
  const currentIds = new Set(fresh.map(row => row.id));
  const visible = fresh.filter(row => !removed(row.source.url, row.id));
  const rows = extractVentureInvestments(visible, data);
  const keys = new Set(rows.map(row => row.key));
  for (const d of data.disclosures) {
    current.add(homepageMaterialUrl(d.url));
    if (d.kind === "investment" && d.confirmation) current.add(homepageMaterialUrl(d.confirmation));
  }
  for (const row of previous) {
    if (current.has(homepageMaterialUrl(row.url)) || (row.evidenceId && currentIds.has(row.evidenceId)) ||
      keys.has(row.key) || removed(row.url, row.evidenceId) ||
      !date(row.date) || !row.project || !projectValid(row.project) || !row.headline || !row.publisher) continue;
    if (!assessHomepagePublication({ title: row.headline, summary: "", type: "融资", source: { url: row.url } }).admitted) continue;
    if (row.round && data.disclosures.some(d => d.kind === "investment" && d.round &&
      d.title.split(/[（()）]/u).some(name => investmentKey(name, d.round!) === row.key))) continue;
    keys.add(row.key);
    rows.push({ ...row, retained: true });
  }
  return rows.sort(newest);
}
