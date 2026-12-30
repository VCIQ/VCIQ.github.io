import { homepageMaterialUrl } from "./homepage-event-identity";
import { coreName, exited } from "./venture-capital";
import { investmentManager, managementRole, type VentureContact } from "./venture-contacts";
import type { Intro } from "./venture-introductions";
import type { MaterialPlan } from "./venture-materials";
import type { Entry } from "./venture-pipeline";
import type { conversation } from "./venture-plan";
import type { PriorityItem } from "./venture-priority";
import type { WatchEvent } from "./venture-watch";

export type BriefContext = {
  item: PriorityItem;
  entry?: Entry;
  paths: readonly Intro[];
  talk: ReturnType<typeof conversation>;
  guide: MaterialPlan;
  news?: WatchEvent;
  contacts: readonly VentureContact[];
};
export const scenarios = ["首次接洽", "请求引荐", "约谈准备", "跟进问题"] as const;
export type Scenario = typeof scenarios[number];

export function briefContacts({ item, contacts }: BriefContext) {
  const team = contacts.filter(p => p.firm === item.name && p.kind !== "author" && homepageMaterialUrl(p.url));
  const priority = item.people.map(p => p.person.name);
  const order = (p: VentureContact) => priority.includes(p.name) ? priority.indexOf(p.name) : priority.length;
  return team.sort((a, b) => order(a) - order(b));
}

export function suggestedScenario({ item, entry, paths, guide }: BriefContext): Scenario {
  const step = entry?.step ?? item.step;
  if (step === "已约谈") return "约谈准备";
  if (step && step !== "待联系") return "跟进问题";
  return !item.review && !guide.review && paths.some(p => p.known && !p.review) ? "请求引荐" : "首次接洽";
}

// A dated event may start a conversation about the institution only. Verify
// the exact record again, so an event from a neighbouring row cannot leak in.
function newsFor({ item, news }: BriefContext) {
  if (!news?.verified || !homepageMaterialUrl(news.url)) return;
  return item.row.firm.disclosures.find(d => d.kind === news.kind && d.title === news.title &&
    d.url === news.url && d.date === news.date && (d.kind === "fund" ? news.label === d.stage :
      !d.automatic && !exited(d.role) && news.label === [d.round, d.role].filter(Boolean).join(" · ")));
}

function angle(p?: VentureContact) {
  if (p && /投后|投资者关系/u.test(p.role)) return {
    ask: "能否请您指点负责 AI 应用的投资团队和项目递交方式？",
    prepare: "用一句话交代客户、问题和产品边界，只询问转介方式。",
  };
  if (p && investmentManager(p)) return {
    ask: "初筛时您更想看同预算下的增量成交，还是跨客户复用的效果？",
    prepare: "准备一页对照实验设计，讲清基线、归因窗口和样本边界。",
  };
  if (p && (p.kind === "partner" || managementRole(p))) return {
    ask: "判断这类产品的长期价值时，您更看重跨平台能力，还是客户持续付费的证据？",
    prepare: "准备一页商业模式对照，区分软件收入和媒体流水，说明平台自有工具的替代风险。",
  };
  return {
    ask: "请问目前是否关注早期 AI 广告项目，方便告知负责团队和项目接收方式吗？",
    prepare: "先核实融资阶段、投资方向和接收渠道，再决定是否递交摘要。",
  };
}

export function investorBrief(context: BriefContext, selected: string, mode: Scenario) {
  const { item, guide, entry, talk } = context;
  const { name, row } = item;
  const stopped = (s?: string) => !!s && ["暂缓", "已完成", "不再跟进"].includes(s);
  if (guide.version === "暂缓发送" || row.paused || row.level === "C" || row.direct.length ||
    row.firm.name !== name || (entry && entry.name !== name) || stopped(entry?.step) || stopped(item.step)) return null;
  const person = briefContacts(context).find(p => p.name === selected);
  const intro = mode === "请求引荐";
  const greeting = !intro && person ? person.name + "您好！" : "您好！";
  const review = item.review || guide.review || row.similar.length > 0 || row.exposure.length > 0 ||
    [person?.experience, person?.project].some(p => p && coreName(p.name));
  if (review) {
    const check = {
      "首次接洽": "想就 AI 广告产品的公开业务范围向贵团队请教。涉及同类项目时，贵团队如何安排经办人员和信息隔离？",
      "请求引荐": "想先了解" + name + "在相近业务上的信息隔离安排，方便指点公开咨询入口吗？无需转交任何材料。",
      "约谈准备": "如果安排交流，能否先确认参会人员和信息隔离安排？我们希望只讨论公开业务范围。",
      "跟进问题": "想请教贵团队如何核实业务重叠并落实信息隔离。方便告知负责核对的团队吗？",
    };
    return {
      person, news: undefined, script: greeting + check[mode],
      question: "若存在业务重叠，是否有独立团队负责评估？",
      prepare: "先核实团队和披露边界，只谈公开信息，不转交材料。",
    };
  }
  const event = newsFor(context);
  const latest = event?.kind === "fund" ? "留意到有关“" + event.title + "”的公开消息。" :
    event && row.relevant.some(d => d.url === event.url && d.title === event.title) ?
      "关注到贵机构对" + event.title + "的投资。" : "";
  const interest = person?.sectors.find(s => /AI|人工智能|营销|广告|企业服务|企业软件|新媒体|出海/u.test(s));
  const opener = interest ? "从公开资料了解到您关注" + interest + "。" :
    latest || (row.best ? "关注到贵机构对" + row.best.title + "的投资。" : "");
  const role = angle(person);
  const question = event?.kind === "fund" ? "这只基金关注哪些融资阶段，早期 AI 广告项目是否在范围内？" :
    event && !latest ? "贵机构目前是否也关注广告技术和 AI 应用？" : role.ask;
  const subject = "我们在做 AI 广告产品，想和您讨论“" + talk.topic + "”这个问题。";
  const diligence = entry?.step === "尽调中";
  const script = intro ? "想请教一下，您是否方便帮忙联系" + name + "的" +
    (person?.name ?? "AI 应用投资团队") + "？我们希望交流" + talk.focus + "场景下的 AI 广告产品。请先征求对方意愿，无需代转材料。" :
    mode === "首次接洽" ? opener + subject + role.ask :
    mode === "约谈准备" ? subject + "如果安排 20 分钟交流，您希望我们提前准备什么？" :
    diligence ? "想确认本轮尽调的优先问题、指定收件人和反馈时间，方便先对齐资料范围吗？" :
    "想就“" + talk.topic + "”请教您的看法。" + role.ask;
  const prepare = intro ? "只征询引荐意愿。核实身份与业务边界后，再联系投资团队。" :
    diligence && mode === "跟进问题" ? "按问题逐项确认接收人、用途及回复日期。" :
    mode === "约谈准备" ? "建议按 5 分钟场景、10 分钟验证方法、5 分钟下一步来谈。" : role.prepare;
  const followUp = intro ? "能否先确认对方的职责和接洽意愿？" :
    !script.includes(question) ? question :
    person ? "继续评估前，您希望先验证哪一项假设？" : "初步判断是否合适，通常需要哪些公开信息？";
  return { person, news: intro ? undefined : event, script: greeting + script, question: followUp, prepare };
}
