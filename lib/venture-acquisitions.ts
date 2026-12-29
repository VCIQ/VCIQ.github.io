import { homepageMaterialUrl } from "./homepage-event-identity";

// Control transactions have buyers and targets, not funding rounds.
// Keep them out of the financing and co-investment ledgers.
export type VentureAcquisition = {
  id: string;
  date: string;
  closed?: string;
  kind: "增资控股" | "收购";
  buyer: string;
  target: string;
  sector: string;
  amount?: string;
  stake?: string;
  note: string;
  publisher: string;
  url: string;
  confirmation?: string;
  confirmationLabel?: string;
};

export const acquisitions: VentureAcquisition[] = [
  {
    id: "sitecore-scrunch-202606", date: "2026-06-03", kind: "收购",
    buyer: "Sitecore", target: "Scrunch", sector: "AI 品牌营销（GEO）",
    note: "Sitecore 宣布已收购 Scrunch，将 AI 搜索中的品牌曝光和引用分析接入内容管理平台。公告未单列交割日。",
    publisher: "Sitecore 收购公告",
    url: "https://www.sitecore.com/company/newsroom/press-releases/2026/06/sitecore-acquires-scrunch-to-help-brands-influence-discovery--and-buying-decisions",
  },
  {
    id: "focusmedia-taimei-202605", date: "2026-05-28", closed: "2026-05-15", kind: "增资控股",
    buyer: "分众传媒", target: "钛镁时代（钛镁AI）", sector: "AI 品牌营销（GEO）",
    amount: "2,000 万元人民币", stake: "51%",
    note: "分众传媒全资子公司上海分众多媒体技术集团有限公司增资取得钛镁时代（上海）人工智能科技有限公司控股权。交割日和增资额据分众传媒半年报。",
    publisher: "证券时报",
    confirmationLabel: "分众传媒半年报第 149 页",
    url: "https://www.stcn.com/article/detail/3932084.html",
    confirmation: "https://disc.static.szse.cn/disc/disk03/finalpage/2026-08-19/3cb7d235-3a06-4c58-a180-3e1f3a9364c6.PDF#page=149",
  },
];

export function acquisitionSourceUrls(rows: VentureAcquisition[] = []) {
  return rows.flatMap(row => row.confirmation ? [row.url, row.confirmation] : [row.url])
    .map(homepageMaterialUrl).filter(Boolean);
}
