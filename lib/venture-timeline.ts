import { homepageMaterialUrl } from "./homepage-event-identity";
import { isNonDurableWeChatArticleUrl } from "./wechat-link-policy";
import { commercialRows } from "./venture-commercial";
import { byCompany, dossiers } from "./venture-intel";
import { ventureWindow } from "./venture-network";
import type { Signal } from "./venture-peer-events";
import type { Peer } from "./venture-peers";

export const tracks = ["融资", "产品", "商业化"] as const;
export type Track = typeof tracks[number];
type Point = Omit<Signal, "kind"> & { kind: Track; basis: string; note?: string };
const fold = (s: string) => s.normalize("NFKC").toLowerCase().replace(/\s+/gu, "");
const reviewed = "已核对披露";

// Date each business indicator by its own source. A current price or a
// dossier review date is not evidence of a historical launch or sale.
function businessPoints(): Point[] {
  const points: Point[] = [];
  function add(name: string, date: string, basis: string, title: string, publisher: string, url: string) {
    points.push({ name, date, basis, title, publisher, url, kind: "商业化", origin: reviewed });
  }
  for (const row of commercialRows) {
    const { name } = row;
    const report = row.sources.find(s => s.url.includes("hkexnews.hk/") || s.url.includes("cninfo.com.cn/"));
    if (report && row.revenue && (name === "深演智能" || name === "易点天下"))
      add(name, name === "深演智能" ? "2026-09-25" : "2026-08-21", "半年报披露",
        row.revenue, report.label, report.url);
    const paid = row.sources.find(s => s.url.includes("webwire.com/"));
    if (name === "Triple Whale" && row.paid && paid)
      add(name, "2023-02-02", "付费品牌", row.paid, paid.label, paid.url);
    const size = row.sources.find(s => s.url.includes("/skai-q3-report-"));
    if (name === "Skai" && size) add(name, "2026-10-27", "覆盖规模", row.scale, size.label, size.url);
  }
  add("LeapMind Growth", "2026-12-23", "客户应用", "更名公告分享财务团队跟踪多店利润、供应链团队预测备货的用法，未披露合同额。",
    "Halo 更名公告", "https://growthgpt.com/growthGPT");
  add("AdAmigo.ai", "2026-11-19", "客户案例", "官网披露 The Work Mat Co. 和 Stilnovo 的投放案例，未列合同金额或续约情况。",
    "AdAmigo.ai 帮助中心", "https://www.adamigo.ai/help/what-is-adamigo");
  add("Madgicx", "2026-11-12", "报价快照", "按每月广告消耗分档，月费 45 美元起，可试用 7 天。",
    "Madgicx 计费说明", "https://madgicx.com/blog/ai-ad-creator-pricing");
  add("Ryze AI", "2026-12-24", "报价快照", "Paid Ads 月付 89 美元，软件价格不随广告消耗变化，媒体费另计。",
    "Ryze 计费示例", "https://www.get-ryze.ai/blog/best-ai-for-google-ads-optimization-tools-that-tell-you-what-to-change-every");
  return points;
}
const milestones = businessPoints();
const dateBasis: Record<string, string> = {
  "peer-deepzero-d": "对价结清日", "peer-deepzero-e": "对价结清日",
  "peer-eclicktech-placement": "验资截至日", "peer-noumena-angel": "融资库记录日",
  "peer-whale-seed": "与 A 轮同日披露",
};

export function timelineRows(peers: Peer[], events: Signal[], now: number) {
  const { end } = ventureWindow(now);
  const result: Point[] = [];
  const seen = new Set<string>();
  const sources = new Set<string>();
  function add(point: Point, id?: string) {
    const { name, kind, title, date, origin, url } = point;
    if (!byCompany.has(name) || date > end || !/^\d{4}-\d{2}-\d{2}$/u.test(date) ||
      !Number.isFinite(Date.parse(date)) || new Date(date).toISOString().slice(0, 10) !== date) return;
    const ref = homepageMaterialUrl(url);
    if (!ref || isNonDurableWeChatArticleUrl(url)) return;
    const key = JSON.stringify([name, kind, id || [date, fold(title)]]);
    const material = JSON.stringify([name, ref, date, kind]);
    if (seen.has(key) || (origin !== reviewed && sources.has(material))) return;
    seen.add(key);
    sources.add(material);
    result.push(point);
  }
  for (const peer of peers) for (const { deal, firms } of peer.rounds) {
    if (deal.automatic) continue;
    const names = [...firms.keys()];
    const parties = names.slice(0, 3).join("、") + (names.length > 3 ? "等 " + names.length + " 个主体" : "");
    add({ name: peer.name, date: deal.date, kind: "融资", basis: dateBasis[deal.dealId ?? ""] ?? "披露日",
      title: [deal.round || "轮次未披露", deal.roundAmount || "金额待核", parties].filter(Boolean).join(" · "),
      note: deal.note, url: deal.url, publisher: deal.publisher, origin: reviewed }, deal.dealId);
  }
  function signal(e: Signal) {
    // Dated, reviewed financings already come from peer.rounds. A release
    // can cover several rounds, and a single changelog many dated updates.
    if (e.kind === "团队" || (e.kind === "融资" && e.origin === reviewed)) return;
    const customer = e.kind === "客户";
    const billing = e.kind === "产品" && /计费规则|订阅价格|定价调整/u.test(e.title);
    add({ ...e, kind: customer || billing ? "商业化" : e.kind === "融资" ? "融资" : "产品",
      basis: customer ? "客户与合作" : billing ? "计费规则" : "披露日" });
  }
  // Keep reviewed product milestones when they leave the rolling news feed.
  for (const d of dossiers) for (const e of d.events) {
    const src = d.sources[e.source - 1];
    signal({ ...e, name: d.name, publisher: src.label, url: src.url, origin: reviewed });
  }
  for (const point of milestones) add(point);
  for (const e of events) if (e.origin === reviewed) signal(e);
  for (const e of events) if (e.origin !== reviewed) signal(e);
  return result.sort((a, b) => b.date.localeCompare(a.date) || tracks.indexOf(a.kind) - tracks.indexOf(b.kind));
}

export function timelineView(rows: Point[], selected: string[], now: number, days = 0, kind: Track | "" = "", checked = false) {
  const period = days ? ventureWindow(now, days) : null;
  const dated = rows.filter(r => selected.includes(r.name) && (!period || period.includes(r.date)));
  const points = dated.filter(r => (!checked || r.origin === reviewed) && (!kind || kind === r.kind));
  const quarters = new Map<string, Map<string, Point[]>>();
  for (const p of points) {
    const key = p.date.slice(0, 4) + " Q" + Math.ceil(Number(p.date.slice(5, 7)) / 3);
    const group = quarters.get(key) ?? new Map<string, Point[]>();
    const list = group.get(p.name) ?? [];
    list.push(p);
    group.set(p.name, list);
    quarters.set(key, group);
  }
  // The interval compares distinct dated records, never estimated cash receipts.
  const summary = selected.map(name => {
    const all = dated.filter(p => p.name === name && p.origin === reviewed);
    const rounds = all.filter(p => p.kind === "融资");
    const dates = [...new Set(rounds.map(r => r.date))];
    const gap = dates.length > 1 ? (Date.parse(dates[0]) - Date.parse(dates[1])) / 86400000 : null;
    return { name, rounds: rounds.length, dates, gap, products: all.filter(p => p.kind === "产品").length,
      business: all.filter(p => p.kind === "商业化").length };
  });
  return { quarters: [...quarters], summary, count: points.length, pending: points.filter(p => p.origin !== reviewed).length };
}
