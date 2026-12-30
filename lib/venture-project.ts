import { projectKey, tracks, verifiedDeals, type FitRow } from "./venture-fit";
import { ventureWindow } from "./venture-network";
import { roundKey, ventureStage } from "./venture-preferences";
import { marketingFocus } from "./venture-marketing";
import type { VentureDisclosure } from "./venture-disclosures";

type Firm = FitRow["firm"];
type Deal = FitRow["events"][number];
export type ProjectInput = { brief: string; track: string; round: string };
const fold = (s: string) => s.normalize("NFKC").toLowerCase().trim();

export const projectTracks = [
  ...tracks,
  { id: "optics", label: "光电与光计算", pattern: /光电|光计算|光互联|硅光|光子芯片|光通信|光模块/u },
  { id: "manufacturing", label: "先进制造", pattern: /智能制造|先进制造|高端装备|超导装备|工业自动化|精密制造/u },
  { id: "mobility", label: "智能出行", pattern: /无人配送|自动驾驶|智能驾驶|无人驾驶|无人车|智能出行/u },
  { id: "security", label: "网络安全", pattern: /网络安全|信息安全|数据安全|cybersecurity/u },
  { id: "consumer", label: "消费", pattern: /消费|零售|电商|电子商务/u },
];

// Map common descriptions to the same vocabulary used on the transaction
// side. A subfield match is stronger than sharing a broad industry.
const fields: [string, string[], RegExp][] = [
  ["AI 制药", ["ai", "health"], /\bai\s*(?:辅助|驱动的?)?(?:制药|药物|新药)|智能制药|计算制药|人工智能.{0,6}(?:药物|制药|新药)/u],
  ["药物研发", ["health"], /药物发现|药物设计|药物研发|drug discovery/u],
  ["虚拟细胞", ["health"], /虚拟细胞|virtual cell/u],
  ["生物医药", ["health"], /生物医药|生物制药|生物药/u],
  ["医疗器械", ["health"], /医疗器械|医疗设备|医学影像|超声成像/u],
  ["大模型", ["ai"], /大模型|大语言模型|大规模语言模型|\bllms?\b/u],
  ["视频大模型", ["ai"], /视频大模型|视频生成|文生视频/u],
  ["广告营销", ["marketing", "enterprise"], /广告|\badtech\b|\bai\s*(?:4|for)\s*ads?\b/u],
  ["智能体", ["ai"], /智能体|\bagents?\b/u],
  ["可穿戴", ["consumer"], /可穿戴|智能眼镜|智能耳机/u],
  ["新材料", ["materials"], /新材料|材料研发|材料发现/u],
  ["光学界面材料", ["materials"], /光学界面材料/u],
  ["视觉脑机接口", ["bci"], /视觉脑机|视觉皮层假体/u],
  ["脑机接口", ["bci"], /脑机接口|脑机交互|脑计算机接口|\bbci\b/u],
  ["灵巧手", ["robot"], /灵巧手|多指手|机械手/u],
  ["具身智能", ["robot"], /具身智能|人形机器人/u],
  ["先进封装", ["chips"], /先进封装|芯粒|\bchiplets?\b/u],
  ["存算芯片", ["chips"], /存算芯片|存算一体|近存计算/u],
  ["芯片级超声", ["chips"], /芯片级超声/u],
  ["硅光芯片", ["chips", "optics"], /硅光芯片|硅光集成|硅光子/u],
  ["光互联", ["optics"], /光互联|光互连/u],
  ["光计算", ["optics"], /光计算|光子计算/u],
  ["量子计算", ["quantum"], /量子计算|quantum computing/u],
  ["燃料电池", ["energy"], /燃料电池/u],
  ["固态电池", ["energy"], /固态电池/u],
  ["核聚变", ["energy"], /核聚变/u],
  ["数据库", ["enterprise"], /数据库|database/u],
  ["无人配送", ["mobility"], /无人配送|末端配送/u],
  ["超导装备", ["manufacturing"], /超导装备|超导设备/u],
  ["商业航天", ["space"], /商业航天|商业火箭/u],
];

function tags(text: string) {
  const positive = fold(text).replace(/(?:\bai\s*4\s*|人工智能赋能)(?=[\u4e00-\u9fff])/gu, "ai ").split(/[,。;!?\n]|但是|而是|转向/u)
    .map(s => s.replace(/(?:不做|不投|不涉及|不是|并非|不含|排除|暂不|非主营).*/u, "")).join(" ");
  const ids = new Set(projectTracks.filter(t => t.pattern.test(positive)).map(t => t.id));
  const details = fields.filter(([, , pattern]) => pattern.test(positive));
  const focus = marketingFocus(positive);
  if (focus) details.unshift([focus[1], ["marketing"], focus[2]]);
  const placement = /广告投放|投放广告/u;
  if (focus ? ["optimize", "buying", "b2b"].includes(focus[0]) : placement.test(positive))
    details.push(["广告投放", ["marketing"], placement]);
  for (const [, groups] of details) for (const id of groups) ids.add(id);
  return { ids, details, focus };
}

export const projectRounds = [
  "Pre-Seed", "种子轮", "天使轮", "天使+轮", "Pre-A 轮", "Pre-A+ 轮", "A 轮", "A+ 轮", "A1 轮", "A2 轮", "Pre-B 轮", "B 轮",
  "B+ 轮", "Pre-C 轮", "C 轮", "C+ 轮", "C3 轮", "D 轮", "E 轮", "F 轮", "Pre-IPO",
];

export function inferRound(brief: string) {
  const candidates = new Map<string, string>();
  for (const s of fold(brief).replace(/[‐‑–—]/gu, "-").split(/[,。;!?\n]|本轮|此次|正在|目前|计划|拟融/u)) {
    if (/上一轮|上轮|已完成|曾获|此前|已获|后续|完成了|不考虑|不是|放弃/u.test(s)) continue;
    for (const m of s.matchAll(/(?<![a-z0-9])(?:(?:pre[\s-]*)?[a-h]\d*\+*\s*轮|(?:天使|种子)\+*轮|pre[\s-]*(?:ipo|seed)\b|series\s+[a-h]\d*\+*(?![a-z])|\b(?:angel|seed) round\b)/gu)) {
      const key = roundKey(m[0]);
      if (ventureStage(m[0]) !== "未分类") candidates.set(key,
        projectRounds.find(r => roundKey(r) === key) ?? m[0].toUpperCase());
    }
  }
  return candidates.size === 1 ? [...candidates.values()][0] : "";
}

export function projectIntent(input: ProjectInput) {
  const brief = input.brief.slice(0, 1200);
  const { ids, details, focus } = tags(brief);
  const manual = projectTracks.find(t => t.id === input.track);
  const topics = manual ? [manual] : projectTracks.filter(t => ids.has(t.id));
  // An AI agent alone is not an advertising case. Keep broad matches
  // available but require a marketing application for the narrow list.
  const relevant = details.filter(([, groups]) => !manual || groups.includes(manual.id));
  const marketing = relevant.filter(([, groups]) => groups.includes("marketing"));
  // A specific use case supersedes the generic word "广告" in the brief.
  // The broad label stays on the deal so a general brief still finds it.
  const specific = marketing.filter(([label]) => label !== "广告营销");
  const labels = focus && (!manual || manual.id === "marketing") ? [focus[1]] :
    (specific.length ? specific : marketing.length ? marketing : relevant).map(([label]) => label);
  const round = input.round === "any" ? "" : input.round || inferRound(brief);
  return { topics, labels, round, phase: round ? ventureStage(round) : "" };
}
type Intent = ReturnType<typeof projectIntent>;

export function overlap(text: string, goal: Intent) {
  const { ids, details } = tags(text);
  const topics = goal.topics.filter(t => ids.has(t.id)).map(t => t.label);
  const labels = details.map(([label]) => label).filter(label => goal.labels.includes(label));
  if (!topics.length && !labels.length) return;
  return { topics, labels };
}

function describe(deal: Deal, goal: Intent) {
  const common = overlap(deal.sector!, goal);
  if (!common) return;
  const exact = !!goal.round && roundKey(deal.round) === roundKey(goal.round);
  if (goal.round && (!exact && (goal.phase === "未分类" || ventureStage(deal.round) !== goal.phase))) return;
  return { deal, ...common, exact };
}
type Case = NonNullable<ReturnType<typeof describe>>;
const compare = (a: Case, b: Case) => Number(!!b.labels.length) - Number(!!a.labels.length) ||
  Number(b.exact) - Number(a.exact) || b.labels.length - a.labels.length || b.topics.length - a.topics.length;
const lead = (c: Case) => ["领投", "联合领投", "独家投资"].includes(c.deal.role);

export function summarizeCases(cases: Case[], recent: ReturnType<typeof ventureWindow>) {
  const projects = (items: Case[]) => new Set(items.map(c => projectKey(c.deal))).size;
  return { cases, projects: projects(cases), recent: projects(cases.filter(c => recent.includes(c.deal.date))),
    leads: projects(cases.filter(lead)) };
}

type Close = Extract<VentureDisclosure, {kind: "fund"}>;

// Only equally relevant cases can contribute activity or leadership to
// a candidate's rank. Never combine a lead on one deal with a round on another.
function recommendation(firm: Firm, cases: Case[], close: Close | undefined, recent: ReturnType<typeof ventureWindow>) {
  const best = cases.filter(c => compare(c, cases[0]) === 0);
  const evidence = summarizeCases(best, recent);
  const signals = [evidence.leads > 0 && "领投或独投", close && "近半年完成募资",
    evidence.recent > 0 && "近90天有投资"].filter((s): s is string => !!s);
  return { firm, ...summarizeCases(cases, recent), close, signals, evidence };
}

function order(a: ReturnType<typeof recommendation>, b: ReturnType<typeof recommendation>) {
  return compare(a.cases[0], b.cases[0]) || b.signals.length - a.signals.length ||
    b.evidence.leads - a.evidence.leads || b.evidence.recent - a.evidence.recent ||
    b.cases[0].deal.date.localeCompare(a.cases[0].deal.date) || a.firm.name.localeCompare(b.firm.name, "zh-CN");
}

export function matchProject(profiles: readonly Firm[], input: ProjectInput, nowMs: number) {
  const year = ventureWindow(nowMs, 365);
  const fundingWindow = ventureWindow(nowMs, 180);
  const recent = ventureWindow(nowMs, 90);
  const goal = projectIntent(input);
  const ready = !!(goal.labels.length || goal.topics.length);
  const references: { firm: Firm; sectors: string[] }[] = [];
  let otherPhase = 0;
  const rows = (ready ? profiles : []).flatMap(firm => {
    const deals = verifiedDeals(firm, year.end).filter(d => year.includes(d.date));
    const cases = deals.flatMap(deal => {
      const item = describe(deal, goal);
      return item ? [item] : [];
    }).sort((a, b) => compare(a, b) || b.deal.date.localeCompare(a.deal.date));
    if (!cases.length) {
      if (deals.some(d => overlap(d.sector!, goal))) otherPhase++;
      else {
        const sectors = firm.sectors.filter(s => overlap(s, goal));
        if (sectors.length) references.push({ firm, sectors });
      }
      return [];
    }
    const close = firm.disclosures.filter((d): d is Close => d.kind === "fund" &&
      ["终关", "募集完成", "最终关闭"].includes(d.stage) && fundingWindow.includes(d.date))
      .sort((a, b) => b.date.localeCompare(a.date))[0];
    return [recommendation(firm, cases, close, recent)];
  }).sort(order);
  references.sort((a, b) => a.firm.name.localeCompare(b.firm.name, "zh-CN"));
  // Filtering re-ranks on the retained cases. An unrelated round must not
  // make a manager appear more active in a narrower set of results.
  function subset(accept: (c: Case) => boolean) {
    return rows.flatMap(row => {
      const cases = row.cases.filter(accept);
      return cases.length ? [recommendation(row.firm, cases, row.close, recent)] : [];
    }).sort(order);
  }
  return { ready, goal, year, recent, rows, references, otherPhase,
    detail: subset(c => !!c.labels.length), precise: subset(c => !!c.labels.length && c.exact), exact: subset(c => c.exact) };
}

export type ProjectResult = ReturnType<typeof matchProject>;
