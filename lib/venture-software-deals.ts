import type { VentureDisclosure } from "./venture-disclosures";

// One public announcement per financing round. Omit cumulative figures,
// financial advisers and investors mentioned only for earlier rounds.
export const softwareDeals: VentureDisclosure[] = [
  {
    kind: "investment", dealId: "software-jiuke", title: "九科信息", date: "2026-01-05",
    sector: "AI 企业自动化", round: "B2 轮",
    institutionId: "特建发亚商基金", role: "领投",
    publisher: "36氪", url: "https://eu.36kr.com/zh/p/3625896773240067",
  },
  {
    kind: "investment", dealId: "software-deeplife", title: "深度智耀", date: "2026-02-02",
    sector: "AI 制药", round: "新一轮（未注明阶段）", roundAmount: "6000 万美元",
    institutionId: "信宸资本", role: "参投",
    coInvestors: [["金镒资本", "参投"], ["凯泰资本", "参投"], ["鼎晖百孚", "追加"], ["新鼎资本", "追加"]],
    publisher: "36氪", url: "https://www.36kr.com/p/3664481484333700",
  },
  {
    kind: "investment", dealId: "software-roundwood", title: "圆木智能", date: "2026-02-10",
    sector: "工业 AI 智能体", round: "天使轮", roundAmount: "数千万元",
    institutionId: "星连资本", role: "领投",
    coInvestors: [["厦金创新", "跟投"]],
    publisher: "投资界", url: "https://news.pedaily.cn/202602/560943.shtml",
  },
  {
    kind: "investment", dealId: "software-nsgt", title: "能师高徒AI", date: "2026-04-17",
    sector: "企业级 AI 智能体", round: "天使轮",
    institutionId: "紫金汇创投", role: "已披露投资方",
    publisher: "投资界", url: "https://news.pedaily.cn/202604/562878.shtml",
  },
  {
    kind: "investment", dealId: "software-zhiyong", title: "智用开物", date: "2026-04-27",
    sector: "工业 AI 智能体", round: "天使+轮", roundAmount: "近亿元",
    institutionId: "瑞枫资本", role: "领投",
    coInvestors: [["创享投资", "跟投"]],
    publisher: "投资界", url: "https://news.pedaily.cn/202604/563219.shtml",
  },
  {
    kind: "investment", dealId: "software-token-infinity", title: "词元无限", date: "2026-07-27",
    sector: "企业级 AI 智能体基础设施", round: "天使++轮",
    institutionId: "临芯投资", role: "领投",
    coInvestors: [["华控基金", "跟投"]],
    publisher: "投资界", url: "https://news.pedaily.cn/202607/566841.shtml",
  },
  {
    kind: "investment", dealId: "software-wanjuan", title: "万卷智能", date: "2026-08-18",
    sector: "工程师智能体", round: "Pre-A 轮", roundAmount: "超千万",
    institutionId: "天际资本", role: "领投",
    publisher: "投资界", url: "https://news.pedaily.cn/202608/567787.shtml",
  },
  {
    kind: "investment", dealId: "software-token-rhythm", title: "基元律动（TokenRhythm）", date: "2026-08-28",
    sector: "AI 基础设施", round: "新一轮（未注明阶段）", roundAmount: "数千万美元",
    institutionId: "弘晖基金", role: "领投",
    coInvestors: [["聚合资本", "参投"], ["尚势资本", "参投"]],
    publisher: "投资界", url: "https://news.pedaily.cn/202608/568248.shtml",
  },
  {
    kind: "investment", dealId: "software-wandou", title: "豌豆智能", date: "2026-12-24",
    sector: "AI 睡眠健康硬件", round: "天使+轮", roundAmount: "亿元级",
    institutionId: "清松资本", role: "领投",
    coInvestors: [["君联资本", "跟投"]],
    publisher: "投资界", url: "https://news.pedaily.cn/202612/573638.shtml",
  },
  {
    kind: "investment", dealId: "software-force-engine", title: "原力引擎", date: "2026-08-26",
    sector: "工业 AI 仿真与智能控制", round: "天使+轮", roundAmount: "近 5000 万元",
    institutionId: "上海科创集团", role: "联合领投",
    coInvestors: [["上海未来产业基金", "联合领投"], ["复旦科创", "联合领投"], ["龙芯创投", "跟投"], ["成为资本", "跟投"]],
    publisher: "投资界", url: "https://news.pedaily.cn/202608/568123.shtml",
  },
];
