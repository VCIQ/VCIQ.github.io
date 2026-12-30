import { domestic, dossiers, type Dossier } from "./venture-intel";

export const models = ["订阅与用量", "投放规模分档", "订阅加服务", "项目与托管"] as const;
export const filters = ["全部证据", "有付费规模", "有收入数据", "有利润或毛利率", "缺收入数据"] as const;
export type CommercialModel = typeof models[number];
type Link = Dossier["sources"][number];
type Disclosure = {
  model: CommercialModel;
  unit: string;
  scale: string;
  paid?: string;
  revenue?: string;
  profit?: string;
  check: string;
  // A number points to the existing, 1-based source list in the dossier.
  sources: (Link | number)[];
};

const details: Record<string, Disclosure> = {
  "LeapMind Growth": {
    model: "订阅与用量", unit: "Halo · 平台月费与积分",
    scale: "官网列出电商及游戏投放案例，未给出付费团队总数。创始人过往管理的项目规模不能计入 Halo。",
    check: "按团队记录积分消耗、每条过审素材成本与次月续费，检查高用量客户能否覆盖推理成本。",
    sources: [5, 4],
  },
  "深演智能": {
    model: "项目与托管", unit: "广告投放与智能体产品",
    scale: "2026 年上半年新签智能体产品合同中，约 30% 的客户采购多个智能体。该比例只覆盖新签产品客户。",
    revenue: "2026 年上半年集团收入 3.98247 亿元，智能体营销服务占 92.9%，智能体产品占 7.1%。",
    profit: "集团毛利率 24.5%，期内利润 819.5 万元。AI 投手的单品利润未单列。",
    check: "把软件订阅和人工服务分别核算，跟踪客户从单个工具升级到多个模块后的新增毛利。",
    sources: [{ label: "港交所 · 深演 2026 中报，客户与财务见 PDF 第 12、16–18 页", url: "https://www.hkexnews.hk/listedco/listconews/sehk/2026/0925/2026092500416_c.pdf#page=17" }],
  },
  "易点天下": {
    model: "订阅加服务", unit: "AdsGo.ai · 月费与投放抽成",
    scale: "AdsGo.ai 官网列出 500 多个品牌，未说明其中多少品牌付费。",
    revenue: "2026 年上半年集团收入 22.32 亿元。其中整合营销服务 11.97 亿元，广告平台业务 9.84 亿元。",
    profit: "整合营销服务毛利率 9.73%，广告平台业务毛利率 19.38%。集团归母净利润 7,845.15 万元，不能据此推算 AdsGo.ai 利润。",
    check: "按投放规模对同一批客户试算两种套餐。把媒体采购、软件和人工分开，检查抽成降档后能否覆盖服务成本。",
    sources: [
      { label: "AdsGo.ai · 品牌覆盖", url: "https://www.adsgo.ai/" },
      { label: "巨潮资讯 · 易点天下 2026 半年报，主要财务指标及第 21 页", url: "https://static.cninfo.com.cn/finalpage/2026-08-21/1225484460.PDF#page=21" },
    ],
  },
  "飞书深诺": {
    model: "项目与托管", unit: "Marvy · 工具与运营团队",
    scale: "集团官网列出累计服务 17 万多家客户，年度管理广告预算 80 亿美元，未注明统计年度。突破 35 亿美元是发展历程中的早期记录。两项预算均不能计入软件收入。",
    check: "将托管媒体预算、实际服务费和软件续费分开，按市场核算每个投手能覆盖的活跃账户数。",
    sources: [{ label: "飞书深诺 · 公司介绍与发展历程", url: "https://www.meetsocial.com/about" }],
  },
  "物自体科技（Noumena）": {
    model: "项目与托管", unit: "GrowX · 结果服务费与 Token 用量",
    scale: "据高鹄资本，头部客户按结果支付服务费，专业用户按 Token 付费。已有品牌合作案例，两类付费客户数均待核。",
    check: "试点前约定可归因的增量订单、退款期和服务费上限。单列驻场工时与模型调用成本，比较两种交付的毛利。",
    sources: [{ label: "高鹄资本 · 物自体双轨收费说明", url: "https://www.cygnusequity.com/news/1163.html" }, 5],
  },
  "Triple Whale": {
    model: "订阅与用量", unit: "年交易额与套餐",
    scale: "官网称使用品牌超过 6 万，涵盖免费用户的可能性需保留。",
    paid: "2023 年 2 月融资公告披露付费品牌超过 5,000 家。与当前使用品牌的统计时间不同，不能相除计算付费率。",
    check: "按同一注册月份追踪免费转付费、升级与续费，检验增量实验能否带来更高续费率。",
    sources: [1, { label: "Triple Whale · 2023 年 B 轮公告及付费品牌数", url: "https://www.webwire.com/ViewPressRel.asp?aId=300093" }],
  },
  "AdAmigo.ai": {
    model: "订阅加服务", unit: "工作区与可选人工托管",
    scale: "官网列出 2,000 多个广告账户。一家代理商可能管理多个账户，付费公司数待核。",
    check: "对相同预算的客户比较自助版和托管版。用托管增收抵扣新增投手工时、素材和售后成本。",
    sources: [{ label: "AdAmigo.ai · 广告账户覆盖", url: "https://www.adamigo.ai/" }],
  },
  "Madgicx": {
    model: "投放规模分档", unit: "月投放额与追踪插件",
    scale: "官网称覆盖 20 万多名广告主，未注明当期付费人数。客户广告支出与软件账单分开。",
    check: "按客户近三个月的实际消耗模拟跨档账单，检查淡旺季、插件和多账户带来的费用变化。",
    sources: [1, 2],
  },
  "Skai": {
    model: "投放规模分档", unit: "年投放额与平台年费",
    scale: "2026 年 10 月公告称覆盖超过 8,200 家品牌及代理商，未单列付费合同数。",
    revenue: "股东 O.R.T. 的估值报告采用 2025 年公司收入约 1.28 亿美元。该数字用于估值，未经评估方独立审计。",
    check: "为大客户单列实施、渠道对接与持续支持成本，比较年度合同回款和第一年交付成本。",
    sources: [
      { label: "Skai · 2026 年第三季度公告", url: "https://skai.io/press-releases/skai-q3-report-highlights-new-stakes-for-advertisers-as-ai-takes-on-more-media-decisions/" },
      { label: "特拉维夫交易所 · O.R.T. 持股估值附件第 5、9 页", url: "https://mayafiles.tase.co.il/rpdf/1731001-1732000/P1731580-01.pdf#page=9" },
    ],
  },
  "Ryze AI": {
    model: "订阅与用量", unit: "工作区数量与使用额度",
    scale: "官网称有 2,000 多名营销人员使用。一个客户可有多位成员，付费企业数待核。",
    check: "按每家代理商实际启用的工作区分摊订阅费，再加入客户支持工时，判断扩容后的单客成本。",
    sources: [{ label: "Ryze AI · 使用者口径", url: "https://www.get-ryze.ai/" }],
  },
};

export const commercialRows = dossiers.map(doc => {
  const info = details[doc.name];
  const [pricing, ...pricingRefs] = doc.facts.pricing;
  const links = [...pricingRefs, ...info.sources].map(s => typeof s === "number" ? doc.sources[s - 1] : s);
  return { ...info, name: doc.name, pricing, region: domestic.includes(doc) ? "国内" : "海外",
    sources: [...new Map(links.map(link => [link.url, link])).values()] };
});

export function commercialSelection(region: string, model: string, evidence: string) {
  return commercialRows.filter(row => (!region || row.region === region) && (!model || row.model === model)
    && (evidence === "全部证据" || (evidence === "有付费规模" && row.paid)
      || (evidence === "有收入数据" && row.revenue) || (evidence === "有利润或毛利率" && row.profit)
      || (evidence === "缺收入数据" && !row.revenue)));
}
