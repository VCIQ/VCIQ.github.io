import { peerHistory } from "./venture-capital-data";
import { marketingDeals } from "./venture-marketing-deals";
import { supplementalMarketingDeals } from "./venture-marketing-supplement";
import { hardtechDeals } from "./venture-hardtech-deals";
import { softwareDeals } from "./venture-software-deals";
import { linkedDisclosures } from "./venture-linked-evidence";

// Reviewed public supplements for the venture reader. Dates below are
// publication dates. Keep a fund close separate from a company financing.
export type VentureDisclosure = {
  institutionId: string;
  date: string;
  title: string;
  publisher: string;
  url: string;
  note?: string;
} & ({
  kind: "fund";
  stage: string;
  amount?: string;
} | {
  kind: "investment";
  automatic?: true;
  role: string;
  dealId?: string;
  confirmation?: string;
  sector?: string;
  coInvestors?: [string, string][];
  // Only used for new participants absent from the existing directory.
  defaultInvestorRegion?: string;
  round: string | null;
  roundAmount?: string;
  investorAmount?: string;
});

export const additionalDisclosures: VentureDisclosure[] = [
  ...linkedDisclosures,
  ...peerHistory,
  ...marketingDeals,
  ...supplementalMarketingDeals,
  ...hardtechDeals,
  ...softwareDeals,
  {
    kind: "investment", institutionId: "高榕创投", date: "2026-11-03",
    dealId: "nuanxinjia-c-plus", title: "暖芯迦", sector: "视觉脑机接口", role: "领投",
    round: "C+ 轮", roundAmount: "5 亿元人民币",
    coInvestors: [["人保股权", "跟投"], ["砺思资本", "跟投"], ["建发新兴投资", "跟投"],
      ["东方嘉富", "跟投"], ["丹合资本", "跟投"], ["杭州产投集团", "跟投"], ["君联资本", "追加"]],
    publisher: "投中网", url: "https://m.chinaventure.com.cn/news/111-20261103-393880.html",
  },
  {
    kind: "fund", institutionId: "sofinnova-partners", date: "2026-11-16",
    title: "Sofinnova Crossover II", stage: "终关", amount: "7.25 亿欧元",
    note: "关注欧洲临床阶段的生物制药与医疗技术企业。",
    publisher: "Sofinnova Partners", url: "https://sofinnovapartners.com/news/sofinnova-partners-closes-725m-crossover-ii-fund",
  },
  {
    kind: "fund", institutionId: "legend-capital", date: "2026-10-13",
    title: "杭州君联嘉途股权投资合伙企业（有限合伙）", stage: "募集完成", amount: "认缴总额 31.6 亿元人民币",
    note: "管理人为君联资本管理股份有限公司。出资方披露的是全基金认缴额。",
    publisher: "密尔克卫公告 2026-100", url: "https://static.cninfo.com.cn/finalpage/2026-10-13/1225601380.PDF",
  },
  {
    kind: "fund", institutionId: "gaorong", date: "2026-09-28",
    title: "天津高榕长赢股权投资基金合伙企业（有限合伙）", stage: "募集完成", amount: "认缴总额 32.61 亿元人民币",
    note: "管理人为西藏高榕资本管理有限公司。基金于 9 月 24 日备案。",
    publisher: "新国都公告 2026-052", url: "https://static.cninfo.com.cn/finalpage/2026-09-28/1225585597.PDF",
  },
  {
    kind: "fund", institutionId: "sofinnova-partners", date: "2026-09-28",
    title: "Sofinnova MD Start IV", stage: "终关", amount: "8200 万欧元",
    note: "计划在欧洲和美国孵化 6 至 8 家医疗技术企业。",
    publisher: "Sofinnova Partners", url: "https://sofinnovapartners.com/news/sofinnova-partners-closes-oversubscribed-82-million-sofinnova-md-start-iv-fund-to-create-the-next-generation-of-medtech-companies",
  },
  {
    kind: "fund", institutionId: "a16z", date: "2026-08-28",
    title: "Machine Age Fund", stage: "已募 · 未区分首关或终关", amount: "11 亿美元",
    note: "面向 AI 基础设施，覆盖芯片、存储、网络、数据中心及机器人。",
    publisher: "a16z", url: "https://a16z.com/the-machine-age-fund/",
  },
  {
    kind: "investment", institutionId: "qiming", date: "2026-12-23",
    dealId: "sonosilicon-a1", sector: "芯片级超声", coInvestors: [["中芯聚源", "追加"], ["水木创投", "追加"]],
    title: "荷声科技", role: "领投", round: "A1 轮",
    note: "公告披露 A1 与 A2 两轮合计为亿元级，启明创投领投 A1 轮。",
    publisher: "启明创投", url: "https://www.qimingvc.com/en/node/7724",
  },
  {
    kind: "investment", institutionId: "qiming", date: "2026-11-16",
    title: "CataX AI", role: "独家投资", round: "种子轮", roundAmount: "4000 万元人民币",
    note: "启明创投孵化，企业全称为上海凯思达生物医药科技有限公司。",
    publisher: "启明创投", url: "https://www.qimingvc.com/en/node/7708",
  },
  {
    kind: "investment", institutionId: "qiming", date: "2026-11-04",
    dealId: "lingchuan-b", sector: "半导体",
    coInvestors: [["亦庄国投屹唐盛和基金", "联合领投"], ["朝晖资本", "联合领投"], ["北工投资", "参投"], ["建信（北京）投资", "参投"]],
    title: "凌川科技", role: "联合领投", round: "B 轮", roundAmount: "10 亿元人民币",
    note: "与亦庄国投屹唐盛和基金、朝晖资本共同领投，资金用于芯片研发、量产和市场拓展。",
    publisher: "启明创投", url: "https://www.qimingvc.com/en/node/7704",
  },
];
