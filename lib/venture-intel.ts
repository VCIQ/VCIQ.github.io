import { brandDossiers } from "./venture-intel-brands";
import { growthDossiers } from "./venture-intel-growth";
import { overseasDossiers } from "./venture-intel-overseas";

export const factLabels = {
  customer: "客户与场景", model: "商业模式", pricing: "怎么收费",
  technology: "技术与交付", team: "核心团队", proof: "案例与局限",
};
export type FactKey = keyof typeof factLabels;
export type SignalKind = "产品" | "客户" | "融资" | "团队";
export type Dossier = {
  name: string; aliases: string[];
  sources: { label: string; url: string }[];
  facts: Record<FactKey, [string, number, ...number[]]>;
  hypothesis: string; experiment: string;
  events: { date: string; kind: SignalKind; title: string; source: number }[];
};
export const domestic = [growthDossiers[0], ...brandDossiers, growthDossiers[1]];
export const abroad = overseasDossiers;
export const dossiers = [...domestic, ...abroad];
export const byCompany = new Map(dossiers.map(d => [d.name, d]));
export const reviewed = "2026-12-30";

// The matrix only attributes a capability if there is a source for that specific action.
// Numbers are 1-based indexes into that company's evidence list, never ratings.
export const axes = {
  creative: ["制作广告素材", "固定商品和素材授权，比较每条审核通过素材的制作成本。"],
  launch: ["账户投放与调整", "在同一批账户回放策略，比较有效投放量、误停率和人工接管次数。"],
  guard: ["人工审批与限额", "模拟消耗突增、转化延迟和断流，核对越权调价、回滚时间与操作日志。"],
  deep: ["按深层转化优化", "按线索随机分组，固定预算和转化观察期，比较实际到店、付费或履约订单成本。"],
  lift: ["增量实验", "保留未干预对照组，按事先约定的周期报告新增成交和不确定区间。"],
  profit: ["按利润衡量", "按订单扣除退款、履约成本、媒体与服务费，再核对每万元预算带来的增量贡献毛利。"],
};
export type Axis = keyof typeof axes;
export const axisKeys = Object.keys(axes) as Axis[];
type Evidence = Partial<Record<Axis, [string, number]>>;
export const evidence: Record<string, Evidence> = {
  "LeapMind Growth": { creative: ["素材生成", 2], launch: ["跨平台建广告", 5], guard: ["预算例外审批", 3],
    deep: ["购买事件优化", 8], profit: ["商品与店铺利润", 7] },
  "深演智能": { creative: ["分人群生成", 7], launch: ["批建与盯盘", 1], deep: ["筛选有效线索", 7] },
  "易点天下": { creative: ["替换低效素材", 3], launch: ["按日调整", 3], guard: ["草稿先审", 3] },
  "飞书深诺": { creative: ["创意智能体", 1], launch: ["多站批量投放", 3], guard: ["人工复核", 1], deep: ["代理服务付费回传", 6] },
  "物自体科技（Noumena）": { creative: ["图文批量生成", 1] },
  "Triple Whale": { creative: ["素材变体", 4], launch: ["调预算与关停", 1], lift: ["增量实验", 5] },
  "AdAmigo.ai": { creative: ["创意制作", 1], launch: ["账户调拨", 5], guard: ["分项开关", 3] },
  "Madgicx": { creative: ["视频广告", 6], launch: ["自动优化", 1], guard: ["批量审批", 5] },
  "Skai": { launch: ["跨渠道投放", 1], profit: ["利润衡量", 2] },
  "Ryze AI": { launch: ["自动扩量", 4], guard: ["上限与频次", 4], deep: ["有效线索优化", 3] },
};

export const reviewKey = "vciq.venture.peer-review.v1";
export const levels = ["待核实", "待开发", "已有描述", "实测通过"] as const;
export type Assessment = {
  version: 1;
  rows: Record<Axis, { status: typeof levels[number]; note: string }>;
};
export function blankAssessment(): Assessment {
  const rows = Object.fromEntries(axisKeys.map(k => [k, { status: levels[0], note: "" }])) as Assessment["rows"];
  return { version: 1, rows };
}
export function parseAssessment(raw: string | null): Assessment | null {
  if (raw === null) return blankAssessment();
  try {
    if (raw.length > 16000) return null;
    const data = JSON.parse(raw);
    if (data?.version !== 1 || !data.rows || Object.keys(data.rows).length !== axisKeys.length) return null;
    const clean = blankAssessment();
    for (const k of axisKeys) {
      const { status, note } = data.rows[k];
      if (!levels.includes(status) || typeof note !== "string" || note.length > 360) return null;
      clean.rows[k] = { status, note };
    }
    return clean;
  } catch { return null; }
}

export function comparison(axis: Axis, group: Dossier[], self: Assessment) {
  const count = group.filter(d => evidence[d.name]?.[axis]).length;
  const { status } = self.rows[axis];
  const common = count * 2 >= group.length;
  const finding = status === "实测通过" ? common ? "对比成本与稳定性" : "可验证差异"
    : status === "已有描述" ? common ? "补充对照结果" : "优先验证差异"
    : status === "待开发" ? common ? "评估补齐成本" : "先验证需求"
    : common ? "优先核对基础能力" : "资料待补";
  return { count, finding, test: axes[axis][1] };
}
