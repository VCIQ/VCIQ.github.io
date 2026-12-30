import { marketingFocus } from "./venture-marketing";
import { due, type Entry, type Step } from "./venture-pipeline";
import type { PriorityItem } from "./venture-priority";
import type { Intro } from "./venture-introductions";

const topics: Record<string, string> = {
  commerce: "从带货素材到预算分配，如何验证新增成交并控制获客成本",
  creative: "素材上线后怎样用转化反馈淘汰低效创意，区分制作效率和投放回报",
  measurement: "怎样设计对照实验，区分平台归因和真实增量",
  buying: "多渠道预算怎样分配，何时触发人工复核和停投",
  optimize: "怎样约束自动调价，用预算上限和人工接管降低试错成本",
  global: "跨市场冷启动怎样测试本地素材，统一不同币种的获客成本",
  b2b: "如何从表单线索追到商机与成交，衡量有效线索成本",
  influencer: "达人素材怎样进入付费投放，区分自然流量和付费转化",
  geo: "品牌被搜索或推荐后，怎样验证后续付费转化的增量",
  video: "短视频素材衰减后，如何安排复测和预算迁移",
  brand: "品牌曝光如何与销售转化验证配合，避免重复计量",
  dialogue: "对话场景如何判断购买意图，区分推荐、点击和实际成交",
};
const goals: Record<Step, [string, string, number]> = {
  "待联系": ["确认接收方式", "确认送达后，隔 3 个工作日询问是否安排 20 分钟交流。", 0],
  "已联系": ["确认反馈与约谈", "确认对方最关心的指标，争取确定首次交流时间。一次未回复可隔 5 个工作日再询问。", 3],
  "已约谈": ["准备会谈提纲", "会前确认参会人和议题，会后 1 个工作日内整理待答问题并约定下一步。", 0],
  "跟进中": ["回应核心疑问", "围绕一个关键疑问补证，确认是否需要合伙人会谈及反馈日期。", 2],
  "尽调中": ["核对尽调清单", "逐项确认资料范围、接收人和截止日，记录未决项及下次同步时间。", 1],
  "已完成": ["已结束", "保留记录。", 0], "暂缓": ["暂缓跟进", "恢复前核对状态。", 0],
  "不再跟进": ["停止跟进", "保留记录。", 0],
};

// The script is deliberately independent of the private project name, notes,
// contacts and intermediaries. Nothing on this page transmits a message.
export function conversation(item: PriorityItem, paths: readonly Intro[], hold = false) {
  const { row, person, close } = item;
  const best = row.best;
  const step = item.step ?? "待联系";
  const [goal, later] = goals[step];
  const sector = marketingFocus(best?.sector ?? "");
  const focus = sector?.[1] || best?.sector || row.mandate || "企业服务";
  const reason = best ? [best.date, best.title, best.round, best.role].filter(Boolean).join(" · ") :
    "公开关注" + focus + "，需先核实是否覆盖广告技术";
  const topic = topics[sector?.[0] ?? ""] ?? (row.fit >= 2 ?
    "如何把营销环节的效率提升转化为可复核的新增成交" :
    "如何用小规模试点验证付费意愿、续费与交付成本，区分软件收入与代投流水");
  const hook = best ? "关注到贵机构对" + best.title + "的投资。" : "想请教贵机构在" + focus + "方向的投资偏好。";
  const warm = paths.find(p => p.known && !p.review);
  const contact = person?.name || (row.pitch ? "项目接收团队" : item.route ? "官网咨询窗口" : "待找引荐人");
  const review = item.review || hold;
  const action = review ? "先核对利益冲突" : step !== "待联系" ? goal : warm ? "先征询引荐意愿" :
    row.pitch ? "按官网指引接洽" : item.route || row.reach ? "确认项目接收渠道" : "寻找引荐人";
  const next = review ? "先确认业务边界、经办团队和信息隔离。确认前只讨论公开信息。" :
    step === "待联系" && warm ? "只询问对方是否方便介绍负责 AI 应用的同事。获得同意后，再确认材料接收范围。" :
    step === "待联系" && !row.pitch ? "先核实是否看早期 AI 广告项目，索取正确的投递方式。收到回复后再安排交流。" : later;
  const ask = review ? "想先确认贵团队对相近项目的信息隔离安排，是否方便只就公开业务范围交流？" :
    step === "尽调中" ? "能否先对齐本轮尽调问题、资料接收人和反馈节点？" :
    step === "已约谈" || step === "跟进中" ? "下次交流想重点讨论" + topic + "。还有哪些问题希望我们提前准备？" :
    step === "已联系" ? "想确认上次的信息是否收到，是否方便安排 20 分钟讨论" + topic + "？" :
    "请问目前是否关注早期 AI 广告项目？我们希望交流" + topic + "。方便转给相关投资同事吗？";
  const question = close ? "近期有募资完成公告，先问新基金的投资阶段和单笔范围是否匹配。" :
    "先问目前关注的融资阶段，以及看项目时优先验证的指标。";
  return { action, contact, focus, reason, topic, next, question, script: "您好！" + hook + ask };
}

const day = 86400_000;
const offset = 8 * 3600_000;
// 国办发明电〔2026〕10号. Keep weekends free even on make-up days.
export const calendarSource = "https://www1.xinhuanet.com/politics/20261105/69adf4f2f2db490c9fc518874a24d602/c.html";
const holidays2027 = [[101, 103], [205, 213], [403, 405], [501, 505], [609, 609], [915, 915], [1001, 1007]];
function weekday(ms: number) {
  const d = new Date(ms);
  if ([0, 6].includes(d.getUTCDay())) return false;
  const md = (d.getUTCMonth() + 1) * 100 + d.getUTCDate();
  return d.getUTCFullYear() !== 2027 || !holidays2027.some(([a, b]) => md >= a && md <= b);
}
function earliest(entry: Entry | undefined, now: number) {
  let ms = now + offset;
  if (!entry) return ms;
  let since = Math.min(entry.updated, now) + offset;
  for (let left = goals[entry.step][2]; left > 0;) {
    since += day;
    if (weekday(since)) left--;
  }
  ms = Math.max(ms, Math.floor(since / day) * day);
  return ms;
}

// Occupied values use UTC wall-clock milliseconds for Beijing date strings,
// the same representation used by the planner's datetime-local fields.
export function suggestSlot(entry: Entry | undefined, now: number, occupied: number[] = []): string {
  if (entry?.next || ["暂缓", "不再跟进", "已完成"].includes(entry?.step ?? "")) return "";
  const start = earliest(entry, now);
  for (let date = Math.floor(start / day) * day; date < start + 90 * day; date += day) {
    if (!weekday(date)) continue;
    for (const hour of [10, 14, 16]) {
      const slot = date + hour * 3600_000;
      if (slot < start + 15 * 60_000 || occupied.some(t => Math.abs(t - slot) < 30 * 60_000)) continue;
      occupied.push(slot);
      return new Date(slot).toISOString().slice(0, 16);
    }
  }
  return "";
}

export function reservedTimes(entries: readonly Entry[], now: number) {
  return entries.filter(e => e.next && due(e, now) !== "closed")
    .map(e => Date.parse(e.next + ":00Z"));
}

// Proposed times never become reminders until explicitly saved. Fill free
// 30-minute slots by rank, keeping every already scheduled record unchanged.
export function planSchedule(items: readonly PriorityItem[], entries: readonly Entry[], now: number) {
  const byName = new Map(entries.map(e => [e.name, e]));
  const occupied = reservedTimes(entries, now);
  return items.map((item, i) => {
    const entry = byName.get(item.name);
    const when = entry ? due(entry, now) : "none";
    const next = entry?.next || (item.row.paused ? "" : suggestSlot(entry, now, occupied));
    return { item, rank: i + 1, entry, next, when };
  });
}
export const knownKey = "vciq.venture.intermediaries.v1";
export function parseKnown(raw: string | null): string[] | null {
  if (raw === null) return [];
  try {
    const v = JSON.parse(raw);
    if (v.version !== 1 || !Array.isArray(v.names) || v.names.length > 300 ||
      !v.names.every((s: unknown) => typeof s === "string" && s.trim() === s && !!s && s.length <= 160) ||
      new Set(v.names).size !== v.names.length) return null;
    return v.names;
  } catch { return null; }
}
