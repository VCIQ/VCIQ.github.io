import type { VentureDisclosure } from "./venture-disclosures";

// Dates refer to the cited disclosures. Shared institutions do not identify
// which fund financed a project or the manager's remaining investment capital.
export const linkedDisclosures: VentureDisclosure[] = [
  {
    kind: "fund", institutionId: "联想之星", date: "2026-12-22",
    title: "联想之星六期基金", stage: "终关", amount: "16 亿元人民币",
    note: "联想控股披露，六期基金已有 20 个项目通过投决，未逐项披露交割情况。",
    publisher: "联想控股", url: "https://www.legendholdings.com.cn/News/detail.aspx?contentid=2809&nodeid=1124&page=ContentPage",
  },
  {
    kind: "fund", institutionId: "华控基金", date: "2026-12-02",
    title: "深圳华控前沿科技私募创业投资基金", stage: "终关", amount: "60 亿元人民币",
    note: "基金在募集期间已开始投资，方向覆盖人工智能、量子计算、商业航天和脑机接口等。",
    publisher: "华控基金", url: "https://www.thcapital.com.cn/article/374.html",
  },
  {
    kind: "fund", institutionId: "博原资本", date: "2026-11-17",
    title: "博原资本二期人民币基金", stage: "终关", amount: "近 11 亿元人民币",
    note: "出资方包括博世集团等产业资本，关注人工智能在工业场景中的应用。",
    publisher: "博原资本 · 美通社", url: "https://www.prnasia.com/story/556661-1.shtml",
  },
  {
    kind: "fund", institutionId: "砺思资本", date: "2026-10-21",
    title: "天津砺思星深股权投资合伙企业（有限合伙）", stage: "募集完成", amount: "实缴总额 75.2 亿元人民币",
    note: "出资人汤臣倍健披露全体合伙人已实缴到位，其中汤臣倍健实缴 5000 万元。",
    publisher: "汤臣倍健公告 · 新浪财经", url: "https://vip.stock.finance.sina.com.cn/corp/view/vCB_AllBulletinDetail.php?id=12652241&stockid=300146",
  },
  {
    kind: "investment", institutionId: "联想之星", date: "2026-12-18",
    dealId: "tianxuan-materials-202612", title: "天璇新材料", role: "领投",
    round: "新一轮（未注明阶段）", sector: "光学界面材料",
    coInvestors: [["乾融控股", "参投"], ["纪源资本", "参投"]],
    publisher: "联想之星", url: "https://www.legendstar.com.cn/news/482534430872272773",
  },
  {
    kind: "investment", institutionId: "砺思资本", date: "2026-12-17",
    dealId: "grid-robotics-first", title: "理格万物（Grid Robotics）", role: "领投",
    round: "首轮（未注明阶段）", sector: "具身智能",
    coInvestors: [["DeepSeek", "跟投"], ["红杉中国", "跟投"], ["逐际动力", "跟投"]],
    note: "12 月披露首轮完整投资方及工商变更，实际投资时间和金额未披露。",
    publisher: "投资界", url: "https://news.pedaily.cn/202612/573331.shtml",
  },
  {
    kind: "investment", institutionId: "华控基金", date: "2026-12-15",
    dealId: "baiyao-a", title: "百曜科技", role: "参投", round: "A 轮", sector: "AI 虚拟细胞",
    coInvestors: [["康君资本", "参投"], ["零一创投", "参投"], ["凯泰资本", "参投"], ["齐济投资", "参投"]],
    note: "仅计报道明确列出投资方的 A 轮，单轮金额未披露。",
    publisher: "科创板日报 · 东方财富网", url: "https://finance.eastmoney.com/a/202612153955655752.html",
  },
  {
    kind: "investment", institutionId: "联想之星", date: "2026-12-01",
    dealId: "douxiaobao-angel", title: "豆小宝", role: "参投", round: "天使轮", sector: "AI 可穿戴终端",
    roundAmount: "数千万元人民币", coInvestors: [["XVC", "参投"]],
    note: "按报道披露日计，文中未列真实交割日。",
    publisher: "雷峰网", url: "https://www.leiphone.com/category/industrynews/Khyc7evyhxY4fdqn.html",
  },
  {
    kind: "investment", institutionId: "华控基金", date: "2026-12-04",
    dealId: "photonic-nexus-202612", title: "芯界光核", role: "领投", round: "第三轮（阶段待核）", sector: "光互联",
    roundAmount: "亿元级人民币", coInvestors: [["东方嘉富", "跟投"]],
    note: "采用企业成立以来的融资次序，公开报道对具体阶段的表述不一致。",
    publisher: "大河财立方", url: "https://www.dahecube.com/live/903654.html",
  },
  {
    kind: "investment", institutionId: "砺思资本", date: "2026-10-22",
    dealId: "yuanshi-angel-plus", title: "元示科技", role: "领投", round: "天使+轮", sector: "AI 虚拟细胞",
    coInvestors: [["道彤投资", "跟投"]],
    note: "原文以 Monolith 列名。天使轮及天使+轮合计近亿元，未披露单轮金额。",
    publisher: "投中网", url: "https://www.chinaventure.com.cn/news/111-20261022-393720.html",
  },
  {
    kind: "investment", institutionId: "博裕投资", date: "2026-10-20",
    dealId: "neolix-e", title: "新石器（Neolix）", role: "联合领投", round: "E 轮", sector: "无人配送",
    roundAmount: "4 亿美元",
    coInvestors: [["砺思资本", "参投"], ["纪源资本", "参投"], ["Vertex Growth", "参投"], ["华映资本", "参投"],
      ["广汽资本", "参投"], ["金鼎资本", "参投"], ["朗玛峰创投", "参投"], ["高榕创投", "跟投"],
      ["磊石资本", "跟投"], ["软银亚洲", "跟投"], ["亦庄国投", "跟投"]],
    note: "另一联合领投方为未具名的国家级基金，此处仅列部分具名投资方。",
    publisher: "新华财经", url: "https://www.cnfin.com/gs-lb/detail/20261020/4483545_1.html",
  },
  {
    kind: "investment", institutionId: "博原资本", date: "2026-10-19",
    dealId: "memsilicon-a", title: "铭芯启睿", role: "领投", round: "A 轮", sector: "存算芯片",
    roundAmount: "超 4 亿元人民币",
    coInvestors: [["米哈游", "跟投"], ["博世创投", "跟投"], ["创领资本", "跟投"], ["兆易创新", "跟投"],
      ["复容投资", "追加"], ["国开科创", "追加"], ["恒裕资本", "追加"], ["锦秋基金", "追加"],
      ["顺禧基金", "追加"], ["中科创星", "追加"]],
    note: "此处仅列部分具名投资方，博原资本与博世创投按原报道分别列示。",
    publisher: "科创板日报", url: "https://www.chinastarmarket.cn/detail/2508542",
  },
];
