import { homepageMaterialUrl } from "./homepage-event-identity";
import type { ventureActivity } from "./venture-activity";
import { coreName, holding, matchesRival, pathIndex } from "./venture-capital";
import type { VentureDisclosure } from "./venture-disclosures";
import { verifiedDeals } from "./venture-fit";
import { marketingFocus } from "./venture-marketing";
import { ventureWindow } from "./venture-network";
import { due, type Entry, type Step } from "./venture-pipeline";
import { suggestSlot } from "./venture-plan";
import { watchEvents, type WatchEvent } from "./venture-watch";
import { isNonDurableWeChatArticleUrl } from "./wechat-link-policy";

type Firm = ReturnType<typeof ventureActivity>["profiles"][number];
export type Pulse = {
  events: WatchEvent[];
  latest?: WatchEvent;
  fresh: boolean;
  action: string;
  reason: string;
  next: string;
  risk: boolean;
  blocked: boolean;
};

const participant = /^(?:领投|联合领投|跟投|参投|追加|联合投资|独家投资|独投|认购|战略投资|战略参投|已披露投资方)$/u;
const unsettled = /待核|待交叉验证|未核实|尚未确认|待确认|传闻|传出|拟投|拟募|计划募资|撤回|撤销|已撤资|否认投资|终止投资|终止募集|\b(?:rumou?red|unconfirmed|withdrawn|cancelled)\b/iu;

function confirmed(firm: Firm, d: VentureDisclosure) {
  if (!d.institutionId || (d.institutionId !== firm.name && d.institutionId !== firm.record?.id) ||
    !d.title.trim() || !d.publisher.trim() || !homepageMaterialUrl(d.url) || isNonDurableWeChatArticleUrl(d.url) ||
    unsettled.test([d.title, d.note, d.publisher].join(" "))) return false;
  return d.kind === "investment" ? !d.automatic && participant.test(d.role) && !unsettled.test(d.round ?? "") :
    ["终关", "募集完成", "最终关闭"].includes(d.stage);
}

function relevance(event: WatchEvent) {
  const sector = event.sector ?? "";
  if (/广告|营销|\b(?:adtech|martech)\b/iu.test(sector)) return 3;
  if (event.kind === "fund") return 2;
  return /AI\s*(?:应用|智能体)|企业级\s*AI|人工智能应用|企业服务|企业软件|SaaS/iu.test(sector) ? 1 : 0;
}

const actions: Record<Step, string> = {
  待联系: "确认投资范围和接收渠道", 已联系: "询问反馈及交流时间", 已约谈: "更新会谈提纲",
  跟进中: "补充上次讨论的证据", 尽调中: "确认尽调范围与反馈节点",
  暂缓: "保持暂缓", 已完成: "保留归档", 不再跟进: "停止跟进",
};

// Only public evidence is used here. The notes, contacts and local rival list
// must never appear in a talking point or become a new source of activity.
function talkingPoint(event: WatchEvent) {
  const name = event.title;
  if (event.kind === "fund") return name + "已完成募资，先核实是否关注早期 AI 广告项目，再询问单笔投资范围。";
  if (relevance(event) === 3) {
    const focus = marketingFocus(event.sector ?? "")?.[1] ?? "广告营销";
    return "结合" + name + "的" + focus + "案例，了解团队如何评估付费转化和增量回报。";
  }
  if (relevance(event) === 1) return "从" + name + "切入，了解团队如何评估企业客户的付费意愿和续费。";
  return "对" + name + "的投资显示机构近期有出手，仍需确认团队是否关注早期 AI 广告。";
}

export function firmPulse(firm: Firm, entry: Entry | undefined, now: number, rivals: readonly string[], review: boolean): Pulse {
  const recent = ventureWindow(now, 90);
  const disclosures = firm.disclosures.filter(d => confirmed(firm, d));
  // Deduplicate across all dates before applying the window. Do not promote
  // reprints, news cards or automatically extracted deals into new signals.
  const deals = verifiedDeals({ ...firm, disclosures }, recent.end, true);
  const funds = disclosures.filter(d => d.kind === "fund");
  const all = watchEvents({ ...firm, disclosures: [...deals, ...funds], reports: [] }, now)
    .filter(e => e.verified && recent.includes(e.date));
  const latest = all[0];
  const valid = !entry || entry.name === firm.name;
  const updated = valid && entry ? ventureWindow(entry.updated, 1).end : "";
  const fresh = !!(updated && latest && latest.date > updated);
  // Keep the newest event, then reserve space for the most relevant context.
  const context = all.slice(1).sort((a, b) => relevance(b) - relevance(a)).slice(0, 2);
  const events = latest ? [latest, ...context.sort((a, b) => b.date.localeCompare(a.date))] : [];

  // An older holding can still block contact. A shareholder snapshot or
  // indirect relationship must never be displayed as a recent financing.
  const paths = pathIndex(recent.end).get(firm.name) ?? [];
  const direct = deals.some(d => matchesRival(d.title, rivals)) ||
    paths.some(p => holding(p) && matchesRival(p.peer, rivals));
  const risk = review || direct || paths.length > 0 ||
    deals.some(d => coreName(d.title) || marketingFocus(d.sector ?? "")?.[0] === "optimize");
  const step = entry?.step ?? "待联系";
  const stopped = step === "暂缓" || step === "已完成" || step === "不再跟进";
  const blocked = !valid || stopped || direct;
  const base = { events, latest, fresh, blocked, risk, next: "" };
  if (!valid) return { ...base, action: "核对机构", reason: "清单记录与机构不一致，暂不安排跟进。" };
  if (stopped) return { ...base, action: actions[step], reason: "保留当前状态，机构动态仅供查阅。" };
  if (direct) return { ...base, action: "暂停接洽", reason: "涉及指定竞品投资或持股，先核实团队与信息隔离，暂不发送材料。" };
  if (risk) return { ...base, action: "先复核业务重叠", reason: "核实业务边界、经办团队和信息隔离后，再决定是否接洽。" };
  if (!latest) return { ...base, action: "沿用原计划", reason: "近 90 天未见已核实的投资或募资完成披露。" };
  if (entry && !fresh) return { ...base, action: "沿用原计划", reason: "暂无披露日期晚于上次记录的已核实动态。" };

  const event = events.filter(e => !updated || e.date > updated).sort((a, b) => relevance(b) - relevance(a))[0];
  const reason = talkingPoint(event);
  if (entry?.next) {
    const action = due(entry, now) === "overdue" ? "先复核逾期安排" : "保留原定时间";
    return { ...base, action, reason: actions[step] + "。" + reason };
  }
  return { ...base, action: actions[step], reason, next: suggestSlot(entry, now) };
}
