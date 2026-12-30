import type { ventureActivity } from "./venture-activity";
import type { VentureDisclosure } from "./venture-disclosures";
import { ventureWindow } from "./venture-network";
import { roundKey, ventureStage } from "./venture-preferences";

type Profile = ReturnType<typeof ventureActivity>["profiles"][number];
type Deal = Extract<VentureDisclosure, { kind: "investment" }>;
export type FitRow = {
  firm: Profile;
  events: Deal[];
  projects: number;
  recent: number;
  leads: number;
  sectors: string[];
  profileOnly: boolean;
};

// Only examine the sector attached to the deal itself. A company name, an
// adjacent financing round or a manager's general interests cannot supply it.
export const tracks = [
  { id: "ai", label: "AI", pattern: /\b(?:ai|aigc|agi|llms?)\b|artificial intelligence|人工智能|大模型|生成式智能|智能体/u },
  { id: "chips", label: "半导体", pattern: /半导体|芯片|集成电路|先进封装|晶圆|光刻|\b(?:semiconductors?|chips?|hbm|eda)\b/u },
  { id: "bci", label: "脑机接口", pattern: /脑机接口|脑机交互|脑计算机接口|\bbci\b|brain[- ]computer interface/u },
  { id: "robot", label: "具身智能", pattern: /具身智能|机器人|灵巧手|\brobot(?:s|ics)?\b|embodied (?:ai|intelligence)/u },
  { id: "health", label: "医疗健康", pattern: /医疗|生物医药|制药|新药|虚拟细胞|临床|生命健康|生物技术|诊断|\b(?:biotech|medtech|healthcare)\b/u },
  { id: "quantum", label: "量子科技", pattern: /量子|\bquantum\b/u },
  { id: "materials", label: "新材料", pattern: /新材料|先进材料|光学界面材料|复合材料|纳米材料|advanced materials/u },
  { id: "energy", label: "新能源", pattern: /新能源|电池|光伏|氢能|储能|风能|可控核聚变|\b(?:batteries|battery|solar)\b/u },
  { id: "space", label: "商业航天", pattern: /航天|火箭|卫星|\b(?:satellites?|spaceflight|aerospace)\b/u },
  { id: "marketing", label: "广告与营销", pattern: /广告|营销|\b(?:geo|adtech|martech)\b/u },
  { id: "enterprise", label: "企业服务", pattern: /企业服务|企业软件|工业软件|云软件|数据库|\b(?:saas|erp|crm)\b/u },
];
export const fitTracks = tracks.map(({ id, label }) => ({ id, label }));
export const fitStages = [
  { id: "early", label: "早期" }, { id: "growth", label: "成长" }, { id: "late", label: "后期" },
];
const fold = (s: string) => s.normalize("NFKC").trim().toLowerCase();
// Keep the original title for display. Chinese releases often append an
// English name in parentheses; a later one may omit it.
export const projectKey = (d: Deal) => fold(d.title)
  .replace(/(?<=\p{Script=Han})\s*\([a-z][a-z0-9 .&-]{2,}\)$/u, "").replace(/\s+/gu, "");
const count = (deals: Deal[]) => new Set(deals.map(projectKey)).size;
const broad = /^(?:未分类|未披露|未知|科技|科技创新|科技创业|硬科技|深科技|高新技术|产业投资|产业转型|创新创业|新兴产业|战略性新兴产业|未来产业|投资|天使投资|初创期|种子期|早期|成长投资)$/u;
const topic = (id: string) => tracks.find(t => t.id === id || fold(t.label) === id ||
  (id === "人工智能" && t.id === "ai") || (id === "机器人" && t.id === "robot"));
const phaseOf = (term: string) => fitStages.find(s => s.id === term || s.label === term)?.label;
const isRound = (term: string) => ventureStage(term) !== "未分类" &&
  (term.length > 1 || /^[a-h]$/u.test(term));

export function verifiedDeals(firm: Profile, end: string, includeUnclassified = false) {
  const rounds = new Map<string, Deal>();
  for (const d of firm.disclosures) {
    if (d.kind !== "investment" || d.automatic || !d.title.trim() ||
      (!includeUnclassified && (!d.sector?.trim() || broad.test(fold(d.sector)))) ||
      d.date > end || !/^\d{4}-\d\d-\d\d$/u.test(d.date) ||
      !Number.isFinite(Date.parse(d.date)) || new Date(d.date).toISOString().slice(0, 10) !== d.date) continue;
    const key = JSON.stringify([projectKey(d), roundKey(d.round),
      ventureStage(d.round) === "未分类" ? d.dealId ?? d.url : null]);
    // Reprints must not move an older round into a newer date window.
    const prior = rounds.get(key);
    if (!prior || d.date < prior.date) rounds.set(key, d);
  }
  return [...rounds.values()].sort((a, b) => b.date.localeCompare(a.date));
}

export function ventureFit(allProfiles: readonly Profile[], query: string, nowMs: number, track = "", stage = "") {
  const window = ventureWindow(nowMs, 90);
  const month = ventureWindow(nowMs);
  const group = topic(fold(track));
  const phase = phaseOf(stage);
  const tokens = fold(query).replace(/\bseries\s+([a-z]\d*\+*)/gu, "$1轮").replace(/\s+轮/gu, "轮")
    .split(/[\s、,]+/u).filter(Boolean);
  const verified: FitRow[] = [];
  const profiles: FitRow[] = [];
  for (const firm of allProfiles) {
    const identity = fold(firm.aliases.join(" "));
    // A, B and stage names act as filters even when an institution's English
    // name contains the same letters. Broad words are not sector evidence.
    const terms = tokens.filter(t => topic(t) || phaseOf(t) || isRound(t) ||
      broad.test(t) || t.length < 2 || !identity.includes(t));
    const matches = (sector: string, deal?: Deal) => {
      const label = fold(sector);
      if (!label || broad.test(label) || (track && !group?.pattern.test(label))) return false;
      const detail = deal ? fold([deal.title, deal.role, ventureStage(deal.round)].join(" ")) : "";
      return terms.every(t => {
        const preset = topic(t);
        if (preset) return preset.pattern.test(label);
        const requested = phaseOf(t);
        if (requested) return !!deal && ventureStage(deal.round) === requested;
        if (isRound(t)) return !!deal && roundKey(deal.round) === roundKey(t);
        if (broad.test(t) || /^[a-z0-9]$/u.test(t)) return false;
        return label.replace(/\s+/gu, "").includes(t) || detail.includes(t);
      });
    };
    const events = verifiedDeals(firm, window.end).filter(d => window.includes(d.date) &&
      (!stage || ventureStage(d.round) === phase) && matches(d.sector!, d));
    if (events.length) {
      verified.push({
        firm, events, projects: count(events), recent: count(events.filter(d => month.includes(d.date))),
        leads: count(events.filter(d => ["领投", "联合领投", "独家投资"].includes(d.role))),
        sectors: [...new Set(events.map(d => d.sector!.trim()))], profileOnly: false,
      });
    } else if (!stage && (track || terms.length)) {
      const sectors = firm.sectors.filter(s => matches(s));
      if (sectors.length) profiles.push({
        firm, sectors, events: [], projects: 0, recent: 0, leads: 0, profileOnly: true,
      });
    }
  }
  verified.sort((a, b) => b.projects - a.projects || b.recent - a.recent || b.leads - a.leads ||
    b.events[0].date.localeCompare(a.events[0].date) || a.firm.name.localeCompare(b.firm.name, "zh-CN"));
  profiles.sort((a, b) => a.firm.name.localeCompare(b.firm.name, "zh-CN"));
  return { window, rows: [...verified, ...profiles], verified, profiles };
}
