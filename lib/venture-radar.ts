import { homepageMaterialUrl } from "./homepage-event-identity";
import { ventureWindow } from "./venture-network";
import type { Signal } from "./venture-peer-events";
import { matchesPeer, peerNames } from "./venture-peers";

export const radarReadKey = "vciq.venture.radar-read.v1";
export const radarKinds = { 融资: "融资", 产品: "产品升级", 客户: "客户与合作" };

// A priority is a reading suggestion, independent of the evidence status and investor tier.
function focus(kind: keyof typeof radarKinds, title: string) {
  if (kind === "融资") return {
    reason: "融资动向", priority: 3,
    action: "核对轮次、出资主体及经办团队。若与候选机构重合，先确认信息隔离，再决定可提供的材料。",
  };
  if (kind === "客户") return {
    reason: "合作范围", priority: 1,
    action: "核对客户行业、服务范围和披露日期，区分案例回顾、试点与新签合同。",
  };
  if (/深层转化|回传|增量|归因|利润|成交|付费转化|\b(?:attribution|incrementality|profit|conversion[s]?)\b/iu.test(title))
    return { reason: "效果衡量", priority: 2, action: "对照转化口径与观察期，核实能否衡量增量成交或实际利润。" };
  if (/自动(?:投放|扩量|出价|调价|停投|优化)|预算|审批|跨账户|跨渠道|\b(?:budget[s]?|autopilot|bidding|approval[s]?)\b/iu.test(title))
    return { reason: "投放控制", priority: 2, action: "核对自动执行权限、预算上限和撤销机制，复测异常消耗时的保护措施。" };
  if (/定价|订阅|计费|收费|\b(?:pricing|billing|subscription)\b/iu.test(title))
    return { reason: "收费变化", priority: 2, action: "按相同账户数和消耗量重算月费、超额费和服务成本。" };
  if (/更名|大版本|升级至|\d+\.0\b|\b(?:rebrands?|major release)\b/iu.test(title))
    return { reason: "品牌或版本", priority: 2, action: "对照新旧版本的可用功能、客户范围与迁移要求，区分改名和能力变化。" };
  return { reason: "功能动态", priority: 1, action: "查看更新说明，确认开放范围、使用门槛和适用的广告渠道。" };
}

// Consume peerEvents after its source checks, consolidation and dismissals.
export function radarRows(events: readonly Signal[], now: number, days = 30, rivals: readonly string[] = []) {
  const period = ventureWindow(now, days);
  return events.flatMap(event => {
    const { name, date, title, kind, origin } = event;
    if (kind === "团队" || !period.includes(date)) return [];
    const url = homepageMaterialUrl(event.url);
    if (!url) return [];
    const aliases = peerNames(name);
    const selected = rivals.some(r => matchesPeer(aliases, r));
    const checked = origin === "已核对披露";
    // Retain separate entries on a shared changelog. A newly verified item should resurface.
    const id = JSON.stringify([date, name, kind, url, title, checked]);
    return [{ ...event, kind, id, selected, checked, ...focus(kind, title) }];
  }).sort((a, b) => Number(b.checked) - Number(a.checked) || Number(b.selected) - Number(a.selected) ||
    b.priority - a.priority || b.date.localeCompare(a.date));
}

export function parseRadarRead(raw: string | null): Set<string> | null {
  if (raw === null) return new Set();
  try {
    const ids = JSON.parse(raw);
    if (!Array.isArray(ids) || !ids.every(id => typeof id === "string")) return null;
    return new Set(ids);
  } catch { return null; }
}

export function markRadarRead(read: ReadonlySet<string>, items: readonly { id: string }[], seen: boolean) {
  const next = new Set(read);
  for (const { id } of items) {
    if (seen) next.add(id);
    else next.delete(id);
  }
  return JSON.stringify([...next].slice(-2000));
}
